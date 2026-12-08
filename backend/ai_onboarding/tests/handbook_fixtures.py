"""Test helper: a handbook case with an ACCEPTED mandate (rule R1), built through the real service
(objective approved by the requester, mandate accepted by a different user, native ValidationFlow)."""
from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from ai_onboarding import handbook_case as hc

FIELDS = {
    "sponsor": "The executive sponsor sponsors this assessment and acknowledges its objective.",
    "authority": "The assessment team requests records under the authority of the executive sponsor.",
    "confidentiality": "Records and results are kept confidential to the assessment team and the sponsor.",
    "access_boundaries": "In scope: policies, registers and record exports for the assessment.\n"
                         "Out of bounds: production changes and data not needed for the assessment.",
    "testing_permissions": "Allowed tests: reading records, sampling and interviews.\n"
                           "Needs further approval: technical or intrusive tests such as scanning.",
    "escalation": "Refused access or serious weaknesses are escalated to the executive sponsor.",
}


def start_case_with_objective(user, domain, framework):
    case = hc.start_case(user, domain_id=domain.pk, framework_id=framework.pk, assessment_type="compliance_gap",
                         assessment_type_label="Compliance gap assessment",
                         objective_text="Management needs to know where we stand against the framework before "
                                        "the budget decision.")
    hc.approve_objective(user, case.pk, text="Assess the organization against the framework to support the "
                                             "budget decision of management.",
                         expected_outputs=["Gap register", "Risk register", "Remediation plan"])
    return case


def submit_mandate(user, case, approver, days=90):
    hc.submit_mandate(user, case.pk, fields=FIELDS, approver_id=approver.pk,
                      valid_until=timezone.localdate() + timedelta(days=days))
    case.refresh_from_db()
    return case.plan["handbook"]["mandate"]["flow_id"]


def grant_mandate(user, domain, framework, approver):
    """A case for (user, domain) whose mandate `approver` accepted. Returns (case, flow_id)."""
    case = start_case_with_objective(user, domain, framework)
    flow_id = submit_mandate(user, case, approver)
    hc.decide_mandate(approver, flow_id, decision="accept")
    return case, flow_id
