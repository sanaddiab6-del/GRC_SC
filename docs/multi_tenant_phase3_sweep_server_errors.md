# Multi-tenancy Phase 3 — server errors seen by the URL sweep (pre-existing, not tenancy)

Recorded on 2026-12-13 at the user's request, when Phase 3 was accepted. **Not fixed now.**

## Where they come from

The Phase 3 URL sweep (`backend/tenancy/tests/test_isolation_api.py`, P3-T3, commit 50e7af1) calls
every route of the URL resolver with the other tenant's ids in the path, the body and the filters.
In each direction (Banking Group → NCSC and NCSC → Banking Group) the same **89 calls** raised an
unhandled exception (the test client reports it as status 599; a live server answers 500).

- None of them is a tenancy issue: none returned any data, and the sweep's leak, change, link and
  path-id checks all passed (P3-T2/T3 green).
- They are in code paths Phase 3 did not change, and the causes are visible in the messages:
  - `FieldError: Cannot resolve keyword 'name'` (46): the sweep sends `?search=`; the default
    `search_fields = ["name", "description"]` of `BaseModelViewSet` (`core/views.py:701`) is applied
    to models that have no `name`. The same routes answer normally without `search`.
  - `ValueError: Serializer … not found` (actors, workflow case events and approval steps): the
    viewset names a serializer class that does not exist.
  - `TypeError: …get_serializer_class() got an unexpected keyword argument 'action'` (library
    `object/` actions).
  - `DoesNotExist: Permission matching query does not exist` (SSO settings): a permission row that
    the test database (built with `--nomigrations`) does not contain.
  - The rest: a missing `get_preferences` on `User`, `status` used before assignment in the
    findings-assessment report actions, a view returning no `Response` (`duplicate`), a
    `FieldsRelatedField` without `to_internal_value`, a `KeyError` on a missing body field,
    DORA export without an LEI, SAML with an unregistered provider.

## The list (one direction; ids replaced by `{id}`; 64 distinct calls, 89 in total)

| Count | Method | Route | Exception (first 120 characters) |
|---:|---|---|---|
| 2 | GET | `/api/accounts/saml/x/metadata/` | ValueError: Provider 'None' is not registered. |
| 2 | GET | `/api/accounts/saml/x/sls/` | ValueError: Provider 'None' is not registered. |
| 2 | GET | `/api/actors/{id}/object/` | ValueError: Serializer ActorWriteSerializer not found in any provided modules |
| 1 | GET | `/api/ebios-rm/kill-chains/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: antecedents, created_at, elementary_action, elementar |
| 1 | GET | `/api/ebios-rm/kill-chains/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: antecedents, created_at, elementary_action, elementar |
| 1 | GET | `/api/ebios-rm/kill-chains/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: antecedents, created_at, elementary_action, elementar |
| 1 | GET | `/api/ebios-rm/kill-chains/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: antecedents, created_at, elementary_action, elementar |
| 1 | GET | `/api/ebios-rm/operational-scenarios/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attack_path, attack_path_id, created_at, ebios_rm_stu |
| 1 | GET | `/api/ebios-rm/operational-scenarios/{id}/likelihood/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attack_path, attack_path_id, created_at, ebios_rm_stu |
| 1 | GET | `/api/ebios-rm/operational-scenarios/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attack_path, attack_path_id, created_at, ebios_rm_stu |
| 1 | GET | `/api/ebios-rm/operational-scenarios/{id}/risk-matrix/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attack_path, attack_path_id, created_at, ebios_rm_stu |
| 1 | GET | `/api/ebios-rm/operational-scenarios/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attack_path, attack_path_id, created_at, ebios_rm_stu |
| 1 | GET | `/api/ebios-rm/operational-scenarios/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attack_path, attack_path_id, created_at, ebios_rm_stu |
| 1 | GET | `/api/ebios-rm/ro-to/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: activity, created_at, ebios_rm_study, ebios_rm_study_ |
| 1 | GET | `/api/ebios-rm/ro-to/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: activity, created_at, ebios_rm_study, ebios_rm_study_ |
| 1 | GET | `/api/ebios-rm/ro-to/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: activity, created_at, ebios_rm_study, ebios_rm_study_ |
| 1 | GET | `/api/ebios-rm/ro-to/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: activity, created_at, ebios_rm_study, ebios_rm_study_ |
| 1 | GET | `/api/ebios-rm/stakeholders/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: applied_controls, attack_paths, category, category_id |
| 1 | GET | `/api/ebios-rm/stakeholders/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: applied_controls, attack_paths, category, category_id |
| 1 | GET | `/api/ebios-rm/stakeholders/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: applied_controls, attack_paths, category, category_id |
| 1 | GET | `/api/ebios-rm/stakeholders/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: applied_controls, attack_paths, category, category_id |
| 2 | GET | `/api/entities/generate_dora_roi/` | ValueError: Cannot generate DORA RoI export: main entity has no LEI. The entityID parameter requires a valid LEI (EBA Fi |
| 1 | GET | `/api/evidence-revisions/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attachment, attachment_hash, created_at, evidence, ev |
| 1 | GET | `/api/evidence-revisions/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attachment, attachment_hash, created_at, evidence, ev |
| 1 | GET | `/api/evidence-revisions/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attachment, attachment_hash, created_at, evidence, ev |
| 1 | GET | `/api/evidence-revisions/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: attachment, attachment_hash, created_at, evidence, ev |
| 2 | GET | `/api/findings-assessments/{id}/md/` | UnboundLocalError: cannot access local variable 'status' where it is not associated with a value |
| 2 | GET | `/api/findings-assessments/{id}/pdf/` | UnboundLocalError: cannot access local variable 'status' where it is not associated with a value |
| 2 | GET | `/api/integrations/configs/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: created_at, credentials, folder, folder_id, id, is_ac |
| 2 | GET | `/api/integrations/configs/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: created_at, credentials, folder, folder_id, id, is_ac |
| 2 | GET | `/api/integrations/configs/{id}/remote-objects/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: created_at, credentials, folder, folder_id, id, is_ac |
| 2 | GET | `/api/integrations/configs/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: created_at, credentials, folder, folder_id, id, is_ac |
| 1 | GET | `/api/integrations/configs/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: created_at, credentials, folder, folder_id, id, is_ac |
| 4 | GET | `/api/loaded-libraries/{id}/object/` | TypeError: LoadedLibraryViewSet.get_serializer_class() got an unexpected keyword argument 'action' |
| 1 | GET | `/api/pmbok/accreditations/{id}/cascade-info/` | FieldError: Unsupported lookup 'icontains' for ForeignKey or join on the field not permitted. |
| 1 | GET | `/api/pmbok/accreditations/{id}/object/` | FieldError: Unsupported lookup 'icontains' for ForeignKey or join on the field not permitted. |
| 1 | GET | `/api/pmbok/accreditations/{id}/` | FieldError: Unsupported lookup 'icontains' for ForeignKey or join on the field not permitted. |
| 1 | GET | `/api/pmbok/accreditations/` | FieldError: Unsupported lookup 'icontains' for ForeignKey or join on the field not permitted. |
| 1 | GET | `/api/requirement-assignments/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: actor, compliance_assessment, compliance_assessment_i |
| 1 | GET | `/api/requirement-assignments/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: actor, compliance_assessment, compliance_assessment_i |
| 1 | GET | `/api/requirement-assignments/{id}/requirements_list/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: actor, compliance_assessment, compliance_assessment_i |
| 1 | GET | `/api/requirement-assignments/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: actor, compliance_assessment, compliance_assessment_i |
| 1 | GET | `/api/requirement-assignments/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: actor, compliance_assessment, compliance_assessment_i |
| 1 | GET | `/api/resilience/escalation-thresholds/{id}/cascade-info/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: asset_assessment, asset_assessment_id, created_at, fo |
| 1 | GET | `/api/resilience/escalation-thresholds/{id}/object/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: asset_assessment, asset_assessment_id, created_at, fo |
| 1 | GET | `/api/resilience/escalation-thresholds/{id}/quali_impact/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: asset_assessment, asset_assessment_id, created_at, fo |
| 1 | GET | `/api/resilience/escalation-thresholds/{id}/risk-matrix/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: asset_assessment, asset_assessment_id, created_at, fo |
| 1 | GET | `/api/resilience/escalation-thresholds/{id}/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: asset_assessment, asset_assessment_id, created_at, fo |
| 1 | GET | `/api/resilience/escalation-thresholds/` | FieldError: Cannot resolve keyword 'name' into field. Choices are: asset_assessment, asset_assessment_id, created_at, fo |
| 2 | GET | `/api/settings/sso/cascade-info/` | DoesNotExist: Permission matching query does not exist. |
| 2 | GET | `/api/settings/sso/object/` | DoesNotExist: Permission matching query does not exist. |
| 2 | GET | `/api/settings/sso/` | DoesNotExist: Permission matching query does not exist. |
| 4 | GET | `/api/stored-libraries/{id}/object/` | TypeError: StoredLibraryViewSet.get_serializer_class() got an unexpected keyword argument 'action' |
| 2 | GET | `/api/user-preferences/` | AttributeError: 'User' object has no attribute 'get_preferences' |
| 2 | GET | `/api/workflow-case-approval-steps/{id}/object/` | ValueError: Serializer WorkflowCaseApprovalStepWriteSerializer not found in any provided modules |
| 4 | GET | `/api/workflow-case-events/{id}/object/` | ValueError: Serializer WorkflowCaseEventWriteSerializer not found in any provided modules |
| 2 | GET | `/api/workflow-case-events/` | ValueError: Serializer WorkflowCaseEventReadSerializer not found in any provided modules |
| 1 | PATCH | `/api/settings/sso/` | DoesNotExist: Permission matching query does not exist. |
| 1 | POST | `/api/iam/password-reset/` | KeyError: 'email' |
| 1 | POST | `/api/requirement-nodes/` | NotImplementedError: FieldsRelatedField.to_internal_value() must be implemented for field . If you do not need to suppor |
| 1 | POST | `/api/risk-assessments/{id}/duplicate/` | AssertionError: Expected a Response, HttpResponse or StreamingHttpResponse to be returned from the view, but recei |
| 1 | POST | `/api/workflow-case-approval-steps/` | ValueError: Serializer WorkflowCaseApprovalStepWriteSerializer not found in any provided modules |
| 1 | POST | `/api/workflow-case-events/` | ValueError: Serializer WorkflowCaseEventWriteSerializer not found in any provided modules |
| 1 | PUT | `/api/settings/sso/` | DoesNotExist: Permission matching query does not exist. |
