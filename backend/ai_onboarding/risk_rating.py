"""Proposed risk rating for an A6 risk scenario draft: the code decides, not the model.

Plan M06, steps 12, 17, 18 (2026-12-03). Pure functions, no model call, no database write.

- Methodology: the platform matrix chosen by the user, 5x5 ISO-27005. Its own labels are the
  only accepted values. Read from the loaded RiskMatrix when it exists, otherwise from the
  stored library file shipped with the platform (read-only).
- A rating is a likelihood/impact pair. Each half needs its matrix label, an exact quote of the
  objective, and a one-line reason. A label not on the matrix, a quote that is not in the
  objective, or a reason that states an incident, loss, history, year or figure the objective
  does not state drops the pair to not_rated. not_rated is always a valid answer.
- Treatment is a proposal only: mitigate, transfer, avoid or accept. "accept" never creates a
  RiskAcceptance and never sets the scenario's treatment (that needs the platform's own
  acceptance workflow).
- Target (after treatment) is proposed: never above the inherent rating, equal to it for accept.
- Current is never proposed here: it stays not rated until verified control evidence exists.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .case_plan_gates import invented_years

MATRIX_URN = "urn:intuitem:risk:matrix:5x5-iso27005"
MATRIX_LIBRARY_FILE = "risk-matrix-5x5-iso-27005.yaml"
NOT_RATED = "not_rated"
TREATMENTS = ("mitigate", "transfer", "avoid", "accept")
QUOTE_MIN_WORDS = 4
QUOTE_MAX_CHARS = 220
REASON_MAX_CHARS = 180


class MatrixUnavailable(Exception):
    pass


def _matrix_fields(definition: dict) -> dict:
    return {key: definition[key] for key in ("probability", "impact", "risk", "grid") if key in definition}


@lru_cache(maxsize=1)
def _library_matrix() -> dict:
    import yaml
    from django.conf import settings

    path = Path(getattr(settings, "LIBRARIES_PATH", Path(settings.BASE_DIR) / "library" / "libraries"))
    data = yaml.safe_load((path / MATRIX_LIBRARY_FILE).read_text(encoding="utf-8"))
    matrix = next(m for m in data["objects"]["risk_matrix"] if m["urn"].lower() == MATRIX_URN)
    return {"urn": MATRIX_URN, "name": matrix["name"], **_matrix_fields(matrix)}


def selected_matrix() -> dict:
    """The 5x5 ISO-27005 definition: the loaded RiskMatrix if present, else the library file."""
    try:
        from core.models import RiskMatrix

        loaded = RiskMatrix.objects.filter(urn=MATRIX_URN).first()
    except Exception:  # noqa: BLE001 - no database (offline tests): the library file is the same matrix
        loaded = None
    if loaded is not None:
        return {"urn": MATRIX_URN, "name": loaded.name, **_matrix_fields(loaded.json_definition)}
    try:
        return _library_matrix()
    except Exception as exc:  # noqa: BLE001 - no matrix means no rating, never a guessed one
        raise MatrixUnavailable(str(exc)) from exc


def labels(matrix: dict, axis: str) -> list[str]:
    return [str(item["name"]) for item in matrix[axis]]


def index_of(matrix: dict, axis: str, label: Any) -> int | None:
    """Matrix position of an exact label, else None. Never maps a near label."""
    names = labels(matrix, axis)
    return names.index(label) if isinstance(label, str) and label in names else None


def level_of(matrix: dict, probability: int, impact: int) -> str:
    """Display only: the commit leaves the official level to core.models.risk_scoring."""
    return str(matrix["risk"][matrix["grid"][probability][impact]]["name"])


# GRC rubric per level of the 5x5 ISO-27005 matrix (2026-12-03, Nawras: every risk got the middle
# cell). Likelihood follows the exposure the objective states; impact follows the affected data or
# asset (its classification and business purpose). Keyed by matrix position.
LIKELIHOOD_RUBRIC = (
    "No stated weakness makes the scenario reachable; it needs several conditions the objective does not state.",
    "A stated weakness exists, but only a few named internal people can reach it and the objective states a "
    "control that limits it.",
    "A stated weakness is reachable by internal staff in normal work, with no stated control against misuse.",
    "The objective states an exposure that makes misuse easy and unnoticed: shared credentials, nobody "
    "reviews or monitors, active accounts of people who left, or third-party remote access with no agreement.",
    "The objective states the weakness is open to the internet or to many unknown parties with no control at all.",
)
IMPACT_RUBRIC = (
    "Public or non-sensitive information; no effect on customers or on a business service.",
    "Internal operational data or tools; limited, recoverable disruption of an internal process.",
    "Personal data of employees or a limited part of customer data, or disruption of one business service.",
    "Customer financial or personal data (card payments, customer records, transactions) or a regulated "
    "service: exposure, change or loss would harm many customers and the licence.",
    "The core service stops for all customers, or full card data of all customers is exposed, with "
    "regulatory and licence consequences.",
)


def prompt_scale(matrix: dict) -> dict:
    """What the model sees: the labels it must copy, each with its GRC rubric."""
    def rubric(axis, texts):
        return [{"label": item["name"], "meaning": texts[n] if len(matrix[axis]) == len(texts) else
                 item.get("description", "")} for n, item in enumerate(matrix[axis])]
    return {
        "matrix": matrix["name"],
        "likelihood_labels": rubric("probability", LIKELIHOOD_RUBRIC),
        "impact_labels": rubric("impact", IMPACT_RUBRIC),
        "treatments": list(TREATMENTS),
    }


def asset_profile(asset_draft: Any) -> dict | None:
    """The affected asset of an A6 draft: name (the A4 title subject), classification, purpose."""
    if not isinstance(asset_draft, dict):
        return None
    title = str(asset_draft.get("title") or "")
    name = title.split(":", 1)[-1].split(" — ")[0].strip()
    attrs = {a.get("field"): str(a.get("proposed_value") or "").strip()
             for a in asset_draft.get("proposed_attributes") or [] if isinstance(a, dict)}
    if not name:
        return None
    return {"name": name[:120], "information_classification": attrs.get("information_classification", "")[:180],
            "business_purpose": attrs.get("business_purpose", "")[:180]}


def wire_schema(matrix: dict) -> dict:
    """The proposed_rating object of the A6 model result (labels are enums of the matrix)."""
    likelihood = {"type": "string", "enum": [*labels(matrix, "probability"), NOT_RATED]}
    impact = {"type": "string", "enum": [*labels(matrix, "impact"), NOT_RATED]}
    quote = {"type": "string", "maxLength": QUOTE_MAX_CHARS}
    reason = {"type": "string", "maxLength": REASON_MAX_CHARS}
    props = {
        "likelihood": likelihood, "likelihood_objective_quote": quote, "likelihood_reason": reason,
        "impact": impact, "impact_objective_quote": quote, "impact_reason": reason,
        "proposed_treatment": {"type": "string", "enum": [*TREATMENTS, NOT_RATED]},
        "treatment_reason": reason,
        "target_likelihood": likelihood, "target_impact": impact,
    }
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


PROMPT_RULES = (
    "proposed_rating: choose likelihood and impact ONLY from risk_rating_scale labels, copied exactly.",
    "For each, copy into *_objective_quote the exact words of the case objective that support it "
    "(at least four words, copied, not reworded), and give a one-line reason.",
    "If the objective gives no basis for a value, answer not_rated. not_rated is a correct answer.",
    "Use the meaning of each label: likelihood follows the exposure the objective states; impact follows "
    "the affected data or asset in affected_asset_profile (its classification and business purpose).",
    "Never mention an incident, breach, loss, fine, amount, year or past event the objective does not state.",
    "proposed_treatment is a proposal only (mitigate, transfer, avoid or accept) with a reason; "
    "target_likelihood and target_impact are the expected rating after that treatment and are never "
    "higher than the inherent rating. For accept, the target equals the inherent rating.",
)


# --- gates --------------------------------------------------------------------------------

_WORDS = re.compile(r"[a-z0-9]+(?:['’-][a-z0-9]+)*")
# History: allowed only when the objective states it too (checked by word stem).
_HISTORY = re.compile(
    r"\b(?:previous(?:ly)?|in\s+the\s+past|history|historical(?:ly)?|happened|occurred|"
    r"last\s+(?:year|month|week|quarter)|recently|frequently|repeatedly|several\s+times|"
    r"(?:has|have|had)\s+(?:already\s+)?(?:been\s+)?(?:exploited|abused|breached|attacked|hacked|compromised|"
    r"leaked|lost|stolen|fined|suffered|experienced))\b",
    re.IGNORECASE,
)
# An event or loss: a risk may say it COULD happen ("could lead to loss of card data"); stated as
# a fact it must be in the objective.
_EVENT = re.compile(
    r"\b(?:incidents?|breach(?:es|ed)?|attacked|hacked|compromised|leak(?:ed|s)?|stolen|theft|lost|"
    r"loss(?:es)?|fined?|fines|penalt(?:y|ies)|lawsuits?|outages?|downtime|ransom\w*)\b",
    re.IGNORECASE,
)
_HEDGE = re.compile(r"\b(?:could|may|might|would|can|cannot|potential(?:ly)?|possible|possibly|risk\s+of|"
                    r"if|likel(?:y|ihood)|lead\s+to|result\s+in|expose\w*|enable\w*|allow\w*)\b", re.IGNORECASE)
_FIGURE = re.compile(r"(?:[$€£¥]|\b(?:usd|eur|jod|sar|aed|gbp)\b)\s*\d|\d[\d,.]*\s*(?:%|percent|million|billion|"
                     r"thousand|k\b|m\b|usd|eur|jod|sar|aed|gbp|dollars?|dinars?|euros?|customers|users|records)",
                     re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _norm(text: str) -> str:
    return " ".join(_WORDS.findall(str(text or "").casefold().replace("’", "'")))


def _stem(word: str) -> str:
    return re.sub(r"[^a-z]", "", word.casefold())[:5]


def quote_in_objective(quote: str, objective: str) -> bool:
    """An exact (normalized) run of at least QUOTE_MIN_WORDS words of the objective."""
    q = _norm(quote)
    return len(q.split()) >= QUOTE_MIN_WORDS and f" {q} " in f" {_norm(objective)} "


def invented_in_reason(reason: str, objective: str) -> list[str]:
    """History, losses, figures or years in a reason that the objective does not state."""
    text = str(reason or "")
    objective_stems = {_stem(w) for w in re.findall(r"[A-Za-z]+", objective or "")}
    objective_numbers = set(_NUMBER.findall(objective or ""))
    found = []

    def stated(words: str) -> bool:  # the key word is the last one ("has been compromised")
        return _stem(re.findall(r"[A-Za-z]+", words)[-1]) in objective_stems

    for match in _HISTORY.finditer(text):
        if not stated(match.group(0)):
            found.append(match.group(0))
    for match in _EVENT.finditer(text):
        clause = re.split(r"[.;:!?]", text[:match.start()])[-1]
        if not stated(match.group(0)) and not _HEDGE.search(clause):
            found.append(match.group(0))
    for match in _FIGURE.finditer(text):
        if not set(_NUMBER.findall(match.group(0))) <= objective_numbers:
            found.append(match.group(0))
    found += invented_years([text], [objective])
    return found


def _clean_text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _pair(raw: dict, matrix: dict, objective: str, prefix: str = "") -> tuple[dict | None, str | None]:
    """A rated likelihood/impact pair with its quotes and reasons, or (None, drop code)."""
    picked = {}
    for name, axis in (("likelihood", "probability"), ("impact", "impact")):
        label = raw.get(prefix + name)
        if label in (None, "", NOT_RATED):
            return None, "no_basis_not_rated"
        index = index_of(matrix, axis, label)
        if index is None:
            return None, "label_not_in_matrix"
        picked[name] = {"label": label, "index": index}
        if not prefix:  # the inherent rating carries the evidence; the target follows the treatment
            quote = _clean_text(raw.get(f"{name}_objective_quote"), QUOTE_MAX_CHARS)
            reason = _clean_text(raw.get(f"{name}_reason"), REASON_MAX_CHARS)
            if not quote_in_objective(quote, objective):
                return None, "quote_not_in_objective"
            if len(reason) < 10:
                return None, "reason_missing"
            if invented_in_reason(reason, objective):
                return None, "invented_fact_in_reason"
            picked[name].update(quote=quote, reason=reason)
    return picked, None


def validate_proposed_rating(raw: Any, *, objective: str, matrix: dict) -> dict:
    """Cleaned proposal for one A6 draft. Fields that fail a gate become not_rated."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"status": "proposed_not_verified", "matrix_urn": matrix["urn"], "matrix": matrix["name"],
           "inherent": NOT_RATED, "treatment": NOT_RATED, "target": NOT_RATED,
           "current": NOT_RATED, "dropped": {}}
    inherent, why = _pair(raw, matrix, objective)
    if inherent:
        p, i = inherent["likelihood"]["index"], inherent["impact"]["index"]
        out["inherent"] = {**inherent, "level": level_of(matrix, p, i)}
    else:
        out["dropped"]["inherent"] = why

    strategy = raw.get("proposed_treatment")
    reason = _clean_text(raw.get("treatment_reason"), REASON_MAX_CHARS)
    if strategy in (None, "", NOT_RATED):
        out["dropped"]["treatment"] = "no_basis_not_rated"
    elif strategy not in TREATMENTS:
        out["dropped"]["treatment"] = "treatment_not_allowed"
    elif len(reason) < 10:
        out["dropped"]["treatment"] = "reason_missing"
    elif invented_in_reason(reason, objective):
        out["dropped"]["treatment"] = "invented_fact_in_reason"
    elif strategy == "accept" and not inherent:
        out["dropped"]["treatment"] = "accept_requires_inherent_rating"
    else:
        out["treatment"] = {"strategy": strategy, "reason": reason}

    if inherent and out["treatment"] != NOT_RATED:
        target, why = _pair(raw, matrix, objective, prefix="target_")
        if target:
            tp, ti = target["likelihood"]["index"], target["impact"]["index"]
            p, i = inherent["likelihood"]["index"], inherent["impact"]["index"]
            if tp > p or ti > i:
                why, target = "target_above_inherent", None
            elif out["treatment"]["strategy"] == "accept" and (tp, ti) != (p, i):
                why, target = "accept_changes_rating", None
        if target:
            out["target"] = {**target, "level": level_of(matrix, tp, ti)}
        else:
            out["dropped"]["target"] = why
    else:
        out["dropped"]["target"] = "needs_inherent_and_treatment"
    return out


def is_rated(rating: Any) -> bool:
    return isinstance(rating, dict) and isinstance(rating.get("inherent"), dict)


def rationale_text(rating: dict) -> str:
    """The "Proposed rating" paragraph of the native description (plain text)."""
    if not is_rated(rating) and rating.get("treatment") == NOT_RATED:
        return ""
    parts = [f"Proposed rating ({rating['matrix']}; AI proposal approved for saving by a reviewer, "
             f"not verified by evidence):"]
    inherent = rating.get("inherent")
    if isinstance(inherent, dict):
        for name in ("likelihood", "impact"):
            x = inherent[name]
            parts.append(f"Inherent {name} {x['label']}: {x['reason']} Objective: \"{x['quote']}\".")
    else:
        parts.append("Inherent rating: not rated (the objective gives no basis).")
    parts.append("Current rating: not rated (no verified control evidence).")
    treatment = rating.get("treatment")
    if isinstance(treatment, dict):
        note = " Proposal only: no risk acceptance is created." if treatment["strategy"] == "accept" else ""
        parts.append(f"Proposed treatment: {treatment['strategy']}. {treatment['reason']}{note}")
    target = rating.get("target")
    if isinstance(target, dict):
        parts.append(f"Proposed target after treatment (residual, proposed): likelihood "
                     f"{target['likelihood']['label']}, impact {target['impact']['label']}.")
    return " ".join(parts)
