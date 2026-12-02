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

from .pre_assessment_topics import deficiency_cue_position, states_deficiency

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
    r"|assum\w*|would|should|must|shall|will|propos\w*|ensur\w*|requir\w*|prohibit\w*|recommend\w*|plann?\w*"
    r"|likely|unknown|pending|to be|do not|don't|avoid\w*|evidence|complian\w*|verdict|artifact\w*|claim\w*"
    r"|established|supplied|approv\w*|decision\w*|sign-?off|assess\w*|risks?|at risk|risking)\b",
    re.IGNORECASE,
)
# Rules, proposals and review steps: wherever they stand, the sentence is not a fact.
_NORMATIVE = re.compile(
    r"\b(?:should|must|shall|will|propos\w*|ensur\w*|requir\w*|prohibit\w*|recommend\w*|plann?\w*|to be"
    r"|do not|don't|avoid\w*|evidence|complian\w*|verdict|artifact\w*|claim\w*|established|supplied|approv\w*"
    r"|decision\w*|sign-?off|assess\w*|confirm\w*|verif\w*)\b",
    re.IGNORECASE,
)
# Probability words excuse a sentence only when they come before the weakness it states:
# "If the server lacks logging ..." is a condition; "This lack of segmentation undermines
# confidentiality and could lead to fraud" states the lack as a fact first.
_EPISTEMIC = re.compile(
    r"\b(?:if|could|may|might|potential(?:ly)?|possibl[ey]|hypothe\w*|whether|unverified|assum\w*|would"
    r"|likely|unknown|pending|risks?|at risk|risking)\b",
    re.IGNORECASE,
)


_EPISTEMIC_WORDS = frozenset({"if", "could", "may", "might", "potential", "potentially", "possible", "possibly",
                              "whether", "unverified", "would", "likely", "unknown", "pending", "risk", "risks",
                              "risking", "hypothetical", "hypothesis", "assume", "assumed", "assuming"})
# Findings and remediation are conditional by contract, so hedging does not excuse a new
# weakness there; only statements about the review process are left out.
_PROCESS = re.compile(
    r"\b(?:evidence|complian\w*|verdict|artifact\w*|claim\w*|supplied|approv\w*|sign-?off|establish(?:es|ed)?"
    r"\s+compliance|not[_ ]assessed|needs[_ ]evidence|not[_ ]yet|not[_ ]applicable|not\s+(?:confirm|prove|indicate)\w*)\b",
    re.IGNORECASE,
)
# "Without secure access, the system risks ..." is a condition, not a fact.
_CONDITIONAL_START = re.compile(r"^\W*(?:without|unless|absent)\b", re.IGNORECASE)


_EQUIVALENT = {
    "chang": "chang", "rotat": "chang", "updat": "chang", "stati": "chang", "stale": "chang", "uncha": "chang",
    "same": "chang", "still": "chang",
    "remov": "remov", "deact": "remov", "disab": "remov", "revok": "remov", "revoc": "remov", "decom": "remov", "delet": "remov",
    "teste": "test", "testi": "test", "tests": "test", "valid": "test", "verif": "test",
    "crede": "passw", "passw": "passw",
    "accou": "accou", "login": "accou", "usern": "accou",
    # "no dedicated / individual accounts" is the same weakness as "shares one password".
    "share": "share", "dedic": "share", "indiv": "share",
    "evalu": "asses", "asses": "asses",
}


def _stems(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall((text or "").casefold()):
        if w in _STOP:
            continue
        stem = w[:5]
        out.add(_EQUIVALENT.get(stem, _EQUIVALENT.get(w, stem)))
    return out


# "share" as a verb ("staff access and share test data") is not a weakness in a draft; the
# Pre-Assessment cue stays as it is for the objective.
_SHARE_VERB = re.compile(r"\b(?:share|shares|sharing)\b", re.IGNORECASE)


# "the absence of MFA" states a missing measure as much as "no MFA" (Nawras, 2026-12-02: the objective
# says MFA is enabled on the AWS console).
_ABSENCE_OF = re.compile(r"\babsence\s+of\b", re.IGNORECASE)


def _states_weakness(sentence: str) -> bool:
    return states_deficiency(_SHARE_VERB.sub(" ", sentence)) or bool(_ABSENCE_OF.search(sentence))


def sentences(texts: Iterable[str]) -> list[str]:
    out: list[str] = []
    for text in texts:
        out += [s.strip() for s in _SENTENCE.split(str(text or "")) if s.strip()]
    return out


# A standard's edition ("27001:2022", "ISO/IEC 27002:2022") is not a fact about the organization.
_STANDARD_EDITION = re.compile(r"\b\d{3,5}(?:-\d+)?:(?:19|20)\d{2}\b")


def invented_years(texts: Iterable[str], own_texts: Iterable[str], framework: str = "") -> list[str]:
    """Years in the draft that its own sentences of the objective do not contain. The year of
    the selected framework and any standard edition ("27001:2022") are not counted."""
    allowed = {y for t in list(own_texts) + [framework] for y in _YEAR.findall(str(t or ""))}
    found = set()
    for t in texts:
        found |= set(_YEAR.findall(_STANDARD_EDITION.sub(" ", str(t or ""))))
    return sorted(y for y in found if y not in allowed)


# What a weakness sentence says is missing: the words right after "lack/no/not/never/without"
# ("lack of password rotation" -> password, rotation; "no hashing" -> hashing). Adjectives that
# are a weakness by themselves ("unencrypted") are their own claim.
_CLAIM_CUES = frozenset({"lack", "lacks", "lacking", "no", "not", "never", "without", "missing", "absent", "absence",
                         "none", "nor", "shared", "share", "shares", "sharing", "same", "still", "only"})
# "shared access", "shared setup": the sharing itself is the claim, whatever follows it.
_SHARE_CUES = frozenset({"shared", "share", "shares", "sharing"})
_SELF_CLAIMS = frozenset({"unencrypted", "unmasked", "plaintext", "cleartext", "unsecured", "unprotected",
                          "unmonitored", "unpatched", "outdated", "unsupported"})
_CLAIM_SKIP = frozenset("""
    of a an the any all its their our it is are was were be been being have has had to for on in at by with
    currently current properly proper formal adequate sufficient clear regular regularly timely real yet
    exist exists existing used using use there this that such
""".split())
CLAIM_WORDS = 2


def _claims(sentence: str) -> list[tuple[int, set[str]]]:
    """Each weakness the sentence states, with the position (word index) of its cue."""
    words = re.findall(r"[a-z][a-z0-9-]*", (sentence or "").casefold())
    claims: list[tuple[int, set[str]]] = []
    for i, word in enumerate(words):
        if word in _SELF_CLAIMS:
            claims.append((i, {word[:5]}))
            continue
        if word not in _CLAIM_CUES:
            continue
        taken: list[str] = []
        for nxt in words[i + 1:]:
            if nxt in _CLAIM_CUES or len(taken) == CLAIM_WORDS:
                break
            if nxt in _CLAIM_SKIP or len(nxt) < 3:
                continue
            taken.append(nxt)
        if word in _SHARE_CUES:
            claims.append((i, _stems(" ".join(taken)) | {"share"}))
        elif taken:
            claims.append((i, _stems(" ".join(taken)) or {taken[0][:5]}))
    return claims


# The kind of the subject's own weakness, as the model typed it in the case plan (closed list,
# checked by case_plan_service.verify_weaknesses): a claim of the same kind in other words is
# that weakness again. "stored in the same location as the servers", "not isolated from the
# server systems" repeat "tapes stored in the same data room" (insecure_location; Al-Noor
# threat 05-02 was rejected for these paraphrases, 2026-12-01). No kind for absent or
# insufficient: their claims must still share a word with the weakness.
_KIND_STEMS: dict[str, frozenset[str]] = {
    "insecure_location": frozenset({"locat", "room", "site", "sites", "premi", "place", "build", "segre", "isola",
                                    "separ", "offsi", "off-s"}),
    "shared": frozenset({"share", "uniqu"}),
    # "outda": "the policy is outdated" repeats "never been updated" (Al-Noor finding 11-02, 2026-12-02).
    "not_maintained": frozenset({"chang", "test", "revie", "maint", "patch", "renew", "revis", "outda"}),
    "combined_roles": frozenset({"share", "indep", "separ", "segre", "funct", "divis", "depar", "dutie", "duty"}),
}
_KIND_CUES: dict[str, frozenset[str]] = {
    "insecure_location": frozenset({"same"}),
    "shared": frozenset({"same", "shared", "share", "shares", "sharing"}),
}


def _same_kind(cue: str, claim: set[str], own_types: Iterable[str]) -> bool:
    return any(cue in _KIND_CUES.get(t, ()) or claim & _KIND_STEMS.get(t, frozenset()) for t in own_types)


def _unexcused_claims(sentence: str, own_weaknesses: Iterable[str], hedge_excuses: bool,
                      own_types: Iterable[str] = ()) -> list[set[str]]:
    """The weaknesses a sentence states as facts about this subject that the objective does not
    state for it.

    A claim is the subject's own when what it says is missing shares a key word (with a few
    general equivalents) with the subject's weakness sentences: "lack of password rotation"
    repeats "the Wi-Fi password has not been changed"; "no hashing of the backup files" does
    not repeat "copied to a NAS in the same office". A rule or proposal word anywhere makes
    the sentence a rule. A probability word excuses only the claims after it: "If the server
    lacks logging" is a condition; "This lack of segmentation undermines ... and could lead
    to fraud" states the lack first (Masar, 2026-11-30)."""
    own = list(own_weaknesses)
    own_stems = set().union(*(_stems(o) for o in own)) if own else set()
    text = re.sub(r"\s+", " ", sentence).casefold()
    if hedge_excuses and _NORMATIVE.search(text):
        return []
    words = re.findall(r"[a-z][a-z0-9-]*", text)
    hedges = [i for i, w in enumerate(words) if w in _EPISTEMIC_WORDS]
    flagged = []
    own_types = tuple(own_types)
    for position, claim in _claims(sentence):
        if claim & own_stems:
            continue
        if own_types and position < len(words) and _same_kind(words[position], claim, own_types):
            continue
        if hedge_excuses and any(h < position for h in hedges):
            continue
        flagged.append(claim)
    return flagged


def unstated_weaknesses(texts: Iterable[str], own_weaknesses: Iterable[str], *, hedge_excuses: bool = True,
                        own_types: Iterable[str] = ()) -> list[str]:
    """Sentences that state a weakness as a fact that the objective does not state for this
    subject ("There is no audit trail", "The fleet app does not support account deactivation")."""
    own = list(own_weaknesses)
    flagged = []
    for sentence in sentences(texts):
        if not _states_weakness(sentence):
            continue
        if _PROCESS.search(sentence) or _CONDITIONAL_START.search(sentence) or sentence.rstrip().endswith("?"):
            continue  # a statement about the review, "Without X, ..." (a condition), or a question
        if _unexcused_claims(sentence, own, hedge_excuses, own_types):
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


# Policies state rules ("no reuse of the last four passwords") and evidence requests state
# a scope ("the three card machines, not the website"): not facts about the organization.
_RULE_ACTIVITIES = frozenset({"policies", "evidence_requests"})


def _gate_sources(planned_quote: str, own_weaknesses: list[str], objective: str, has_subject: bool
                  ) -> tuple[list[str], list[str]]:
    """The weaknesses the text states for this draft, and the sentences its years may come from.
    A case-wide draft (human review, report: no subject and no quote) may use any year of the
    objective."""
    stated = list(own_weaknesses) + ([planned_quote] if planned_quote and states_deficiency(planned_quote) else [])
    year_sources = stated + [planned_quote] + ([objective] if not has_subject and not planned_quote else [])
    return stated, year_sources


# Invented positive facts: a sentence of the content that says a security measure or property
# exists ("relies on regular monitoring", "operates on dedicated servers", "via secure API
# endpoints", "managed within the identity directory system") when the objective never names
# it (Al-Noor asset drafts, 2026-12-01). Rules, proposals, conditions, weaknesses and questions
# are not such facts. Replay over 73 accepted asset/threat/risk/finding drafts (Masar, Qudra,
# Petra, Zaytouna, Al-Noor): 11 sentences in 9 drafts, 8 of them real inventions, 3 general
# descriptions ("the logs serve as an audit trail"). Repairable: only the sentence is deleted.
POSITIVE_FACT_ACTIVITIES = frozenset({"assets", "threats", "risk_scenarios", "audit_findings"})
_POSITIVE_TERMS = re.compile(
    r"\b(?:dedicated|monitor(?:ed|ing|s)?|encrypt\w*|firewall\w*|segment(?:ed|ation)|segregat\w*|logged|logging"
    r"|audit trails?|siem|antivirus|anti-malware|patched|patching|hardened|redundan\w*|failover|off-?site"
    r"|automated|automatic(?:ally)?|access controls?|role-based|least privilege|intrusion|multi-factor|mfa"
    r"|two-factor|vpn|cloud-based|api|apis|directory|single sign-on|sso)\b",
    re.IGNORECASE,
)
_PROPOSAL = re.compile(
    r"\b(?:implement\w*|enforc\w*|deploy\w*|introduc\w*|enabl\w*|adopt\w*|treatment|mitigat\w*|option"
    r"|violat\w*|principles?|essential|necessary|needed|important|absence|lack\w*)\b",
    re.IGNORECASE,
)


def _term_stem(word: str) -> str:
    return re.sub(r"[^a-z]", "", word.casefold())[:5]


def invented_positive_facts(texts: Iterable[str], objective: str) -> list[str]:
    """Sentences that state a security measure as a fact that the objective does not name."""
    allowed = {_term_stem(w) for w in re.findall(r"[A-Za-z][A-Za-z-]*", objective or "")}
    found = []
    for sentence in sentences(texts):
        low = sentence.casefold()
        if (_NORMATIVE.search(low) or _PROPOSAL.search(low) or sentence.rstrip().endswith("?")
                or _states_weakness(sentence)):
            continue
        terms = [m for m in _POSITIVE_TERMS.finditer(sentence) if _term_stem(m.group(0).split()[0]) not in allowed]
        if terms and not _EPISTEMIC.search(low[:terms[0].start()]):
            found.append(sentence)
    return found


# A shared account is fixed by one individual named account per person (ISO A.5.16, A.8.2, A.8.5),
# never by keeping it for fewer people (Nawras, 2026-12-02: draft-07-01 "restrict the shared account
# to one developer", draft-13-01 "pass if only one admin account exists", against draft-12-04).
SHARED_FIX_ACTIVITIES = frozenset({"applied_controls", "control_effectiveness", "remediation", "policies",
                                   "evidence_requests", "residual_risk"})
_KEEPS_SHARED = re.compile(
    r"\b(?:restrict\w*|limit\w*|confin\w*|reduc\w*|assign\w*)\s+(?:the\s+)?(?:use\s+of\s+)?(?:the\s+)?"
    r"(?:shared|single|common)\s+(?:\w+\s+){0,2}?(?:accounts?|logins?|credentials?|passwords?)\s+to\s+"
    r"(?:one|a\s+single|a\s+designated|a\s+named|only)\b"
    r"|\bonly\s+one\s+(?:\w+\s+){0,2}?(?:accounts?|logins?|users?|admins?|administrators?)\s+"
    r"(?:exists?|is\s+used|remains?|is\s+present|is\s+found|is\s+active)\b"
    r"|\b(?:one|a\s+single)\s+(?:designated\s+|named\s+)?(?:developer|administrator|admin|person|user|engineer)\s+"
    r"(?:uses?|holds?|keeps?|owns?|manages?)\s+(?:the\s+)?shared\b"
    r"|\b(?:keep|retain|continue\s+(?:to\s+use|using))\s+(?:the\s+)?shared\s+(?:\w+\s+)?(?:accounts?|logins?|credentials?|passwords?)\b",
    re.IGNORECASE,
)


def keeps_shared_account(texts: Iterable[str]) -> list[str]:
    """Sentences that fix a shared account by keeping it for fewer people."""
    return [s for s in sentences(texts) if _KEEPS_SHARED.search(s)]


# A proposed control is a proposal: "backups are implemented via AWS RDS", "a control is implemented"
# state an implementation the objective never mentions (Nawras, 2026-12-02). A sentence whose words
# are all in the objective ("MFA is enabled on the AWS console") repeats the text and is not counted.
IMPLEMENTATION_ACTIVITIES = frozenset({"applied_controls", "control_effectiveness"})
_IMPLEMENTED = re.compile(
    r"\b(?:is|are|has\s+been|have\s+been|was|were)\s+(?:currently\s+|already\s+|now\s+|fully\s+)?"
    r"(?:implemented|in\s+place|deployed|configured|enabled|enforced|operational|installed|performed|conducted)\b",
    re.IGNORECASE,
)
_CONDITION_WORDS = re.compile(r"\b(?:once|when|after|until|if|unless|whether)\b", re.IGNORECASE)
_TOKEN = re.compile(r"[a-z][a-z0-9]{2,}")
_IMPLEMENTATION_GENERIC = frozenset("""
    the and for are was were been has have via with into from this that its their our all any
    implemented place deployed configured enabled enforced operational installed performed conducted
    currently already now fully control controls measure measures
""".split())


def _tokens(text: str) -> set[str]:
    return {w[:5] for w in _TOKEN.findall((text or "").casefold()) if w not in _IMPLEMENTATION_GENERIC}


def invented_implementations(texts: Iterable[str], objective: str) -> list[str]:
    """Sentences that state a control or measure as already implemented when the objective does not."""
    known = _tokens(objective)
    found = []
    for sentence in sentences(texts):
        match = _IMPLEMENTED.search(sentence)
        if not match or _NORMATIVE.search(sentence) or _CONDITION_WORDS.search(sentence[:match.start()]):
            continue
        words = _tokens(sentence)
        if words and words <= known:
            continue  # the objective's own statement
        found.append(sentence)
    return found


# Products, cloud services and roles a draft must not add when the objective does not name them
# (Nawras, 2026-12-02: "AWS RDS", "the CISO" for a company that names neither).
_NAMED_THINGS = re.compile(
    r"\b(?:aws|amazon|rds|s3|ec2|azure|gcp|google\s+cloud|active\s+directory|entra(?:\s+id)?|okta|splunk"
    r"|crowdstrike|sentinel|microsoft\s+defender|hashicorp|kubernetes|servicenow|jira|ciso|cio|cto|dpo)\b",
    re.IGNORECASE,
)


def invented_names(texts: Iterable[str], objective: str) -> list[str]:
    """Sentences naming a product, cloud service or role that the objective does not name."""
    named = {m.group(0).casefold() for m in _NAMED_THINGS.finditer(objective or "")}
    named = {re.sub(r"\s+", " ", n) for n in named}
    return [s for s in sentences(texts)
            if any(re.sub(r"\s+", " ", m.group(0).casefold()) not in named for m in _NAMED_THINGS.finditer(s))]


# A finding is a possible finding: "may not meet", never "violates" (user, 2026-12-02).
_VIOLATION = re.compile(r"\bviolat\w*|\bin\s+breach\s+of\b", re.IGNORECASE)


def definitive_violations(texts: Iterable[str]) -> list[str]:
    return [s for s in sentences(texts) if _VIOLATION.search(s)]


# What is left after a repair must still read as a text: a content that now starts with "This
# gap ..." or "It ..." points at a sentence that was deleted (Nawras draft-11-05, 2026-12-02).
_ANAPHOR_START = re.compile(r"^\W*(?:this|these|that|those|it|its|they|their|such|the\s+same)\b", re.IGNORECASE)


def starts_with_reference(text: str) -> bool:
    return bool(_ANAPHOR_START.search(text or ""))


# Gates whose failing sentences the generator may delete instead of rejecting the draft.
REPAIRABLE_FAILURES = frozenset({"invented_year", "unstated_weakness_as_fact", "invented_positive_fact",
                                 "shared_account_kept", "invented_implementation", "invented_name",
                                 "definitive_violation"})


def offending_sentences(texts: list[str], *, code: str, planned_quote: str, own_weaknesses: list[str],
                        framework: str = "", objective: str = "", has_subject: bool = True,
                        own_types: Iterable[str] = (), content: str = "") -> list[tuple[str, str]]:
    """Each sentence that makes a repairable gate fail, with that gate: a year its own sentences
    of the objective do not contain, a weakness stated as a fact that the text does not state
    for this subject, or (content only) a security measure the text does not state. Same rules
    as planned_draft_failure."""
    stated, year_sources = _gate_sources(planned_quote, own_weaknesses, objective, has_subject)
    found: list[tuple[str, str]] = []
    for sentence in sentences(texts):
        if invented_years([sentence], year_sources, framework):
            found.append((sentence, "invented_year"))
    if code not in _RULE_ACTIVITIES:
        is_finding = code in ("audit_findings", "remediation") and bool(planned_quote)
        taken = {x for x, _ in found}
        found += [(x, "unstated_weakness_as_fact")
                  for x in unstated_weaknesses(texts, stated, hedge_excuses=not is_finding, own_types=own_types)
                  if x not in taken]
    if code in POSITIVE_FACT_ACTIVITIES:
        taken = {x for x, _ in found}
        found += [(x, "invented_positive_fact") for x in invented_positive_facts([content], objective)
                  if x not in taken]
    for gate, bad in _new_gate_sentences(code, texts, objective, own_types):
        taken = {x for x, _ in found}
        found += [(x, gate) for x in bad if x not in taken]
    return found


def _new_gate_sentences(code: str, texts: list[str], objective: str, own_types: Iterable[str]
                        ) -> list[tuple[str, list[str]]]:
    """The Nawras gates (2026-12-02), in order, each with its failing sentences."""
    out = []
    if code in SHARED_FIX_ACTIVITIES and "shared" in tuple(own_types):
        out.append(("shared_account_kept", keeps_shared_account(texts)))
    if code in IMPLEMENTATION_ACTIVITIES:
        out.append(("invented_implementation", invented_implementations(texts, objective)))
    if objective:
        out.append(("invented_name", invented_names(texts, objective)))
    if code == "audit_findings":
        out.append(("definitive_violation", definitive_violations(texts)))
    return out


def planned_draft_failure(*, code: str, title: str, content: str, texts: list[str], planned_quote: str,
                          own_weaknesses: list[str], framework: str = "", objective: str = "",
                          has_subject: bool = True, own_types: Iterable[str] = ()) -> str | None:
    """The first "the AI does not invent" gate a planned draft fails, or None. Same function for
    the generator and for replays of saved drafts. A case-wide draft (human review, report:
    no subject and no quote) may use any year of the objective."""
    stated, year_sources = _gate_sources(planned_quote, own_weaknesses, objective, has_subject)
    if invented_years(texts, year_sources, framework):
        return "invented_year"
    is_finding = code in ("audit_findings", "remediation") and bool(planned_quote)
    if is_finding and not shares_the_stated_weakness(f"{title} {content}", planned_quote):
        return "finding_not_the_stated_deficiency"
    if code not in _RULE_ACTIVITIES and unstated_weaknesses(texts, stated, hedge_excuses=not is_finding,
                                                           own_types=own_types):
        return "unstated_weakness_as_fact"
    if code in POSITIVE_FACT_ACTIVITIES and invented_positive_facts([content], objective):
        return "invented_positive_fact"
    for gate, bad in _new_gate_sentences(code, texts, objective, own_types):
        if bad:
            return gate
    # cross_subject_leak is not applied (user, 2026-11-30): it rejected context words such as
    # "warehouse" in an ERP draft; isolating links is the main fix for cross-subject drafts.
    return None


# Control and clause numbers as the frameworks in SICO write them: ISO "A.5.17", PCI "A3.3.1",
# NIST CSF "PR.AA-01", ECC "2-3-1", and a dotted number after a word that names it
# ("clause 9.2", "Requirement 8.3.6"). A plain "4.0" or "2.5" is not read as a reference.
_REFERENCE_TOKENS = (
    re.compile(r"\b[A-Z]{1,2}\.\d{1,2}(?:\.\d{1,2})*\b"),
    re.compile(r"\bA\d{1,2}(?:\.\d{1,2})+\b"),
    re.compile(r"\b[A-Z]{2}\.[A-Z]{2}(?:-\d{1,2})?\b"),
    re.compile(r"(?<![\w-])\d{1,2}-\d{1,2}-\d{1,2}(?:-\d{1,2})?(?![\w-])"),
    re.compile(r"(?i:\b(?:clause|control|requirement|req|section|sub-?clause|article)s?\.?\s+(?:no\.?\s*|#\s*)?)"
               r"(\d{1,2}(?:\.\d{1,2}){1,3})\b"),
)


def _reference_key(ref: str) -> str:
    """Compared without case, and "PR.AA-1" as "PR.AA-01"."""
    return re.sub(r"-(\d)\b", r"-0\1", str(ref).strip().casefold())


def unknown_framework_references(texts: Iterable[str], references: Iterable[str]) -> list[str]:
    """Control or clause numbers in the texts that the selected framework does not have
    ("A.12.1" in ISO/IEC 27001:2022, whose Annex A runs A.5-A.8; Masar batch3, 2026-12-01).
    A parent of an existing reference ("A.5", "PR.AA") counts as existing. With no list of
    references nothing is checked."""
    known = {_reference_key(r) for r in references if str(r or "").strip()}
    if not known:
        return []
    found = []
    for text in texts:
        for pattern in _REFERENCE_TOKENS:
            for match in pattern.finditer(str(text or "")):
                token = match.group(match.lastindex or 0)
                key = _reference_key(token)
                # "control 5.17" is ISO's "A.5.17" written without its Annex letter.
                if any(k in known or any(r.startswith(k + ".") or r.startswith(k + "-") for r in known)
                       for k in (key, "a." + key)):
                    continue
                if token not in found:
                    found.append(token)
    return found


def shares_the_stated_weakness(text: str, quote: str, minimum: int = 2) -> bool:
    """A finding or remediation names at least `minimum` meaningful words of its weakness."""
    return len(_stems(text) & _stems(quote)) >= minimum
