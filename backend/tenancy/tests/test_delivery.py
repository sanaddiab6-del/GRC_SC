"""Multi-tenancy Phase 3 step 8 (design §6 notifications, integrations and audit; Q-P3-6, Q-P3-7,
Q-P3-17; P3-T11, P3-T12 delivery part, P3-T13 notification part, P3-T16)."""

from __future__ import annotations

import pytest

from core.models import AppliedControl, Evidence
from core.utils import RoleCodename as RC
from iam.models import Folder, UserGroup, RoleAssignment
from notifications.models import Notification, NotificationDeliveryLog, NotificationEvent
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.delivery import records_for_recipient, tenant_id_for_audit
from tenancy.models import TenantMembership

from .helpers import make_folder, make_platform_admin, make_user, role, token_client

pytestmark = pytest.mark.django_db
MODULES = ["compliance", "asset_management", "control_management", "policy_management",
           "evidence_management", "findings_remediation"]


@pytest.fixture
def world():
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=MODULES)
    both = make_user("both")
    services.create_membership(admin, tenant=ncsc, user=both, roles=[role(RC.READER)], all_entities=True,
                               modules=MODULES)
    services.create_membership(admin, tenant=bank, user=both, roles=[role(RC.READER)],
                               entities=[bank.default_entity], modules=MODULES)
    legacy = make_folder("Legacy domain")
    legacy_user = make_user("legacy")
    group = UserGroup.objects.create(name="legacy-dm", folder=legacy)
    ra = RoleAssignment.objects.create(user_group=group, role=role(RC.DOMAIN_MANAGER), folder=legacy,
                                       is_recursive=True)
    ra.perimeter_folders.add(legacy)
    group.user_set.add(legacy_user)
    return dict(admin=admin, ncsc=ncsc, bank=bank, ncsc_admin=ncsc_admin, bank_admin=bank_admin, both=both,
                legacy=legacy, legacy_user=legacy_user, mof=ncsc.default_entity.folder,
                bank_folder=bank.default_entity.folder)


def _fan_out(folder, name="Evidence"):
    from notifications.tasks import fan_out_notifications

    evidence = Evidence.objects.create(name=name, folder=folder)
    event = NotificationEvent.objects.filter(object_id=evidence.id).latest("created_at")
    fan_out_notifications.call_local(str(event.id))
    return event, set(Notification.objects.filter(event=event).values_list("user_id", flat=True))


def test_fan_out_reaches_only_users_who_may_view_the_record(world):  # P3-T11
    w = world
    _, recipients = _fan_out(w["mof"])
    assert w["ncsc_admin"].id in recipients and w["both"].id in recipients
    assert w["admin"].id not in recipients  # F2: the platform administrator gets no tenant event
    assert w["bank_admin"].id not in recipients and w["legacy_user"].id not in recipients
    _, recipients = _fan_out(w["legacy"])
    assert w["legacy_user"].id in recipients and w["admin"].id in recipients  # legacy unchanged
    assert w["ncsc_admin"].id not in recipients


def test_event_without_folder_has_no_recipient(world):  # Q-P3-17 (b)
    from notifications.tasks import fan_out_notifications

    event = NotificationEvent.objects.create(event_type="evidence.created", object_type="evidence",
                                             object_id=w_id(), object_name="x", folder=None, payload={})
    fan_out_notifications.call_local(str(event.id))
    assert not Notification.objects.filter(event=event).exists()


def w_id():
    import uuid

    return uuid.uuid4()


def test_suspended_membership_stops_queued_delivery(world):  # P3-T12, §6 (d)
    from notifications.tasks import deliver_email_notification

    w = world
    event, recipients = _fan_out(w["mof"])
    notification = Notification.objects.get(event=event, user=w["both"])
    services.set_membership_status(w["admin"], TenantMembership.objects.get(tenant=w["ncsc"], user=w["both"]),
                                   TenantMembership.Status.SUSPENDED)
    deliver_email_notification.call_local(str(notification.id))
    assert NotificationDeliveryLog.objects.filter(
        notification=notification, channel=NotificationDeliveryLog.Channel.EMAIL,
        status=NotificationDeliveryLog.DeliveryStatus.SKIPPED).exists()


def test_in_app_list_follows_the_selected_tenant(world):  # §6 (b), P3-T13
    w = world
    ncsc_event, _ = _fan_out(w["mof"], "NCSC evidence")
    bank_event, _ = _fan_out(w["bank_folder"], "Bank evidence")

    def listed(tenant):
        body = token_client(w["both"], tenant).get("/api/notifications/").json()
        return {n["event"]["object_name"] for n in body["results"]}, body["unread_count"]

    names, unread = listed(w["ncsc"])
    assert "NCSC evidence" in names and "Bank evidence" not in names and unread == 1
    names, unread = listed(w["bank"])
    assert "Bank evidence" in names and "NCSC evidence" not in names and unread == 1
    names, unread = listed(None)
    assert names == set() and unread == 0
    count = token_client(w["both"], w["ncsc"]).get("/api/notifications/unread-count/").json()
    assert count["unread_count"] == 1


def test_reminders_hold_only_records_the_recipient_may_view(world):  # P3-T11, Q-P3-6, Q-P3-17 (a)
    w = world
    mof_control = AppliedControl.objects.create(name="MoF control", folder=w["mof"])
    bank_control = AppliedControl.objects.create(name="Bank control", folder=w["bank_folder"])
    legacy_control = AppliedControl.objects.create(name="Legacy control", folder=w["legacy"])
    records = [mof_control, bank_control, legacy_control]
    assert records_for_recipient(w["both"].email, records) == records[:2] + [legacy_control]
    assert records_for_recipient(w["ncsc_admin"].email, records) == [mof_control, legacy_control]
    assert records_for_recipient(w["admin"].email, records) == [legacy_control]  # F2
    assert records_for_recipient("team-mailbox@example.test", records) == [legacy_control]
    services.set_membership_status(w["admin"], TenantMembership.objects.get(tenant=w["ncsc"], user=w["both"]),
                                   TenantMembership.Status.SUSPENDED)
    assert records_for_recipient(w["both"].email, records) == [bank_control, legacy_control]


def test_reminder_task_narrows_the_list(world, monkeypatch, settings):
    from core import tasks

    w = world
    settings.EMAIL_HOST, settings.EMAIL_PORT, settings.DEFAULT_FROM_EMAIL = "smtp", 25, "grc@example.test"
    monkeypatch.setattr(tasks.GlobalSettings.objects, "get",
                        lambda **kw: type("G", (), {"value": {"notifications_enable_mailing": True}})())
    records = [AppliedControl.objects.create(name="Bank control", folder=w["bank_folder"])]
    assert tasks.check_email_configuration(w["ncsc_admin"].email, records) is False
    records = [AppliedControl.objects.create(name="MoF control", folder=w["mof"]),
               AppliedControl.objects.create(name="Bank control 2", folder=w["bank_folder"])]
    assert tasks.check_email_configuration(w["ncsc_admin"].email, records) is True
    assert [r.name for r in records] == ["MoF control"]
    assert tasks.check_email_configuration(w["ncsc_admin"].email, []) is True  # no record: unchanged


def test_webhook_goes_only_to_owners_who_may_view(world, monkeypatch, settings):  # P3-T16, F6
    from webhooks import service
    from webhooks.models import WebhookEndpoint, WebhookEventType

    w = world
    monkeypatch.setattr(service, "ff_is_enabled", lambda flag: True)
    settings.WEBHOOK_ALLOW_PRIVATE_IPS = True  # no DNS in the test container
    sent = []
    # webhook sends are scheduled on commit as lambdas bound to the endpoint id (e_id=...)
    monkeypatch.setattr(service.transaction, "on_commit",
                        lambda fn, *a, **k: sent.append(fn) if fn.__defaults__ else None)
    event_type, _ = WebhookEventType.objects.get_or_create(name="appliedcontrol.created")
    endpoint = WebhookEndpoint.objects.create(name="NCSC hook", owner=w["ncsc_admin"].actor, url="https://127.0.0.1/hook",
                                              secret="s", folder=w["mof"])
    endpoint.event_types.add(event_type)  # no target folders: today every folder's events
    service.dispatch_webhook_event(AppliedControl.objects.create(name="Bank", folder=w["bank_folder"]), "created")
    assert sent == []
    service.dispatch_webhook_event(AppliedControl.objects.create(name="MoF", folder=w["mof"]), "created")
    assert len(sent) == 1


def test_audit_entries_carry_the_tenant_id(world):  # Q-P3-7
    from auditlog.models import LogEntry
    from django.contrib.contenttypes.models import ContentType

    w = world
    control = AppliedControl.objects.create(name="Audited", folder=w["mof"])
    legacy_control = AppliedControl.objects.create(name="Audited legacy", folder=w["legacy"])
    entry = LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(AppliedControl),
                                    object_pk=str(control.pk)).latest("timestamp")
    assert (entry.additional_data or {}).get("tenant_id") == str(w["ncsc"].pk)
    legacy_entry = LogEntry.objects.filter(object_pk=str(legacy_control.pk)).latest("timestamp")
    assert "tenant_id" not in (legacy_entry.additional_data or {})
    membership_entries = LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(TenantMembership),
        object_pk=str(TenantMembership.objects.get(tenant=w["bank"], user=w["both"]).pk))
    assert membership_entries.count() >= 2  # create, then the roles (many-to-many) change
    assert {e.additional_data["tenant_id"] for e in membership_entries} == {str(w["bank"].pk)}
    assert tenant_id_for_audit(w["ncsc"]) == str(w["ncsc"].pk)
