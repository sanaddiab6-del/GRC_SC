# Multi-tenancy Phase 6, P6-T15 (docs/multi_tenant_phase6_design.md §9.3): data for the workspace
# scenario, added on top of `demo` (run `demo` first). Written through the tenancy services; one
# synthetic applied control per entity, one existing (legacy) domain. Run with: stack.sh workspaces
# The password is read from the environment of the backend container call (see stack.sh).
import os

from core.models import AppliedControl
from core.utils import RoleCodename as RC
from iam.models import Folder, Role, RoleAssignment, User, UserGroup
from tenancy import services
from tenancy.models import Tenant

PW = os.environ["E2E_PASSWORD"]
# applied controls belong to control_management and the dashboard counters to dashboards_reports
# (tenancy/modules.py): both tenants get them, and so do the memberships created here
MODULES = ["compliance", "control_management", "dashboards_reports"]
READER = [Role.objects.get(name=RC.READER)]
admin = User.objects.get(email="admin@e2e.test")
ncsc, bank = Tenant.objects.get(identifier="ncsc"), Tenant.objects.get(identifier="banking-group")
entity = {e.name: e for e in [*ncsc.entities.all(), *bank.entities.all()]}


def user(email):
    u = User.objects.filter(email=email).first() or User.objects.create_user(email=email, password=PW)
    User.objects.filter(pk=u.pk).update(first_login=False)
    return u


if not User.objects.filter(email="multi@e2e.test").exists():
    ncsc, bank = (services.update_tenant(admin, t, modules=sorted(set(t.modules) | set(MODULES))) for t in (ncsc, bank))
    multi, mof_only, legacy_user = user("multi@e2e.test"), user("mof-only@e2e.test"), user("legacy@e2e.test")
    # two workspaces: NCSC (all entities) and Banking Group (Bank A)
    services.create_membership(admin, tenant=ncsc, user=multi, roles=READER, all_entities=True, modules=MODULES)
    services.create_membership(admin, tenant=bank, user=multi, roles=READER, entities=[entity["Bank A"]],
                               modules=MODULES)
    # one workspace, one entity
    services.create_membership(admin, tenant=ncsc, user=mof_only, roles=READER,
                               entities=[entity["Ministry of Finance"]], modules=MODULES)
    for name, tag in (("Ministry of Finance", "MoF"), ("Ministry of Health", "MoH"), ("Bank A", "Bank A")):
        AppliedControl.objects.create(name=f"{tag} E2E control", folder=entity[name].folder)
    # an existing domain outside every tenant, reached through an ordinary role assignment
    legacy = Folder.objects.create(name="Legacy Domain", parent_folder=Folder.get_root_folder(),
                                   content_type=Folder.ContentType.DOMAIN, create_iam_groups=False)
    group = UserGroup.objects.create(name="legacy-domain-managers", folder=legacy)
    ra = RoleAssignment.objects.create(user_group=group, role=Role.objects.get(name=RC.DOMAIN_MANAGER),
                                       folder=legacy, is_recursive=True)
    ra.perimeter_folders.add(legacy)
    group.user_set.add(legacy_user)
    AppliedControl.objects.create(name="Legacy E2E control", folder=legacy)

for c in AppliedControl.objects.order_by("name"):
    print("CONTROL", c.name, "|", c.folder.name)
for u in User.objects.filter(email__in=["multi@e2e.test", "mof-only@e2e.test", "legacy@e2e.test"]):
    print("USER", u.email, sorted((m.tenant.name, "all" if m.all_entities else "scoped")
                                  for m in u.tenant_memberships.all()))
