"""Gates for drafts that follow the case plan: the AI does not invent.

Pure functions, no model call, no database. Used by quality_sico_drafts_v5 for planned drafts
only; drafts made without a plan are not affected.

- A year in a draft must appear in the draft's own sentences of the objective ("since 2021"
  belongs to the Wi-Fi sentence, not to the web portal).
- A weakness written as a fact must be one the objective states for this subject. Hedged or
  normative sentences ("if", "could", "must", "shall") are proposals, not facts.
- A finding or remediation must be about the weakness of its own sentence, nothing else
  ("no integrity verification / hashing" is not "a NAS in the same office").
"""
from __future__ import annotations

import re
from typing import Iterable

from .pre_assessment_topics import states_deficiency

_YEAR = re.compile(r"(?<![0-9])(?:19|20)[0-9]{2}(?![0-9])")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
_WORD = re.compile(r"[a-z][a-z0-9]{3,}")
_STOP = frozenset("""
    this that with from have has had were was they them their there these those which what when where
    will would could should must shall been being into onto over under also only very more most such than
    then each other some your yours ours about after before because while within without upon
    company organization organisation proposed potential possible conditional hypothesis unverified
    confirm confirmed verify review owner role draft record
""".split())
# A sentence with one of these is a proposal, a condition or a statement about the review
# process, not a fact about the organization.
_HEDGE = re.compile(
    r"\b(?:if|could|may|might|potential(?:ly)?|possibl[ey]|hypothe\w*|confirm\w*|verif\w*|whether|unverified"
    r"|assum\w*|would|should|must|shall|will|propos\w*|ensure\w*|requir\w*|prohibit\w*|recommend\w*|plann?\w*"
    r"|likely|unknown|pending|to be|do not|don't|avoid\w*|evidence|complian\w*|verdict|artifact\w*|claim\w*"
    r"|established|supplied|approv\w*|decision\w*|sign-?off|assess\w*)\b",
    re.IGNORECASE,
)
# Findings and remediation are conditional by contract, so hedging does not excuse a new
# weakness there; only statements about the review process are left out.
_PROCESS = re.compile(
    r"\b(?:evidence|complian\w*|verdict|artifact\w*|claim\w*|supplied|approv\w*|sign-?off|establish(?:es|ed)?"
    r"\s+compliance)\b",
    re.IGNORECASE,
)
MIN_OWN_SHARE = 0.5


def _stems(text: str) -> set[str]:
    return {w[:5] for w in _WORD.findall((text or "").casefold()) if w not in _STOP}


def sentences(texts: Iterable[str]) -> list[str]:
    out: list[str] = []
    for text in texts:
        out += [s.strip() for s in _SENTENCE.split(str(text or "")) if s.strip()]
    return out


def invented_years(texts: Iterable[str], own_texts: Iterable[str]) -> list[str]:
    """Years in the draft that its own sentences of the objective do not contain."""
    allowed = {y for t in own_texts for y in _YEAR.findall(str(t or ""))}
    return sorted({y for t in texts for y in _YEAR.findall(str(t or "")) if y not in allowed})


def _is_own(sentence: str, own_weaknesses: Iterable[str]) -> bool:
    """At least half of the sentence's meaningful words come from one of its own weaknesses."""
    words = _stems(sentence)
    if not words:
        return True
    return any(len(words & _stems(own)) / len(words) >= MIN_OWN_SHARE for own in own_weaknesses)


def unstated_weaknesses(texts: Iterable[str], own_weaknesses: Iterable[str], *, hedge_excuses: bool = True
                        ) -> list[str]:
    """Sentences that state a weakness as a fact that the objective does not state for this
    subject ("There is no audit trail", "The fleet app does not support account deactivation")."""
    own = list(own_weaknesses)
    flagged = []
    for sentence in sentences(texts):
        if not states_deficiency(sentence):
            continue
        if _PROCESS.search(sentence):
            continue
        if hedge_excuses and _HEDGE.search(sentence):
            continue
        if _is_own(sentence, own):
            continue
        flagged.append(sentence)
    return flagged


# Words common to many weaknesses or to GRC writing: never a sign of another subject.
_GENERIC = frozenset("""
    security information cybersecurity company customers customer staff employees employee people system
    systems access accounts account office server servers management manager policy policies review reviewed
    training awareness password passwords never changed active every night shared share shares data network
    business service services users user team teams process controls control evidence report records record
    application applications device devices backup backups
""".split())


def leaked_terms(texts: Iterable[str], own_texts: Iterable[str], other_weaknesses: Iterable[str]) -> list[str]:
    """Distinctive words of another subject's weakness ("penetration", "portal", "mailbox") in a
    draft about something else: words of 5+ letters found in exactly one other weakness sentence,
    in none of the draft's own sentences, and not generic."""
    own = set()
    for t in own_texts:
        own |= {w for w in _WORD.findall(str(t or "").casefold())}
    counts: dict[str, int] = {}
    for sentence in other_weaknesses:
        for w in set(_WORD.findall(str(sentence or "").casefold())):
            counts[w] = counts.get(w, 0) + 1
    distinctive = {w for w, n in counts.items()
                   if n == 1 and len(w) >= 5 and w not in own and w not in _GENERIC and w not in _STOP}
    found = set()
    for t in texts:
        found |= {w for w in _WORD.findall(str(t or "").casefold()) if w in distinctive}
    return sorted(found)


def shares_the_stated_weakness(text: str, quote: str, minimum: int = 2) -> bool:
    """A finding or remediation names at least `minimum` meaningful words of its weakness."""
    return len(_stems(text) & _stems(quote)) >= minimum
