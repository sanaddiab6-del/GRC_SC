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
- Target (after treatment) is proposed: for mitigate/transfer/avoid strictly lower than the inherent
  rating on likelihood or impact (never higher); for accept the code sets it to the inherent rating.
- Rating quality (2026-12-03): a likelihood quote must state the exposure as a fact (no "we think",
  "may", "not sure"); an impact quote must name the affected asset or its data (anchor words of the
  A4 asset draft), and may be the likelihood sentence only if that sentence names the data.
- Current is never proposed here: it stays not rated until verified control evidence exists.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .case_plan_gates import invented_years, sentences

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


def asset_sentence(asset_draft: Any, objective: str, fallback: str = "") -> str:
    """The asset's own objective sentence, as the case plan quoted it for the A4 draft (its
    planned_quote), else the fallback (the A6 slot's quote: the case plan gives an asset's chain
    the same sentence). Only a sentence that is really in the objective is returned."""
    for candidate in ((asset_draft or {}).get("planned_quote") if isinstance(asset_draft, dict) else "", fallback):
        candidate = " ".join(str(candidate or "").split())
        if candidate and quote_in_objective(candidate, objective):
            return candidate[:QUOTE_MAX_CHARS]
    return ""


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
    "likelihood_objective_quote: a sentence that states the exposure as a fact, never one that only "
    "supposes it (we think, may, not sure).",
    "impact_objective_quote: copy it ONLY from case_objective_for_rating_quotes, never from "
    "affected_asset_profile or any other field. affected_asset_profile only says which data words the "
    "impact quote must name.",
    "impact_preferred_objective_sentence is the affected asset's own sentence of the objective: quote this "
    "sentence for impact if it names the affected data. Otherwise quote another objective sentence that names "
    "the affected data; use the likelihood sentence only if it names the data.",
    "If no sentence of the objective names the affected data, impact is not_rated: that is correct.",
    "Never mention an incident, breach, loss, fine, amount, year or past event the objective does not state.",
    "proposed_treatment is a proposal only (mitigate, transfer, avoid or accept) with a reason; "
    "target_likelihood and target_impact are the expected rating after that treatment: for mitigate, "
    "transfer or avoid, lower than the inherent rating on likelihood or impact (never higher); for "
    "accept, the target equals the inherent rating.",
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


# A sentence that only supposes a fact ("We think ... may appear ..., but we are not sure") cannot
# ground a likelihood: likelihood needs a stated exposure.
_UNCERTAIN = re.compile(
    r"\b(?:we\s+(?:think|believe|suspect|assume|guess)|may|might|maybe|perhaps|possibly|probably|could|"
    r"not\s+sure|unsure|unclear|it\s+seems|apparently|we\s+do\s+not\s+know)\b", re.IGNORECASE)
# Words of an asset's classification or purpose that do not name data ("confidential", "store").
_GENERIC = frozenset("""
    the and for with our from into that this are its all any use used using data information store stores stored
    storing manage manages managing management enable enables support supports supporting contain contains
    containing service services real time high highly sensitivity sensitive confidential restricted public secret
    internal classification level secure scalable reliable reliability tools staff delivery core main
    process processing processes provide provides availability integrity critical
""".split())
_ANCHOR_WORD = re.compile(r"[a-z][a-z0-9]{2,}")


def _stems(text: str, skip=frozenset()) -> set[str]:
    return {w[:5] for w in _ANCHOR_WORD.findall(str(text or "").casefold()) if w not in skip}


def anchors(asset: dict | None) -> tuple[set[str], set[str]]:
    """(asset name stems, data stems from its classification and business purpose)."""
    if not asset:
        return set(), set()
    name = _stems(asset.get("name"), frozenset({"the", "and", "for", "with", "our"}))
    data = _stems(f"{asset.get('information_classification', '')} {asset.get('business_purpose', '')}",
                  _GENERIC)
    return name, data


def sentence_of(quote: str, objective: str) -> tuple[int | None, str]:
    """Position and text of the objective sentence that contains the quote."""
    q = f" {_norm(quote)} "
    for n, sentence in enumerate(sentences([objective])):
        if q in f" {_norm(sentence)} ":
            return n, sentence
    return None, quote


def _field(name: str, raw: dict, matrix: dict, objective: str) -> tuple[dict | None, str | None]:
    axis = "probability" if name == "likelihood" else "impact"
    label = raw.get(name)
    if label in (None, "", NOT_RATED):
        return None, "no_basis_not_rated"
    index = index_of(matrix, axis, label)
    if index is None:
        return None, "label_not_in_matrix"
    quote = _clean_text(raw.get(f"{name}_objective_quote"), QUOTE_MAX_CHARS)
    reason = _clean_text(raw.get(f"{name}_reason"), REASON_MAX_CHARS)
    if not quote_in_objective(quote, objective):
        return None, "quote_not_in_objective"
    if len(reason) < 10:
        return None, "reason_missing"
    if invented_in_reason(reason, objective):
        return None, "invented_fact_in_reason"
    return {"label": label, "index": index, "quote": quote, "reason": reason}, None


def _target(raw: dict, matrix: dict) -> tuple[dict | None, str | None]:
    picked = {}
    for name, axis in (("likelihood", "probability"), ("impact", "impact")):
        label = raw.get(f"target_{name}")
        if label in (None, "", NOT_RATED):
            return None, "no_basis_not_rated"
        index = index_of(matrix, axis, label)
        if index is None:
            return None, "label_not_in_matrix"
        picked[name] = {"label": label, "index": index}
    return picked, None


def validate_proposed_rating(raw: Any, *, objective: str, matrix: dict, asset: dict | None = None) -> dict:
    """Cleaned proposal for one A6 draft. Fields that fail a gate become not_rated.

    asset: the affected asset (asset_profile of the A4 draft); its name, classification and
    business purpose are the words an impact quote must name.
    """
    raw = raw if isinstance(raw, dict) else {}
    out = {"status": "proposed_not_verified", "matrix_urn": matrix["urn"], "matrix": matrix["name"],
           "asset": (asset or {}).get("name"), "likelihood": NOT_RATED, "impact": NOT_RATED,
           "inherent": NOT_RATED, "treatment": NOT_RATED, "target": NOT_RATED, "current": NOT_RATED,
           "dropped": {}}
    likelihood, why = _field("likelihood", raw, matrix, objective)
    if likelihood and _UNCERTAIN.search(sentence_of(likelihood["quote"], objective)[1]):
        likelihood, why = None, "likelihood_quote_uncertain"
    if likelihood:
        out["likelihood"] = likelihood
    else:
        out["dropped"]["likelihood"] = why

    impact, why = _field("impact", raw, matrix, objective)
    if impact:
        name_stems, data_stems = anchors(asset)
        quote_stems = _stems(impact["quote"])
        same = likelihood is not None and (
            sentence_of(impact["quote"], objective)[0] is not None
            and sentence_of(impact["quote"], objective)[0] == sentence_of(likelihood["quote"], objective)[0])
        if not asset:
            impact, why = None, "affected_asset_unknown"
        elif not quote_stems & (name_stems | data_stems):
            impact, why = None, "impact_quote_names_no_asset_or_data"
        elif same and not quote_stems & data_stems:
            impact, why = None, "impact_quote_is_the_likelihood_sentence"
    if impact:
        out["impact"] = impact
    else:
        out["dropped"]["impact"] = why

    inherent = None
    if likelihood and impact:
        inherent = {"likelihood": likelihood, "impact": impact,
                    "level": level_of(matrix, likelihood["index"], impact["index"])}
        out["inherent"] = inherent
    else:
        out["dropped"]["inherent"] = "needs_likelihood_and_impact"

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

    if not inherent or out["treatment"] == NOT_RATED:
        out["dropped"]["target"] = "needs_inherent_and_treatment"
        return out
    p, i = likelihood["index"], impact["index"]
    if out["treatment"]["strategy"] == "accept":
        # Accepting changes nothing: the target is the inherent rating (written by the code).
        target = {"likelihood": {"label": likelihood["label"], "index": p},
                  "impact": {"label": impact["label"], "index": i}, "set_by_code": "accept_keeps_inherent"}
        why = None
    else:
        target, why = _target(raw, matrix)
        if target:
            tp, ti = target["likelihood"]["index"], target["impact"]["index"]
            if tp > p or ti > i:
                target, why = None, "target_above_inherent"
            elif (tp, ti) == (p, i):
                target, why = None, "target_not_lower_than_inherent"
    if target:
        out["target"] = {**target, "level": level_of(matrix, target["likelihood"]["index"],
                                                      target["impact"]["index"])}
    else:
        out["dropped"]["target"] = why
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
        parts.append("Inherent rating: not rated (a rating needs a supported likelihood and impact).")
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


def inherent_cell(rating: Any) -> tuple[str, str] | None:
    """(likelihood label, impact label) of a rated proposal, else None."""
    if not is_rated(rating):
        return None
    return rating["inherent"]["likelihood"]["label"], rating["inherent"]["impact"]["label"]


def differentiation_note(cells: list[tuple[str, str] | None]) -> str | None:
    """A note for the human reviewer when every rated risk of a case has the same inherent cell
    (Nawras, 2026-12-03: all "3 - likely / 3 - serious"). It never rejects or changes a value."""
    rated = [c for c in cells if c]
    if len(rated) < 2 or len(set(rated)) > 1:
        return None
    likelihood, impact = rated[0]
    return (f"Reviewer note: all {len(rated)} rated risks of this case have the same inherent rating "
            f"(likelihood {likelihood}, impact {impact}). Check that each rating follows its own stated "
            f"exposure and affected data before approving. The proposed values were not changed.")
