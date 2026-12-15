# P5-T10 demo data for a manual review, written through the tenancy services (as the screens do).
# Run with: stack.sh demo   (does nothing if a tenant already exists). See README.md.
from core.utils import RoleCodename as RC
from iam.models import Role, User
from tenancy import services
from tenancy.boundary import selected_tenant
from tenancy.models import Tenant

U = {e.split("@")[0]: User.objects.get(email=e) for e in
     ["admin@e2e.test", "ncsc-admin@e2e.test", "bank-admin@e2e.test", "mof-user@e2e.test"]}
MODULES = ["compliance"]
EAD = [Role.objects.get(name=RC.ENTITY_ADMINISTRATOR)]

if not Tenant.objects.exists():
    ncsc = services.provision_tenant(U["admin"], name="NCSC", identifier="ncsc", initial_admin=U["ncsc-admin"],
                                     default_entity_name="Ministry of Finance", modules=MODULES)
    bank = services.provision_tenant(U["admin"], name="Banking Group", identifier="banking-group",
                                     initial_admin=U["bank-admin"], default_entity_name="Bank A", modules=MODULES)
    services.create_membership(U["admin"], tenant=ncsc, user=U["mof-user"], roles=EAD,
                               entities=[ncsc.default_entity], modules=MODULES)
    services.create_membership(U["admin"], tenant=bank, user=U["mof-user"], roles=EAD,
                               entities=[bank.default_entity], modules=MODULES)
    services.create_entity(U["ncsc-admin"], tenant=ncsc, name="Ministry of Health")
    mof = ncsc.default_entity
    with selected_tenant(ncsc.pk):
        cyber = services.create_unit(U["ncsc-admin"], entity=mof, name="Cybersecurity Department")
        soc = services.create_unit(U["ncsc-admin"], entity=mof, name="SOC", parent=cyber)
        head = services.create_position(U["ncsc-admin"], entity=mof, name="Head of SOC")
        services.create_assignment(U["ncsc-admin"],
                                   membership=U["mof-user"].tenant_memberships.get(tenant=ncsc),
                                   position=head, unit=soc)

for t in Tenant.objects.order_by("name"):
    print("TENANT", t.name, t.status, "| entities:", sorted(t.entities.values_list("name", flat=True)),
          "| members:", sorted((m.user.email, m.status, "all" if m.all_entities else "scoped")
                               for m in t.memberships.all()))
