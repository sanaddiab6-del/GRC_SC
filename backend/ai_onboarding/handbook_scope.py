"""Handbook steps 3, 4 and 5 (stage S2): organization profile, regulatory applicability register, scope.

Everything here runs only under a case whose mandate is in force (rule R1) and takes its inputs from the
approved case: organization, framework + edition, assessment type and objective are never asked again.

Step 3, organization profile (HB p.4): known facts (the cited statements of the stored "Understand the
organization" run, whole organization), the business process overview (code, from the platform's assets:
process -> information / system -> owner role) and the initial context requests, plus the person's own
assumptions, each kept separate. The person (case owner) confirms it.

Step 4, regulatory applicability register (HB p.4-5): the selected official framework edition, snapshotted by
code (library version, publication date, assessable requirement count and a SHA-256 of the requirement nodes),
with the person's rationale, owner and questions. The AI may propose OTHER obligations "for review only"
(Plan p.10); a person decides each one. The person confirms the register.

Step 5, scope (HB p.5): organization, locations, departments, processes, systems, information, third parties,
evidence period, reference date (rule R3), limitations and exclusions kept separate, rationale. Code proposes
the lists from the platform records; the person edits. Approval (HB p.5 "Management approval of a scope"): the
sponsor who accepted the mandate approves it through the same native ValidationFlow. Until a RACI exists
(step 6, S3) the sponsor is the only management authority recorded on the case. HB Table 6 makes the CISO
accountable for "Assessment scope"; from S3 the RACI decides who approves a scope revision.

Assessment criteria (rule R4): the discovery thresholds are editable defaults; the case owner confirms them;
the case records the values, who confirmed them and when. A later edit is a new confirmation.

Stored results (S2 fix A): the Understand and Discover results are stored in the case (server side) and shown
from there; a result of another case or of the old browser checkpoint is never restored into a case.

Mandate boundaries vs sources (S2 fix C): every file and record category the assessment would read is listed
and compared (by words, from names and labels only, no file content) with the mandate's "Out of bounds" text.
A match is FLAGGED for a person: until that person decides ("read" or "do not read"), the item is held (not
read). Code never decides it.
"""
from __future__ import annotations

import json
import re
from datetime import date

from django.db import transaction
from django.utils import timezone

from . import handbook_case as hc
from .models import Engagement, EngagementExecution

PROFILE_STAGE = "hb03_profile"
REGISTER_STAGE = "hb04_frameworks"
SCOPE_STAGE = hc.FLOW_KINDS["scope"]
CRITERIA_STAGE = "hb05_criteria"
MAX_LIST = 60
MAX_ITEM = 300
MAX_EVIDENCE_YEARS_DAYS = 3 * 366
CATEGORIES = (("assets", "Assets (platform records)"), ("suppliers", "Third parties / suppliers (platform records)"),
              ("teams", "Teams (platform records)"), ("departments", "Departments (platform perimeters)"))
SCOPE_LISTS = ("locations", "departments", "processes", "systems", "information", "third_parties")
DECISIONS = ("applicable", "not_applicable", "needs_review")


def _now() -> str:
    return timezone.now().isoformat()


def _digest(value) -> str:
    return hc.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str))


def _locked(user, case_id):
    """(case, hb) with the row locked; call inside transaction.atomic()."""
    case = hc._owned_case(user, case_id)
    case = Engagement.objects.select_for_update().get(pk=case.pk)
    return case, hc._hb(case)


def _require_mandate(case) -> None:
    state = hc.mandate_state(case)
    if not state["in_force"]:
        raise hc.CaseError("The mandate is not in force: " + state["reason"], http_status=403, code="mandate_required")


def _clean_list(values, name: str, *, minimum: int = 0) -> list[str]:
    if values is None:
        values = []
    if not isinstance(values, list) or len(values) > MAX_LIST:
        raise hc.CaseError(f"{name}: a list of at most {MAX_LIST} lines.", code=name)
    out = []
    for raw in values:
        text = " ".join(str(raw or "").split())[:MAX_ITEM]
        if not text:
            continue
        marker = hc.contains_marker(text)
        if marker:
            raise hc.CaseError(f"{name}: remove the check note \"{marker}\" (it is a review note).", code="internal_marker")
        if text.casefold() not in {o.casefold() for o in out}:
            out.append(text)
    if len(out) < minimum:
        raise hc.CaseError(f"{name}: write at least {minimum} line{'s' if minimum > 1 else ''}.", code=name)
    return out


def _text(value, name: str, minimum: int) -> str:
    text = " ".join(str(value or "").split())[:2000]
    if len(text) < minimum:
        raise hc.CaseError(f"{name}: at least {minimum} characters.", code=name)
    marker = hc.contains_marker(text)
    if marker:
        raise hc.CaseError(f"{name}: remove the check note \"{marker}\" (it is a review note).", code="internal_marker")
    return text


def _scope_open(hb) -> bool:
    """A scope request is open or accepted: steps 3 and 4 are locked (the scope text names their digests)."""
    from core.models import ValidationFlow

    scope = hb.get("scope")
    if not scope:
        return False
    flow = ValidationFlow.objects.filter(pk=scope["flow_id"]).first()
    return flow is not None and flow.status in ("submitted", "accepted")


# ------------------------------------------------------------------------------- stored results (fix A)

def _work(hb) -> dict:
    return hb.setdefault("work", {})


def work_reset(user, case, kind: str, perimeter_id: str | None) -> None:
    """A new Understand / Discover run of this case for this scope: the stored result starts empty."""
    with transaction.atomic():
        case, hb = _locked(user, case.pk)
        _work(hb)[kind] = {"perimeter_id": perimeter_id, "items": {}, "order": [], "result": None,
                           "started_at": _now(), "updated_at": _now()}
        hc._save_hb(case, hb)


def work_put(user, case, kind: str, perimeter_id: str | None, key: str, item: dict) -> bool:
    """Stores one result of the current run (same case, same scope); False when it belongs to another run."""
    with transaction.atomic():
        case, hb = _locked(user, case.pk)
        store = _work(hb).get(kind)
        if not store or store.get("perimeter_id") != perimeter_id:
            return False
        if key == "result":
            store["result"] = item
        else:
            store["items"][key] = item
            if key not in store["order"]:
                store["order"].append(key)
        store["updated_at"] = _now()
        hc._save_hb(case, hb)
    return True


def work_items(case, kind: str, perimeter_id: str | None) -> list[dict] | None:
    store = (hc._hb(case).get("work") or {}).get(kind)
    if not store or store.get("perimeter_id") != perimeter_id:
        return None
    return [store["items"][k] for k in store["order"] if k in store["items"]]


def work_view(hb) -> dict:
    out = {}
    for kind, store in (hb.get("work") or {}).items():
        out[kind] = {"perimeter_id": store.get("perimeter_id"), "started_at": store.get("started_at"),
                     "updated_at": store.get("updated_at"), "result": store.get("result"),
                     "items": [store["items"][k] for k in store.get("order", []) if k in store.get("items", {})]}
    return out


# ------------------------------------------------------------------------------- boundaries (fix C)

# Words that say nothing about WHAT is out of bounds (grammar and the generic words of any mandate).
_STOP = frozenset("""the and or of to in on for with by from as at is are be any all no not nor only other than
beyond what which that this these those its their our your within without into onto over under per via such
including include includes except unless needed need used use uses using may must should will can could
uploaded upload evidence file files record records assessment team platform grc beyond contain contains
change changes changed changing access accessed read reading data""".split())


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z]+", (text or "").casefold())
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if len(w) >= 3 and w not in _STOP}


def out_of_bounds_text(hb) -> str:
    fields = (hb.get("mandate") or {}).get("fields") or {}
    found = hc.labelled_parts(fields.get("access_boundaries") or "", [label for label, _k in hc.ACCESS_PARTS])
    return found.get("Out of bounds:", "")


def _file_name(evidence) -> str:
    import os

    revision = evidence.last_revision
    return os.path.basename(revision.attachment.name) if revision is not None and revision.attachment else ""


def boundary_items(user, case) -> list[dict]:
    """Every file and record category the assessment would read, with the words it shares with the mandate's
    "Out of bounds" text (names, labels and descriptions only; no file content is opened)."""
    from core.models import Perimeter

    from . import scope_sources as ss

    hb = hc._hb(case)
    words = _tokens(out_of_bounds_text(hb))
    scope = ss.resolve_scope(user, str(case.folder_id), None)
    decisions = hb.get("boundary") or {}
    digest = hc.sha256(out_of_bounds_text(hb))
    records = {"assets": [a.name for a in scope["assets"]], "suppliers": [e.name for e in scope["entities"]],
               "teams": [t.name for t in scope["teams"]],
               "departments": [p.name for p in Perimeter.objects.filter(folder_id=case.folder_id)]}
    items = []
    for key, label in CATEGORIES:
        names = records[key]
        matched = {}
        for name in names:
            shared = sorted(words & _tokens(name))
            if shared:
                matched[name] = shared
        items.append({"key": f"category:{key}", "kind": "category", "name": label, "count": len(names),
                      "matched_words": sorted({w for ws in matched.values() for w in ws}),
                      "matched_in": sorted(matched)[:12]})
    for evidence in scope["evidences"]:
        name = _file_name(evidence)
        text = " ".join([name.replace("_", " ").replace("-", " ").replace(".", " "), evidence.name,
                         evidence.description or "", *(l.label for l in evidence.filtering_labels.all())])
        items.append({"key": f"file:{evidence.pk}", "kind": "file", "name": name or evidence.name,
                      "record": evidence.name, "matched_words": sorted(words & _tokens(text)), "matched_in": []})
    for item in items:
        item["flagged"] = bool(item["matched_words"])
        decision = decisions.get(item["key"])
        item["decision"] = decision if decision and decision.get("out_of_bounds_sha256") == digest else None
        item["held"] = item["flagged"] and item["decision"] is None
    return items


def read_exclusions(user, case) -> dict:
    """What the readers must skip for this case: items a person decided not to read, and flagged items that
    are held until a person decides. {"evidence_ids": set, "categories": set, "reasons": {id or category: text}}"""
    out = {"evidence_ids": set(), "categories": set(), "reasons": {}}
    for item in boundary_items(user, case):
        decision = (item["decision"] or {}).get("decision")
        if decision == "read" or not (item["held"] or decision == "do_not_read"):
            continue
        reason = ("excluded by a person: outside the mandate (" + item["decision"]["note"] + ")"
                  if decision == "do_not_read" else
                  "held until a person decides: it may conflict with the mandate's Out of bounds text ("
                  + ", ".join(item["matched_words"]) + ")")
        kind, ident = item["key"].split(":", 1)
        (out["evidence_ids"] if kind == "file" else out["categories"]).add(ident)
        out["reasons"][ident] = reason
    return out


def decide_boundary(user, case_id, *, key: str, decision: str, note: str) -> dict:
    if decision not in ("read", "do_not_read"):
        raise hc.CaseError("Choose read or do not read.", code="decision")
    note = _text(note, "Reason", 5)
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        _require_mandate(case)
        if hb.get("profile"):
            raise hc.CaseError("The organization profile is already confirmed on what was read; start a new case to "
                               "change what is read.", http_status=409, code="profile_confirmed")
        item = next((i for i in boundary_items(user, case) if i["key"] == key), None)
        if item is None:
            raise hc.CaseError("This item is not in the case's sources.", http_status=404, code="not_found")
        before = ((hb.get("boundary") or {}).get(key) or {}).get("decision")
        hb.setdefault("boundary", {})[key] = {"decision": decision, "note": note, "by": str(user.pk),
                                              "by_email": user.email, "at": _now(),
                                              "out_of_bounds_sha256": hc.sha256(out_of_bounds_text(hb)),
                                              "matched_words": item["matched_words"]}
        if before and before != decision:  # what is read changed: earlier results are not valid any more
            hb["work"] = {}
        hc._save_hb(case, hb)
    return hb["boundary"][key]


# ------------------------------------------------------------------------------- step 3: profile

def process_overview(user, case, exclude: dict | None = None) -> dict:
    """Business process -> information / system dependency -> owner role, from the platform's assets (code).
    Primary assets are the business processes and information; supporting assets the systems."""
    from . import scope_sources as ss

    scope = ss.resolve_scope(user, str(case.folder_id), None, exclude=exclude)
    rows, linked = [], set()
    supporting = [a for a in scope["assets"] if a.type != "PR"]
    for asset in (a for a in scope["assets"] if a.type == "PR"):
        deps = [s.name for s in supporting if asset.pk in {p.pk for p in s.parent_assets.all()}]
        linked |= set(deps)
        owners = [str(o) for o in asset.owner.all()]
        rows.append({"process": asset.name, "dependencies": deps, "owner_role": ", ".join(owners) or None})
    unlinked = [s.name for s in supporting if s.name not in linked]
    questions = []
    no_deps = [r["process"] for r in rows if not r["dependencies"]]
    if no_deps:
        questions.append({"text": f"No supporting system is linked to {len(no_deps)} of {len(rows)} business processes "
                                  "or information assets in the platform: which systems support each of them?",
                          "by_code": True, "about": no_deps})
    no_owner = [r["process"] for r in rows if not r["owner_role"]]
    if no_owner:
        questions.append({"text": "No owner role is recorded for: " + ", ".join(no_owner) + ". Who owns them?",
                          "by_code": True, "about": no_owner})
    return {"rows": rows, "systems_without_process_link": unlinked, "questions": questions,
            "excluded_categories": scope.get("excluded_categories", {})}


def profile_preview(user, case) -> dict:
    """What step 3 would confirm now: facts and requests from the stored whole-organization Understand run."""
    hb = hc._hb(case)
    items = work_items(case, "understand", None) or []
    profile = next((d for d in items if d.get("kind") == "profile"), None)
    scope = next((d for d in items if d.get("kind") == "scope"), None)
    facts = [{"n": i, "text": s["text"], "topic": s.get("topic"), "source_key": s.get("source_key"),
              "sources": s.get("sources", [])} for i, s in enumerate((profile or {}).get("statements", []))]
    requests = [{"text": m["text"], "by_code": bool(m.get("by_code"))} for m in (scope or {}).get("missing_information", [])]
    overview = process_overview(user, case, read_exclusions(user, case))
    understand = (hb.get("work") or {}).get("understand") or {}
    return {"facts": facts, "context_requests": overview["questions"] + requests, "process_overview": overview,
            "understand_run": {"stored": bool(items), "whole_organization": understand.get("perimeter_id") is None
                               and bool(understand), "updated_at": understand.get("updated_at"),
                               "profile_drafted": profile is not None, "scope_drafted": scope is not None}}


def confirm_profile(user, case_id, *, assumptions, drop) -> dict:
    assumptions = _clean_list(assumptions, "Assumptions")
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        _require_mandate(case)
        if _scope_open(hb):
            raise hc.CaseError("The scope request is open or approved: the profile it rests on is locked.",
                               http_status=409, code="scope_open")
        held = [i["name"] for i in boundary_items(user, case) if i["held"]]
        if held:
            raise hc.CaseError("Decide the sources flagged against the mandate's Out of bounds text first: "
                               + ", ".join(held[:5]) + ("…" if len(held) > 5 else ""), http_status=409,
                               code="boundary_undecided")
        preview = profile_preview(user, case)
        if not preview["understand_run"]["whole_organization"]:
            raise hc.CaseError("Run \"Understand the organization\" with Scope = Whole organization first: the "
                               "profile is of the organization.", http_status=409, code="understand_required")
        dropped = {int(d) for d in drop or [] if str(d).isdigit()}
        facts = [f for f in preview["facts"] if f["n"] not in dropped]
        body = {"facts": facts, "dropped_facts": sorted(dropped), "process_overview": preview["process_overview"],
                "context_requests": preview["context_requests"], "assumptions": assumptions,
                "understand_updated_at": preview["understand_run"]["updated_at"]}
        digest = _digest(body)
        version = len(hb.get("previous_profiles", [])) + 1 + (1 if hb.get("profile") else 0)
        if hb.get("profile"):
            hb["previous_profiles"] = [*hb.get("previous_profiles", []), hb["profile"]]
        EngagementExecution.objects.create(
            engagement=case, stage=PROFILE_STAGE, batch_key=f"v{version}",
            status=EngagementExecution.Status.COMMITTED, prepared_digest=digest, committed_digest=digest,
            prepared_result={"facts": len(facts), "context_requests": len(body["context_requests"]),
                             "assumptions": len(assumptions)},
            committed_result={"confirmed_at": _now()}, approved_by_id=str(user.pk))
        hb["profile"] = {**body, "sha256": digest, "version": version, "confirmed_by": str(user.pk),
                         "confirmed_by_email": user.email, "confirmed_at": _now()}
        hc._save_hb(case, hb)
    return hb["profile"]


# ------------------------------------------------------------------------------- step 4: register

def framework_snapshot(case) -> dict:
    """The selected official edition, as loaded in the platform (code): metadata and a digest of its nodes."""
    from core.models import Framework, RequirementNode

    framework = Framework.objects.select_related("library").get(pk=case.framework_id)
    nodes = list(RequirementNode.objects.filter(framework=framework).order_by("urn")
                 .values_list("urn", "ref_id", "name", "description", "assessable"))
    return {**hc.framework_edition(framework), "urn": framework.urn or "",
            "edition": hc.edition_text(hc.framework_edition(framework)),
            "requirement_nodes": len(nodes), "assessable_requirements": sum(1 for n in nodes if n[4]),
            "requirements_sha256": _digest(nodes)}


OBLIGATION_KINDS = ("law", "regulation", "framework", "contract", "other")
OBLIGATIONS_TASK = (
    "Propose OTHER obligations (laws, regulations, sector frameworks or contracts) that MAY apply to this "
    "organization besides the selected framework, FOR REVIEW ONLY by a person: you decide nothing. Each proposal: "
    "the obligation's name, its kind, why it may apply in one sentence, and the source_key of the profile fact "
    "(P1, P2...) that suggests it. Prefer the frameworks listed in loaded_frameworks when one fits. Use only the "
    "facts given; never state that the organization is subject to, compliant with or in breach of anything. "
    "If nothing suggests another obligation, return an empty list."
)


def _obligations_schema() -> dict:
    item = {"type": "object", "additionalProperties": False, "required": ["obligation", "kind", "why", "source_key"],
            "properties": {"obligation": {"type": "string", "minLength": 3, "maxLength": 120, "pattern": r"^[^\[\]]*$"},
                           "kind": {"type": "string", "enum": list(OBLIGATION_KINDS)},
                           "why": {"type": "string", "minLength": 10, "maxLength": 300, "pattern": r"^[^\[\]]*$"},
                           "source_key": {"type": "string", "minLength": 2, "maxLength": 10}}}
    return {"type": "object", "additionalProperties": False, "required": ["proposals"],
            "properties": {"proposals": {"type": "array", "maxItems": 6, "items": item}}}


def loaded_frameworks(user, case) -> list[str]:
    from core.models import Framework
    from iam.models import Folder, RoleAssignment

    ids = set(map(str, RoleAssignment.get_accessible_object_ids(Folder.get_root_folder(), user, Framework)[0]))
    return [f.name for f in Framework.objects.order_by("name") if str(f.pk) in ids and f.pk != case.framework_id]


def propose_obligations(user, case_id, selection) -> dict:
    """One model call on the confirmed profile facts; every proposal is gated and stays "for review only"."""
    from jsonschema import Draft202012Validator

    from . import org_understanding as ou

    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    _require_mandate(case)
    if not hb.get("profile"):
        raise hc.CaseError("Confirm the organization profile first (step 3).", http_status=409, code="profile_required")
    facts = hb["profile"]["facts"]
    frameworks = loaded_frameworks(user, case)
    ctx = hc.typed_context(hb)
    ctx.citable = {}
    for n, fact in enumerate(facts, start=1):
        ctx.citable[ou._norm_key(f"P{n}")] = {"key": f"P{n}", "text": fact["text"],
                                              "source": {"kind": "profile_fact", "name": f"profile fact P{n}",
                                                         "cites": fact.get("sources", [])}}
    base_words = set(ctx.scope_words) | {w for f in facts for w in ou._words(f["text"])}
    payload = {"task": OBLIGATIONS_TASK,
               "inputs": {"organization": hb["inputs"]["organization"]["name"],
                          "approved_objective": hb["objective"]["text"],
                          "selected_framework": hb["inputs"]["framework"]["name"],
                          "profile_facts": [{"key": f"P{n}", "text": f["text"]} for n, f in enumerate(facts, start=1)],
                          "loaded_frameworks": frameworks}}
    schema = _obligations_schema()
    output = selection.provider.generate_structured(
        capability=ou.CAPABILITY, model=selection.config.model, system_prompt=hc.OBJECTIVE_SYSTEM,
        user_payload=payload, json_schema=schema, timeout_seconds=min(240, selection.config.timeout_seconds),
        max_output_tokens=min(1200, selection.config.max_output_tokens), temperature=ou.TEMPERATURE,
        schema_name="sico_handbook_obligations_v1")
    Draft202012Validator(schema).validate(output)
    proposals, removed = [], []
    library = {ou._seq(name): name for name in frameworks + [hb["inputs"]["framework"]["name"]]}
    for item in output["proposals"]:
        name = " ".join(item["obligation"].split())
        if ou._seq(name) == ou._seq(hb["inputs"]["framework"]["name"]):
            removed.append({"sentence": name, "reason": "already_selected"})
            continue
        own = ou._words(name)  # the proposal may name itself in its reason
        ctx.scope_words = base_words | own
        ctx.number_sources = " ".join([hc.typed_context(hb).number_sources, name])
        kept, gone = ou.gate_statement({"text": item["why"], "source_key": item["source_key"]}, ctx,
                                       check_purpose=False, field="obligation", obligation=name)
        if gone:
            removed.append(gone)
            continue
        proposals.append({"obligation": name, "kind": item["kind"], "why": kept["text"],
                          "source_key": kept["source_key"], "sources": kept["sources"],
                          "in_platform_library": ou._seq(name) in library,
                          "status": "proposed_for_review_only"})
    draft = {"proposals": proposals, "removed": removed, "model": selection.config.model, "drafted_at": _now(),
             "note": "AI proposals for review only: a person decides whether each obligation applies."}
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        hb["register_draft"] = draft
        hc._save_hb(case, hb)
    return draft


def confirm_register(user, case_id, *, rationale, owner, questions, decisions) -> dict:
    rationale = _text(rationale, "Rationale", 20)
    owner = _text(owner, "Owner", 3)
    questions = _clean_list(questions, "Questions for legal or regulatory experts")
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        _require_mandate(case)
        if not hb.get("profile"):
            raise hc.CaseError("Confirm the organization profile first (step 3).", http_status=409,
                               code="profile_required")
        if _scope_open(hb):
            raise hc.CaseError("The scope request is open or approved: the register it rests on is locked.",
                               http_status=409, code="scope_open")
        entries = [{"obligation": hb["inputs"]["framework"]["name"], "kind": "framework", "status": "selected",
                    "edition": framework_snapshot(case), "rationale": rationale, "owner": owner,
                    "source": "selected in step 1 (official edition loaded in the platform)"}]
        proposals = (hb.get("register_draft") or {}).get("proposals", [])
        decisions = decisions or {}
        for n, proposal in enumerate(proposals):
            decided = decisions.get(str(n)) or {}
            decision = decided.get("decision")
            if decision not in DECISIONS:
                raise hc.CaseError(f"Decide the AI proposal \"{proposal['obligation']}\" (applies, does not apply, or "
                                   "needs legal / regulatory review).", code="decisions")
            note = " ".join(str(decided.get("note") or "").split())[:500]
            if decision != "needs_review" and len(note) < 10:
                raise hc.CaseError(f"\"{proposal['obligation']}\": give the reason for your decision (at least 10 "
                                   "characters).", code="decisions")
            entries.append({**proposal, "status": {"applicable": "applicable_confirmed_by_person",
                                                   "not_applicable": "not_applicable_decided_by_person",
                                                   "needs_review": "pending_legal_or_regulatory_review"}[decision],
                            "decision_note": note, "source": "AI proposal (for review only), decided by a person"})
        body = {"entries": entries, "questions": questions}
        digest = _digest(body)
        version = len(hb.get("previous_registers", [])) + 1 + (1 if hb.get("register") else 0)
        if hb.get("register"):
            hb["previous_registers"] = [*hb.get("previous_registers", []), hb["register"]]
        EngagementExecution.objects.create(
            engagement=case, stage=REGISTER_STAGE, batch_key=f"v{version}",
            status=EngagementExecution.Status.COMMITTED, prepared_digest=digest, committed_digest=digest,
            prepared_result={"entries": len(entries), "questions": len(questions)},
            committed_result={"confirmed_at": _now()}, approved_by_id=str(user.pk))
        hb["register"] = {**body, "sha256": digest, "version": version, "confirmed_by": str(user.pk),
                          "confirmed_by_email": user.email, "confirmed_at": _now()}
        hc._save_hb(case, hb)
    return hb["register"]


# ------------------------------------------------------------------------------- criteria (R4)

def confirm_criteria(user, case_id, *, values: dict) -> dict:
    from . import discovery as dv
    from . import discovery_checks as dc

    values = values or {}
    unknown = sorted(set(values) - set(dv.ASSUMPTIONS))
    if unknown:
        raise hc.CaseError("Unknown criteria: " + ", ".join(unknown), code="criteria")
    for aid, raw in values.items():
        a = dv.ASSUMPTIONS[aid]
        number = dc.parse_number(raw)
        low, high = dv._LIMITS[a["kind"]]
        if number is None or not low <= number <= high:
            raise hc.CaseError(f"{a['label']}: a number from {low} to {high} {a['unit']}.", code="criteria")
    resolved = dv.resolve_assumptions({k: str(v) for k, v in values.items()})
    items = [{k: a[k] for k in ("id", "label", "value", "default", "unit", "kind", "basis", "edited")}
             for a in resolved.values()]
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        _require_mandate(case)
        if hb.get("criteria"):
            hb["previous_criteria"] = [*hb.get("previous_criteria", []), hb["criteria"]]
        digest = _digest({i["id"]: i["value"] for i in items})
        version = len(hb.get("previous_criteria", [])) + 1
        EngagementExecution.objects.create(
            engagement=case, stage=CRITERIA_STAGE, batch_key=f"v{version}",
            status=EngagementExecution.Status.COMMITTED, prepared_digest=digest, committed_digest=digest,
            prepared_result={i["id"]: i["value"] for i in items}, committed_result={"confirmed_at": _now()},
            approved_by_id=str(user.pk))
        hb["criteria"] = {"items": items, "values": {i["id"]: i["value"] for i in items}, "sha256": digest,
                          "version": version, "confirmed_by": str(user.pk), "confirmed_by_email": user.email,
                          "confirmed_at": _now()}
        hc._save_hb(case, hb)
    return hb["criteria"]


def confirmed_assumptions(case) -> dict | None:
    """The confirmed criteria in the discovery assumption format, or None."""
    from . import discovery as dv

    criteria = hc._hb(case).get("criteria")
    if not criteria:
        return None
    return dv.resolve_assumptions({k: str(v) for k, v in criteria["values"].items()})


# ------------------------------------------------------------------------------- step 5: scope

def scope_proposal(user, case_id) -> dict:
    """Code-only proposal of the scope lists from the platform records and the stored Understand run."""
    from . import org_understanding as ou
    from . import scope_sources as ss

    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    _require_mandate(case)
    if not hb.get("register"):
        raise hc.CaseError("Confirm the regulatory applicability register first (step 4).", http_status=409,
                           code="register_required")
    exclude = read_exclusions(user, case)
    scope = ss.resolve_scope(user, str(case.folder_id), None, exclude=exclude)
    from core.models import Perimeter

    items = work_items(case, "understand", None) or []
    understood = next((d for d in items if d.get("kind") == "scope"), {}) or {}
    information = [t["type"] for t in understood.get("information_type_candidates", [])]
    limitations = [{"text": f"{name} is not read", "impact": reason}
                   for name, reason in sorted({**scope.get("excluded", {}),
                                               **scope.get("excluded_categories", {})}.items())]
    for item in boundary_items(user, case):
        if (item["decision"] or {}).get("decision") == "do_not_read":
            limitations.append({"text": f"{item['name']} is not read (outside the mandate)",
                                "impact": "Conclusions that depend on it cannot be drawn from it."})
    exclusions = [{"text": e["text"], "reason": "stated in " + ", ".join(s.get("cite", "") for s in e.get("sources", [])),
                   "impact": ""} for e in understood.get("exclusions", [])]
    proposal = {"organization": hb["inputs"]["organization"]["name"],
                "locations": [],
                "departments": [ss.department_name(p.name) for p in Perimeter.objects.filter(
                    folder_id=case.folder_id).order_by("name")] if "departments" not in exclude["categories"] else [],
                "processes": [a.name for a in scope["assets"] if a.type == "PR"],
                "systems": [a.name for a in scope["assets"] if a.type != "PR"],
                "information": information, "third_parties": [e.name for e in scope["entities"]],
                "framework": hb["register"]["entries"][0]["edition"]["edition"],
                "evidence_from": "", "evidence_to": "", "reference_date": "",
                "limitations": limitations, "exclusions": exclusions, "rationale": "",
                "notes": {"locations": "No location record exists in the platform: enter the agreed locations.",
                          "information": "Information types found by code in the stored Understand run (Scope draft)."
                          if information else "Run \"Understand the organization\" (Whole organization) to list "
                                              "information types, or enter them.",
                          "exclusion_vs_limitation": "An exclusion means an area is not included; a limitation means "
                                                     "the ability to assess it is constrained (HB p.5). Out of scope "
                                                     "is not \"not applicable\"."},
                "drafted_at": _now(), "source": "code (platform records and the stored Understand run); no AI"}
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        hb["scope_draft"] = proposal
        hc._save_hb(case, hb)
    return proposal


def _date(value, name: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise hc.CaseError(f"{name}: choose a date.", code=name.lower().replace(" ", "_"))


def clean_scope_fields(fields: dict) -> dict:
    fields = fields or {}
    out = {"locations": _clean_list(fields.get("locations"), "Locations", minimum=1),
           "departments": _clean_list(fields.get("departments"), "Departments", minimum=1)}
    for name in ("processes", "systems", "information", "third_parties"):
        out[name] = _clean_list(fields.get(name), name.replace("_", " ").capitalize())
    start, end = _date(fields.get("evidence_from"), "Evidence period start"), _date(fields.get("evidence_to"),
                                                                                    "Evidence period end")
    reference = _date(fields.get("reference_date"), "Reference date")
    if not start < end <= reference:
        raise hc.CaseError("The evidence period must start before it ends, and the reference date may not be before "
                           "its end.", code="evidence_period")
    if (reference - start).days > MAX_EVIDENCE_YEARS_DAYS:
        raise hc.CaseError("The evidence period and reference date may span at most three years.",
                           code="evidence_period")
    out.update(evidence_from=start.isoformat(), evidence_to=end.isoformat(), reference_date=reference.isoformat())
    for name, parts in (("limitations", ("text", "impact")), ("exclusions", ("text", "reason", "impact"))):
        rows = fields.get(name) or []
        if not isinstance(rows, list) or len(rows) > MAX_LIST:
            raise hc.CaseError(f"{name.capitalize()}: at most {MAX_LIST}.", code=name)
        clean = []
        for row in rows:
            row = row if isinstance(row, dict) else {}
            entry = {p: " ".join(str(row.get(p) or "").split())[:MAX_ITEM] for p in parts}
            if not entry["text"]:
                continue
            short = [p for p in parts if len(entry[p]) < 3]
            if short:
                raise hc.CaseError(f"{name.capitalize()[:-1]} \"{entry['text']}\": write its {' and its '.join(short)} "
                                   "(HB p.5: record both and explain their impact on the conclusions).", code=name)
            for value in entry.values():
                marker = hc.contains_marker(value)
                if marker:
                    raise hc.CaseError(f"Remove the check note \"{marker}\" from {name}.", code="internal_marker")
            clean.append(entry)
        out[name] = clean
    out["rationale"] = _text(fields.get("rationale"), "Rationale", 20)
    return out


def scope_text(hb, fields: dict, *, approver, case_id) -> str:
    edition = hb["register"]["entries"][0]["edition"]
    lines = [f"Assessment scope request (SICO case {case_id})",
             f"Organization: {hb['inputs']['organization']['name']}",
             f"Approved objective: {hb['objective']['text']}",
             f"Framework: {edition['name']} ({edition['edition']}; {edition['assessable_requirements']} assessable "
             f"requirements; nodes SHA-256 {edition['requirements_sha256'][:16]})",
             f"Mandate: {hb['mandate']['ref_id']}",
             f"Approver (the sponsor who accepted the mandate): {hc._person(approver)}"]
    for name in SCOPE_LISTS:
        lines.append(f"{name.replace('_', ' ').capitalize()}: " + ("; ".join(fields[name]) or "none"))
    lines += [f"Evidence period: {fields['evidence_from']} to {fields['evidence_to']}",
              f"Reference date (every date-based check uses it): {fields['reference_date']}"]
    lines += ["Limitations: " + ("; ".join(f"{l['text']} (impact: {l['impact']})" for l in fields["limitations"])
                                 or "none")]
    lines += ["Exclusions: " + ("; ".join(f"{e['text']} (reason: {e['reason']}; impact: {e['impact']})"
                                          for e in fields["exclusions"]) or "none")]
    lines += [f"Rationale: {fields['rationale']}",
              "Management approval of this scope does not cancel regulatory obligations outside it; out of scope is "
              "not \"not applicable\" (HB p.5).",
              f"Rests on: objective {hb['objective']['sha256'][:16]}, profile {hb['profile']['sha256'][:16]}, "
              f"register {hb['register']['sha256'][:16]}"]
    return "\n".join(lines)


def submit_scope(user, case_id, *, fields: dict, notes: str = "") -> dict:
    """The scope request: a native ValidationFlow to the sponsor who accepted the mandate (or a resubmission
    of the flow the sponsor sent back for changes)."""
    from core.models import FlowEvent, ValidationFlow
    from iam.models import User

    fields = clean_scope_fields(fields)
    with transaction.atomic():
        case, hb = _locked(user, case_id)
        _require_mandate(case)
        if not hb.get("profile") or not hb.get("register"):
            raise hc.CaseError("Confirm the organization profile (step 3) and the register (step 4) first.",
                               http_status=409, code="register_required")
        approver = User.objects.filter(pk=hb["mandate"]["approver_id"], is_active=True).first()
        if approver is None or approver.pk == user.pk:
            raise hc.CaseError("The sponsor who accepted the mandate approves the scope; that account is not "
                               "available.", http_status=409, code="approver")
        current = hb.get("scope")
        flow = ValidationFlow.objects.filter(pk=current["flow_id"]).first() if current else None
        if flow is not None:
            hc.refresh_expiry(flow, current)
            if flow.status in ("submitted", "accepted"):
                raise hc.CaseError(f"The scope request {flow.ref_id} is already {flow.status}.", http_status=409,
                                   code="scope_open")
        text = scope_text(hb, fields, approver=approver, case_id=case.pk)
        digest = hc.sha256(text)
        valid_until = date.fromisoformat(hb["mandate"]["valid_until"])  # a scope never outlives its mandate
        domain = hc.readable_domain(user, case.folder_id)
        if flow is not None and flow.status == "change_requested" and flow.approver_id == approver.pk:
            flow.request_notes = text
            flow.validation_deadline = valid_until
            flow.status = ValidationFlow.Status.SUBMITTED
            flow.save(update_fields=["request_notes", "validation_deadline", "status", "updated_at"])
            event_notes = "Scope resubmitted after a change request." + (f" {notes.strip()}" if notes.strip() else "")
        else:
            if flow is not None:
                if flow.status in hc.OPEN_STATUSES:
                    flow.status = ValidationFlow.Status.DROPPED
                    flow.save(update_fields=["status", "updated_at"])
                    FlowEvent.objects.create(validation_flow=flow, event_type=flow.status, event_actor=user,
                                             event_notes="Replaced by a new scope request.", folder=flow.folder)
                hb["previous_scopes"] = [*hb.get("previous_scopes", []), current]
            flow = ValidationFlow.objects.create(folder=domain, requester=user, approver=approver,
                                                 status=ValidationFlow.Status.SUBMITTED, request_notes=text,
                                                 validation_deadline=valid_until)
            event_notes = "Scope request submitted from the SICO case." + (f" {notes.strip()}" if notes.strip() else "")
        FlowEvent.objects.create(validation_flow=flow, event_type=flow.status, event_actor=user,
                                 event_notes=event_notes, folder=flow.folder)
        EngagementExecution.objects.update_or_create(
            engagement=case, stage=SCOPE_STAGE, batch_key=flow.ref_id,
            defaults={"status": EngagementExecution.Status.PREPARED, "prepared_digest": digest,
                      "prepared_result": {"flow_id": str(flow.pk), "fields": fields}, "committed_digest": "",
                      "committed_result": {}, "approved_by_id": ""})
        hb["scope"] = {"flow_id": str(flow.pk), "ref_id": flow.ref_id, "requester_id": str(user.pk),
                       "approver_id": str(approver.pk), "fields": fields, "valid_from": timezone.localdate().isoformat(),
                       "valid_until": valid_until.isoformat(), "sha256": digest,
                       "objective_sha256": hb["objective"]["sha256"], "profile_sha256": hb["profile"]["sha256"],
                       "register_sha256": hb["register"]["sha256"], "submitted_at": _now()}
        hc._save_hb(case, hb)
    return hb["scope"]


def scope_state(case) -> dict:
    """{"in_force": bool, "reason": str, "reference_date": ...}: the scope approval decision for this case.
    Approval is required before stage S3 and before any check runs."""
    from core.models import ValidationFlow

    hb = hc._hb(case)
    scope = hb.get("scope")
    mandate = hc.mandate_state(case)
    if not mandate["in_force"]:
        return {"in_force": False, "reason": "The mandate is not in force: " + mandate["reason"]}
    if not scope:
        return {"in_force": False, "reason": "No scope has been submitted for approval yet (step 5)."}
    flow = ValidationFlow.objects.filter(pk=scope["flow_id"]).first()
    if flow is None:
        return {"in_force": False, "reason": "The scope approval record no longer exists."}
    hc.refresh_expiry(flow, scope)
    if flow.status != "accepted":
        return {"in_force": False, "status": flow.status, "reason": f"The scope {flow.ref_id} is {flow.status}."}
    if str(flow.approver_id) != scope["approver_id"] or scope["approver_id"] != hb["mandate"]["approver_id"]:
        return {"in_force": False, "status": flow.status, "reason": "The scope's approver is not the mandate's sponsor."}
    if str(flow.requester_id) != scope["requester_id"] or flow.approver_id == flow.requester_id:
        return {"in_force": False, "status": flow.status, "reason": "The scope's requester was changed."}
    if hc.sha256(flow.request_notes or "") != scope["sha256"]:
        return {"in_force": False, "status": flow.status, "reason": "The scope text changed after it was submitted."}
    for name in ("objective", "profile", "register"):
        if (hb.get(name) or {}).get("sha256") != scope[f"{name}_sha256"]:
            return {"in_force": False, "status": flow.status,
                    "reason": f"The {name} changed after the scope was submitted: submit the scope again."}
    accepted = flow.events.filter(event_type="accepted").order_by("-created_at").first()
    if accepted is None or accepted.event_actor_id != flow.approver_id:
        return {"in_force": False, "status": flow.status, "reason": "No acceptance by the approver is recorded."}
    return {"in_force": True, "status": flow.status, "reason": f"Scope {flow.ref_id} approved.", "ref_id": flow.ref_id,
            "reference_date": scope["fields"]["reference_date"], "evidence_from": scope["fields"]["evidence_from"],
            "evidence_to": scope["fields"]["evidence_to"]}


def checks_gate(case) -> tuple[date, dict]:
    """(reference date, confirmed criteria) for a date-based or threshold check of this case (R3, R4).
    Never the system date: the reference date recorded in the approved scope."""
    state = scope_state(case)
    if not state["in_force"]:
        raise hc.CaseError("Checks run only on an approved scope (step 5), which records the reference date: "
                           + state["reason"], http_status=409, code="scope_required")
    assumptions = confirmed_assumptions(case)
    if assumptions is None:
        raise hc.CaseError("Confirm the assessment criteria first (step 5): no check runs on unconfirmed criteria.",
                           http_status=409, code="criteria_required")
    return date.fromisoformat(state["reference_date"]), assumptions


# ------------------------------------------------------------------------------- view

def steps_view(user, case, *, mandate_in_force: bool, full: bool = True) -> dict:
    from core.models import ValidationFlow

    from . import discovery as dv

    hb = hc._hb(case)
    scope = hb.get("scope")
    flow = ValidationFlow.objects.select_related("approver", "requester").filter(
        pk=scope["flow_id"]).first() if scope else None
    state = scope_state(case)
    out = {"profile": hb.get("profile"), "register": hb.get("register"), "register_draft": hb.get("register_draft"),
           "scope": hc.mandate_view(flow, scope) if flow else None, "scope_draft": hb.get("scope_draft"),
           "scope_in_force": state["in_force"], "scope_reason": state["reason"],
           "reference_date": state.get("reference_date"), "previous_scopes": len(hb.get("previous_scopes", [])),
           "criteria": hb.get("criteria"), "criteria_defaults": list(dv.resolve_assumptions().values()),
           "steps_3_4_locked": _scope_open(hb)}
    if mandate_in_force:  # organization records are read only under a mandate in force (R1)
        out["boundaries"] = boundary_items(user, case)
        out["out_of_bounds"] = out_of_bounds_text(hb)
        out["profile_preview"] = profile_preview(user, case)
        if full:
            out["work"] = work_view(hb)
    return out
