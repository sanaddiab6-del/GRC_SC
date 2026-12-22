"""Handbook step 18 (stage S7): risk treatment, on the server-side case only.

HB p.19-20, "Risk treatment answers what to do, who will do it and when. Review current residual risk, risk appetite,
mandatory requirements, feasibility, cost, business need and expected effectiveness. Discuss with the technical team,
risk owner and authorized management. Do not choose alone." Deliverable (HB p.20): "Risk treatment decisions, target
risk estimates, proposed controls and treatment actions for approval." The target rating is set here: it "is an
estimate finalized during treatment planning, not actual reduction" (HB p.17).

Decisions of the S7 review (human, 2026-12-22):
- Q1: who may accept a risk of each level is the structured choice of the methodology in force (step 12: the risk
  owner, the sponsor, or not acceptable), approved by the sponsor; code enforces it.
- Q2: a level marked "urgently addressed" (HB p.12) may be accepted only by the sponsor and is always flagged.
- Q3: no acceptance while the current rating is provisional.
- Q4: an acceptance is a case ValidationFlow; no RiskAcceptance or other platform record is written.
- Q5: an existing platform acceptance is shown only (never changed); deciding again is a new acceptance request.
- Q6: the risk owner validates by request, or the lead records "confirmed on behalf of" (method, date).
- Q7: runs on the confirmed ratings as they are, with a banner (ratings sharing one cell, ratings without owner
  validation); a final strategy and target, and any acceptance, need an owner-validated rating first. No calibration.
- Q8: the AI proposes a role and a duration only; the lead sets the person and the date.
Not in the handbook (approved): RTP-/ACT- numbering, stored AI results (R2), a deadline after the mandate period is
flagged, not refused. The current rating is never changed here (HB p.20: "Do not reduce current residual risk because a
plan exists"). This stage creates no finding.
"""
from __future__ import annotations

from collections import Counter
from datetime import date

from django.utils import timezone

from . import handbook_case as hc
from . import handbook_controls as hctl
from . import handbook_plan as hp
from . import handbook_risk as hr
from . import handbook_scope as hs

STAGE = "hb18_treatment"
STRATEGIES = tuple(k for k, _l in hr.TREATMENT_OPTIONS)
# HB p.19, the strategy table: "Strategy / Meaning".
STRATEGY_MEANING = {"mitigate": "Reduce risk through controls", "transfer": "Share certain consequences",
                    "avoid": "Stop activity causing the particular risk",
                    "accept": "Formally tolerate eligible residual risk"}
TRANSFER_NOTE = ("Transfer/share covers certain consequences only (e.g. specified financial losses); it does not "
                 "prevent the event or remove the organization's responsibility, and is often combined with "
                 "mitigation (HB p.19-20).")
AVOID_NOTE = ("Avoid stops the activity that causes this risk: assess the alternative's risks; a prohibition "
              "without enforcement is not necessarily effective avoidance (HB p.19).")
ACCEPT_NOTE = ("Acceptance is not ignoring the risk and cannot waive mandatory obligations; it records the reasons, "
               "the remaining risk, monitoring and review (HB p.19).")
NO_REDUCTION = ("The current rating is the one confirmed at step 17: a treatment plan does not reduce current "
                "residual risk (HB p.20); reassess after implementation and verification (steps 41-43).")
TARGET_ABOVE = "code set the target {axis} to the current one: a target is not above the current residual risk"
TARGET_ACCEPT = "code set the target to the current rating: acceptance tolerates the residual risk (HB p.19)"
TARGET_NA = "Not applicable to the avoided activity after verified cessation (HB p.20)"


def _person_of(hb, key: str | None) -> dict:
    row = next((s for s in (hb.get("raci") or {}).get("stakeholders", []) if s["key"] == key), None) or {}
    return {"key": key, "person": row.get("person"), "user_id": row.get("user_id"), "role": row.get("role")}


def stakeholder(hb, kind: str) -> dict:
    row = next((s for s in (hb.get("raci") or {}).get("stakeholders", []) if s["kind"] == kind), None) or {}
    return {"key": row.get("key"), "person": row.get("person"), "user_id": row.get("user_id"), "role": row.get("role")}


def require_s7(case, hb) -> dict:
    """Step 18 follows the confirmed ratings of step 17 (HB p.17-19) and the methodology in force, which must say who
    may accept each level (Q1). The ratings keep their methodology version: a new version that changes only the
    appetite or the authority does not re-rate anything (the matrix must be the same)."""
    method = hctl.require_ratings(case, hb)
    ratings = hb.get("ratings")
    if not ratings:
        raise hc.CaseError("Confirm the ratings first (step 17).", http_status=409, code="ratings_required")
    if ratings.get("controls_version") != hb["controls"]["version"]:
        raise hc.CaseError("Confirm the ratings again: the control inventory changed after them (step 17).",
                           http_status=409, code="ratings_stale")
    matrix = hr.matrix_view()
    if (method.get("matrix") or {}).get("sha256") not in (None, matrix["sha256"]) or \
            ratings["matrix"]["grid"] != matrix["grid"]:
        raise hc.CaseError("The risk matrix changed after the ratings: rate again (step 17).", http_status=409,
                           code="ratings_stale")
    if not hr.has_acceptance_rules(method):
        raise hc.CaseError(f"The methodology in force ({method['ref_id']} v{method.get('version', 1)}) does not say "
                           "who may accept each risk level: submit a new version with the structured authority "
                           "(step 12) and have the sponsor approve it.", http_status=409,
                           code="methodology_authority_required")
    return method


def _pick(rating: dict) -> dict:
    return {k: rating[k] for k in ("likelihood", "impact", "level")}


def _requirements(controls: dict, sc: dict, credit: dict) -> list[str]:
    """The requirements linked to the risk (step 15) and to its linked controls (step 16): the mandatory obligations
    an acceptance cannot waive (HB p.12, p.19)."""
    rows = {c["key"]: c for c in controls["controls"]}
    out = set(r for r in sc.get("requirements") or [] if r)
    for c in credit["controls"]:
        out |= set((rows.get(c["control"]) or {}).get("requirements") or [])
    return sorted(out)


def _addresses(controls: dict, sc: dict, credit: dict) -> list[dict]:
    """What a treatment action may address (HB p.19: "Match each vulnerability to a proposed control"): the risk's
    weaknesses, its linked controls that are not verified, and its planned controls."""
    out = [{"key": w, "text": f"weakness {w}" + (f": {sc['weakness']}" if sc.get("weakness") else "")}
           for w in sc.get("weaknesses") or []]
    for c in credit["controls"]:
        if c["state"] in ("contradicted", "not covered"):
            out.append({"key": c["control"], "text": f"linked control {c['control']} ({c['state']})"})
        elif c["state"].startswith("no credit"):
            out.append({"key": c["control"], "text": f"planned control {c['control']} (no credit until in force)"})
    for p in sc.get("planned_controls") or []:
        if p not in {x["key"] for x in out}:
            out.append({"key": p, "text": f"planned control {p} (no credit until in force)"})
    if not out:
        out.append({"key": "scenario", "text": "the scenario itself (no weakness or unverified control is linked)"})
    return out


def risk_rows(hb, method: dict, matrix: dict) -> list[dict]:
    """The confirmed step 17 ratings as step 18 reads them, in priority order: "Compare current residual risks with
    appetite to identify treatment priorities" (HB p.18). Code only; the current rating is copied, never changed."""
    controls, ratings = hb["controls"], hb["ratings"]
    scen = {sc["key"]: sc for sc in controls["scenarios"]}
    levels = [lv["label"] for lv in matrix["levels"]]
    rows = []
    for r in ratings["rows"]:
        sc = scen.get(r["key"], {})
        credit = hctl.control_credit(controls, r["key"])
        rule = hr.acceptance_rule(method, r["current"]["level"])
        owner = _person_of(hb, r.get("owner"))
        rows.append({
            "key": r["key"], "name": r["name"], "origin": r["origin"], "facts": r.get("facts") or {},
            "inherent": _pick(r["inherent"]), "current": _pick(r["current"]),
            "rated_under": f"{ratings['methodology']['ref_id']} v{ratings['methodology'].get('version', 1)}",
            "provisional": r.get("provisional") or "", "owner": owner, "owner_note": r.get("owner_note", ""),
            "rating_validated": bool(r.get("owner_confirmation")), "rating_owner_state": r.get("owner_state", ""),
            "rule": rule, "urgent": rule["urgent"],
            "controls": credit["controls"], "addresses": _addresses(controls, sc, credit),
            "requirements": _requirements(controls, sc, credit),
            "recorded_treatment": sc.get("treatment", "") if r["origin"] == "register" else "",
            "record_id": sc.get("record_id")})
    rows.sort(key=lambda x: (-levels.index(x["current"]["level"]), not x["urgent"],
                             -levels.index(x["inherent"]["level"]), x["key"]))
    for n, row in enumerate(rows, 1):
        row["priority"] = n
    return rows


def banner(rows: list[dict]) -> dict:
    """Q7 (open item (f) of S6): the ratings are used as confirmed; the banner says how many share one cell and how
    many lack the owner's validation. Nothing is recalculated."""
    total = len(rows)
    cells = Counter((r["current"]["likelihood"], r["current"]["impact"]) for r in rows)
    (cell, same), = cells.most_common(1) or [((None, None), 0)]
    unvalidated = sum(not r["rating_validated"] for r in rows)
    parts = []
    if same > 1:
        parts.append(f"{same} of {total} risks are at the same current rating ({cell[0]} × {cell[1]})")
    if unvalidated:
        parts.append(f"{unvalidated} of {total} ratings are not validated by their risk owner (step 17)")
    text = ("; ".join(parts) + ". AI proposals are allowed; a final strategy and target, and any acceptance, need "
            "the owner-validated rating first (decision Q7). No calibration is applied.") if parts else ""
    return {"same_cell": same, "cell": list(cell) if same > 1 else None, "unvalidated": unvalidated,
            "total": total, "text": text}


def gated_target(matrix: dict, current: dict, proposed: dict | None, strategy: str) -> tuple[dict, list[str]]:
    """The target as code allows it: never above the current rating on either axis (HB p.17: the expected risk after
    proposed additional measures); for "accept" the target is the current rating. The level is the matrix cell."""
    if strategy == "accept" or not proposed:
        return hctl._rating(matrix, current["likelihood"], current["impact"]), (
            [TARGET_ACCEPT] if strategy == "accept" else [])
    out, notes = {}, []
    for axis in hctl.AXES:
        if hctl._index(matrix, axis, proposed[axis]) > hctl._index(matrix, axis, current[axis]):
            out[axis] = current[axis]
            notes.append(TARGET_ABOVE.format(axis=axis))
        else:
            out[axis] = proposed[axis]
    return hctl._rating(matrix, out["likelihood"], out["impact"]), notes


def target_matrix(matrix: dict, rows: list[dict]) -> list[list[list[dict]]]:
    """The target view of the populated matrix (HB p.19: "Use distinct inherent/current/target views"); a risk with
    no target (avoided activity after verified cessation) is not placed."""
    cells = [[[] for _i in matrix["impact"]] for _l in matrix["likelihood"]]
    for r in rows:
        t = r.get("target")
        if t:
            cells[hctl._index(matrix, "likelihood", t["likelihood"])][hctl._index(matrix, "impact", t["impact"])] \
                .append({"key": r["key"], "final": bool(r.get("final"))})
    return cells


def overview(user, case, hb) -> dict:
    """What the page shows before any proposal: the gate, the risks in priority order with their existing platform
    acceptances (read only, Q5), and the banner."""
    try:
        method = require_s7(case, hb)
    except hc.CaseError as exc:
        return {"ready": False, "reason": str(exc), "code": exc.code}
    matrix = hr.matrix_view()
    rows = risk_rows(hb, method, matrix)
    existing = existing_acceptances(user, case, hb, rows)
    for r in rows:
        r["existing_acceptances"] = existing.get(r["key"], [])
    return {"ready": True, "methodology": {"ref_id": method["ref_id"], "version": method.get("version", 1)},
            "rows": rows, "banner": banner(rows), "strategies": [
                {"key": k, "meaning": STRATEGY_MEANING[k]} for k in method["fields"]["treatment_options"]],
            "note": NO_REDUCTION, "reference_date": reference_date(case)}


def reference_date(case) -> str:
    """The assessment's reference date (rule R3), recorded with the approved scope."""
    return hs.scope_state(case).get("reference_date") or timezone.localdate().isoformat()


def treatment_view(user, case, hb) -> dict:
    if not hb.get("ratings"):
        return {"treatment_overview": None, "treatment_draft": None, "treatment": None}
    return {"treatment_overview": overview(user, case, hb), "treatment_draft": hb.get("treatment_draft"),
            "treatment": hb.get("treatment"), "previous_treatments": len(hb.get("previous_treatment", [])),
            "acceptances": acceptances_view(hb)}


# ------------------------------------------------------------------------------- AI proposal, one risk per call
#
# HB B3 (p.52): step 18 "Recommend treatment strategy, controls and actions". The AI proposes the strategy, the
# actions (each tied to a weakness or an unverified control of this risk), the document needs and the target; it
# names a role and a duration only (Q8). Code checks the answer and keeps the target at or below the current rating.
# One risk per server request (R5); each answer is stored under its R2 key and reused.

PROPOSE_RULE = "hb18-treatment-v1"
MAX_ACTIONS = 3  # 2026-12-22 (S7 fix): fewer, shorter answers on the CPU-only local model
MAX_DOCUMENTS = 2
DOCUMENT_KINDS = ("policy", "standard", "procedure")
EFFECTS = ("likelihood", "impact", "both")
MIN_REASON = 20
DEPENDENCY_REMOVED = "invalid dependency removed"
# Decision of 2026-12-22 (not in the handbook): a risk with no valid AI proposal after two attempts does not block the
# plan; it stays listed as "treatment pending" (same pattern as step 11 "not rated").
TREATMENT_PENDING = ("treatment pending: no valid AI proposal after two attempts (needs review); set the treatment "
                     "yourself or start the proposals again")
TREAT_SYSTEM = ("You propose how to treat one information security risk for an assessment lead. Use only the facts "
                "given. Answer with compact JSON only, on one line: no indentation and no line breaks.")
TREAT_TASK = (
    "Propose how to treat this risk (HB p.19-20). Pick one strategy from allowed_strategies and, only if useful, one "
    "other to combine (else \"\"). reason: at most 20 words naming the current rating, the appetite and the evidence. "
    "Actions: the fewest specific actions that address the listed items (match a weakness to a control; never a vague"
    " task such as 'fix the risk'), written like a register line: the action in 5 to 12 words naming what is done and"
    " on which system or record; one listed role key; a duration in days (never a person or a date); the closure "
    "evidence, the success criteria and the resources in at most 6 words each. depends_on lists earlier positions "
    "only: the first action (position 0) depends on nothing (an empty list), and an action never depends on itself or"
    " a later one. A document need (policy, standard or procedure) only when an action needs one; its reason in at "
    "most 8 words. target: the likelihood and impact expected after the actions succeed, never above the current "
    "rating; its rationale in at most 15 words naming the actions (an estimate, not an actual reduction). For avoid, "
    "state the alternative's risk and how the stopped activity is enforced; otherwise leave both empty. Do not claim "
    "any action is done."
)


def roles(hb) -> list[dict]:
    """The roles an action may name (Q8): the stakeholders of the confirmed RACI."""
    return [{"key": s["key"], "role": s["role"]} for s in (hb.get("raci") or {}).get("stakeholders", [])]


def allowed_strategies(method: dict, row: dict) -> list[str]:
    """The methodology's treatment options; "accept" is not offered while the current rating is provisional (Q3) or
    when the level is not acceptable (Q1)."""
    out = [k for k in method["fields"]["treatment_options"] if k in STRATEGIES]
    if row["provisional"] or row["rule"]["accepted_by"] == "not_acceptable":
        out = [k for k in out if k != "accept"]
    return out


def _treat_schema(matrix: dict, strategies: list[str], addresses: list[str], role_keys: list[str]) -> dict:
    """Enforced while the model writes. Text limits are short (S7 fix, 2026-12-22): the output is most of the time
    of a call on the CPU-only local model; every limit is still above the code minimum."""
    text = lambda n: {"type": "string", "maxLength": n}  # noqa: E731
    action = {"type": "object", "additionalProperties": False,
              "required": ["action", "addresses", "role", "duration_days", "closure_evidence", "success_criteria",
                           "resources", "depends_on", "effect"],
              "properties": {"action": text(100), "addresses": {"type": "string", "enum": addresses},
                             "role": {"type": "string", "enum": role_keys},
                             "duration_days": {"type": "integer", "minimum": 1, "maximum": 365},
                             "closure_evidence": text(60), "success_criteria": text(60), "resources": text(60),
                             "depends_on": {"type": "array", "maxItems": MAX_ACTIONS,
                                            "items": {"type": "integer", "minimum": 0, "maximum": MAX_ACTIONS - 1}},
                             "effect": {"type": "string", "enum": list(EFFECTS)}}}
    document = {"type": "object", "additionalProperties": False, "required": ["kind", "title", "reason"],
                "properties": {"kind": {"type": "string", "enum": list(DOCUMENT_KINDS)}, "title": text(80),
                               "reason": text(80)}}
    target = hctl._axis_schema([x["label"] for x in matrix["likelihood"]], [x["label"] for x in matrix["impact"]])
    target = {**target, "properties": {**target["properties"], "rationale": text(120)}}
    return {"type": "object", "additionalProperties": False,
            "required": ["strategy", "combined_with", "reason", "actions", "document_needs", "avoid", "target"],
            "properties": {
                "strategy": {"type": "string", "enum": strategies},
                "combined_with": {"type": "string", "enum": ["", *strategies]},
                "reason": text(160),
                "actions": {"type": "array", "maxItems": MAX_ACTIONS, "items": action},
                "document_needs": {"type": "array", "maxItems": MAX_DOCUMENTS, "items": document},
                "avoid": {"type": "object", "additionalProperties": False,
                          "required": ["alternative_risk", "enforcement"],
                          "properties": {"alternative_risk": text(160), "enforcement": text(160)}},
                "target": target}}


SCHEMA_NAME = "sico_hb18_treatment_v1"
MAX_TOKENS = 1600


def treat_request(row: dict, strategies: list[str], role_list: list[dict], matrix: dict,
                  reason: str | None) -> tuple[str, dict, dict, int]:
    """One model request for one risk: only that risk's data; the scales by label (the schema enforces them) and
    the roles by key (S7 fix, 2026-12-22: shorter input and output). The R2 key inputs are not built here."""
    payload = {"task": TREAT_TASK, "risk": {**row["facts"], "key": row["key"]},
               "current_rating": row["current"], "inherent_rating": row["inherent"],
               "provisional": row["provisional"] or "no: the linked controls are verified or none is linked",
               "existing_controls": row["controls"],
               "appetite": {"text": row["rule"]["appetite"], "accepted_by": row["rule"]["accepted_by_text"],
                            "urgently_addressed": row["urgent"]},
               "allowed_strategies": [{"key": k, "meaning": STRATEGY_MEANING[k]} for k in strategies],
               "addresses": row["addresses"], "roles": [{"key": r["key"], "role": r["role"]} for r in role_list],
               "related_requirements": row["requirements"],
               "likelihood_scale": [x["label"] for x in matrix["likelihood"]],
               "impact_scale": [x["label"] for x in matrix["impact"]]}
    if row["recorded_treatment"]:
        payload["treatment_recorded_in_the_register"] = row["recorded_treatment"]
    if reason:
        payload["previous_answer_refused"] = reason
    schema = _treat_schema(matrix, strategies, [a["key"] for a in row["addresses"]], [r["key"] for r in role_list])
    return TREAT_SYSTEM, payload, schema, MAX_TOKENS


def _text(value, limit: int) -> str:
    return hr._words(value)[:limit]


def checked_proposal(raw: dict, row: dict, matrix: dict, strategies: list[str], role_list: list[dict]) -> dict:
    """Code checks of one AI answer (a failure is retried with its reason, then "needs review")."""
    strategy = raw.get("strategy")
    if strategy not in strategies:
        raise ValueError(f"strategy: choose one of {', '.join(strategies)}.")
    combined = raw.get("combined_with") or ""
    if combined and (combined not in strategies or combined == strategy):
        raise ValueError("combined_with: another allowed strategy, or an empty string.")
    reason = _text(raw.get("reason"), 500)
    if len(reason) < MIN_REASON:
        raise ValueError("reason: name the current rating, the appetite and the evidence.")
    addresses = {a["key"]: a["text"] for a in row["addresses"]}
    by_key = {r["key"]: r["role"] for r in role_list}
    actions, repairs = [], []
    raw_actions = raw.get("actions") or []
    if strategy != "accept" and not raw_actions:
        raise ValueError(f"actions: {strategy} needs at least one specific action (HB p.20).")
    for n, a in enumerate(raw_actions):
        what = _text(a.get("action"), 240)
        if len(what) < 20 or len(what.split()) < 4:
            raise ValueError(f"action {n}: write a specific action, never a vague task (HB p.20).")
        if a.get("addresses") not in addresses:
            raise ValueError(f"action {n}: address one listed item.")
        if a.get("role") not in by_key:
            raise ValueError(f"action {n}: name one listed role key.")
        days = a.get("duration_days")
        if not isinstance(days, int) or not 1 <= days <= 365:
            raise ValueError(f"action {n}: a duration in days (1-365).")
        closure = _text(a.get("closure_evidence"), 200)
        if len(closure) < 10:
            raise ValueError(f"action {n}: state the closure evidence (HB p.20).")
        given = sorted({d for d in a.get("depends_on") or [] if isinstance(d, int)})
        depends = [d for d in given if 0 <= d < n]
        if len(depends) < len(given):  # repair by deletion only: never invent a dependency
            repairs.append(f"action {n + 1}: {DEPENDENCY_REMOVED} (on "
                           + ", ".join("itself" if d == n else f"position {d}" for d in given if d not in depends)
                           + ")")
        if a.get("effect") not in EFFECTS:
            raise ValueError(f"action {n}: its effect (likelihood, impact or both).")
        actions.append({"action": what, "addresses": a["addresses"], "addresses_text": addresses[a["addresses"]],
                        "role": a["role"], "role_text": by_key[a["role"]], "duration_days": days,
                        "closure_evidence": closure, "success_criteria": _text(a.get("success_criteria"), 200),
                        "resources": _text(a.get("resources"), 200), "depends_on": depends, "effect": a["effect"]})
    documents, seen = [], set()
    for d in raw.get("document_needs") or []:
        title = _text(d.get("title"), 120)
        if d.get("kind") in DOCUMENT_KINDS and len(title) >= 5 and (d["kind"], title.casefold()) not in seen:
            seen.add((d["kind"], title.casefold()))
            documents.append({"kind": d["kind"], "title": title, "reason": _text(d.get("reason"), 200)})
    avoid = raw.get("avoid") or {}
    avoid = {"alternative_risk": _text(avoid.get("alternative_risk"), 300),
             "enforcement": _text(avoid.get("enforcement"), 300)}
    if "avoid" in (strategy, combined) and (len(avoid["alternative_risk"]) < 10 or len(avoid["enforcement"]) < 10):
        raise ValueError("avoid: state the alternative's risk and how the cessation is enforced (HB p.19).")
    target = hctl._checked_axis(raw.get("target") or {}, matrix, "target")
    gated, notes = gated_target(matrix, row["current"], target, strategy)
    return {"strategy": strategy, "combined_with": combined, "reason": reason, "actions": actions,
            "document_needs": documents, "avoid": avoid if "avoid" in (strategy, combined) else None,
            "target": {**gated, "rationale": target["rationale"], "code_notes": notes}, "code_repairs": repairs}


def strategy_notes(strategy: str, combined: str) -> list[str]:
    chosen = {strategy, combined}
    return [n for k, n in (("transfer", TRANSFER_NOTE), ("avoid", AVOID_NOTE), ("accept", ACCEPT_NOTE)) if k in chosen]


def treatment_basis(hb, method: dict) -> dict:
    return {"ratings_version": hb["ratings"]["version"], "controls_version": hb["controls"]["version"],
            "methodology": method["ref_id"], "methodology_version": method.get("version", 1),
            "raci_version": hb["raci"]["version"]}


def treatment_draft(user, case_id, *, selection=None, restart: bool = False) -> dict:
    """Step 18: one risk per request (R5); the AI proposes, code checks; stored under R2 keys, so a second run calls
    no model for an unchanged risk. Nothing is written to the platform; the current ratings are not changed."""
    from django.db import transaction

    case = hc._owned_case(user, case_id)
    hb = hc._hb(case)
    method = require_s7(case, hb)
    matrix = hr.matrix_view()
    rows = risk_rows(hb, method, matrix)
    role_list = roles(hb)
    basis = treatment_basis(hb, method)
    draft = hb.get("treatment_draft")
    if restart or not draft or draft.get("basis") != basis:
        draft = {"basis": basis, "proposals": {}, "needs_review": [], "drafted_at": hr._now(),
                 "progress": {"done": 0, "total": len(rows), "current": []}}
    groups = []
    for row in rows:
        strategies = allowed_strategies(method, row)
        inputs = {"rule": PROPOSE_RULE, "risk": row["facts"], "key": row["key"], "current": row["current"],
                  "inherent": row["inherent"], "provisional": row["provisional"], "controls": row["controls"],
                  "rule_of_level": {k: row["rule"][k] for k in ("accepted_by", "urgent", "appetite")},
                  "strategies": strategies, "addresses": row["addresses"], "roles": role_list,
                  "requirements": row["requirements"], "recorded_treatment": row["recorded_treatment"],
                  "matrix": matrix["sha256"]}
        groups.append({"id": row["key"], "label": row["name"], "key": hcur_key(inputs), "inputs": inputs,
                       "row": row, "strategies": strategies})
    model = hr._Selection(selection, "propose the risk treatment")

    def call(group, reason):
        row = group["row"]
        system, payload, schema, max_tokens = treat_request(row, group["strategies"], role_list, matrix, reason)
        raw = hr._model_call(model.get(), system_prompt=system, payload=payload, schema=schema,
                             schema_name=SCHEMA_NAME, max_tokens=max_tokens)
        return checked_proposal(raw, row, matrix, group["strategies"], role_list)

    run = hr._run_next(hb, "hb18treat", groups, restart=restart, call=call)
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        hr._save_run(hb, "hb18treat", run)
        for g in groups:
            result = run["results"].get(g["id"])
            if result is not None:
                draft["proposals"][g["id"]] = {
                    **result, "notes": strategy_notes(result["strategy"], result["combined_with"]),
                    "source": "proposed by the AI: the lead confirms, the risk owner validates", "result_key": g["key"]}
        draft["needs_review"] = run["needs_review"]
        draft["needs_review_keys"] = sorted(hr._review_ids(run))
        draft["progress"] = run["progress"]
        hb["treatment_draft"] = draft
        hc._save_hb(case, hb)
    return draft


def hcur_key(inputs: dict) -> str:
    from . import handbook_current as hcur

    return hcur.result_key("hb18treat", inputs)


# ------------------------------------------------------------------------------- the lead confirms the plan
#
# HB p.19-20: the risk treatment plan RTP (related risk, current / target, strategy, risk owner, coordinator, status
# "Pending approval / open"), its actions (ID, action, responsible, deadline, closure evidence; with resources,
# dependencies, success criteria and the estimated target) and the document needs. "Do not choose alone": the risk
# owner validates (Q6); management authorizes the selected strategies at step 40 (HB p.40). Actions are one shared
# register with stable ACT- IDs: the same action for several risks is one action linked to each (HB p.36).

BASIS_FIELDS = (("feasibility", "Feasibility"), ("cost", "Cost"), ("business_need", "Business need"),
                ("expected_effectiveness", "Expected effectiveness"))
STATUS_OPEN = "Pending approval / open"
PROPOSAL = "proposal: the rating awaits the risk owner's validation (step 17, decision Q7)"
MANDATE_FLAG = "after the mandate period (ends {end}): later work needs a new mandate"


def _norm(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def _lead_actions(key: str, edit: dict, base: list[dict], row: dict, role_list: list[dict]) -> list[dict]:
    """The actions of one risk: the proposal's, or the list the lead writes (same checks as the AI's)."""
    if not isinstance(edit.get("actions"), list):
        return [dict(a) for a in base]
    by_key = {r["key"]: r["role"] for r in role_list}
    addresses = {a["key"]: a["text"] for a in row["addresses"]}
    out = []
    for n, a in enumerate(edit["actions"]):
        a = a if isinstance(a, dict) else {}
        what = _text(a.get("action"), 240)
        if len(what) < 20 or len(what.split()) < 4:
            raise hc.CaseError(f"{key} action {n + 1}: write a specific action, never a vague task (HB p.20).",
                               code="action")
        if a.get("addresses") not in addresses:
            raise hc.CaseError(f"{key} action {n + 1}: choose what it addresses.", code="action")
        if a.get("role") not in by_key:
            raise hc.CaseError(f"{key} action {n + 1}: choose the responsible role.", code="action")
        closure = _text(a.get("closure_evidence"), 200)
        if len(closure) < 10:
            raise hc.CaseError(f"{key} action {n + 1}: state the closure evidence (HB p.20).", code="action")
        days = a.get("duration_days") if isinstance(a.get("duration_days"), int) else None
        depends = sorted({d for d in a.get("depends_on") or [] if isinstance(d, int) and 0 <= d < n})
        out.append({"action": what, "addresses": a["addresses"], "addresses_text": addresses[a["addresses"]],
                    "role": a["role"], "role_text": by_key[a["role"]], "duration_days": days,
                    "closure_evidence": closure, "success_criteria": _text(a.get("success_criteria"), 200),
                    "resources": _text(a.get("resources"), 200), "depends_on": depends,
                    "effect": a.get("effect") if a.get("effect") in EFFECTS else "both"})
    return out


def _assign(key: str, actions: list[dict], assign: dict, old: dict, hb, today, final: bool) -> None:
    """Q8: the lead names the person (a RACI stakeholder) and the date of each action; a final plan needs both."""
    people = {s["key"]: s for s in hb["raci"]["stakeholders"]}
    end = (hb.get("mandate") or {}).get("valid_until")
    for n, a in enumerate(actions):
        given = assign.get(str(n)) if isinstance(assign.get(str(n)), dict) else None
        kept = old.get(_norm(a["action"])) or {}
        person = (given or {}).get("person", kept.get("person"))
        due = (given or {}).get("due", kept.get("due"))
        if person in (None, "") and due in (None, "") and not final:
            a.update(person=None, person_name=None, due=None, flags=[])
            continue
        if person not in people:
            raise hc.CaseError(f"{key} action {n + 1}: choose the responsible person from the RACI (Q8).",
                               code="person")
        day = hp._date(due, f"{key} action {n + 1}: deadline")
        if day < today:
            raise hc.CaseError(f"{key} action {n + 1}: the deadline is in the past.", code="dates")
        a.update(person=person, person_name=people[person].get("person"), due=day.isoformat(),
                 flags=[MANDATE_FLAG.format(end=end)] if end and day.isoformat() > end else [])
    for n, a in enumerate(actions):
        for d in a["depends_on"]:
            if a.get("due") and actions[d].get("due") and a["due"] < actions[d]["due"]:
                raise hc.CaseError(f"{key} action {n + 1}: it ends before action {d + 1} it depends on.",
                                   code="dates")


def _decision(key: str, edit: dict, base: dict | None, row: dict, matrix: dict, strategies: list[str],
              role_list: list[dict], today) -> dict:
    """A plan the lead writes or changes for one risk: the same checks as the AI's, plus a reason."""
    reason = _text(edit.get("reason"), 500)
    if len(reason) < MIN_REASON:
        raise hc.CaseError(f"{key}: give the reason for the treatment you set (at least {MIN_REASON} characters).",
                           code="reason")
    strategy = edit.get("strategy") or (base or {}).get("strategy")
    if strategy not in strategies:
        raise hc.CaseError(f"{key}: choose one of {', '.join(strategies)}"
                           + (" (no acceptance while the current rating is provisional, Q3)." if row["provisional"]
                              else "."), code="strategy")
    combined = edit.get("combined_with", (base or {}).get("combined_with", "")) or ""
    if combined and (combined not in strategies or combined == strategy):
        raise hc.CaseError(f"{key}: combine with another allowed strategy, or none.", code="strategy")
    actions = _lead_actions(key, edit, (base or {}).get("actions") or [], row, role_list)
    if strategy != "accept" and not actions:
        raise hc.CaseError(f"{key}: {strategy} needs at least one specific action (HB p.20).", code="action")
    avoid = edit.get("avoid") if isinstance(edit.get("avoid"), dict) else ((base or {}).get("avoid") or {})
    avoid = {"alternative_risk": _text(avoid.get("alternative_risk"), 300),
             "enforcement": _text(avoid.get("enforcement"), 300)}
    if "avoid" in (strategy, combined) and (len(avoid["alternative_risk"]) < 10 or len(avoid["enforcement"]) < 10):
        raise hc.CaseError(f"{key}: state the alternative's risk and how the cessation is enforced (HB p.19).",
                           code="avoid")
    target_na = bool(edit.get("target_na")) and strategy == "avoid"
    value = edit.get("target") or (base or {}).get("target") or {}
    if target_na:
        target = None
    else:
        if value.get("likelihood") not in [x["label"] for x in matrix["likelihood"]] or \
                value.get("impact") not in [x["label"] for x in matrix["impact"]]:
            raise hc.CaseError(f"{key}: choose the target likelihood and impact on the approved matrix.",
                               code="target")
        target, notes = gated_target(matrix, row["current"], value, strategy)
        if notes and strategy != "accept":
            raise hc.CaseError(f"{key}: the target cannot be above the current rating (HB p.17).", code="target")
        target = {**target, "rationale": reason, "code_notes": notes}
    documents = edit.get("document_needs") if isinstance(edit.get("document_needs"), list) \
        else (base or {}).get("document_needs") or []
    documents = [{"kind": d["kind"], "title": _text(d.get("title"), 120), "reason": _text(d.get("reason"), 200)}
                 for d in documents if isinstance(d, dict) and d.get("kind") in DOCUMENT_KINDS
                 and len(_text(d.get("title"), 120)) >= 5]
    return {"strategy": strategy, "combined_with": combined, "reason": reason, "actions": actions,
            "document_needs": documents, "avoid": avoid if "avoid" in (strategy, combined) else None,
            "target": target, "target_na": target_na,
            "source": f"set by the assessment lead on {today.isoformat()}: {reason}"}


def _basis_of(key: str, edit: dict, old: dict | None, final: bool) -> dict:
    """HB p.19: "Review current residual risk, risk appetite, mandatory requirements, feasibility, cost, business need
    and expected effectiveness." The lead records the four that no record holds; a final plan needs all four."""
    given = edit if isinstance(edit, dict) else {}
    out = {}
    for name, label in BASIS_FIELDS:
        text = _text(given.get(name, (old or {}).get(name, "")), 300)
        if final and len(text) < 3:
            raise hc.CaseError(f"{key}: record the {label.lower()} considered (HB p.19; write \"unknown\" if it is "
                               "not known yet).", code="basis")
        out[name] = text
    return out


def _pair_of(plan: dict) -> list:
    """What the owner validated (JSON form, so it compares with the stored version)."""
    t = plan.get("target")
    return [plan["strategy"], plan.get("combined_with", ""), [t["likelihood"], t["impact"]] if t else None,
            [_norm(a["action"]) for a in plan["actions"]]]


def confirm_treatment(user, case_id, *, decisions=None, assign=None, basis=None, owner_confirmations=None) -> dict:
    """The lead confirms the treatment plan (a new version each time). decisions: {risk: plan the lead writes or
    changes}; assign: {risk: {action index: {person, due}}} (Q8); basis: {risk: {feasibility, cost, business_need,
    expected_effectiveness}}; owner_confirmations: {risk: {owner, method, on}} recorded ON BEHALF of the risk owner
    (Q6), never shown as the owner's own validation. A risk whose rating the owner has not validated stays a proposal
    (Q7). The current rating is copied, never changed; nothing is written to the platform; no finding."""
    from django.db import transaction

    from . import handbook_current as hcur

    decisions = decisions if isinstance(decisions, dict) else {}
    assign = assign if isinstance(assign, dict) else {}
    basis = basis if isinstance(basis, dict) else {}
    owner_confirmations = owner_confirmations if isinstance(owner_confirmations, dict) else {}
    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        method = require_s7(case, hb)
        matrix = hr.matrix_view()
        draft = hb.get("treatment_draft")
        if not draft or draft.get("basis") != treatment_basis(hb, method):
            raise hc.CaseError("Prepare the treatment proposals again: the ratings, the controls, the RACI or the "
                               "methodology in force changed.", http_status=409, code="treatment_stale")
        rows = risk_rows(hb, method, matrix)
        existing = existing_acceptances(user, case, hb, rows)
        keys = [r["key"] for r in rows]
        unknown = sorted((set(decisions) | set(assign) | set(basis) | set(owner_confirmations)) - set(keys))
        if unknown:
            raise hc.CaseError(f"{', '.join(unknown)}: not a risk of this stage.", code="risk")
        today = timezone.localdate()
        role_list = roles(hb)
        lead = stakeholder(hb, "lead")
        prev = hb.get("treatment") or {}
        prev_rows = {r["key"]: r for r in prev.get("rows", [])}
        kept_by_lead = {k for k, r in prev_rows.items() if r.get("lead_changed") and not r.get("result_key")}
        missing = [k for k in keys if k not in draft["proposals"] and k not in decisions and k not in kept_by_lead]
        review = set(needs_review_keys(hb))
        if [k for k in missing if k not in review]:
            raise hc.CaseError(f"Treat {', '.join(k for k in missing if k not in review)} first (continue, or write "
                               "the treatment yourself).", http_status=409, code="treatment_pending")
        pending = [{"key": r["key"], "name": r["name"], "priority": r["priority"], "current": r["current"],
                    "provisional": r["provisional"], "risk_owner": r["owner"], "status": TREATMENT_PENDING}
                   for r in rows if r["key"] in missing]
        prev_actions = {a["id"]: a for a in prev.get("actions", [])}
        out_rows = []
        for row in rows:
            if row["key"] in missing:
                continue  # decision of 2026-12-22: "treatment pending", listed apart; never blocks the others
            key, proposal = row["key"], draft["proposals"].get(row["key"])
            old = prev_rows.get(key)
            strategies = allowed_strategies(method, row)
            final = row["rating_validated"]
            if key in decisions:
                plan = _decision(key, decisions[key] if isinstance(decisions[key], dict) else {}, proposal, row,
                                 matrix, strategies, role_list, today)
                plan["lead_changed"] = True
            elif old and old.get("lead_changed") and old.get("result_key") == (proposal or {}).get("result_key"):
                plan = {k: old[k] for k in ("strategy", "combined_with", "reason", "document_needs", "avoid",
                                            "target", "target_na", "source")}
                plan["actions"] = [{k: v for k, v in prev_actions[a].items()
                                    if k not in ("id", "risks", "person", "person_name", "due", "flags")}
                                   for a in old["action_ids"] if a in prev_actions]
                plan["lead_changed"] = True  # the lead's plan is never undone by a re-confirm
            else:
                if proposal["strategy"] not in strategies:
                    raise hc.CaseError(f"{key}: the proposal's strategy is no longer allowed: write the treatment.",
                                       code="strategy")
                plan = {k: proposal[k] for k in ("strategy", "combined_with", "reason", "document_needs", "avoid",
                                                 "target")}
                plan.update(actions=[dict(a) for a in proposal["actions"]], target_na=False,
                            source=proposal["source"], lead_changed=False)
            kept = {}
            if old:
                for a in old["action_ids"]:
                    if a in prev_actions:
                        kept[_norm(prev_actions[a]["action"])] = prev_actions[a]
            _assign(key, plan["actions"], assign.get(key) if isinstance(assign.get(key), dict) else {}, kept, hb,
                    today, final)
            plan_basis = _basis_of(key, basis.get(key) if isinstance(basis.get(key), dict) else {},
                                   (old or {}).get("basis"), final)
            if key in owner_confirmations:
                if not final:
                    raise hc.CaseError(f"{key}: the risk owner validates the treatment once the rating is validated "
                                       "(step 17, decision Q7).", http_status=409, code="rating_not_validated")
                confirmation = hcur._owner_confirmation(owner_confirmations[key], key)
            elif old and old.get("owner_confirmation") and old.get("pair") == _pair_of(plan):
                confirmation = old["owner_confirmation"]
            else:
                confirmation = None
            pending_accept = plan["strategy"] == "accept"
            out_rows.append({
                "key": key, "name": row["name"], "origin": row["origin"], "priority": row["priority"],
                "inherent": row["inherent"], "current": row["current"], "provisional": row["provisional"],
                "rule": row["rule"], "urgent": row["urgent"], "requirements": row["requirements"],
                "risk_owner": row["owner"], "coordinator": {"key": lead.get("key"), "person": lead.get("person"),
                                                            "role": "coordinator (assessment lead)"},
                "strategy_meaning": STRATEGY_MEANING[plan["strategy"]],
                "notes": strategy_notes(plan["strategy"], plan["combined_with"]), **plan,
                "basis": {**plan_basis, "current_residual_risk": f"{row['current']['likelihood']} × "
                                                                 f"{row['current']['impact']} = {row['current']['level']}",
                          "appetite": row["rule"]["appetite"],
                          "mandatory_requirements": row["requirements"]},
                "final": final, "status": STATUS_OPEN if final else PROPOSAL,
                "acceptance_needed": (f"acceptance by {row['rule']['accepted_by_text']} ({row['rule']['methodology']})"
                                      if pending_accept else None),
                "owner_confirmation": confirmation, "pair": _pair_of(plan),
                "owner_state": (f"confirmed on behalf of {confirmation['owner']} by "
                                f"{lead.get('person') or 'the assessment lead'} ({confirmation['method']}, "
                                f"{confirmation['on']})") if confirmation else
                               ("awaiting the risk owner's validation" if final else
                                "the risk owner validates once the rating is validated (step 17)"),
                "existing_acceptances": existing.get(key, []),
                "result_key": (proposal or {}).get("result_key"), "rtp": (old or {}).get("rtp")})
        register = _number(out_rows, prev_actions)
        body = _plan_body(hb, matrix, method, out_rows, register, pending)
        return hcur._confirm(user, case, hb, "treatment", STAGE, body,
                             {"risks": len(out_rows), "final": sum(r["final"] for r in out_rows),
                              "pending": len(pending), "actions": len(body["actions"]),
                              "requests": len(body["requests"]), "findings": 0})


def needs_review_keys(hb) -> list[str]:
    """The risks whose AI proposal failed twice (state "needs review") and that hold no stored proposal."""
    state = (hb.get("ai_runs") or {}).get("hb18treat") or {}
    proposals = (hb.get("treatment_draft") or {}).get("proposals") or {}
    return [k for k, v in state.items() if v.get("state") == hr.NEEDS_REVIEW and k not in proposals]


def _number(rows: list[dict], prev_actions: dict) -> dict[str, dict]:
    """Stable RTP- and ACT- IDs (not in the handbook, approved): an action with the same text keeps its ID; the
    same action for several risks is one action linked to each."""
    taken = {r["rtp"] for r in rows if r.get("rtp")}
    n = max([int(x.split("-")[1]) for x in taken] or [0])
    for r in sorted(rows, key=lambda x: x["priority"]):
        if not r.get("rtp"):
            n += 1
            r["rtp"] = f"RTP-{n:03d}"
    by_text = {_norm(a["action"]): a["id"] for a in prev_actions.values()}
    last = max([int(i.split("-")[1]) for i in prev_actions] or [0])
    register: dict[str, dict] = {}
    for r in sorted(rows, key=lambda x: x["priority"]):
        ids = []
        for a in r["actions"]:
            norm = _norm(a["action"])
            existing = next((x for x in register.values() if _norm(x["action"]) == norm), None)
            if existing:
                existing["risks"].append(r["key"])
                ids.append(existing["id"])
                continue
            aid = by_text.get(norm)
            if not aid or aid in register:
                last += 1
                aid = f"ACT-{last:03d}"
            register[aid] = {"id": aid, **a, "risks": [r["key"]]}
            ids.append(aid)
        for a, aid in zip(r["actions"], ids):
            register[aid]["depends_on_ids"] = [ids[d] for d in a["depends_on"]]
        r["action_ids"] = ids
        r.pop("actions")
    rows.sort(key=lambda x: x["priority"])
    return register


def _plan_body(hb, matrix: dict, method: dict, rows: list[dict], register: dict[str, dict],
               pending: list[dict] | None = None) -> dict:
    pending = pending or []
    actions = sorted(register.values(), key=lambda a: a["id"])
    documents: dict[tuple, dict] = {}
    for r in rows:
        for d in r["document_needs"]:
            entry = documents.setdefault((d["kind"], _norm(d["title"])), {**d, "risks": [],
                                                                          "when": "drafted at steps 34-36 (HB p.20)"})
            entry["risks"].append(r["key"])
    requests, by_owner = [], {}
    for r in rows:
        if r["final"] and not r["owner_confirmation"]:
            by_owner.setdefault(r["risk_owner"]["key"], []).append(r)
    for owner, group in by_owner.items():
        requests.append({"key": f"R18-{len(requests) + 1}", "step": 18, "owner": owner, "records": [],
                         "text": ("Validate the treatment of " + ", ".join(r["key"] for r in group) + " (HB p.19: "
                                  "do not choose alone): the strategy, the target, the actions, their owners and "
                                  "deadlines."),
                         "source": "step 18 risk owner validation", "state": "requested",
                         "risks": [r["key"] for r in group]})
    return {"rows": rows, "actions": actions, "document_needs": list(documents.values()),
            "target_matrix": target_matrix(matrix, [{**r, "final": r["final"]} for r in rows]),
            "current_matrix": hctl.populated_matrix(matrix, [{"key": r["key"], "current": r["current"],
                                                              "provisional": r["provisional"]}
                                                             for r in sorted([*rows, *pending],
                                                                             key=lambda x: x["priority"])],
                                                    "current"),
            "pending": pending,
            "matrix": {"likelihood": [x["label"] for x in matrix["likelihood"]],
                       "impact": [x["label"] for x in matrix["impact"]], "grid": matrix["grid"],
                       "name": matrix["name"]},
            "methodology": {"ref_id": method["ref_id"], "version": method.get("version", 1)},
            "ratings_version": hb["ratings"]["version"], "requests": requests, "findings": [],
            "note": NO_REDUCTION}


# ------------------------------------------------------------------------------- existing acceptances (read only)
#
# Q5 (2026-12-22): an acceptance already recorded in the platform is shown, never changed. Code states whether it is in
# force at the reference date (R3), whether the step 16 evidence contradicts the linked controls its risk relies on,
# and whether its approver still has the authority for the current rating under the methodology in force. Deciding
# again is a new acceptance request of this stage (HB p.19: acceptance by an authorized owner).

DECIDE_AGAIN = ("the approver must decide again (HB p.19); this assessment does not change, revoke or expire the "
                "platform record (Q5)")


def _evidence_parts(row: dict, state: str) -> list[str]:
    text = (row.get("provisional") or "").removeprefix("provisional: ")
    return [p for p in text.split("; ") if p and f" {state}" in p]


def acceptance_verdict(ra, row: dict, hb, reference: str) -> dict:
    """One platform acceptance of one risk, as this assessment reads it (code only)."""
    approver = str(ra.approver) if ra.approver_id else "no approver"
    expiry = ra.expiry_date.isoformat() if ra.expiry_date else None
    if ra.state != "accepted":
        validity, valid = f"{ra.state}: not in force", False
    elif expiry and expiry < reference:
        validity, valid = f"expired on {expiry}", False
    else:
        validity, valid = (f"valid until {expiry}" if expiry else "valid (no expiry date)"), True
    contradicted, uncovered = _evidence_parts(row, "contradicted"), _evidence_parts(row, "not covered")
    justification = ra.justification or ""
    if contradicted:
        evidence = (f"its justification \"{justification}\" is contradicted by the evidence: "
                    + "; ".join(contradicted))
    elif uncovered:
        evidence = f"its justification \"{justification}\" is not verified: " + "; ".join(uncovered)
    else:
        evidence = f"its justification \"{justification}\" is not contradicted by the step 16 evidence"
    rule, level = row["rule"], row["current"]["level"]
    sponsor = stakeholder(hb, "sponsor")
    authority = None
    if rule["accepted_by"] == "not_acceptable":
        authority = f"the current rating {level} is not acceptable under {rule['methodology']}: treatment required"
    elif rule["accepted_by"] == "sponsor" and str(ra.approver_id or "") != str(sponsor.get("user_id") or ""):
        authority = (f"the current rating {level} exceeds the authority of its approver {approver}: under "
                     f"{rule['methodology']} the sponsor ({sponsor.get('person') or 'named in the RACI'}) decides")
    elif rule["accepted_by"] == "risk_owner" and str(ra.approver_id or "") not in (
            str(row["owner"].get("user_id") or ""), str(sponsor.get("user_id") or "")):
        authority = (f"its approver {approver} is not the risk owner ({row['owner'].get('person') or 'to confirm'}) "
                     f"who may accept {level} under {rule['methodology']}")
    again = (not valid) or bool(contradicted) or bool(authority)
    parts = [f"acceptance \"{ra.name}\" {validity}"]
    parts.append(("but " if valid and (contradicted or uncovered) else "") + evidence)
    if authority:
        parts.append(authority)
    if again:
        parts.append(DECIDE_AGAIN)
    return {"record_id": str(ra.pk), "name": ra.name, "state": ra.state, "approver": approver,
            "accepted_at": ra.accepted_at.date().isoformat() if ra.accepted_at else None, "expiry": expiry,
            "justification": justification, "valid": valid, "contradicted": contradicted, "not_covered": uncovered,
            "authority": authority, "decide_again": again, "text": "; ".join(parts) + "."}


def existing_acceptances(user, case, hb, rows: list[dict]) -> dict[str, list[dict]]:
    """The platform acceptances of the register's risks (read under the mandate, R1), by risk key."""
    from core.models import RiskAcceptance

    from . import handbook_current as hcur

    by_record = {r["record_id"]: r for r in rows if r["origin"] == "register" and r.get("record_id")}
    if not by_record:
        return {}
    readable = hcur._readable(user, RiskAcceptance)
    reference = reference_date(case)
    out: dict[str, list[dict]] = {}
    for ra in (RiskAcceptance.objects.filter(risk_scenarios__in=list(by_record)).distinct()
               .select_related("approver").prefetch_related("risk_scenarios").order_by("name")):
        if str(ra.pk) not in readable:
            continue
        for rs in ra.risk_scenarios.all():
            row = by_record.get(str(rs.pk))
            if row is not None:
                out.setdefault(row["key"], []).append(acceptance_verdict(ra, row, hb, reference))
    return out


# ------------------------------------------------------------------------------- acceptance requests (Q4)
#
# HB p.19: "Accept: formally tolerate eligible residual risk ... The authorized ... owner documents acceptance,
# reasons, remaining risk, monitoring and review. Acceptance is not ignoring the risk and cannot waive mandatory
# obligations." Record fields (HB p.47): risk; residual rating; justification; authority; approval date; conditions;
# expiry/review; monitoring. The request is a case ValidationFlow to the approver the methodology in force names for
# the current level (Q1); code refuses any other approver, a provisional rating (Q3), a rating the owner has not
# validated (Q7) and a level that is not acceptable. Nothing is written to RiskAcceptance or RiskScenario (Q4).

URGENT_LINE = "Level {level} is to be urgently addressed (HB p.12): acceptance by the sponsor only."
WAIVE_LINE = ("Acceptance cannot waive mandatory obligations (HB p.12, p.19): the related requirements {reqs} must "
              "still be met.")


def _required_approver(hb, row: dict) -> dict:
    rule = row["rule"]
    if rule["accepted_by"] == "not_acceptable":
        raise hc.CaseError(f"{row['key']}: a risk of level {row['current']['level']} is not acceptable under "
                           f"{rule['methodology']}: treat it.", http_status=409, code="not_acceptable")
    who = stakeholder(hb, "sponsor") if rule["accepted_by"] == "sponsor" else row["risk_owner"]
    if not who.get("user_id"):
        raise hc.CaseError(f"{row['key']}: no person is named as {rule['accepted_by_text']} for this risk (RACI).",
                           http_status=409, code="approver")
    return who


def _acceptance_fields(key: str, fields: dict, today) -> dict:
    fields = fields if isinstance(fields, dict) else {}
    out = {"justification": hp._short(fields.get("justification"), f"{key}: reasons for accepting", 20, 500),
           "remaining_risk": hp._short(fields.get("remaining_risk"), f"{key}: the remaining risk", 10, 300),
           "conditions": hp._short(fields.get("conditions"), f"{key}: the conditions of the acceptance", 5, 300),
           "monitoring": hp._short(fields.get("monitoring"), f"{key}: how the risk is monitored", 10, 300)}
    review = hp._date(fields.get("review_date"), f"{key}: review / expiry date")
    if review <= today:
        raise hc.CaseError(f"{key}: the review / expiry date must be after today.", code="dates")
    out["review_date"] = review.isoformat()
    return out


def acceptance_text(hb, row: dict, clean: dict, approver: dict, *, case_id, existing: list[dict]) -> str:
    cur, rule = row["current"], row["rule"]
    lines = [f"Risk acceptance request (SICO case {case_id}; handbook step 18)",
             f"Organization: {hb['inputs']['organization']['name']}",
             f"Risk: {row['key']} {row['name']} ({row['rtp']})",
             f"Residual rating (current, step 17): {cur['likelihood']} × {cur['impact']} = {cur['level']}",
             f"Inherent rating: {row['inherent']['likelihood']} × {row['inherent']['impact']} = "
             f"{row['inherent']['level']}",
             f"Authority ({rule['methodology']}): {rule['accepted_by_text']}; {rule['authority']}",
             f"Approver: {approver.get('person')}",
             f"Risk owner: {row['risk_owner'].get('person') or 'to confirm'}",
             f"Justification: {clean['justification']}",
             f"Remaining risk: {clean['remaining_risk']}",
             f"Conditions: {clean['conditions']}",
             f"Monitoring: {clean['monitoring']}",
             f"Review / expiry date: {clean['review_date']}"]
    if row.get("urgent"):
        lines.append(URGENT_LINE.format(level=cur["level"]))
    lines.append(WAIVE_LINE.format(reqs=", ".join(row["requirements"])) if row["requirements"]
                 else hr.OBLIGATIONS_LINE)
    for ra in existing:
        lines.append(f"Recorded platform acceptance (not changed by this request): {ra['text']}")
    return "\n".join(lines)


def request_acceptance(user, case_id, *, risk, fields=None, approver_id=None, notes: str = "") -> dict:
    """The lead asks the authorized approver to accept one risk whose confirmed treatment is "accept"."""
    from django.db import transaction

    from core.models import FlowEvent, ValidationFlow
    from iam.models import User

    from .models import EngagementExecution

    with transaction.atomic():
        case, hb = hs._locked(user, case_id)
        method = require_s7(case, hb)
        plan = hb.get("treatment")
        if not plan:
            raise hc.CaseError("Confirm the treatment plan first (step 18).", http_status=409,
                               code="treatment_required")
        row = next((r for r in plan["rows"] if r["key"] == risk), None)
        if row is None:
            raise hc.CaseError(f"{risk}: not a risk of the treatment plan.", code="risk")
        live = {r["key"]: r for r in risk_rows(hb, method, hr.matrix_view())}.get(risk)
        if live is None or live["current"] != row["current"] or live["rule"] != row["rule"]:
            raise hc.CaseError(f"{risk}: the rating or the methodology changed after the treatment plan: confirm the "
                               "plan again.", http_status=409, code="treatment_stale")
        if row["provisional"]:
            raise hc.CaseError(f"{risk}: the current rating is provisional ({row['provisional']}): no acceptance "
                               "until the controls are verified (Q3).", http_status=409, code="provisional")
        if not row["final"]:
            raise hc.CaseError(f"{risk}: the risk owner has not validated the rating (step 17): no acceptance yet "
                               "(Q7).", http_status=409, code="rating_not_validated")
        if row["strategy"] != "accept":
            raise hc.CaseError(f"{risk}: the confirmed strategy is {row['strategy']}: confirm the treatment as "
                               "\"accept\" first.", http_status=409, code="strategy_not_accept")
        who = _required_approver(hb, row)
        if approver_id and str(approver_id) != str(who["user_id"]):
            raise hc.CaseError(f"{risk}: only {who.get('person')} ({row['rule']['accepted_by_text']}, "
                               f"{row['rule']['methodology']}) may accept a {row['current']['level']} risk.",
                               http_status=403, code="approver_not_authorized")
        approver = User.objects.filter(pk=who["user_id"], is_active=True).first()
        if approver is None or approver.pk == user.pk:
            raise hc.CaseError(f"{risk}: the authorized approver's account is not available, or it is yours (no "
                               "self-approval).", http_status=409, code="approver")
        acceptances = hb.setdefault("acceptances", {})
        for fid, rec in acceptances.items():
            if rec["risk"] == risk:
                flow = ValidationFlow.objects.filter(pk=fid).first()
                if flow is not None and flow.status in hc.OPEN_STATUSES:
                    raise hc.CaseError(f"{risk}: the acceptance request {flow.ref_id} is still {flow.status}.",
                                       http_status=409, code="acceptance_open")
        today = timezone.localdate()
        clean = _acceptance_fields(risk, fields, today)
        existing = existing_acceptances(user, case, hb, [live]).get(risk, [])
        text = acceptance_text(hb, row, clean, who, case_id=case.pk, existing=existing)
        digest = hc.sha256(text)
        domain = hc.readable_domain(user, case.folder_id)
        flow = ValidationFlow.objects.create(folder=domain, requester=user, approver=approver,
                                             status=ValidationFlow.Status.SUBMITTED, request_notes=text,
                                             validation_deadline=date.fromisoformat(clean["review_date"]))
        FlowEvent.objects.create(validation_flow=flow, event_type=flow.status, event_actor=user,
                                 event_notes=("Risk acceptance request submitted from the SICO case."
                                              + (f" {notes.strip()}" if notes.strip() else "")), folder=flow.folder)
        EngagementExecution.objects.update_or_create(
            engagement=case, stage=hc.ACCEPTANCE_STAGE, batch_key=flow.ref_id,
            defaults=dict(status=EngagementExecution.Status.PREPARED, prepared_digest=digest,
                          prepared_result={"flow_id": str(flow.pk), "risk": risk, "fields": clean},
                          committed_digest="", committed_result={}, approved_by_id=""))
        acceptances[str(flow.pk)] = {
            "flow_id": str(flow.pk), "ref_id": flow.ref_id, "risk": risk, "requester_id": str(user.pk),
            "approver_id": str(approver.pk), "fields": clean, "rating": row["current"], "rule": row["rule"],
            "urgent": row["urgent"], "treatment_version": plan["version"], "valid_from": today.isoformat(),
            "valid_until": clean["review_date"], "sha256": digest, "submitted_at": hr._now()}
        hc._save_hb(case, hb)
    return acceptances[str(flow.pk)]


def acceptance_state(hb, record: dict) -> dict:
    """Whether an acceptance is in force: accepted by its approver, text unchanged, not past its review date, and
    the current rating still the one accepted (a new rating needs a new decision)."""
    from core.models import ValidationFlow

    flow = ValidationFlow.objects.filter(pk=record["flow_id"]).first()
    if flow is None:
        return {"in_force": False, "reason": "The acceptance record no longer exists."}
    hc.refresh_expiry(flow, record)
    if flow.status != "accepted":
        return {"in_force": False, "status": flow.status, "reason": f"{flow.ref_id} is {flow.status}."}
    accepted = flow.events.filter(event_type="accepted").order_by("-created_at").first()
    if str(flow.approver_id) != record["approver_id"] or accepted is None or accepted.event_actor_id != flow.approver_id:
        return {"in_force": False, "status": flow.status, "reason": "No acceptance by the authorized approver."}
    if hc.sha256(flow.request_notes or "") != record["sha256"]:
        return {"in_force": False, "status": flow.status, "reason": "The acceptance text changed after it was sent."}
    now = next((r for r in (hb.get("ratings") or {}).get("rows", []) if r["key"] == record["risk"]), None)
    if now is None or _pick(now["current"]) != record["rating"]:
        return {"in_force": False, "status": flow.status,
                "reason": "The current rating changed after the acceptance: the approver decides again."}
    return {"in_force": True, "status": flow.status, "accepted_at": accepted.created_at.isoformat(),
            "reason": f"Accepted by {hc._person(flow.approver)} until {record['valid_until']}."}


def acceptances_view(hb) -> list[dict]:
    from core.models import ValidationFlow

    out = []
    for fid, rec in (hb.get("acceptances") or {}).items():
        flow = ValidationFlow.objects.select_related("approver", "requester").filter(pk=fid).first()
        if flow is None:
            continue
        out.append({**hc.mandate_view(flow, rec), "risk": rec["risk"], "rating": rec["rating"],
                    "urgent": rec["urgent"], "state": acceptance_state(hb, rec)})
    return out
