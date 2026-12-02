"""SICO AI Pre-Assessment: closed topic list, requirement retrieval and text detectors.

Pure Python: no database, no Django settings and no model call. The model only labels each
fact with topics from TOPIC_ENUM; this module turns those topics into a short list of
framework requirements with a deterministic keyword search, so the same fact always gives
the same short list.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable

CONTEXT_ONLY = "context_only"

# Synonyms are matched against the English requirement text of the selected framework.
# A term ending in "*" is a prefix ("encrypt*" matches "encryption"); every other term must
# match whole words. Keep terms specific: a short prefix such as "log*" would also match
# "logical" and "login".
TOPICS: dict[str, tuple[str, ...]] = {
    "authentication_passwords": (
        "password*", "passphrase*", "credential*", "authentication factor*",
        "default password*", "login", "log-on", "logon", "user authentication",
        # Password age / rotation: "the same password since 2022" is about these.
        "changed at least", "changed periodically", "rotat*", "password change*",
        "password age", "expir*",
        # A password is the proof of an individual identity (ISO A.5.16, A.8.5). Phrases,
        # not "identit*": the bare stem pushed PCI's password requirements out of the list.
        "identity management", "identities are managed", "identity verification",
        "verify user identit*",
    ),
    "mfa": (
        "multi-factor", "multi factor", "mfa", "two-factor", "2fa",
        "one-time password*", "otp",
    ),
    "access_control": (
        "access control*", "access right*", "least privilege", "need-to-know",
        "need to know", "privileged", "administrator*", "admin", "user account*",
        "access review*", "authoriz*", "shared account*", "generic id*", "shared id*",
        "group, shared", "identity and access",
        # Leavers: "accounts of employees who left the company are not removed" is about
        # revoking access (ISO A.5.18 "access revocation", A.6.5 "after termination").
        "left the company", "leaver*", "terminat*", "offboarding", "off-boarding",
        "removed", "removal", "revok*", "revocation",
        # Individual identity: "the finance team shares one mailbox and one password" breaks
        # it (ISO A.5.16 "identities are managed", A.8.5 "verify user identities").
        "identit*",
    ),
    "sensitive_data_storage": (
        "cardholder data", "account data", "pan", "primary account number*", "card number*",
        "stor*", "retention", "retain*", "sensitive authentication data", "personal data",
        "personally identifiable", "pii", "privacy", "confidential*", "classif*",
        "trade secret*", "intellectual property",
        # "full card numbers may appear in the application logs" is about masking (ISO A.8.11
        # "Data masking"; Nawras, 2026-12-02: that requirement had no term of any topic).
        "mask*",
    ),
    "encryption_keys": (
        "encrypt*", "cryptograph*", "key management", "cryptographic key*", "tls",
        "transmission*", "unreadable", "hash*", "tokeniz*", "truncat*",
    ),
    "third_party_providers": (
        "third-part*", "third part*", "service provider*", "tpsp*", "supplier*", "vendor*",
        "hosting", "cloud", "outsourc*", "contract*", "agreement*", "managed service*",
    ),
    "payment_terminals": (
        "poi", "point of interaction", "payment terminal*", "card-reading device*",
        "tamper*", "skimm*", "substitution", "pos",
    ),
    "web_application_security": (
        "web application*", "website*", "public-facing", "payment page*", "script*",
        "e-commerce", "web application firewall", "injection",
    ),
    "network_security": (
        "network security control*", "firewall*", "segmentation", "dmz", "wireless",
        "router*", "network diagram*", "data flow*", "network",
    ),
    "vulnerability_patching": (
        "vulnerabilit*", "patch*", "security update*", "scan", "scans", "scanning", "scanned", "penetration test*", "asv",
        "malware", "anti-malware",
    ),
    "secure_configuration": (
        "configuration standard*", "hardening", "harden*", "default setting*", "baseline*",
        "system component*", "configuration*",
    ),
    "logging_monitoring": (
        "log", "logs", "logging", "audit log*", "audit trail*", "monitor*", "alert*",
        "siem", "time synchroni*", "event log*",
    ),
    "incident_response": (
        "incident*", "breach*", "response plan*", "compromise*", "forensic*",
    ),
    "asset_inventory": (
        "inventory", "inventories", "asset*", "hardware", "software",
    ),
    "governance_policy": (
        "polic*", "procedure*", "roles and responsibilities", "approved", "management",
        "strategy", "strategies", "roadmap", "isms", "scope", "cybersecurity function",
        "information security function", "steering committee", "independent", "compliance",
    ),
    "risk_management": (
        "risk assessment*", "targeted risk analysis", "risk treatment", "risk register*",
        "risk management", "risk*",
    ),
    "awareness_training": (
        "awareness", "training", "trained", "phishing", "personnel", "staff", "education",
        "skill*",
    ),
    "physical_security": (
        "physical", "facilit*", "premises", "visitor*", "media", "cctv", "secure area*",
        "server room*",
    ),
    "backup_continuity": (
        "backup*", "back-up*", "recovery", "restor*", "continuity", "disaster",
        "resilien*", "availability",
    ),
    "secure_development": (
        "software development", "developer*", "development", "change management",
        "code review*", "bespoke", "custom software", "testing environment*", "change control",
    ),
    "endpoint_devices": (
        "endpoint*", "laptop*", "workstation*", "mobile device*", "removable media",
        "byod", "bring your own device",
    ),
}

TOPIC_ENUM: tuple[str, ...] = (*TOPICS.keys(), CONTEXT_ONLY)

SHORTLIST_SIZE = 6

# Weights: a topic synonym says more than a word the model wrote in its paraphrase, and a
# hit in the requirement itself says more than a hit only in its section heading.
_TOPIC_WEIGHT = 3.0
_CLAIM_WEIGHT = 1.5
_CONTEXT_FACTOR = 0.5
_DECAY = 0.5
# Only the presence of a term counts, not how often it appears, so a long requirement is
# not favoured and needs no length penalty (a penalty pushed down long but exact
# requirements such as ECC 1-2-1). The diminishing weight inside a topic is what stops a
# long requirement from winning by listing many broad synonyms.

_STOPWORDS = frozenset(
    """
    about above after again against also always among another because been before being
    below between both cannot could does doing down during each every from further have
    having here into itself just many more most must never other ours over same should
    some such than that their them then there these they this those through under until
    very were what when where which while whom with would your yours company companies
    organization organisation business still since using used uses want need needs asked
    sure whether maybe think perhaps probably possibly unsure unclear known
    """.split()
)

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9\-]*")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = (
        text.replace("’", "'").replace("‘", "'")
        .replace("“", '"').replace("”", '"')
        .replace("–", "-").replace("—", "-").replace("‑", "-")
    )
    return re.sub(r"\s+", " ", text).strip().lower()


def _term_pattern(term: str) -> re.Pattern[str]:
    term = term.lower()
    if term.endswith("*"):
        return re.compile(r"(?<![a-z0-9])" + re.escape(term[:-1]))
    return re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])")


_TOPIC_PATTERNS: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    topic: tuple((term, _term_pattern(term)) for term in terms) for topic, terms in TOPICS.items()
}


@dataclass(frozen=True)
class RequirementCandidate:
    """One assessable requirement of the selected framework, as plain data."""

    key: str  # RequirementAssessment / RequirementNode id, or any stable id in tests
    ref_id: str
    text: str  # name + description of the requirement itself
    context: str = ""  # names and descriptions of its parent sections
    has_assessable_children: bool = False
    order: int = 0  # position in the framework, used only to break ties
    conditional: bool = False  # the description starts with "If ..." / "Where ..."
    subject: str = ""  # requirement name + description words before its first verb
    stands_alone: bool = False  # a parent whose own text is a requirement (PCI 9.5.1.2)


@dataclass
class _Indexed:
    candidate: RequirementCandidate
    text: str
    context: str


def _own_requirement_text(description: str | None) -> bool:
    """A parent whose description is itself a requirement ("POI device surfaces are
    periodically inspected to detect tampering"), not an introduction to its children
    ("... must include at least the following:")."""
    text = _fold(description or "").strip()
    if len(text) < 40 or text.endswith(":") or "following" in text[-40:]:
        return False
    return True


def build_candidates(nodes: Iterable[dict]) -> list[RequirementCandidate]:
    """Turn framework nodes into candidates.

    Each node is a dict with urn, parent_urn, assessable, ref_id, name and description (the
    shape of RequirementNode rows and of library YAML nodes). Parent sections become the
    context of their children; a node with assessable children is kept but flagged, because
    the children are the specific requirements.
    """
    nodes = list(nodes)
    by_urn = {n.get("urn"): n for n in nodes if n.get("urn")}
    has_assessable_child: set[str] = set()
    for n in nodes:
        parent = n.get("parent_urn")
        if parent and n.get("assessable"):
            has_assessable_child.add(parent)
    # Parents of plain requirements (assessable nodes with no assessable children). A parent is
    # a requirement of its own only at that level: PCI 9.5.1.2 sits beside 9.5.1.1 and 9.5.1.3;
    # section nodes such as 1.1 or 9.5 do not.
    leaf_parents = {n.get("parent_urn") for n in nodes
                    if n.get("assessable") and n.get("urn") not in has_assessable_child and n.get("parent_urn")}

    candidates: list[RequirementCandidate] = []
    for order, n in enumerate(nodes):
        if not n.get("assessable"):
            continue
        context_parts: list[str] = []
        parent = by_urn.get(n.get("parent_urn"))
        seen: set[str] = set()
        while parent is not None and parent.get("urn") not in seen:
            seen.add(parent.get("urn"))
            context_parts.append(" ".join(filter(None, [parent.get("name"), parent.get("description")])))
            parent = by_urn.get(parent.get("parent_urn"))
        candidates.append(
            RequirementCandidate(
                key=str(n.get("key") or n.get("id") or n.get("urn") or n.get("ref_id")),
                ref_id=str(n.get("ref_id") or ""),
                text=" ".join(filter(None, [n.get("name"), n.get("description")])),
                context=" ".join(context_parts),
                has_assessable_children=n.get("urn") in has_assessable_child,
                stands_alone=(n.get("urn") in has_assessable_child and n.get("parent_urn") in leaf_parents
                              and _own_requirement_text(n.get("description"))),
                order=order,
                conditional=is_conditional_requirement(n.get("description") or ""),
                subject=requirement_subject(n.get("name"), n.get("description")),
            )
        )
    return candidates


def _claim_terms(claim: str) -> list[str]:
    words = _WORD_RE.findall(_fold(claim))
    terms: list[str] = []
    for word in words:
        word = word.strip("-")
        if len(word) < 4 or word in _STOPWORDS or word.isdigit():
            continue
        if word not in terms:
            terms.append(word)
    return terms


def _diminishing(weights: list[float]) -> float:
    """Best hit counts fully, the next one half, then a quarter, and so on."""
    return sum(w * (_DECAY ** i) for i, w in enumerate(sorted(weights, reverse=True)))


def shortlist_requirements(
    candidates: list[RequirementCandidate],
    topics: Iterable[str],
    claim: str = "",
    k: int = SHORTLIST_SIZE,
    subject_words: str = "",
) -> list[RequirementCandidate]:
    """Return at most k requirements for one fact, best first, deterministic.

    subject_words (what a verified weakness is about, copied from its sentence by the model):
    requirements on that subject come first, in score order ("cybersecurity policy" -> ECC 1-3-x
    before 1-8-x "Cybersecurity reviews"; Al-Noor 1-3-4 was rank 17, 2026-12-01).

    Parent requirements whose assessable children exist are skipped in favour of the
    children. A fact labelled only context_only gets an empty list.
    """
    topic_list = [t for t in dict.fromkeys(topics) if t in TOPICS]
    if not topic_list:
        return []

    indexed = [
        _Indexed(c, _fold(c.text), _fold(c.context))
        for c in candidates
        if not c.has_assessable_children or c.stands_alone
    ]
    if not indexed:
        return []
    total = len(indexed)

    # One group per topic, and one group per word of the model's paraphrase. Inside a topic
    # group the hits are summed with diminishing weight, so a long requirement that happens
    # to contain many broad synonyms ("approved", "management", "scope") does not beat a
    # requirement that matches the specific words of the fact.
    groups: list[list[tuple[re.Pattern[str], float]]] = []
    for topic in topic_list:
        groups.append([(pattern, _TOPIC_WEIGHT) for _term, pattern in _TOPIC_PATTERNS[topic]])
    for word in _claim_terms(claim):
        groups.append([(_term_pattern(word), _CLAIM_WEIGHT)])

    # Inverse document frequency over this framework only: a word found in every
    # requirement ("cybersecurity" in ECC) carries almost no weight.
    weighted: list[list[tuple[re.Pattern[str], float]]] = []
    for group in groups:
        kept: list[tuple[re.Pattern[str], float]] = []
        for pattern, weight in group:
            df = sum(1 for i in indexed if pattern.search(i.text) or pattern.search(i.context))
            if df == 0:
                continue
            idf = math.log(1.0 + (total - df + 0.5) / (df + 0.5))
            kept.append((pattern, weight * idf))
        if kept:
            weighted.append(kept)

    scored: list[tuple[float, int, RequirementCandidate]] = []
    for item in indexed:
        own = 0.0
        ctx = 0.0
        for group in weighted:
            own_hits: list[float] = []
            ctx_hits: list[float] = []
            for pattern, weight in group:
                if pattern.search(item.text):
                    own_hits.append(weight)
                elif pattern.search(item.context):
                    ctx_hits.append(weight * _CONTEXT_FACTOR)
            own += _diminishing(own_hits)
            ctx += _diminishing(ctx_hits)
        if own <= 0 and ctx <= 0:
            continue
        scored.append((own + ctx, item.candidate.order, item.candidate))

    scored.sort(key=lambda row: (-row[0], row[1]))
    ranked = [row[2] for row in scored]
    if subject_words:
        own = [c for c in ranked if subject_matches(subject_words, c.subject)]
        own_keys = {c.key for c in own}
        ranked = own + [c for c in ranked if c.key not in own_keys]
    return ranked[:k]


# Conditional requirements: "If passwords are used as the only factor..." cannot be
# judged non-compliant unless the condition itself is stated, so these become a
# Potential gap. The condition is not always first: PCI writes "Additional requirement
# for service providers only: If passwords ...".
_CONDITIONAL_OPENING = re.compile(r"(?:^|[.:;]\s*)\W*(if|where|when|in case)\b", re.IGNORECASE)
_CONDITIONAL_OPENING_CHARS = 250
_CONDITIONAL_ANYWHERE = re.compile(
    r"\b(where applicable|if applicable|when applicable|where relevant|if used|where used"
    r"|service providers? only|for service providers)\b",
    re.IGNORECASE,
)


def is_conditional_requirement(text: str) -> bool:
    folded = _fold(text)
    return bool(
        _CONDITIONAL_OPENING.search(folded[:_CONDITIONAL_OPENING_CHARS])
        or _CONDITIONAL_ANYWHERE.search(folded)
    )


# Uncertainty in the objective: a fact from such a sentence can never become a
# Non-compliant or Partially compliant result.
_UNCERTAIN = re.compile(
    r"(\bnot sure\b|\bunsure\b|\bnot certain\b|\buncertain\b|\bi think\b|\bi guess\b"
    r"|\bwe think\b|\bmaybe\b|\bmay be\b|\bperhaps\b|\bprobably\b|\bpossibly\b|\bmight\b"
    r"|\bdon'?t know\b|\bdo not know\b|\bno idea\b|\bunclear\b|\bnot clear\b|\bnot known\b"
    r"|\bunknown\b|\bnot confirmed\b|\bto be confirmed\b"
    r"|لست متأكد|مش متأكد|مو متأكد|مش متاكد|لست متاكد|ما بعرف|ما نعرف|لا أعرف|لا اعرف"
    r"|لا نعرف|يمكن|ربما|أظن|اظن|نظن|على ما أعتقد|على ما اعتقد|غير متأكد|غير متاكد|غير واضح)",
    re.IGNORECASE,
)


def is_uncertain(text: str) -> bool:
    return bool(_UNCERTAIN.search(_fold(text)))


# A stated deficiency: an explicit result (Non-compliant / Partially compliant) needs the
# quoted words themselves to say that something is missing, never done, shared or stale.
# "Customers pay by card on our website" states no deficiency, so nothing can be explicit.
# Contractions count, with or without the apostrophe, as people type them ("don't",
# "dont"). English only for now; Arabic objectives fall back to To be confirmed.
_DEFICIENCY = re.compile(
    r"(?<![a-z0-9])(?:"
    r"not|no|never|without|nobody|nothing|none|neither|nor|no one|no longer"
    r"|lack|lacks|lacking|lacked|missing|absent|unable|cannot|only one"
    r"|still|same|shared|share|shares|sharing"
    r"|full\s+card\s+numbers?|plain\s*text|clear\s*text|unencrypted|unmasked"
    r"|dont|doesnt|didnt|havent|hasnt|hadnt|isnt|arent|wasnt|werent|cant|wont|wouldnt"
    r"|shouldnt|couldnt|mustnt|neednt"
    r")(?![a-z0-9])"
    r"|[a-z]n't(?![a-z0-9])"
)


def states_deficiency(text: str) -> bool:
    return bool(_DEFICIENCY.search(_fold(text)))


# What a fact is, as the model reads it (extract v2). The model decides whether a sentence
# states a weakness, also one without a negative word ("The IT department of 6 people also
# handles cybersecurity"); the code only checks the words it copied (pre_assessment_service).
FACT_ROLES = ("weakness", "control_in_place", "context", "uncertain")
WEAKNESS_TYPES = ("absent", "not_maintained", "shared", "combined_roles", "insecure_location", "insufficient")

# Who wants compliance is background, not a fact about the organization's security: "The
# Ministry requires us to comply with ECC before the next academic year" (Al-Noor,
# 2026-12-01: it gave noise results).
_COMPLIANCE_GOAL = re.compile(r"(?<![a-z0-9])(?:comply|complying|compliance|compliant|certif[a-z]*|accredit[a-z]*)(?![a-z0-9])")
_EXTERNAL_PARTY = re.compile(
    r"(?<![a-z0-9])(?:ministry|ministries|regulators?|regulatory|authority|authorities|government|central bank"
    r"|banks?|auditors?|customers?|clients?|partners?|board|investors?|insurers?|nca|sama)(?![a-z0-9])"
)
_DEMAND = re.compile(
    r"(?<![a-z0-9])(?:requires?|required|requiring|asks?|asked|demands?|demanded|mandates?|mandated"
    r"|expects?|expected|wants?|wanted|obliges?|obliged)(?![a-z0-9])"
)


# An obligation or a plan is not a weakness stated as a fact: "A new internal data protection
# policy was approved and must be implemented within 2 months" (ISO CITY, 2026-12-01: the model
# copied "must be implemented within 2 months" as the weakness, A.5.1 became Partially).
_OBLIGATION_OR_PLAN = re.compile(
    # "plan" only as a verb: "no business continuity plan" is a weakness, not a plan
    # (2026-12-02: the bare noun turned Al-Noor 3-1-1 from 3/3 to 0/3).
    r"(?<![a-z0-9])(?:must|shall|should|will|(?:plan|plans|planned|planning|scheduled|intends?|intended)\s+to"
    r"|going to|needs? to|has to|have to|is to be|are to be)(?![a-z0-9])"
)


def states_obligation_or_plan(text: str) -> bool:
    return bool(_OBLIGATION_OR_PLAN.search(_fold(text)))


def is_external_demand(text: str) -> bool:
    """A sentence that only says that someone wants compliance. A sentence that also states a
    weakness ("the bank asked us because we still share one password") is not one."""
    folded = _fold(text)
    if states_deficiency(folded) or not _COMPLIANCE_GOAL.search(folded):
        return False
    return bool(_EXTERNAL_PARTY.search(folded) or _DEMAND.search(folded))


def deficiency_cue_position(text: str) -> int | None:
    """Where the first weakness word stands in the (folded) text, or None."""
    match = _DEFICIENCY.search(_fold(text))
    return match.start() if match else None


# "Exists but not maintained": "an IT policy from 2019 that has never been reviewed",
# "backups ... have never been tested", "the Wi-Fi password has not been changed". The thing
# exists, so a clause asking to establish or implement it is not contradicted; only a clause
# about reviewing, updating or testing it is, and then only in part.
_MAINTENANCE_GAP = re.compile(
    r"\b(?:never|not)\s+(?:been\s+|yet\s+)?(?:reviewed|updated|changed|tested|maintained|revised|rotated"
    r"|audited|checked|renewed|patched)\b|\bno\s+longer\s+(?:reviewed|updated|maintained)\b"
)
_ABSENCE = re.compile(
    r"\b(?:do|does|did)\s+not\s+have\b|\b(?:dont|don't|doesnt|doesn't|didnt|didn't)\s+have\b"
    r"|\bwithout\b|\black(?:s|ing)?\b|\bno\s+(?!longer\b)[a-z]"
)
_MAINTENANCE_CLAUSE = re.compile(
    r"\b(?:review|updat|maintain|test|regular|periodic|interval|rotat|chang|revis|audit|monitor|renew)[a-z]*\b"
)


def states_maintenance_gap(quote: str) -> bool:
    text = _fold(quote)
    return bool(_MAINTENANCE_GAP.search(text)) and not _ABSENCE.search(text)


def is_maintenance_clause(clause: str) -> bool:
    return bool(_MAINTENANCE_CLAUSE.search(_fold(clause)))


# Total absence: "staff have never received security awareness training", "we have no
# separate cybersecurity team", "we do not have a written policy". The thing does not exist at
# all, so a clause it breaks is broken entirely: Non-compliant, never Partially. Not a
# maintenance gap ("never been tested" says the thing exists).
_NEVER_DONE = re.compile(
    r"\bnever\s+(?:had|received|done|did|conducted|performed|held|provided|given|attended|run|carried\s+out"
    r"|implemented|established|defined|documented|created|trained|completed)\b"
)


def states_absence(quote: str) -> bool:
    text = _fold(quote)
    if states_maintenance_gap(text):
        return False
    return bool(_NEVER_DONE.search(text) or _ABSENCE.search(text))


def states_nonexistence(quote: str) -> bool:
    """The thing itself does not exist ("There is no business continuity plan", "we do not
    have a documented strategy"), not only an activity never done ("employees have never
    received any training" says nothing about whether a programme was developed and approved;
    Najd 1-10-1, 2026-12-01)."""
    text = _fold(quote)
    return bool(_ABSENCE.search(text)) and not states_maintenance_gap(text)


# A weakness of place: "backups ... copied every night to a NAS in the same office". What it
# contradicts is availability after an incident or a site loss, not "backed up regularly".
_LOCATION_GAP = re.compile(
    r"\bsame\s+(?:office|room|server\s+room|building|site|location|premises|rack|floor)\b"
    r"|\bon[- ]site\s+only\b|\bnot\s+off[- ]?site\b"
)
_LOCATION_CLAUSE = re.compile(
    r"\b(?:availab|disaster|recover|off[- ]?site|separate\s+(?:location|site)|remote\s+(?:site|location)"
    r"|geograph|another\s+(?:site|location)|incident)"
)


# The clause an explicit result cites must be the kind of clause the weakness breaks (user rule,
# 2026-12-02, after 10 wrong explicit results in 3 runs: A.5.1 "defining scope, setting goals",
# 5.2 "outlining commitments", A.8.13 "regularly and securely" for backups never tested, 1-3-4
# "Changes and reviews must be approved and documented", A.5.15 "access control mechanisms"
# for leavers). Verb forms only: "reviews" as a noun is not a review clause.
def _forms(*words: str) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(w) for w in words) + r")(?![a-z0-9])")


CLAUSE_WORDS_BY_TYPE: dict[str, re.Pattern[str]] = {
    # An activity never done also breaks the clause that asks for it to be done ("The program must
    # be conducted periodically" for "never received any awareness training").
    # Not "defining": ISO A.5.1 "Measures include defining scope, setting goals" is about what a policy
    # contains, not about establishing it (replay 2026-12-02: it let 2 wrong clauses through). The
    # judge is told which words to copy instead (pre_assessment_llm.clause_hint).
    "absent": _forms("define", "defined", "establish", "established", "establishes", "document", "documented",
                     "implement", "implemented", "implements", "develop", "developed", "develops",
                     "conduct", "conducted", "conducting", "perform", "performed", "provide", "provided"),
    # "User authentication based on username and password": each user has his own login.
    "shared": _forms("unique", "uniquely", "individual", "individually", "identity", "identities", "assigned",
                     "username", "usernames"),
    "combined_roles": _forms("independent", "independence", "separate", "separated", "separation", "segregation",
                             "segregated", "conflict", "conflicting", "conflicts", "dedicated"),
}
# Not maintained: the clause must ask for the same action the weakness says is not done.
_MAINTENANCE_ACTIONS = (
    (_forms("updated", "update", "reviewed", "review", "revised", "revise"),
     _forms("review", "reviewed", "update", "updated", "revise", "revised", "maintain", "maintains", "maintained")),
    (_forms("tested", "test", "testing", "verified", "restored"),
     _forms("test", "tested", "tests", "testing", "verified", "verify", "verification", "restore", "restored", "restoration")),
    (_forms("changed", "change", "rotated", "rotate", "renewed"),
     _forms("change", "changed", "rotate", "rotated", "rotation", "renew", "renewed", "update", "updated", "updates")),
    (_forms("patched", "patch", "patching"), _forms("patch", "patched", "patching", "update", "updated", "updates")),
)
_MAINTENANCE_ANY = _forms("review", "reviewed", "update", "updated", "periodic", "periodically", "regularly")
_PERIODICITY = _forms("periodic", "periodically", "regular", "regularly")
# Accounts of people who left: only a removal / revocation clause is broken.
_LEAVERS = re.compile(
    r"\b(?:left\s+the\s+(?:company|firm|organi[sz]ation|university|school)|who\s+left|former\s+(?:employees?|staff|drivers?)"
    r"|leavers?|ex-employees?|departed|departure|resigned|terminated|termination)\b"
)
def states_leaver_gap(quote: str) -> bool:
    return bool(_LEAVERS.search(_fold(quote)))


_LEAVER_CLAUSE = re.compile(r"\b(?:remov\w*|revok\w*|revocation|terminat\w*|disabl\w*|deactivat\w*|de-?provision\w*|offboard\w*)")


_BACKUP_FORMS = re.compile(r"\bback(?:ed|ing)?[\s-]?ups?\b|\bbackups?\b")


# Logs that nobody reviews (Nawras, 2026-12-02: "Application logs are collected, but nobody reviews
# them"). The logs exist; what is never done is looking at them, so only a clause that asks for
# monitoring, analysis or review is broken (ISO A.8.15 "to support monitoring", A.8.16 "ongoing
# monitoring"), and entirely: the activity itself never happens.
_LOGS = re.compile(r"\b(?:logs?|logging|logged|audit\s+trails?)\b")
_NOBODY_REVIEWS = re.compile(
    r"\b(?:nobody|no\s+one|no-one|never|not)\b(?:\s+\w+){0,3}?\s+(?:review|monitor|analy[sz]|check|look\s+at|read)\w*"
)
_LOG_REVIEW_CLAUSE = re.compile(r"\b(?:monitor\w*|analy[sz]\w*|review\w*)")


def states_log_review_gap(quote: str) -> bool:
    text = _fold(quote)
    return bool(_LOGS.search(text) and _NOBODY_REVIEWS.search(text))


_AGREEMENT_FORMS = re.compile(r"\b(?:contracts?|contractual|agreements?)\b")


def _distinctive(text: str) -> set[str]:
    text = _BACKUP_FORMS.sub("backup", _fold(text))  # "backed up" names the same thing as "Backups"
    # "explicit contract clauses" names the same thing as "no signed security agreement" (Nawras A.5.20).
    text = _AGREEMENT_FORMS.sub("agreement", text)
    return {w[:5] for w in _WORD_RE.findall(text)
            if len(w) >= 5 and w not in _GENERIC_SUBJECT_WORDS and w not in _STOPWORDS}


def clause_fits_weakness(clause: str, *, weakness_type: str, weakness_words: str, subject_words: str,
                         quote: str) -> bool:
    """Whether the cited clause is the kind of clause this weakness breaks. Unknown or other
    types (insecure_location: Partially at most anyway; insufficient) keep the other rules."""
    text = _fold(clause)
    if _LEAVERS.search(_fold(quote)):
        return bool(_LEAVER_CLAUSE.search(text))
    if states_log_review_gap(quote):
        return bool(_LOG_REVIEW_CLAUSE.search(text))
    if not weakness_type:
        return True
    if weakness_type == "not_maintained":
        said = _fold(weakness_words or quote)
        actions = [clause_forms for weakness_forms, clause_forms in _MAINTENANCE_ACTIONS if weakness_forms.search(said)]
        if actions and any(p.search(text) for p in actions):
            return True
        # Or a periodicity clause about the same thing ("critical information is backed up regularly"
        # for "Backups ... never been tested"); "regularly and securely" alone names nothing.
        named = f"{weakness_words} {subject_words} {quote}"
        if _PERIODICITY.search(text) and _distinctive(clause) & _distinctive(named):
            return True
        return not actions and bool(_MAINTENANCE_ANY.search(text)) and bool(_distinctive(clause) & _distinctive(named))
    pattern = CLAUSE_WORDS_BY_TYPE.get(weakness_type)
    if pattern is None:
        return True
    # Or the clause names the same thing as the weakness ("receive ... awareness training" for
    # "never received security awareness training", "penetration tests" for "never had a
    # penetration test", "passwords" for "shares one ... password").
    named = f"{weakness_words} {subject_words}".strip() or quote  # no verified words: the quote itself
    return bool(pattern.search(text) or _distinctive(clause) & _distinctive(named))


_FRAGMENT_SPLIT = re.compile(r"(?<=[.;:])\s+|,\s+")


def fitting_clause(requirement_text: str, *, weakness_type: str, weakness_words: str, subject_words: str,
                   quote: str) -> str | None:
    """The requirement's own words that ask for what this weakness says is missing, when the judge
    said the requirement is not met but copied other words of it (Nawras / Zaytouna A.5.1: the judge
    always copied "defining scope, setting goals", never "establishes and maintains information
    security policies"). Only a fragment of the requirement (sentence or comma part) that is the
    right kind of clause and names what the weakness is about; None when there is no such fragment
    or more than one. Every other check still runs on the fragment."""
    if not subject_words or not weakness_type:
        return None
    named = _distinctive(f"{subject_words} {weakness_words}")
    found = []
    kind_words = CLAUSE_WORDS_BY_TYPE.get(weakness_type)
    for fragment in _FRAGMENT_SPLIT.split(requirement_text or ""):
        fragment = fragment.strip().rstrip(".;:")
        # The candidate text is "<name> <description>": start at the description ("Policy Establish
        # an information security policy ..." -> "Establish an information security policy ...").
        start = fragment.find("This control ")
        if start > 0:
            fragment = fragment[start:]
        elif kind_words is not None:
            match = kind_words.search(fragment.lower())
            if match and 0 < match.start() and len(fragment[:match.start()].split()) <= 8 \
                    and fragment[match.start()].isupper():
                fragment = fragment[match.start():]
        if len(fragment) < 12:
            continue
        if not (_distinctive(fragment) & named):
            continue
        if clause_fits_weakness(fragment, weakness_type=weakness_type, weakness_words=weakness_words,
                                subject_words=subject_words, quote=quote) and (
                weakness_type == "not_maintained" or (kind_words is not None and kind_words.search(_fold(fragment)))):
            found.append(fragment)
    return found[0] if len(found) == 1 else None


def states_location_gap(quote: str) -> bool:
    return bool(_LOCATION_GAP.search(_fold(quote)))


_SHARED_QUOTE = re.compile(r"\b(?:share|shares|shared|sharing)\b|\bsame\s+(?:password|account|login|credentials?)\b")


def weakness_type_from_quote(quote: str) -> str:
    """The kind of weakness by the cue words alone, for a fact whose model type was not verified
    (Zaytouna run 1, 2026-12-01: the weakness words were not copied exactly, so A.8.13
    "regularly and securely" passed for "backups ... have never been tested")."""
    if states_maintenance_gap(quote):
        return "not_maintained"
    if states_location_gap(quote):
        return "insecure_location"
    if _SHARED_QUOTE.search(_fold(quote)):
        return "shared"
    if states_absence(quote):
        return "absent"
    return ""


def location_clause_mismatch(quote: str, clause: str) -> bool:
    """True when the quote states a weakness of place and the cited clause is not about
    availability, recovery or a separate site."""
    return bool(_LOCATION_GAP.search(_fold(quote))) and not _LOCATION_CLAUSE.search(_fold(clause))


def topics_for_text(text: str, limit: int = 2) -> tuple[str, ...]:
    """Topics found by the code alone (term matches), most matches first; used for a stated
    weakness that no model fact covered."""
    folded = _fold(text)
    counts = []
    for order, (topic, patterns) in enumerate(_TOPIC_PATTERNS.items()):
        hits = sum(1 for _term, pattern in patterns if pattern.search(folded))
        if hits:
            counts.append((-hits, order, topic))
    return tuple(topic for _h, _o, topic in sorted(counts)[:limit])


# Subject anchor. A finding must be about what the quote is about, and must cite the clause
# the quote actually contradicts. Each concept below has the words that bring it into a
# requirement's subject or a cited clause, and the words that show it in the user's quote.
# Every concept found in the requirement's subject or in the cited clause must show in the
# quote; otherwise the result is To be confirmed. Measured examples it stops:
#   PCI 8.6.3 "Passwords for any application and system accounts" vs "the same admin password";
#   ECC 1-2-3 "A cybersecurity steering committee" vs "no separate cybersecurity team";
#   ECC 2-2-3 clause "Multi-factor authentication for remote access" vs "one shared VPN account".
# English only for now: an Arabic quote shows none of these words, so such results fall back
# to To be confirmed.
ANCHOR_CONCEPTS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "committee": (("committee*", "steering", "board"), ("committee*", "steering", "board")),
    "system_accounts": (
        ("application and system account*", "system and application account*", "system account*",
         "application account*", "service account*", "accounts used by systems"),
        ("system account*", "application account*", "service account*", "api account*",
         "technical account*", "integration account*"),
    ),
    "mfa": (
        ("multi-factor", "multi factor", "mfa", "two-factor", "2fa", "one-time password*"),
        ("multi-factor", "multi factor", "mfa", "two-factor", "2fa", "otp", "one-time"),
    ),
    "passwords": (
        ("password*", "passphrase*", "username*"),
        ("password*", "passphrase*", "credential*", "username*", "login*", "log in", "account*"),
    ),
    "remote_access": (("remote*",), ("remote*", "vpn", "from home", "from outside", "rdp", "teamviewer", "anydesk")),
    "wireless": (("wireless", "wi-fi", "wifi"), ("wireless", "wi-fi", "wifi")),
    "third_party": (
        ("third-part*", "third part*", "service provider*", "tpsp*", "supplier*", "vendor*", "outsourc*",
         "managed service*"),
        ("third-part*", "third part*", "provider*", "supplier*", "vendor*", "outsourc*", "hosting",
         "contractor*", "partner*", "managed service*", "cloud"),
    ),
    "threats": (("threat*",), ("threat*", "phishing", "attack*", "malware", "ransomware", "scam*")),
    "roles": (
        ("roles and responsibilities", "organizational structure", "organisational structure", "roles"),
        ("role", "roles", "responsibilities", "org chart", "organizational structure",
         "organisational structure", "job description*", "raci"),
    ),
    "strategy": (("strategy", "strategies"), ("strategy", "strategies")),
    "roadmap": (("roadmap*",), ("roadmap*",)),
    "documentation": (
        ("document*", "developed and approved", "approved"),
        ("document*", "written", "approved", "approval", "polic*", "procedure*"),
    ),
    "periodicity": (
        ("periodic*", "regular*", "at least once", "every", "annual*", "frequency", "interval*"),
        ("never", "periodic*", "regular*", "every", "once", "annual*", "yearly", "monthly", "weekly",
         "daily", "since", "no longer", "frequen*", "times a"),
    ),
    "awareness_training": (("awareness", "training"), ("awareness", "training", "trained", "train")),
    "security_function": (
        ("cybersecurity function", "security function", "dedicated", "division", "department", "independent"),
        ("team", "department", "function", "unit", "division", "separate", "dedicated", "independent",
         "manager", "person", "staff"),
    ),
    "backup_recovery": (
        ("backup*", "back-up*", "recovery", "restor*"),
        ("backup*", "back-up*", "back up", "recover*", "restor*"),
    ),
    "scope_coverage": (("scope and coverage", "coverage"), ("scope", "coverage", "all systems", "not all", "only some", "critical")),
    "logging": (("log", "logs", "logging", "audit trail*", "event log*"), ("log", "logs", "logging", "audit trail*", "monitor*")),
    "encryption": (
        ("encrypt*", "cryptograph*", "unreadable", "hash*", "tokeniz*", "truncat*"),
        ("encrypt*", "plain text", "plaintext", "clear text", "cleartext", "hash*", "unreadable", "mask*", "tokeniz*"),
    ),
    "physical": (
        # Not "facilities": ECC writes "information processing facilities" for systems.
        ("physical*", "visitor*", "premises", "secure area*"),
        ("physical*", "visitor*", "room", "building", "premises", "office", "door*", "lock*", "cctv", "guard*"),
    ),
    "payment_terminals": (
        ("poi", "point of interaction", "card-reading device*", "payment terminal*"),
        ("card machine*", "terminal*", "pos", "poi", "card reader*", "payment device*"),
    ),
    "web_application": (
        ("web application*", "public-facing", "payment page*", "script*"),
        ("website*", "web site*", "web app*", "online store", "e-commerce", "payment page*", "portal*", "online shop*"),
    ),
    "privileged": (("privileged", "administrator*"), ("admin*", "privileged", "root", "superuser*")),
    "vulnerabilities": (
        ("vulnerabilit*", "patch*", "penetration test*"),
        ("vulnerab*", "patch*", "update*", "pentest*", "penetration", "scan", "scans", "scanning", "scanned", "outdated", "unsupported"),
    ),
    "incidents": (("incident*", "breach*"), ("incident*", "breach*", "attack*", "hack*", "compromise*")),
    "mobile_media": (
        ("mobile device*", "byod", "laptop*", "storage media", "removable media"),
        ("mobile*", "phone*", "laptop*", "byod", "usb", "tablet*", "personal device*", "media"),
    ),
    "email": (("e-mail", "email"), ("email", "e-mail", "mail", "phishing")),
    # Audits and reviews are their own subject: "no separate cybersecurity team" says nothing
    # about independent audits (ECC 1-8-2), and "never received any training" says nothing
    # about reviewing the awareness programme (ECC 1-10-5).
    "audit_review": (
        ("audit*", "review*", "assess*"),
        ("audit*", "review*", "assess*", "check*", "inspect*", "evaluat*"),
    ),
    # Project management is its own subject: "we have never done a risk assessment" says
    # nothing about security inside projects (ISO A.5.8 "Measures include risk assessments").
    "project_management": (("project*",), ("project*",)),
    # Browsing and Internet use (ECC 2-5-3 "Secure browsing and Internet connectivity") are
    # their own subject: "one shared VPN account" says nothing about them.
    "browsing_internet": (
        ("brows*", "internet connectivity", "internet access", "web filter*", "websites"),
        ("brows*", "internet", "website*", "web filter*", "download*", "online"),
    ),
    # Need-to-know (ISO A.8.3) is about restricting sensitive information; a team sharing
    # one mailbox does not say who may see what.
    "need_to_know": (
        ("need-to-know", "need to know", "sensitive information"),
        ("need-to-know", "need to know", "sensitive", "confidential", "restricted", "restrict*", "everyone",
         "all staff", "all employees", "unauthori*"),
    ),
    # Secure development (ISO A.8.25-A.8.29): "the portal has never had a penetration test" is
    # not about development or acceptance testing.
    "secure_development": (
        ("development", "acceptance", "application security requirement*", "secure coding", "software development"),
        ("develop*", "coding", "code", "acceptance", "release*", "build*", "design*"),
    ),
    # Contracts and agreements (ECC 4-1-2 "Non-disclosure clauses ...", PCI 12.8.2 "written
    # agreements") are their own subject: "the vendor connects using one shared VPN account"
    # says nothing about a contract.
    "contracts": (
        ("contract*", "agreement*", "non-disclosure", "service level", "sla"),
        ("contract*", "agreement*", "nda", "non-disclosure", "sla", "service level", "terms", "signed"),
    ),
    # Access rights are their own subject: "an IT policy that has never been reviewed" says
    # nothing about reviewing access rights (ISO A.5.18), drivers' active accounts do.
    "access_rights": (
        ("access right*",),
        ("access", "account*", "permission*", "rights", "user*", "login*", "privilege*"),
    ),
    # Individual identity (ISO A.5.16, A.8.5): "shares one mailbox and one password" is about
    # it; "the Wi-Fi password has not been changed since 2021" is not.
    "identity": (
        ("identit*",),
        ("identit*", "account*", "user*", "username*", "login*", "log in", "mailbox*", "share", "shares",
         "shared", "sharing", "individual*", "person*", "people"),
    ),
    "firewall_network": (
        ("network security control*", "firewall*", "segmentation"),
        ("firewall*", "network*", "router*", "segment*", "vlan*"),
    ),
}

# Checked in the requirement's subject only: inside a clause these words are usually
# context ("quick recovery of data and systems after cybersecurity incidents").
SUBJECT_ONLY_CONCEPTS = frozenset({"incidents"})

_ANCHOR_PATTERNS = {
    concept: (tuple(_term_pattern(t) for t in triggers), tuple(_term_pattern(t) for t in evidence))
    for concept, (triggers, evidence) in ANCHOR_CONCEPTS.items()
}

# The subject of a requirement is what comes before its first verb: "Passwords/passphrases
# for any application and system accounts | are protected ...".
_FIRST_VERB = re.compile(
    r"\b(must|shall|should|is|are|has|have|will|can|needs to|need to|ensures?|establish(?:es)?|implements?)\b",
    re.IGNORECASE,
)
_SUBJECT_MAX_WORDS = 25


def requirement_subject(name: str | None, description: str | None) -> str:
    text = _fold(description or "")
    # ISO texts read "This control protects/deploys/ensures ... Measures include encryption".
    # Whatever the verb, the subject is the control's name: without this, an unknown verb
    # let "encryption" into A.5.17's subject and every password finding fell to To be
    # confirmed.
    if text.startswith("this control ") and name:
        return _fold(name)
    # For "If passwords are used as the only factor ..." this keeps "if passwords", which
    # still names what the requirement is about.
    match = _FIRST_VERB.search(text)
    subject = text[: match.start()] if match else text
    subject = " ".join(subject.split()[:_SUBJECT_MAX_WORDS])
    return " ".join(filter(None, [_fold(name or ""), subject]))


# What a verified weakness is about (its subject_words) against a requirement's subject.
# Words found in most requirements of a framework say nothing about the subject.
_GENERIC_SUBJECT_WORDS = frozenset(
    """cybersecurity cyber security information organization organisation organizations company
    companies the our all their its this that with for and of in on management manager managers
    requirement requirements""".split()
)


# Words that name the same subject in other forms (Nawras, 2026-12-02): "Application logs" is the
# subject of ISO A.8.15 "Logging"; a "third-party call center" that of A.5.19 "Information security
# in supplier relationships" and A.5.20 "... supplier agreements" (A.5.19 was rank 8).
_SUBJECT_SAME = {
    **dict.fromkeys(("log", "logs", "logged", "logging"), "loggi"),
    **dict.fromkeys(("third-party", "third-parties", "vendor", "vendors", "supplier", "suppliers", "provider",
                     "providers", "outsourced", "outsourcing", "contractor", "contractors"), "suppl"),
}


def _subject_stems(text: str) -> set[str]:
    return {_SUBJECT_SAME.get(w, w[:5]) for w in _WORD_RE.findall(_fold(text))
            if (len(w) >= 4 or w in _SUBJECT_SAME) and w not in _GENERIC_SUBJECT_WORDS and w not in _STOPWORDS}


def subject_matches(subject_words: str, requirement_subject: str) -> bool:
    """True when a distinctive word of what the weakness is about ("business continuity plan",
    "cybersecurity policy") names the requirement's subject too ("Cybersecurity requirements for
    business continuity management", "The cybersecurity policies and procedures")."""
    return bool(_subject_stems(subject_words) & _subject_stems(requirement_subject))


# A weakness of a known type, on the requirement's own subject, shows some anchors itself:
# a plan that does not exist is not defined, documented or approved either (ECC 3-1-1); a
# policy "never updated since 2020" was not reviewed periodically (ECC 1-3-4).
IMPLIED_BY_TYPE: dict[str, frozenset[str]] = {
    "absent": frozenset({"documentation"}),
    "not_maintained": frozenset({"audit_review", "periodicity"}),
}

# Words added to the retrieval of a verified weakness, so the requirement about that kind of
# gap comes up ("never been updated" -> "reviewed periodically").
TYPE_RETRIEVAL_TERMS: dict[str, str] = {
    "absent": "defined documented established",
    "not_maintained": "reviewed periodically updated",
    "shared": "unique individual",
    "combined_roles": "dedicated independent",
    "insecure_location": "separate location",
    "insufficient": "",
}


def missing_anchors(subject: str, clause: str, quote: str) -> list[str]:
    """Concepts named in the requirement's subject or in the cited clause that the quote
    does not show. An empty list means the finding stays about what the quote says."""
    subject, clause, quote = _fold(subject), _fold(clause), _fold(quote)
    missing = []
    for concept, (triggers, evidence) in _ANCHOR_PATTERNS.items():
        in_clause = concept not in SUBJECT_ONLY_CONCEPTS and any(p.search(clause) for p in triggers)
        named = in_clause or any(p.search(subject) for p in triggers)
        if named and not any(p.search(quote) for p in evidence):
            missing.append(concept)
    return missing
