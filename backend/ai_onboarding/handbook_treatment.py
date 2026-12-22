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

from django.utils import timezone

from . import handbook_case as hc
from . import handbook_controls as hctl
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


def overview(case, hb) -> dict:
    """What the page shows before any proposal: the gate, the risks in priority order and the banner."""
    try:
        method = require_s7(case, hb)
    except hc.CaseError as exc:
        return {"ready": False, "reason": str(exc), "code": exc.code}
    matrix = hr.matrix_view()
    rows = risk_rows(hb, method, matrix)
    return {"ready": True, "methodology": {"ref_id": method["ref_id"], "version": method.get("version", 1)},
            "rows": rows, "banner": banner(rows), "strategies": [
                {"key": k, "meaning": STRATEGY_MEANING[k]} for k in method["fields"]["treatment_options"]],
            "note": NO_REDUCTION, "reference_date": reference_date(case)}


def reference_date(case) -> str:
    """The assessment's reference date (rule R3), recorded with the approved scope."""
    return hs.scope_state(case).get("reference_date") or timezone.localdate().isoformat()


def treatment_view(user, case, hb) -> dict:
    if not hb.get("ratings"):
        return {"treatment_overview": None}
    return {"treatment_overview": overview(case, hb)}

