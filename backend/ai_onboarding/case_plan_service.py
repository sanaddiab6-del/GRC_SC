"""SICO AI case plan: how many drafts each activity gets, decided from the objective.

The model lists the assets the objective names, each with a quote (case_plan_llm). This
module checks every quote against the objective (the same check as the Pre-Assessment),
drops anything that is not an asset, an asset whose existence the text doubts, and repeats,
and then counts. Stated deficiencies are found by code alone: sentences of the objective
that say something is missing, never done, shared or stale and are not uncertain (the
Pre-Assessment cue lists). The model never decides a number.

Nothing here calls a model or writes to the database. The Pre-Assessment modules are only
imported, never changed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .pre_assessment_service import copied_words, normalize_text, verify_quote
from .pre_assessment_topics import (
    WEAKNESS_TYPES,
    RequirementCandidate,
    deficiency_cue_position,
    is_external_demand,
    is_uncertain,
    missing_anchors,
    states_obligation_or_plan,
    shortlist_requirements,
    states_deficiency,
    topics_for_text,
)
from .sico_ai_case_draft_views import DRAFT_ACTIVITIES

# Activity numbers on SICO AI Next (1-3 are source-backed scaffolds, not AI drafts).
ASSETS, THREATS, RISKS, CONTROLS, POLICIES, EVIDENCE = 4, 5, 6, 7, 8, 9
REQUIREMENT_REVIEWS, FINDINGS, REMEDIATION, EFFECTIVENESS = 10, 11, 12, 13
HUMAN_REVIEW, RESIDUAL, REPORTS = 14, 15, 16
_EXPECTED_CODES = {
    ASSETS: "assets", THREATS: "threats", RISKS: "risk_scenarios", CONTROLS: "applied_controls",
    POLICIES: "policies", EVIDENCE: "evidence_requests", REQUIREMENT_REVIEWS: "requirement_reviews",
    FINDINGS: "audit_findings", REMEDIATION: "remediation", EFFECTIVENESS: "control_effectiveness",
    HUMAN_REVIEW: "human_review", RESIDUAL: "residual_risk", REPORTS: "reports",
}
assert all(DRAFT_ACTIVITIES[n - 1][0] == code for n, code in _EXPECTED_CODES.items()), \
    "SICO activity registry has changed; refuse to guess."
PLANNED_ACTIVITIES = tuple(sorted(_EXPECTED_CODES))

# Limits. Every per-activity limit stays at or below 12, the draft index limit of the page.
MAX_ASSETS = 6
MAX_FINDINGS = 5
MAX_POLICIES = 3
MAX_REQUIREMENT_REVIEWS = 3
MAX_EFFECTIVENESS = 3
MAX_RESIDUAL = 3
# The total number of drafts of a planned case (user, 2026-11-30: 45). Change it here only.
MAX_TOTAL_DRAFTS = 45
MAX_ASSET_NAME_CHARS = 80

ASSET_TYPES = (
    "application", "data_store", "server_or_infrastructure", "endpoint_device",
    "network_or_remote_access", "cloud_or_third_party_service", "identity_or_account",
    "backup_media", "physical_site", "payment_device", "communication_service",
)
OTHER_TYPE = "other"

# Words that make a name a governance item, not an asset.
_NOT_ASSET = re.compile(
    r"\b(polic(?:y|ies)|strateg(?:y|ies)|team|teams|training|awareness|assessments?|audits?|"
    r"compliance|certifi\w*|programm?e?s?|committee|procedures?|frameworks?|standards?|iso|pci|ecc|"
    r"nist|risks?|objectives?|requirements?|roadmap)\b",
    re.IGNORECASE,
)
# A name made only of these words is people, not an asset.
_PEOPLE = frozenset("""
    staff employee employees people user users team manager managers developer developers customer
    customers client clients vendor vendors student students parent parents personnel workforce
    contractor contractors partner partners it the our their its and of
""".split())
_STOPWORDS = frozenset("""
    the our their its and for with all any are was were has have had this that from into onto
    company organization organisation business we they you use uses used using keep kept
""".split())

# Existence doubt. "not sure if we have a firewall" doubts the asset; "not sure if staff
# laptops are encrypted" doubts a property of laptops that exist.
_EXISTENCE_VERBS_BEFORE = re.compile(
    r"\b(have|has|had|use|uses|using|own|owns|run|runs|there is|there are|got)\b", re.IGNORECASE)
_EXISTENCE_WORDS_AFTER = re.compile(
    r"^\W*(?:\w+\W+){0,3}?(exist|exists|existed|saved|stored|kept|held|retained|recorded|"
    r"installed|deployed|in place|used)\b",
    re.IGNORECASE,
)
_UNCERTAIN_CUE = re.compile(
    r"\b(not sure|unsure|not certain|uncertain|don'?t know|do not know|no idea|maybe|perhaps|"
    r"probably|possibly|might|we think|i think|not clear|unclear|not known|unknown)\b",
    re.IGNORECASE,
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\n+")


@dataclass(frozen=True)
class VerifiedAsset:
    index: int  # 1-based, order of first mention in the objective
    name: str
    asset_type: str
    quote: str
    sentence: str
    position: int


# --------------------------------------------------------------------------- helpers

def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalize_text(text).casefold())


def _stem(word: str) -> str:
    return word[:5]


def _name_stems(name: str) -> set[str]:
    return {_stem(w) for w in _words(name) if len(w) >= 3 and w not in _STOPWORDS}


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", normalize_text(text).casefold())


def _forms(word: str) -> set[str]:
    """A word and its singular/plural forms ("account", "accounts"; "entry", "entries")."""
    forms = {word, word + "s", word + "es"}
    if word.endswith("ies"):
        forms.add(word[:-3] + "y")
    if word.endswith("es"):
        forms.add(word[:-2])
    if word.endswith("s"):
        forms.add(word[:-1])
    if word.endswith("y"):
        forms.add(word[:-1] + "ies")
    return forms


def _name_words(name: str) -> list[str]:
    return [w for w in _words(name) if len(w) >= 3 and w not in _STOPWORDS]


def name_in_text(name: str, text: str) -> bool:
    """At least one meaningful word of the name appears in the text as a whole word, singular
    or plural ("accounts" matches "account", never "accountant"). Short names written with a
    hyphen ("Wi-Fi") are compared without spaces and hyphens."""
    text_words = set(_words(text))
    if any(_forms(w) & text_words for w in _name_words(name)):
        return True
    compact = _compact(name)
    return len(compact) >= 4 and compact in _compact(text)


def is_not_an_asset(name: str) -> bool:
    words = [w for w in _words(name) if w not in _STOPWORDS]
    if not words:
        return True
    return bool(_NOT_ASSET.search(name)) or all(w in _PEOPLE for w in words)


def existence_doubted(sentence: str, name: str) -> bool:
    """True when the sentence doubts that the asset exists, not just one of its properties."""
    text = normalize_text(sentence)
    cue = _UNCERTAIN_CUE.search(text)
    if cue is None:
        return False
    stems = _name_stems(name)
    after = text[cue.end():]
    # The first word of the name after the cue.
    hit = None
    for match in re.finditer(r"[A-Za-z0-9]+", after):
        if _stem(match.group(0).casefold()) in stems:
            hit = match
            break
    if hit is None:
        return False  # the asset is named before the doubt: "a database but not sure if ..."
    if _EXISTENCE_VERBS_BEFORE.search(after[: hit.start()]):
        return True  # "not sure if we have a firewall"
    rest = after[hit.end():]
    # Skip the remaining words of the name: "not sure if card numbers are saved".
    for word in rest.split()[:3]:
        if _stem(re.sub(r"\W", "", word).casefold()) in stems:
            rest = rest[rest.find(word) + len(word):]
    return bool(_EXISTENCE_WORDS_AFTER.search(rest))


def _field(item: dict, *names: str) -> Any:
    # Keys as the model wrote them: "Asset type", "asset_type", "asset's_type" all match.
    simple = {re.sub(r"[^a-z]", "", str(k).casefold().replace("'s", "")): v for k, v in item.items()}
    for name in names:
        value = simple.get(re.sub(r"[^a-z]", "", name))
        if value not in (None, ""):
            return value
    return None


def _asset_type(value: Any) -> str:
    text = re.sub(r"[^a-z]+", "_", str(value or "").casefold()).strip("_")
    return text if text in ASSET_TYPES else OTHER_TYPE


def _same_asset(a: VerifiedAsset, name: str, asset_type: str) -> bool:
    if a.name.casefold() == name.casefold():
        return True
    return a.asset_type == asset_type != OTHER_TYPE and bool(_name_stems(a.name) & _name_stems(name))


# --------------------------------------------------------------------------- assets

def verify_assets(raw_assets: Any, objective: str) -> tuple[list[VerifiedAsset], list[dict[str, str]]]:
    """Keep only assets with a verified quote that names them and states they exist."""
    dropped: list[dict[str, str]] = []
    candidates: list[tuple[int, str, str, str, str]] = []
    if not isinstance(raw_assets, list):
        return [], [{"reason": "no_asset_list", "name": ""}]
    text = normalize_text(objective)
    for raw in raw_assets[:20]:
        if not isinstance(raw, dict):
            dropped.append({"reason": "not_an_object", "name": ""})
            continue
        name = normalize_text(str(_field(raw, "name", "asset_name", "asset") or ""))[:MAX_ASSET_NAME_CHARS]
        quote = str(_field(raw, "quote", "evidence") or "")
        asset_type = _asset_type(_field(raw, "asset_type", "type", "category"))
        if len(name) < 2:
            dropped.append({"reason": "no_name", "name": name})
            continue
        verified = verify_quote(quote, objective)
        if verified is None:
            dropped.append({"reason": "quote_not_in_objective", "name": name})
            continue
        if not name_in_text(name, verified.quote):
            dropped.append({"reason": "name_not_in_quote", "name": name})
            continue
        if is_not_an_asset(name):
            dropped.append({"reason": "not_an_asset", "name": name})
            continue
        if existence_doubted(verified.sentence, name):
            dropped.append({"reason": "existence_uncertain", "name": name})
            continue
        position = text.casefold().find(verified.quote.casefold())
        candidates.append((position if position >= 0 else len(text), name, asset_type,
                           verified.quote, verified.sentence))

    unique: list[tuple[int, str, str, str, str]] = []
    for position, name, asset_type, quote, sentence in sorted(candidates, key=lambda c: c[0]):
        if any(_same_asset(VerifiedAsset(0, n, t, q, se, p), name, asset_type) for p, n, t, q, se in unique):
            dropped.append({"reason": "duplicate_asset", "name": name})
            continue
        unique.append((position, name, asset_type, quote, sentence))
    # A password is part of the asset it opens: "Wi-Fi password" belongs to "warehouse Wi-Fi"
    # (Masar, 2026-11-29: it took a chain from assets with their own weaknesses).
    names = [n for _p, n, _t, _q, _s in unique]
    whole: list[tuple[int, str, str, str, str]] = []
    for item in unique:
        if _credential_of(item[1], [n for n in names if n != item[1]], item[4]):
            dropped.append({"reason": "part_of_asset", "name": item[1]})
            continue
        whole.append(item)
    # Over the limit, an asset that owns a stated weakness is kept before one that does not
    # (Masar, 2026-11-29: the shared mailbox and the NAS were cut for ERP and scanners).
    owners = {_owner([n for _p, n, _t, _q, _s in whole], sentence) for sentence in stated_deficiencies(objective)}
    chosen = sorted(whole, key=lambda c: (c[1] not in owners, c[0]))[:MAX_ASSETS]
    for item in whole:
        if item not in chosen:
            dropped.append({"reason": "over_asset_limit", "name": item[1]})
    kept = [VerifiedAsset(i, name, asset_type, quote, sentence, position)
            for i, (position, name, asset_type, quote, sentence) in enumerate(sorted(chosen), start=1)]
    return kept, dropped


def _mention_positions(name: str, text: str) -> list[int]:
    """Where the words of an asset name stand in the folded text."""
    folded = normalize_text(text).casefold()
    tokens = [w for w in _words(name) if w not in _STOPWORDS and len(w) >= 2]
    positions = []
    for token in tokens:
        for form in _forms(token):
            positions += [m.start() for m in re.finditer(rf"(?<![a-z0-9]){re.escape(form)}(?![a-z0-9])", folded)]
    return positions


def _owner(names: list[str], sentence: str) -> str | None:
    """The asset a weakness sentence is about: of the assets it names, the one whose name
    stands closest to the weakness word ("... connected to the warehouse Wi-Fi, and the Wi-Fi
    password has not been changed" -> the Wi-Fi, not the scanners named first)."""
    cue = deficiency_cue_position(sentence)
    named = [n for n in names if name_in_text(n, sentence)]
    if not named:
        return None
    if cue is None:
        return named[0]
    def distance(name: str) -> int:
        spots = _mention_positions(name, sentence)
        return min((abs(p - cue) for p in spots), default=10 ** 6)
    return min(named, key=lambda n: (distance(n), names.index(n)))


_CREDENTIAL_WORDS = frozenset({"password", "passwords", "passphrase", "passphrases", "credential", "credentials",
                               "login", "logins", "pin", "pins"})


# Words that do not name what a credential opens ("one password", "shared password").
_NAMELESS = frozenset({"one", "single", "shared", "same", "common", "team", "group", "generic"})


def _credential_of(name: str, others: list[str], sentence: str = "") -> bool:
    """The name is a credential ("Wi-Fi password") of another listed asset ("warehouse Wi-Fi").
    A credential with no name of its own ("one password", "shared password") belongs to an
    asset named in the same sentence ("shares one mailbox and one password" -> the mailbox);
    "admin password" keeps its own name and stays."""
    words = _words(name)
    if not any(w in _CREDENTIAL_WORDS for w in words):
        return False
    named = [w for w in words if w not in _CREDENTIAL_WORDS and w not in _STOPWORDS]
    if not [w for w in named if w not in _NAMELESS]:
        return any(not any(w in _CREDENTIAL_WORDS for w in _words(o)) and name_in_text(o, sentence)
                   for o in others)
    base = "".join(named)
    if len(base) < 3:
        return False
    for other in others:
        other_words = _words(other)
        if any(w in _CREDENTIAL_WORDS for w in other_words):
            continue
        if base in "".join(other_words):
            return True
    return False


# --------------------------------------------------------------------------- deficiencies

def objective_sentences(objective: str) -> list[str]:
    return [s for s in (normalize_text(p) for p in _SENTENCE_SPLIT.split(objective or "")) if s]


MAX_MODEL_WEAKNESSES = 12


def verify_weaknesses(raw: Any, objective: str) -> list[dict[str, str]]:
    """Weaknesses the model reads in the objective, also ones without a negative word ("The IT
    department of 6 people also handles cybersecurity"). The code only checks: the quote is in
    the objective, subject_words are in the same sentence, the type is from the closed list, and
    the sentence is not uncertain and not a compliance demand. One per sentence. The page sends
    them back with every draft request, where they are checked again the same way."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    if not isinstance(raw, list):
        return out
    for item in raw[:MAX_MODEL_WEAKNESSES * 2]:
        if not isinstance(item, dict):
            continue
        verified = verify_quote(str(_field(item, "quote", "sentence") or ""), objective)
        if verified is None or is_uncertain(verified.sentence) or is_external_demand(verified.sentence):
            continue
        if not states_deficiency(verified.quote) and states_obligation_or_plan(verified.quote):
            continue  # an obligation or a plan, not a weakness
        kind = re.sub(r"[\s-]+", "_", str(_field(item, "weakness_type") or "").strip().casefold())
        subject = copied_words(_field(item, "subject_words"), verified.sentence)
        key = verified.sentence.casefold()
        if kind not in WEAKNESS_TYPES or not subject or key in seen:
            continue
        seen.add(key)
        out.append({"sentence": verified.sentence, "subject_words": subject, "weakness_type": kind})
    return out[:MAX_MODEL_WEAKNESSES]


def stated_deficiencies(objective: str, weaknesses: Any = ()) -> list[str]:
    """Sentences that state a deficiency and are not uncertain, in order: the cue words (code
    only), and the sentences of the model's verified weaknesses (verify_weaknesses)."""
    model = {str(w.get("sentence", "")).casefold() for w in weaknesses or () if isinstance(w, dict)}
    return [s for s in objective_sentences(objective)
            if not is_uncertain(s) and (states_deficiency(s) or s.casefold() in model)]


def weakness_types(sentences: Any, weaknesses: Any) -> list[str]:
    """The model's type of each of these weakness sentences that it typed."""
    wanted = {str(s).casefold() for s in sentences or ()}
    return list(dict.fromkeys(w["weakness_type"] for w in weaknesses or ()
                              if isinstance(w, dict) and str(w.get("sentence", "")).casefold() in wanted))


# --------------------------------------------------------------------------- counts

def _counts(assets: int, width: int, deficiencies: int, trimmed: bool = False) -> dict[int, int]:
    """trimmed: over the total limit, policies, control tests and residual reviews go to one
    each before the chain is shortened (budget option (a), user, 2026-11-29)."""
    findings = min(MAX_FINDINGS, deficiencies)
    return {
        ASSETS: assets,
        THREATS: width,  # one per asset in the chain
        RISKS: width,  # one per threat
        CONTROLS: width,  # one per risk
        POLICIES: 1 if trimmed else min(MAX_POLICIES, max(1, deficiencies)),
        EVIDENCE: width,  # one per control
        REQUIREMENT_REVIEWS: min(MAX_REQUIREMENT_REVIEWS, max(1, deficiencies)),
        FINDINGS: findings,  # only what the objective states as missing
        REMEDIATION: findings,  # one per finding
        EFFECTIVENESS: min(1 if trimmed else MAX_EFFECTIVENESS, width),
        HUMAN_REVIEW: 1,
        RESIDUAL: min(1 if trimmed else MAX_RESIDUAL, width),
        REPORTS: 1,
    }


def _chain_order(assets: list[VerifiedAsset], deficiencies: list[str]) -> list[VerifiedAsset]:
    """Assets that own a stated weakness first, one per weakness sentence in order (the asset
    closest to the weakness word), then the rest by mention."""
    by_position = sorted(assets, key=lambda a: a.position)
    names = [a.name for a in by_position]
    order: list[VerifiedAsset] = []
    for sentence in deficiencies:
        owner = _owner(names, sentence)
        asset = next((a for a in by_position if a.name == owner), None)
        if asset is not None and asset not in order:
            order.append(asset)
    order += [a for a in by_position if a not in order]
    return order


def _sentence_key(sentence: str) -> str:
    return normalize_text(sentence or "").casefold().rstrip(".!?؟ ")


def _ref(activity: int, index: int) -> str:
    return f"draft-{activity:02d}-{index:02d}"


def plan_case(assets: list[VerifiedAsset], deficiencies: list[str]) -> dict[str, Any]:
    """Draft count per activity, and one slot per draft with its subject and parent.

    Every verified asset is listed. The chain (threat -> risk -> control -> evidence) runs
    for as many assets as the total limit allows, assets that own a stated weakness first
    (one per weakness sentence), then in order of mention. Over the limit, policies, control
    tests and residual reviews go to one each before the chain is shortened.
    """
    chain_order = _chain_order(assets, deficiencies)
    # One chain per stated weakness: a second asset of the same weakness sentence gets no chain of
    # its own, so the slot goes to the next asset (Nawras, 2026-12-02: threats 05-01 and 05-05 were
    # both the shared admin account, on the database and on the account).
    weakness_keys = {_sentence_key(s) for s in deficiencies}
    chained: set[str] = set()
    chain: list[VerifiedAsset] = []
    for a in chain_order:
        key = _sentence_key(a.sentence)
        if key in weakness_keys:
            if key in chained:
                continue
            chained.add(key)
        chain.append(a)
    chain_order = chain
    width = len(chain_order)

    def total(w: int, t: bool) -> int:
        return sum(_counts(len(assets), w, len(deficiencies), t).values())

    # Every asset that owns a stated weakness gets a chain, even when that goes over the limit
    # (user, 2026-11-30); the limit only shortens the chain of assets without a weakness.
    owners = {_owner([a.name for a in assets], s) for s in deficiencies} - {None}
    min_width = min(len(owners), len(chain_order))
    trimmed = total(width, False) > MAX_TOTAL_DRAFTS
    while width > min_width and total(width, trimmed) > MAX_TOTAL_DRAFTS:
        width -= 1
    counts = _counts(len(assets), width, len(deficiencies), trimmed)

    slots: list[dict[str, Any]] = []

    def add(activity, index, subject=None, quote=None, parent=None):
        slots.append({"activity": activity, "index": index, "draft_reference": _ref(activity, index),
                      "subject": subject, "quote": quote, "parent_reference": parent})

    for a in assets:
        add(ASSETS, a.index, a.name, a.sentence)
    for k, a in enumerate(chain_order[:width], start=1):
        add(THREATS, k, a.name, a.sentence, _ref(ASSETS, a.index))
        add(RISKS, k, a.name, a.sentence, _ref(THREATS, k))
        add(CONTROLS, k, a.name, a.sentence, _ref(RISKS, k))
        add(EVIDENCE, k, a.name, a.sentence, _ref(CONTROLS, k))
    for k in range(1, counts[EFFECTIVENESS] + 1):
        add(EFFECTIVENESS, k, chain_order[k - 1].name, None, _ref(CONTROLS, k))
    for k in range(1, counts[RESIDUAL] + 1):
        add(RESIDUAL, k, chain_order[k - 1].name, None, _ref(RISKS, k))
    for k in range(1, counts[FINDINGS] + 1):
        add(FINDINGS, k, None, deficiencies[k - 1])
        add(REMEDIATION, k, None, deficiencies[k - 1], _ref(FINDINGS, k))
    for activity in (POLICIES, REQUIREMENT_REVIEWS):
        for k in range(1, counts[activity] + 1):
            add(activity, k, None, deficiencies[k - 1] if k <= len(deficiencies) else None)
    add(HUMAN_REVIEW, 1)
    add(REPORTS, 1)
    slots.sort(key=lambda s: (s["activity"], s["index"]))
    return {
        "activity_counts": {str(n): counts[n] for n in PLANNED_ACTIVITIES},
        "total_drafts": sum(counts.values()),
        "chain_width": width,
        "slots": slots,
        "limits": {"assets": MAX_ASSETS, "findings": MAX_FINDINGS, "total": MAX_TOTAL_DRAFTS},
    }


# --------------------------------------------------------------------------- requirements

def _requirement_for(text: str, candidates: list[RequirementCandidate], used: set[str]) -> str | None:
    """The framework requirement the text is about, by the Pre-Assessment search (code only)."""
    # A weakness with no topic word ("the IT manager is also responsible for cybersecurity")
    # is searched as governance: the review is never left to the old rotation (4.1, 4.2...).
    topics = topics_for_text(text or "") or ("governance_policy",)
    # Same subject rule as the Pre-Assessment anchor: a requirement about something the
    # sentence does not show (access rights for "an IT policy never reviewed") is skipped.
    short = [c for c in shortlist_requirements(candidates, topics, text)
             if c.ref_id and not missing_anchors(c.subject, "", text)]
    for candidate in short:
        if candidate.ref_id not in used:
            return candidate.ref_id
    return short[0].ref_id if short else None


def assign_requirements(slots: list[dict[str, Any]], candidates: list[RequirementCandidate]) -> None:
    """Pick the requirement of each requirement review (activity 10) and the evaluation
    criterion of each finding (activity 11) from the user's readable requirements.

    Was: the page took the framework's first requirements in turn (4.1, 4.2, 4.3) whatever the
    weakness. A review and the finding of the same weakness get the same requirement. A
    review with no weakness sentence uses the first asset's sentence. Nothing is invented: a
    slot with no match keeps no reference.
    """
    used: set[str] = set()
    by_quote: dict[str, str] = {}
    first_asset_quote = next((s["quote"] for s in slots if s["activity"] == ASSETS and s.get("quote")), None)
    for slot in slots:
        if slot["activity"] != REQUIREMENT_REVIEWS:
            continue
        text = slot.get("quote") or first_asset_quote
        ref = _requirement_for(text, candidates, used) if text else None
        slot["requirement_reference"] = ref
        if ref:
            used.add(ref)
            if slot.get("quote"):
                by_quote[slot["quote"]] = ref
    for slot in slots:
        if slot["activity"] != FINDINGS:
            continue
        quote = slot.get("quote")
        slot["requirement_reference"] = by_quote.get(quote) or (_requirement_for(quote, candidates, set())
                                                                if quote else None)
