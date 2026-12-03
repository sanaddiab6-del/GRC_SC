"""SICO AI Pre-Assessment: verification, result rules and the database write.

Everything except commit_pre_assessment is pure Python (no database, no model call), so
every rule can be unit tested:

* a quote counts only if it is found verbatim in the objective the user typed;
* the observation is built by code from verified text only, never from free model text;
* Compliant and Not applicable can never be produced;
* a conditional requirement or an uncertain sentence never becomes Non-compliant;
* an explicit result needs a quote that itself states a deficiency;
* the requirement's subject and the cited clause must be about what the quote shows;
* the final write re-runs every one of these checks; nothing the page sends back is
  trusted just because an earlier request produced it.

commit_pre_assessment writes Domain, Perimeter, a new Audit and the results in one
transaction.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Iterable

from .pre_assessment_topics import (
    CONTEXT_ONLY,
    FACT_ROLES,
    IMPLIED_BY_TYPE,
    TOPICS,
    TYPE_RETRIEVAL_TERMS,
    WEAKNESS_TYPES,
    RequirementCandidate,
    clause_fits_weakness,
    fitting_clause,
    is_external_demand,
    is_maintenance_clause,
    is_uncertain,
    location_clause_mismatch,
    missing_anchors,
    shortlist_requirements,
    states_absence,
    states_deficiency,
    states_location_gap,
    states_log_review_gap,
    states_maintenance_gap,
    states_nonexistence,
    states_obligation_or_plan,
    subject_matches,
    topics_for_text,
    weakness_type_from_quote,
)

MAX_FACTS = 13  # was 10: Nawras Pay states 9 weaknesses, 2 measures in place and 1 doubt
# Of these, at most MAX_WEAKNESS_FACTS stated weaknesses: the other slots are kept for measures in
# place and uncertain sentences, which become To be confirmed (Nawras, 2026-12-02: "MFA is enabled
# on the AWS console" and "All company laptops are encrypted" were crowded out by 10 weaknesses).
MAX_WEAKNESS_FACTS = 10
MAX_RAW_FACTS = 20
# The model's certainty words read as "stated"; anything else is uncertain. Uncertainty is
# still found by the code in the sentence ("we think", "not sure"), whatever the model says.
CERTAIN_WORDS = frozenset({"stated", "certain", "confirmed"})
MIN_QUOTE_CHARS = 12
MAX_QUOTE_SHARE = 0.6
MAX_CLAIM_CHARS = 140
MAX_RESULTS_PER_FACT = 3
# Every judged fact keeps its strongest result whatever this cap (apply_caps): with 15 and no such
# rule the last facts lost everything (Nawras, 2026-12-02: the logs and card-number sentences).
MAX_RESULTS_PER_RUN = 30  # 13 facts: with 20 the To be confirmed of the last facts were cut
MAX_QUOTED_CHARS = 300
NAME_MAX_CHARS = 200

# What the judge model may answer for one requirement. Compliant and Not applicable are
# not in the list at all.
RELATIONS = ("not_related", "related_unknown", "gap_explicit", "partial_explicit")

KIND_NON_COMPLIANT = "non_compliant"
KIND_PARTIAL = "partially_compliant"
KIND_POTENTIAL_GAP = "potential_gap"
KIND_TO_BE_CONFIRMED = "to_be_confirmed"

# Platform RequirementAssessment values written for each kind. Only these results exist
# in this feature.
RESULT_FOR_KIND = {
    KIND_NON_COMPLIANT: "non_compliant",
    KIND_PARTIAL: "partially_compliant",
    KIND_POTENTIAL_GAP: "not_assessed",
    KIND_TO_BE_CONFIRMED: "not_assessed",
}
ALLOWED_RESULTS = frozenset(RESULT_FOR_KIND.values())
WRITTEN_STATUS = "in_review"

_KIND_STRENGTH = {
    KIND_NON_COMPLIANT: 3,
    KIND_PARTIAL: 2,
    KIND_POTENTIAL_GAP: 1,
    KIND_TO_BE_CONFIRMED: 0,
}


# --------------------------------------------------------------------------- text helpers

def _unify_characters(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return (
        text.replace("’", "'").replace("‘", "'")
        .replace("“", '"').replace("”", '"')
        .replace("–", "-").replace("—", "-").replace("‑", "-")
    )


def normalize_text(text: str) -> str:
    """NFKC, straight quotes and dashes, single spaces. Case is kept."""
    return re.sub(r"\s+", " ", _unify_characters(text)).strip()


def _normalize_keep_lines(text: str) -> str:
    """Like normalize_text, but line breaks stay: they end a sentence."""
    text = re.sub(r"[^\S\n]+", " ", _unify_characters(text))
    return re.sub(r" ?\n[\s]*", "\n", text).strip()


def normalize_name(name: str) -> str:
    """Organization / Domain name as stored: trimmed, single spaces."""
    return normalize_text(name)[:NAME_MAX_CHARS]


def name_key(name: str) -> str:
    """Comparison key: case and extra spaces do not make a different organization."""
    return normalize_name(name).casefold()


def _clean_quote(quote: str) -> str:
    quote = normalize_text(quote)
    return quote.strip(" \"'.,;:!?-")


def _find(needle: str, haystack: str) -> re.Match[str] | None:
    """Case-insensitive search; any run of spaces or line breaks matches any other."""
    if not needle:
        return None
    pattern = r"\s+".join(re.escape(part) for part in needle.split(" ") if part)
    return re.search(pattern, haystack, flags=re.IGNORECASE)


_SENTENCE_END = re.compile(r"[.!?؟](?=\s|$)|\n")


def sentence_around(text: str, start: int, end: int) -> str:
    """The whole sentence of `text` that contains text[start:end]."""
    left = 0
    for match in _SENTENCE_END.finditer(text, 0, start):
        left = match.end()
    right_match = _SENTENCE_END.search(text, end)
    right = right_match.end() if right_match else len(text)
    return text[left:right].strip()


def shorten(text: str, limit: int = MAX_QUOTED_CHARS) -> str:
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-") + "…"


@dataclass(frozen=True)
class VerifiedQuote:
    quote: str  # the model's quote, cleaned, exactly as it appears in the objective
    sentence: str  # the full sentence of the objective that contains it


def verify_quote(quote: str, objective: str) -> VerifiedQuote | None:
    """Accept a quote only if it is in the objective verbatim (case and spacing aside).

    The returned sentence is what gets shown to people: a model cannot shorten
    "not sure if card numbers are saved" into "card numbers are saved" and have only the
    shortened part quoted.
    """
    text = _normalize_keep_lines(objective)
    cleaned = _clean_quote(quote)
    if len(cleaned) < MIN_QUOTE_CHARS:
        return None
    if text and len(cleaned) > MAX_QUOTE_SHARE * len(normalize_text(text)):
        return None
    match = _find(cleaned, text)
    if match is None:
        return None
    return VerifiedQuote(
        quote=normalize_text(text[match.start():match.end()]),
        sentence=normalize_text(sentence_around(text, match.start(), match.end())),
    )


def verify_clause(clause: str, requirement_text: str) -> str | None:
    """The part of the requirement the model says is not met, if it is really in it."""
    text = normalize_text(requirement_text)
    cleaned = _clean_quote(clause)
    if len(cleaned) < MIN_QUOTE_CHARS:
        return None
    match = _find(cleaned, text)
    if match is None:
        return None
    return text[match.start():match.end()]


# --------------------------------------------------------------------------- facts

@dataclass(frozen=True)
class VerifiedFact:
    index: int
    quote: str
    sentence: str
    claim: str  # model paraphrase, used for retrieval only and never stored
    topics: tuple[str, ...]
    uncertain: bool
    # Extract v2: what the model reads in the quote. Empty when the model gave nothing or
    # when its words were not found (verify_facts); the regex rules then apply as before.
    role: str = ""  # one of FACT_ROLES
    weakness_words: str = ""  # the weakness, copied from the quote
    subject_words: str = ""  # what the weakness is about, copied from the same sentence
    weakness_type: str = ""  # one of WEAKNESS_TYPES

    @property
    def model_weakness(self) -> bool:
        """The model says the quote states a weakness and the words it copied for the weakness
        and for what it is about were found in the quote and its sentence."""
        return self.role == "weakness" and bool(self.weakness_words and self.subject_words and self.weakness_type)

    @property
    def retrieval_claim(self) -> str:
        """What the short list is searched with: the paraphrase, plus, for a verified weakness,
        what it is about and the words of its kind of gap. Same at judge and at commit."""
        if not self.model_weakness:
            return self.claim
        return " ".join(filter(None, [self.claim, self.subject_words, TYPE_RETRIEVAL_TERMS.get(self.weakness_type, "")]))

    @property
    def retrieval_subject(self) -> str:
        """What a verified weakness is about: its requirements come first in the short list."""
        return self.subject_words if self.model_weakness else ""

    @property
    def judgeable(self) -> bool:
        if not any(t != CONTEXT_ONLY for t in self.topics):
            return False
        if is_external_demand(self.sentence):
            return False
        # Background for the model, and no weakness word either: nothing to judge. With a
        # weakness word the fact is still judged (at most To be confirmed, see below).
        return not (self.role == "context" and not states_deficiency(self.quote))

    @property
    def states_deficiency(self) -> bool:
        # Checked on the quote, not the whole sentence: one sentence can hold a neutral
        # fact and a deficiency ("runs on a hosting company server and ... the same admin
        # password since 2022").
        if self.role and self.role != "weakness":
            # The model reads no weakness here: whatever words the quote has, nothing explicit.
            return False
        return self.model_weakness or states_deficiency(self.quote)


_FIELD_NAMES = ("quote", "claim_en", "topics", "certainty", "role", "weakness_words", "subject_words",
                "weakness_type", "ref_id", "relation", "violated_clause", "reason")
MAX_COPIED_WORDS = 12


def _choice(value: Any, allowed: tuple[str, ...]) -> str:
    """The allowed value the model meant. A cut word that starts only one allowed value counts
    ("weak" -> weakness: Najd, all 3 runs of 2026-12-01 lost the IT manager's weakness)."""
    text = re.sub(r"[\s-]+", "_", str(value or "").strip().lower())
    if text in allowed:
        return text
    starts = [a for a in allowed if len(text) >= 4 and a.startswith(text)]
    return starts[0] if len(starts) == 1 else ""


def copied_words(value: Any, text: str) -> str:
    """The model's words if they are in the text verbatim (case and spacing aside), as the
    text writes them; otherwise ''."""
    cleaned = _clean_quote(str(value or ""))
    if len(cleaned) < 3 or len(cleaned.split()) > MAX_COPIED_WORDS:
        return ""
    match = _find(cleaned, text)
    return normalize_text(text[match.start():match.end()]) if match else ""
_FIELD_BY_SIMPLE_KEY = {re.sub(r"[^a-z]", "", name): name for name in _FIELD_NAMES}


def item_fields(raw: dict) -> dict[str, Any]:
    """The known fields of one model item, whatever spacing or case the model used for the
    keys (seen: "ref- id"). Unknown keys are dropped."""
    fields: dict[str, Any] = {}
    for key, value in raw.items():
        name = _FIELD_BY_SIMPLE_KEY.get(re.sub(r"[^a-z]", "", str(key).lower()))
        if name and name not in fields:
            fields[name] = value
    return fields


def _topic_name(value: Any) -> str:
    """The topic name the model meant: it sometimes answers "authentication_passwords:
    password" instead of the bare name. Only names in the closed list are accepted after."""
    if not isinstance(value, str):
        return ""
    return value.split(":", 1)[0].strip().lower()


def _fact_priority(fact: VerifiedFact) -> int:
    """Stated weaknesses first, then uncertain facts, then the rest, background last."""
    if not fact.judgeable:
        return 3
    if not fact.uncertain and fact.states_deficiency:
        return 0
    return 1 if fact.uncertain else 2


def verify_facts(raw_facts: Any, objective: str, *, keep_order: bool = False
                 ) -> tuple[list[VerifiedFact], list[dict[str, str]]]:
    """Keep only facts whose quote is in the objective; return (facts, dropped).

    At most MAX_FACTS are kept, and a stated weakness is never the one left out: facts
    are ordered by _fact_priority (stable) before the limit. keep_order=True (the commit,
    whose judgements point at fact indexes the page already has) keeps the order sent.
    """
    facts: list[VerifiedFact] = []
    dropped: list[dict[str, str]] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    if not isinstance(raw_facts, list):
        return facts, [{"reason": "facts_not_a_list", "quote": ""}]

    for raw in raw_facts:
        if len(facts) >= MAX_RAW_FACTS:
            dropped.append({"reason": "too_many_facts", "quote": str((raw or {}).get("quote", ""))[:80]})
            continue
        if not isinstance(raw, dict):
            dropped.append({"reason": "fact_not_an_object", "quote": ""})
            continue
        raw = item_fields(raw)
        quote = str(raw.get("quote") or "")
        verified = verify_quote(quote, objective)
        if verified is None:
            dropped.append({"reason": "quote_not_in_objective", "quote": quote[:80]})
            continue
        topics = tuple(
            t for t in dict.fromkeys(_topic_name(t) for t in (raw.get("topics") or []))
            if t in TOPICS or t == CONTEXT_ONLY
        )[:2]
        if not topics:
            dropped.append({"reason": "no_known_topic", "quote": quote[:80]})
            continue
        key = (verified.sentence.casefold(), topics)
        if key in seen:
            dropped.append({"reason": "duplicate_fact", "quote": quote[:80]})
            continue
        seen.add(key)
        role = _choice(raw.get("role"), FACT_ROLES)
        model_uncertain = (str(raw.get("certainty") or "").strip().lower() not in CERTAIN_WORDS
                           or role == "uncertain")
        weakness = {}
        if role == "weakness":
            # The weakness must be in the quote, what it is about in the same sentence.
            words = copied_words(raw.get("weakness_words"), verified.quote)
            # An obligation or a plan ("must be implemented within 2 months") is not a weakness.
            weakness = {"weakness_words": "" if states_obligation_or_plan(words) else words,
                        "subject_words": copied_words(raw.get("subject_words"), verified.sentence),
                        "weakness_type": _choice(raw.get("weakness_type"), WEAKNESS_TYPES)}
        facts.append(
            VerifiedFact(
                index=len(facts),
                quote=verified.quote,
                sentence=verified.sentence,
                claim=normalize_text(str(raw.get("claim_en") or ""))[:MAX_CLAIM_CHARS],
                topics=topics,
                # The code decides too: an uncertain sentence stays uncertain whatever
                # the model says.
                uncertain=model_uncertain or is_uncertain(verified.sentence),
                role=role,
                **weakness,
            )
        )
    return _limit(facts, dropped, keep_order=keep_order)


def _limit(facts: list[VerifiedFact], dropped: list[dict[str, str]], *, keep_order: bool
           ) -> tuple[list[VerifiedFact], list[dict[str, str]]]:
    if keep_order:
        ordered = list(facts)
    else:
        ranked = sorted(facts, key=_fact_priority)
        weaknesses = [f for f in ranked if _fact_priority(f) == 0]
        others = [f for f in ranked if _fact_priority(f) in (1, 2)]
        background = [f for f in ranked if _fact_priority(f) == 3]
        # Weaknesses first, but measures in place and doubts keep their reserved slots; a slot
        # nobody else needs goes back to the next weakness.
        first = weaknesses[:MAX_WEAKNESS_FACTS]
        kept_others = others[:MAX_FACTS - len(first)]
        rest = weaknesses[MAX_WEAKNESS_FACTS:][:MAX_FACTS - len(first) - len(kept_others)]
        ordered = first + rest + kept_others
        ordered += [f for f in ranked if f not in ordered and f not in background] + background
    for fact in ordered[MAX_FACTS:]:
        dropped.append({"reason": "too_many_facts", "quote": fact.quote[:80]})
    return [replace(fact, index=i) for i, fact in enumerate(ordered[:MAX_FACTS])], dropped


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\n+")


def stated_weakness_sentences(objective: str) -> list[str]:
    """Sentences of the objective that state a weakness and are not uncertain (code only)."""
    sentences = (normalize_text(p) for p in _SENTENCE_SPLIT.split(objective or ""))
    return [s for s in sentences if s and states_deficiency(s) and not is_uncertain(s)]


def extracted_facts(raw_facts: Any, objective: str) -> tuple[list[VerifiedFact], list[dict[str, str]]]:
    """The extract step: the model's verified facts, plus a safety net.

    A sentence that states a weakness and that no verified fact covers (seen: the model wrote
    "the warehouse Wi-Fi password", the text says "the Wi-Fi password", so the quote was
    dropped) becomes a fact made by the code: the whole sentence as the quote, topics from
    the term lists. Nothing is invented: the quote is the objective's own sentence.
    """
    facts, dropped = verify_facts(raw_facts, objective)
    covered = {f.sentence.casefold() for f in facts}
    added: list[VerifiedFact] = []
    for sentence in stated_weakness_sentences(objective):
        if sentence.casefold() in covered:
            continue
        topics = topics_for_text(sentence)
        verified = verify_quote(sentence.rstrip(".!?؟ "), objective)
        if not topics or verified is None:
            continue
        added.append(VerifiedFact(index=0, quote=verified.quote, sentence=verified.sentence,
                                  claim=normalize_text(sentence)[:MAX_CLAIM_CHARS], topics=topics,
                                  uncertain=False))
        dropped.append({"reason": "weakness_added_by_code", "quote": verified.quote[:80]})
    return _limit(facts + added, dropped, keep_order=False)


# --------------------------------------------------------------------------- outcomes

@dataclass(frozen=True)
class Outcome:
    kind: str
    clause: str | None = None

    @property
    def result(self) -> str:
        return RESULT_FOR_KIND[self.kind]

    @property
    def status(self) -> str:
        return WRITTEN_STATUS

    @property
    def strength(self) -> int:
        return _KIND_STRENGTH[self.kind]


def decide_outcome(
    relation: str,
    *,
    fact_uncertain: bool,
    fact_states_deficiency: bool,
    requirement_conditional: bool,
    clause: str | None,
    requirement_text: str,
    requirement_subject: str,
    fact_quote: str,
    weakness_type: str = "",
    subject_words: str = "",
    weakness_words: str = "",
) -> Outcome | None:
    """Turn the judge's answer for one requirement into what may be written.

    The model only says how the fact relates; the code decides the result.
    """
    if relation not in RELATIONS or relation == "not_related":
        return None
    if relation == "related_unknown" or fact_uncertain:
        return Outcome(KIND_TO_BE_CONFIRMED)
    verified_clause = verify_clause(clause or "", requirement_text)
    if verified_clause is None:
        return Outcome(KIND_TO_BE_CONFIRMED)
    if not fact_states_deficiency:
        # The quote states no deficiency: neither a finding nor a Potential gap.
        return Outcome(KIND_TO_BE_CONFIRMED)
    # What the verified weakness is about (model's subject_words, checked in the sentence) is
    # the requirement's own subject: then the kind of gap shows some anchors by itself.
    same_subject = bool(subject_words) and subject_matches(subject_words, requirement_subject)
    # Only a thing that does not exist at all is not documented either; an activity never done
    # ("never received any training") does not show that its programme was never approved.
    absent = (weakness_type == "absent" or not weakness_type) and states_nonexistence(fact_quote)
    # Logs nobody reviews: the review never happens at all, whatever type the model chose.
    maintenance_gap = ((weakness_type == "not_maintained" or states_maintenance_gap(fact_quote))
                       and not states_log_review_gap(fact_quote))
    implied = frozenset()
    if same_subject:
        implied = ((IMPLIED_BY_TYPE["absent"] if absent else frozenset())
                   | (IMPLIED_BY_TYPE["not_maintained"] if maintenance_gap else frozenset()))
    kind = weakness_type or weakness_type_from_quote(fact_quote)

    def anchored(clause: str) -> bool:
        # The requirement or the cited clause must not be about something the quote does not show
        # (another account type, a committee instead of a team, MFA never mentioned).
        return not [c for c in missing_anchors(requirement_subject, clause, fact_quote) if c not in implied]

    def right_kind(clause: str) -> bool:
        # The clause must be the kind of clause this weakness breaks (define/implement for a missing
        # thing, the same action for one not maintained, removal for leavers, ...). Without a
        # verified model type, the type the cue words show (regex floor).
        return clause_fits_weakness(clause, weakness_type=kind, weakness_words=weakness_words,
                                    subject_words=subject_words, quote=fact_quote)

    if not anchored(verified_clause):
        return Outcome(KIND_TO_BE_CONFIRMED)
    if not right_kind(verified_clause):
        # The judge says this requirement about the weakness's own subject is not met, with words
        # about what the quote shows, but copied the wrong kind of words of it: the requirement's
        # own fragment of the right kind, if there is exactly one (option (a), user, 2026-12-02;
        # "establishes and maintains information security policies" for "We do not have a
        # documented information security policy"; the judge always copied "defining scope").
        fragment = (fitting_clause(requirement_text, weakness_type=weakness_type, weakness_words=weakness_words,
                                   subject_words=subject_words, quote=fact_quote)
                    if same_subject and weakness_type else None)
        if fragment is None or not (anchored(fragment) and right_kind(fragment)):
            return Outcome(KIND_TO_BE_CONFIRMED)
        verified_clause = verify_clause(fragment, requirement_text) or fragment
    # Exists but not maintained ("a policy from 2019 that has never been reviewed"): a clause
    # asking to establish or implement it is not contradicted; a review/update/test clause is,
    # in part only, and only a clause about the same thing ("Cybersecurity reviews" is not
    # about the policy that was never updated).
    if maintenance_gap and subject_words and not same_subject:
        return Outcome(KIND_TO_BE_CONFIRMED)
    if maintenance_gap and not is_maintenance_clause(verified_clause):
        return Outcome(KIND_TO_BE_CONFIRMED)
    # A weakness of place ("a NAS in the same office") contradicts availability or recovery,
    # not "backed up regularly".
    if location_clause_mismatch(fact_quote, verified_clause):
        return Outcome(KIND_TO_BE_CONFIRMED)
    if requirement_conditional:
        return Outcome(KIND_POTENTIAL_GAP, verified_clause)
    if maintenance_gap:
        return Outcome(KIND_PARTIAL, verified_clause)
    # A weakness of place: the thing exists, it is only kept in the wrong place, so a clause it
    # weakens is met in part at most (Najd 2-9-3 was Non-compliant in all 3 runs, 2026-12-02).
    if weakness_type == "insecure_location" or states_location_gap(fact_quote):
        return Outcome(KIND_PARTIAL, verified_clause)
    # Total absence ("staff have never received any training"): a broken clause is broken
    # entirely, whatever strength the model chose. A lighter result than the text is wrong too.
    if relation == "gap_explicit" or states_absence(fact_quote):
        return Outcome(KIND_NON_COMPLIANT, verified_clause)
    return Outcome(KIND_PARTIAL, verified_clause)


@dataclass(frozen=True)
class PlannedResult:
    requirement_key: str
    ref_id: str
    fact_index: int
    rank: int  # position in the fact's short list
    outcome: Outcome
    sentence: str


def apply_caps(
    planned: Iterable[PlannedResult],
    per_fact: int = MAX_RESULTS_PER_FACT,
    per_run: int = MAX_RESULTS_PER_RUN,
) -> list[PlannedResult]:
    """One result per requirement (the strongest), at most per_fact per fact and per_run
    in total. Stronger results and earlier facts are kept first, but every fact keeps its own
    strongest result even past per_run: a cap must never make a stated sentence vanish."""
    best: dict[str, PlannedResult] = {}
    for item in planned:
        current = best.get(item.requirement_key)
        if current is None or (
            (-item.outcome.strength, item.fact_index, item.rank)
            < (-current.outcome.strength, current.fact_index, current.rank)
        ):
            best[item.requirement_key] = item

    ordered = sorted(best.values(), key=lambda p: (-p.outcome.strength, p.fact_index, p.rank))
    own_best = {}
    for item in ordered:
        own_best.setdefault(item.fact_index, item)
    kept: list[PlannedResult] = list(own_best.values()) if per_fact else []
    per_fact_count: dict[int, int] = {i: 1 for i in own_best} if per_fact else {}
    for item in ordered:
        if len(kept) >= per_run:
            break
        if item in kept or per_fact_count.get(item.fact_index, 0) >= per_fact:
            continue
        per_fact_count[item.fact_index] = per_fact_count.get(item.fact_index, 0) + 1
        kept.append(item)
    return sorted(kept, key=lambda p: (-p.outcome.strength, p.fact_index, p.rank))


def _ref_from_clause(clause: str, shortlist: list[RequirementCandidate]) -> str | None:
    """The one requirement of the short list whose text contains the clause verbatim."""
    if not normalize_text(clause):
        return None
    matches = {c.ref_id for c in shortlist if verify_clause(clause, c.text) is not None}
    return matches.pop() if len(matches) == 1 else None


def plan_fact_results(
    fact: VerifiedFact,
    shortlist: list[RequirementCandidate],
    judgements: Any,
) -> tuple[list[PlannedResult], list[dict[str, str]]]:
    """Apply the code's rules to the judge's raw answer for one fact.

    Only requirements of the fact's own short list are accepted, each once; an unknown
    relation (including "compliant" or "not_applicable") is ignored. Returns (results,
    ignored items).
    """
    if not isinstance(judgements, list):
        return [], [{"reason": "judgements_not_a_list", "ref_id": ""}]
    by_ref = {c.ref_id: (rank, c) for rank, c in enumerate(shortlist)}
    planned: list[PlannedResult] = []
    ignored: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in judgements:
        if not isinstance(raw, dict):
            ignored.append({"reason": "judgement_not_an_object", "ref_id": ""})
            continue
        raw = item_fields(raw)
        ref = normalize_text(str(raw.get("ref_id") or ""))
        if not ref:
            # The model sometimes leaves ref_id empty (Zaytouna, 2026-11-29: a correct partial
            # judgement on A.8.13 was lost). The cited clause names the requirement when it
            # is found word for word in exactly one requirement of the short list.
            ref = _ref_from_clause(str(raw.get("violated_clause") or ""), shortlist) or ""
        if ref not in by_ref:
            ignored.append({"reason": "ref_not_in_short_list", "ref_id": ref[:40]})
            continue
        if ref in seen:
            ignored.append({"reason": "duplicate_judgement", "ref_id": ref[:40]})
            continue
        seen.add(ref)
        relation = normalize_text(str(raw.get("relation") or "")).lower()
        if relation not in RELATIONS:
            ignored.append({"reason": "unknown_relation", "ref_id": ref[:40]})
            continue
        rank, candidate = by_ref[ref]
        outcome = decide_outcome(
            relation,
            fact_uncertain=fact.uncertain,
            fact_states_deficiency=fact.states_deficiency,
            requirement_conditional=candidate.conditional,
            clause=str(raw.get("violated_clause") or ""),
            requirement_text=candidate.text,
            requirement_subject=candidate.subject,
            fact_quote=fact.quote,
            weakness_type=fact.weakness_type if fact.model_weakness else "",
            subject_words=fact.subject_words if fact.model_weakness else "",
            weakness_words=fact.weakness_words if fact.model_weakness else "",
        )
        if outcome is not None:
            planned.append(PlannedResult(candidate.key, candidate.ref_id, fact.index, rank, outcome, fact.sentence))
    return apply_caps(planned, per_fact=MAX_RESULTS_PER_FACT, per_run=MAX_RESULTS_PER_FACT), ignored


def build_observation(outcome: Outcome, *, model: str, day: date, sentence: str) -> str:
    """Observation text, built by code from verified text only."""
    prefix = f"[SICO AI · {model} · {day.isoformat()}]"
    said = shorten(sentence)
    if outcome.kind == KIND_NON_COMPLIANT:
        return f'{prefix} Non-compliant: requirement says "{shorten(outcome.clause or "")}" — objective says "{said}"'
    if outcome.kind == KIND_PARTIAL:
        return f'{prefix} Partially compliant: requirement says "{shorten(outcome.clause or "")}" — objective says "{said}"'
    if outcome.kind == KIND_POTENTIAL_GAP:
        return f'{prefix} Potential gap: conditional requirement; its condition is not stated in the objective — "{said}"'
    return f'{prefix} To be confirmed: related to the objective but not stated clearly — "{said}"'


# Company decision (2026-12-02): in a SICO pre-assessment audit, a requirement the run did not
# touch is saved as Not applicable, by the code, after the judge. The judge itself can never
# answer Not applicable (RELATIONS has no such value) and no judged result is overwritten.
UNTOUCHED_RESULT = "not_applicable"


def untouched_observation(*, model: str, day: date) -> str:
    return (f"[SICO AI · {model} · {day.isoformat()}] Not applicable — not covered by the case objective; "
            "confirm or change during human review.")


def summarize(results: Iterable[PlannedResult], assessable_total: int, not_applicable: int = 0) -> dict[str, int]:
    counts = {kind: 0 for kind in RESULT_FOR_KIND}
    for item in results:
        counts[item.outcome.kind] += 1
    written = sum(counts.values())
    counts["not_applicable_untouched"] = not_applicable
    counts["not_assessed_untouched"] = max(0, assessable_total - written - not_applicable)
    return counts


def results_line(summary: dict[str, int]) -> str:
    """The audit description's count line (Not applicable instead of Not assessed)."""
    return (f"Results: {summary.get(KIND_NON_COMPLIANT, 0)} Non-compliant · "
            f"{summary.get(KIND_PARTIAL, 0)} Partially compliant · "
            f"{summary.get(KIND_TO_BE_CONFIRMED, 0) + summary.get(KIND_POTENTIAL_GAP, 0)} To be confirmed · "
            f"{summary.get('not_applicable_untouched', 0)} Not applicable (not covered by the objective).")


# --------------------------------------------------------------------------- names and ids

_SLUG = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")


def framework_label(name: str, ref_id: str | None) -> str:
    """Short framework label: its ref_id when it reads like one ("PCI DSS 4.0.1"),
    otherwise its name (ECC's ref_id is the slug "essential-cybersecurity-controls")."""
    ref = normalize_text(ref_id or "")
    if ref and not _SLUG.fullmatch(ref):
        return ref
    return normalize_text(name)


def perimeter_name(framework_name: str, framework_ref_id: str | None) -> str:
    # No organization name: the platform already shows it as "<Domain>/<Perimeter>".
    name = f"{framework_label(framework_name, framework_ref_id)} scope"
    # The platform refuses "/" in a Perimeter name (PerimeterWriteSerializer.validate_name).
    return name.replace("/", "-")[:NAME_MAX_CHARS]


def perimeter_description(sentences: Iterable[str]) -> str:
    lines = ["Scope drafted by SICO AI Pre-Assessment from the case objective — to be confirmed."]
    for sentence in dict.fromkeys(shorten(s) for s in sentences if s):
        lines.append(f'• "{sentence}"')
    lines.append("Anything not quoted above is not stated in the objective.")
    return "\n".join(lines)


def audit_description(*, model: str, day: date, sentences: Iterable[str], summary: dict[str, int] | None = None) -> str:
    lines = [
        f"SICO AI Pre-Assessment · {model} · {day.isoformat()}",
        "Preliminary gap analysis from the case objective only — not a formal audit; "
        "every result needs human review.",
    ]
    if summary is not None:
        lines.append(results_line(summary))
    quoted = list(dict.fromkeys(shorten(s) for s in sentences if s))
    if quoted:
        lines.append("Facts used:")
        lines.extend(f'• "{s}"' for s in quoted)
    return "\n".join(lines)


_LEADING_INT = re.compile(r"^\s*v?(\d+)", re.IGNORECASE)


def next_version(existing_versions: Iterable[str | None]) -> str:
    """Highest whole number among existing versions, plus one ("1.1" counts as 1)."""
    highest = 0
    for value in existing_versions:
        match = _LEADING_INT.match(str(value or ""))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{highest + 1}.0"


AUDIT_REF_PREFIX = "SICO-AUD"
_AUDIT_REF = re.compile(r"^\s*SICO-AUD-(\d{4})-(\d{4,})\s*$", re.IGNORECASE)


def next_audit_ref_id(year: int, existing_ref_ids: Iterable[str | None]) -> str:
    """SICO-AUD-YYYY-NNNN; the number restarts at 0001 every year and counts ids typed
    by hand in the same format."""
    highest = 0
    for value in existing_ref_ids:
        match = _AUDIT_REF.match(str(value or ""))
        if match and int(match.group(1)) == year:
            highest = max(highest, int(match.group(2)))
    return f"{AUDIT_REF_PREFIX}-{year:04d}-{highest + 1:04d}"


# --------------------------------------------------------------------------- the whole run

def plan_run(
    facts: list[VerifiedFact],
    candidates: list[RequirementCandidate],
    judgements_by_fact: dict[int, Any],
) -> list[PlannedResult]:
    """Re-run every rule for every fact with the judge answers the page sent back.

    The short list is rebuilt here, so a judgement for a requirement outside the fact's
    own short list is ignored. Caps apply across the whole run.
    """
    planned: list[PlannedResult] = []
    for fact in facts:
        items = judgements_by_fact.get(fact.index)
        if not fact.judgeable or not items:
            continue
        shortlist = shortlist_requirements(candidates, fact.topics, fact.retrieval_claim,
                                           subject_words=fact.retrieval_subject)
        results, _ignored = plan_fact_results(fact, shortlist, items)
        planned.extend(results)
    return apply_caps(planned)


# --------------------------------------------------------------------------- database write
#
# Django models are imported inside the function so the rules above stay importable (and
# testable) without a configured database.

# One lock for every pre-assessment write: version and SICO-AUD number are computed and
# used inside it, so two clicks at the same moment cannot get the same values.
ADVISORY_LOCK_KEY = 0x51C0A1A55E55
ORGANIZATION_REFUSAL = (
    "You do not have permission to create or use this organization in SICO. "
    "Ask an administrator."
)


class PreAssessmentRefused(Exception):
    def __init__(self, code: str, detail: str, status: int = 403):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.status = status


def _allowed(user, codename: str, folder) -> bool:
    from django.contrib.auth.models import Permission
    from iam.models import RoleAssignment

    permission = Permission.objects.filter(codename=codename).first()
    return permission is not None and RoleAssignment.is_access_allowed(user, permission, folder)


def _refuse_organization() -> None:
    # Same answer whether the Domain exists but is not readable, or cannot be created:
    # the message never tells a user that an organization they cannot see exists.
    raise PreAssessmentRefused("organization_unavailable", ORGANIZATION_REFUSAL)


def commit_pre_assessment(
    *,
    request,
    framework,
    organization: str,
    facts: list[VerifiedFact],
    results: list[PlannedResult],
    model: str,
    day: date,
) -> dict[str, Any]:
    """Create Domain (if needed), Perimeter (if needed), a new Audit and its results.

    Everything happens in one transaction: any failure leaves nothing behind. The Audit is
    always new, so no Audit made by a person is ever changed.
    """
    from django.db import connection, transaction

    from ai_onboarding.models import PreAssessmentAutoNotApplicable
    from core.models import ComplianceAssessment, Perimeter, RequirementAssessment
    from core.serializers import (
        ComplianceAssessmentWriteSerializer,
        FolderWriteSerializer,
        PerimeterWriteSerializer,
        RequirementAssessmentWriteSerializer,
    )
    from iam.models import Folder, RoleAssignment

    user = request.user
    context = {"request": request}
    org = normalize_name(organization)
    sentences = [f.sentence for f in facts]
    created: dict[str, bool] = {"domain": False, "perimeter": False}

    with transaction.atomic():
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [ADVISORY_LOCK_KEY])

        # Domain: the organization's name, ignoring case and extra spaces.
        root = Folder.get_root_folder()
        domain = next(
            (f for f in Folder.objects.filter(parent_folder=root, content_type=Folder.ContentType.DOMAIN)
             if name_key(f.name) == name_key(org)),
            None,
        )
        if domain is not None:
            if not RoleAssignment.is_object_readable(user, Folder, domain.id):
                _refuse_organization()
        else:
            if not _allowed(user, "add_folder", root):
                _refuse_organization()
            # Same as creating a Domain from the platform's own form.
            serializer = FolderWriteSerializer(
                data={"name": org, "parent_folder": str(root.id), "create_iam_groups": True}, context=context
            )
            serializer.is_valid(raise_exception=True)
            domain = serializer.save()
            Folder.create_default_ug_and_ra(domain)
            created["domain"] = True
        for codename in ("add_complianceassessment", "change_requirementassessment"):
            if not _allowed(user, codename, domain):
                _refuse_organization()

        # Perimeter: one per framework, reused on the next click; its description is
        # never rewritten.
        wanted_perimeter = perimeter_name(str(framework.name), framework.ref_id)
        perimeter = next(
            (p for p in Perimeter.objects.filter(folder=domain) if name_key(p.name) == name_key(wanted_perimeter)),
            None,
        )
        if perimeter is not None:
            if not RoleAssignment.is_object_readable(user, Perimeter, perimeter.id):
                _refuse_organization()
        else:
            if not _allowed(user, "add_perimeter", domain):
                _refuse_organization()
            serializer = PerimeterWriteSerializer(
                data={"folder": str(domain.id), "name": wanted_perimeter,
                      "description": perimeter_description(sentences)},
                context=context,
            )
            serializer.is_valid(raise_exception=True)
            perimeter = serializer.save()
            created["perimeter"] = True

        # Audit: always new. Version and SICO-AUD number are computed under the lock.
        versions = [a.version for a in ComplianceAssessment.objects.filter(perimeter=perimeter)
                    if name_key(a.name) == name_key(org)]
        ref_ids = ComplianceAssessment.objects.filter(
            ref_id__istartswith=f"{AUDIT_REF_PREFIX}-{day.year:04d}-"
        ).values_list("ref_id", flat=True)
        serializer = ComplianceAssessmentWriteSerializer(
            data={
                "folder": str(domain.id),
                "perimeter": str(perimeter.id),
                "framework": str(framework.id),
                "name": org,
                "version": next_version(versions),
                "ref_id": next_audit_ref_id(day.year, ref_ids),
                "status": "in_progress",
                "description": audit_description(model=model, day=day, sentences=sentences),
                # The user who ran it is the author; reviewers stay empty for the human review.
                **({"authors": [str(user.actor.id)]} if getattr(user, "actor", None) is not None else {}),
            },
            context=context,
        )
        serializer.is_valid(raise_exception=True)
        audit = serializer.save()
        audit.create_requirement_assessments()

        # Results, through the platform's own serializer and its write rules.
        rows = {
            str(ra.requirement_id): ra
            for ra in RequirementAssessment.objects.select_for_update().filter(
                compliance_assessment=audit,
                requirement_id__in=[r.requirement_key for r in results],
                requirement__assessable=True,
                selected=True,
            )
        }
        written: list[tuple[PlannedResult, Any, str]] = []
        skipped: list[str] = []
        for item in results:
            row = rows.get(item.requirement_key)
            if row is None:
                skipped.append(item.ref_id)
                continue
            observation = build_observation(item.outcome, model=model, day=day, sentence=item.sentence)
            serializer = RequirementAssessmentWriteSerializer(
                instance=row,
                data={"result": item.outcome.result, "status": item.outcome.status, "observation": observation},
                partial=True,
                context=context,
            )
            serializer.is_valid(raise_exception=True)
            serializer.save()
            written.append((item, row.pk, observation))

        # Every assessable requirement the run did not touch: Not applicable (company decision),
        # through the same serializer, kept in review with a note for the human reviewer.
        untouched_note = untouched_observation(model=model, day=day)
        untouched_rows = list(
            RequirementAssessment.objects.select_for_update().filter(
                compliance_assessment=audit, requirement__assessable=True, selected=True,
                result=RequirementAssessment.Result.NOT_ASSESSED, status=RequirementAssessment.Status.TODO,
            ).exclude(pk__in=[pk for _item, pk, _obs in written])
        )
        for row in untouched_rows:
            serializer = RequirementAssessmentWriteSerializer(
                instance=row,
                data={"result": UNTOUCHED_RESULT, "status": WRITTEN_STATUS, "observation": untouched_note},
                partial=True,
                context=context,
            )
            serializer.is_valid(raise_exception=True)
            serializer.save()

        # Read back: exactly what was planned was saved, and nothing else in the Audit moved.
        for item, pk, observation in written:
            row = RequirementAssessment.objects.get(pk=pk)
            if (row.result, row.status, row.observation) != (item.outcome.result, item.outcome.status, observation):
                raise RuntimeError("persisted_state_mismatch")
        untouched_ids = [row.pk for row in untouched_rows]
        if RequirementAssessment.objects.filter(pk__in=untouched_ids).exclude(
            result=UNTOUCHED_RESULT, status=WRITTEN_STATUS, observation=untouched_note
        ).exists():
            raise RuntimeError("persisted_state_mismatch")
        # Marker: these rows are "auto N/A" (not counted by progress or the report) until a
        # human changes their status or result.
        PreAssessmentAutoNotApplicable.objects.bulk_create([
            PreAssessmentAutoNotApplicable(requirement_assessment_id=pk, compliance_assessment_id=audit.id)
            for pk in untouched_ids
        ])
        if len(PreAssessmentAutoNotApplicable.pending_ids(audit.id)) != len(untouched_ids):
            raise RuntimeError("persisted_state_mismatch")
        touched = RequirementAssessment.objects.filter(compliance_assessment=audit).exclude(
            result=RequirementAssessment.Result.NOT_ASSESSED, status=RequirementAssessment.Status.TODO
        ).count()
        if touched != len(written) + len(untouched_rows):
            raise RuntimeError("persisted_state_mismatch")
        assessable_total = RequirementAssessment.objects.filter(
            compliance_assessment=audit, requirement__assessable=True, selected=True
        ).count()
        summary = summarize([w[0] for w in written], assessable_total, len(untouched_rows))
        serializer = ComplianceAssessmentWriteSerializer(
            instance=audit,
            data={"description": audit_description(model=model, day=day, sentences=sentences, summary=summary)},
            partial=True,
            context=context,
        )
        serializer.is_valid(raise_exception=True)
        audit = serializer.save()

    return {
        "audit": {"id": str(audit.id), "name": audit.name, "version": audit.version, "ref_id": audit.ref_id,
                  "status": audit.status, "url": f"/compliance-assessments/{audit.id}"},
        "domain": {"id": str(domain.id), "name": domain.name, "created": created["domain"]},
        "perimeter": {"id": str(perimeter.id), "name": perimeter.name, "created": created["perimeter"]},
        "summary": summary,
        "results": [{"ref_id": w[0].ref_id, "kind": w[0].outcome.kind, "result": w[0].outcome.result}
                    for w in written],
        "not_in_audit": skipped,
    }
