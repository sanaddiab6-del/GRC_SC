"""Multi-tenancy Phase 3, API sweeps over every route of the URL resolver (design §6, §7, §10).

P3-T2  every list endpoint, per actor: no record of the other tenant (and none of either tenant for
       the platform administrator or a legacy-domain user). P3-T13: the two-tenant user switches.
P6-T5  (Phase 6) the workspaces route, and every list endpoint with an entity selected: no record
       of the other tenant, and nothing that the same caller does not see without the entity.
P3-T3  every route called with the other tenant's ids in the path, the body and the filters:
       refused, no data of the other tenant in any answer, no row of the other tenant changed and
       no new link to it. Search (P3-T8), dashboards `?folder=` (P3-T9) and evidence attachments
       (P3-T7) are routes of the sweep.

Records: one row of every model that has an API serializer, built from the model's fields inside
each tenant (a model whose required fields cannot be filled generically is reported, not hidden).
Every text field carries the tenant's marker, so a leak in any field of any answer is found.
"""

from __future__ import annotations

import io
import json
import re
import uuid
import zipfile
from datetime import date, timedelta

import pytest
from django.db import models, transaction
from django.utils import timezone

from core.utils import RoleCodename as RC
from iam.models import Folder, RoleAssignment, User, UserGroup
from tenancy import services
from tenancy.boundary import is_platform_catalogue, selected_tenant
from tenancy.models import TenantEntity
from tenancy.modules import MODULE_KEYS

from .helpers import make_folder, make_platform_admin, make_user, role, token_client
from .test_inventory import _serialized_models

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _webhook_test_host(settings):
    settings.WEBHOOK_ALLOW_PRIVATE_IPS = True  # the sweep endpoint points at 127.0.0.1, never called out



MARK = {"ncsc": "zqncsc7mark", "bank": "zqbank7mark"}
SKIP_MODELS = {  # identity and tenancy administration: provisioned by the services, not generic
    "iam.folder", "iam.user", "iam.usergroup", "iam.role", "iam.roleassignment",
    "iam.personalaccesstoken", "tenancy.tenant", "tenancy.tenantentity", "tenancy.tenantmembership",
    # Libraries are created only in the root by the library loader (a move to a tenant folder is
    # refused, F4): a shared catalogue (B5), never a tenant record.
    "core.storedlibrary", "core.loadedlibrary",
}
# Routes that serve no tenant data and are excluded from the sweep, with the reason.
SKIP_ROUTES = {
    "api/schema/": "OpenAPI schema generation (static, about a minute per call)",
    "api/schema/swagger-ui/": "static page", "api/schema/redoc/": "static page",
}
WRITE = ("post", "put", "patch", "delete")
# The platform administrator's directory: every user and actor (B6 root exception) and the tenancy
# administration records (B7). Ids and e-mails there are expected; record markers never are.
PLATFORM_ADMIN_DIRECTORY = ("/api/users/", "/api/actors/", "/api/tenancy/")
ID_KEYS = ("pk", "id", "uuid", "object_id")
# Path parameters that name no record: the login provider of the SSO routes (allauth).
NON_RECORD_PARAMS = {"provider_id"}
# The existing refusal of the report actions (status 200 kept as is, Q-P3-19): no data.
REFUSED_BODY = b'{"error":"Permission denied"}'
FILTER_KEYS = ("folder", "perimeter", "id", "id__in", "folder__in", "perimeter__in", "domain",
               "compliance_assessment", "risk_assessment", "framework", "owner", "assets", "entity")


# ------------------------------------------------------------------------------------- world

def _value(field, tag: str, n: int):
    if field.choices:
        first = field.choices[0][1]
        return field.choices[0][1][0][0] if isinstance(first, (list, tuple)) else field.choices[0][0]
    if isinstance(field, models.EmailField):
        return f"{tag}{n}@example.test"
    if isinstance(field, models.URLField):
        return f"https://example.test/{tag}{n}"
    if isinstance(field, models.GenericIPAddressField):
        return "127.0.0.1"
    if isinstance(field, (models.CharField, models.TextField)):
        text = f"{tag} {field.name} {n}"
        return text[: field.max_length] if field.max_length else text
    if isinstance(field, models.BooleanField):
        return False
    if isinstance(field, (models.IntegerField, models.DecimalField, models.FloatField)):
        return 1
    if isinstance(field, models.DateTimeField):
        return timezone.now()
    if isinstance(field, models.DateField):
        return date.today()
    if isinstance(field, models.DurationField):
        return timedelta(days=1)
    if isinstance(field, models.UUIDField):
        return uuid.uuid4()
    if type(field).__name__ == "ArrayField":
        return []
    if isinstance(field, models.JSONField):
        return {}
    return None


def _label(label):
    from django.apps import apps

    return apps.get_model(label)


def _ct(label):
    from django.contrib.contenttypes.models import ContentType

    return ContentType.objects.get_for_model(_label(label))


# Fields a generic value cannot satisfy (a model's own validation needs them): set as the
# application sets them. Each gives keyword values from the builder of the same tenant.
OVERRIDES = {
    "core.riskmatrix": lambda b: {"json_definition": __import__("test_fixtures").RISK_MATRIX_JSON_DEFINITION},
    "core.comment": lambda b: {"applied_control": b.get(_label("core.appliedcontrol"))},
    "core.tasknode": lambda b: {"task_template": b.get(_label("core.tasktemplate"))},
    "metrology.builtinmetricsample": lambda b: {
        "content_type": _ct("core.asset"), "object_id": b.get(_label("core.asset")).pk},
    "metrology.dashboardwidget": lambda b: {"metric_instance": b.get(_label("metrology.metricinstance"))},
    "webhooks.webhookendpoint": lambda b: {"url": "https://127.0.0.1/sweep-hook"},
}


class Builder:
    """One row of a model inside a tenant folder, its required parents built in the same folder."""

    def __init__(self, key: str, folder: Folder, user: User):
        self.key, self.folder, self.user = key, folder, user
        self.made: dict = {}
        self.failed: dict = {}
        self.n = 0

    def get(self, model, depth: int = 0):
        label = model._meta.label_lower
        if label in self.made:
            return self.made[label]
        if model is Folder:
            return self.folder
        if model is User:
            return self.user
        if label == "core.actor":
            actor = model.objects.filter(user=self.user).first()
            if actor is not None:
                self.made[label] = actor
            return actor
        if is_platform_catalogue(model) or label in SKIP_MODELS or depth > 6 or label in self.failed:
            return None
        self.n += 1
        try:
            fixed = OVERRIDES[label](self) if label in OVERRIDES else {}
        except Exception as exc:  # noqa: BLE001 - reported in the coverage numbers
            self.failed[label] = f"override: {type(exc).__name__}: {exc}"
            return None
        kwargs = dict(fixed)
        for field in model._meta.concrete_fields:
            if field.primary_key or field.auto_created or getattr(field, "auto_now", False) \
                    or getattr(field, "auto_now_add", False) or field.name in fixed \
                    or field.attname in fixed:
                continue
            if field.is_relation:
                if field.related_model is Folder and field.name in ("folder", "parent_folder"):
                    kwargs[field.name] = self.folder
                    continue
                if field.null or field.has_default():
                    continue
                parent = self.get(field.related_model, depth + 1)
                if parent is None:
                    self.failed[label] = f"required {field.name} -> {field.related_model._meta.label_lower}"
                    return None
                kwargs[field.name] = parent
                continue
            text = isinstance(field, (models.CharField, models.TextField)) and not field.choices
            if not text and (field.null or field.has_default()):
                continue
            value = _value(field, MARK[self.key], self.n)
            if value is None:
                if field.blank or field.null:
                    continue
                self.failed[label] = f"no generic value for {field.name}"
                return None
            kwargs[field.name] = value
        try:
            with transaction.atomic():
                obj = model.objects.create(**kwargs)
        except Exception as exc:  # noqa: BLE001 - reported in the coverage numbers
            self.failed[label] = f"{type(exc).__name__}: {str(exc)[:120]}"
            return None
        self.made[label] = obj
        return obj


def _world():
    admin = make_platform_admin()
    ncsc_admin, bank_admin, both = make_user("ncsc-admin"), make_user("bank-admin"), make_user("both")
    modules = sorted(MODULE_KEYS)
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=modules)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=modules)
    moh = TenantEntity.objects.create(tenant=ncsc, name="Ministry of Health",
                                      folder=make_folder("Ministry of Health", ncsc.folder))
    services.create_membership(admin, tenant=ncsc, user=both, roles=[role(RC.READER)], all_entities=True,
                               modules=modules)
    services.create_membership(admin, tenant=bank, user=both, roles=[role(RC.READER)],
                               entities=[bank.default_entity], modules=modules)
    legacy = make_folder("Legacy domain")
    legacy_user = make_user("legacy")
    group = UserGroup.objects.create(name="legacy-dm", folder=legacy)
    ra = RoleAssignment.objects.create(user_group=group, role=role(RC.DOMAIN_MANAGER), folder=legacy,
                                       is_recursive=True)
    ra.perimeter_folders.add(legacy)
    group.user_set.add(legacy_user)

    built = {"ncsc": Builder("ncsc", ncsc.default_entity.folder, ncsc_admin),
             "bank": Builder("bank", bank.default_entity.folder, bank_admin)}
    labels = sorted(m._meta.label_lower for m in _serialized_models())
    by_label = {m._meta.label_lower: m for m in _serialized_models()}
    for key in built:
        for label in labels:
            built[key].get(by_label[label])
    # Phase 4 (P4-T11): the organization rows of both tenants, built by the services, join each
    # tenant's records, with the entity they belong to (the entity routes gained writes in Phase 4)
    org = {}
    for key, tenant, user in (("ncsc", ncsc, ncsc_admin), ("bank", bank, bank_admin)):
        entity = tenant.default_entity
        with selected_tenant(tenant.pk):
            unit = services.create_unit(user, entity=entity, name=f"{MARK[key]} unit")
            position = services.create_position(user, entity=entity, name=f"{MARK[key]} position",
                                                description=MARK[key])
            assignment = services.create_assignment(user, membership=user.tenant_memberships.get(),
                                                    position=position, unit=unit)
        org[key] = {"tenancy.tenantentity": entity, "tenancy.organizationalunit": unit,
                    "tenancy.position": position, "tenancy.positionassignment": assignment}
    side = {}
    for key, tenant, user, extra in (("ncsc", ncsc, ncsc_admin, [moh.folder]), ("bank", bank, bank_admin, [])):
        folders = [tenant.folder, *[e.folder for e in tenant.entities.all()], *extra]
        objects = {label: obj for label, obj in built[key].made.items()}
        objects.update(org[key])
        ids = {str(f.pk) for f in folders} | {str(o.pk) for o in objects.values()} | {str(user.pk)}
        side[key] = dict(tenant=tenant, admin=user, folder=tenant.default_entity.folder, folders=folders,
                         objects=objects, ids=ids, mark=MARK[key], emails={user.email})
    return dict(admin=admin, both=both, legacy=legacy, legacy_user=legacy_user, side=side, built=built)


# ------------------------------------------------------------------------------------ routes

def _routes():
    """Every route of the resolver as (path template, params, methods, model, name)."""
    from django.contrib.admindocs.utils import replace_named_groups
    from django.urls import URLPattern, URLResolver, get_resolver

    found, skipped = [], []

    def walk(patterns, prefix):
        for p in patterns:
            if isinstance(p, URLResolver):
                walk(p.url_patterns, prefix + str(p.pattern))
            elif isinstance(p, URLPattern):
                found.append((prefix + str(p.pattern), p.callback, p.name))

    walk(get_resolver().url_patterns, "")
    routes = []
    for raw, callback, name in found:
        template = replace_named_groups(raw)
        template = re.sub(r"<(?:[a-z]+:)?(\w+)>", r"{\1}", template)
        template = template.replace("^", "").replace("$", "").replace("\\Z", "").replace("\\/", "/")
        template = template.replace("\\.", ".").replace("\\-", "-")
        if "{format}" in template or ".{" in template:
            continue  # the `.json` suffix twin of a route already listed
        if not template.startswith(("api/", "serdes/")) or template in SKIP_ROUTES:
            continue
        if re.search(r"[()\[\]*+?|\\]", template):
            skipped.append(raw)
            continue
        cls = getattr(callback, "cls", None)
        actions = getattr(callback, "actions", None)
        if actions:
            methods = [m for m in actions if m in ("get", *WRITE)]
        elif cls is not None:
            methods = [m for m in ("get", *WRITE) if hasattr(cls, m)]
        else:
            methods = ["get"]
        model = getattr(cls, "model", None) or getattr(getattr(cls, "queryset", None), "model", None)
        params = re.findall(r"{(\w+)}", template)
        routes.append(("/" + template, tuple(params), tuple(methods), model, name))
    return sorted(set(routes), key=lambda r: (r[0], r[4] or "")), skipped


def _model_for_param(param: str, route_model, objects):
    if param in ID_KEYS and route_model is not None:
        return route_model._meta.label_lower
    base = re.sub(r"_(id|pk|uuid)$", "", param).replace("_", "")
    for label in objects:
        if label.split(".")[1] == base:
            return label
    return None


def _candidates(param: str, route_model, other) -> list[str]:
    """Ids of the other tenant to put in a path parameter."""
    if param in NON_RECORD_PARAMS:
        return ["x"]
    label = _model_for_param(param, route_model, other["objects"])
    if route_model is Folder and param in ID_KEYS:
        return [str(other["folder"].pk)]
    if route_model is User and param in ID_KEYS:
        return [str(other["admin"].pk)]
    if label and label in other["objects"]:
        return [str(other["objects"][label].pk)]
    if param in ID_KEYS or param.endswith(("_id", "_pk", "uuid")) or param == "folder":
        out = [str(other["folder"].pk)]
        if "core.asset" in other["objects"]:
            out.append(str(other["objects"]["core.asset"].pk))
        return out
    return ["x"]  # not an id (e.g. a language or a model name): the route still runs


def _body(route_model, other) -> dict:
    """A write body naming the other tenant's records in every relation field."""
    objects, folder = other["objects"], str(other["folder"].pk)
    body = {"name": "sweep", "folder": folder, "parent_folder": folder, "id": folder, "ids": [folder],
            "folder_id": folder, "domain_id": folder, "user_id": str(other["admin"].pk)}
    for label, obj in objects.items():
        model_name = label.split(".")[1]
        body.setdefault(f"{model_name}_id", str(obj.pk))
        body.setdefault(model_name, str(obj.pk))
    if route_model is not None:
        for field in route_model._meta.get_fields():
            target = getattr(field, "related_model", None)
            if target is None or field.auto_created and not field.concrete:
                continue
            if target is Folder:
                value = folder
            elif target is User:
                value = str(other["admin"].pk)
            elif target._meta.label_lower in objects:
                value = str(objects[target._meta.label_lower].pk)
            else:
                continue
            body[field.name] = [value] if field.many_to_many else value
    return body


def _filters(other) -> dict:
    folder = str(other["folder"].pk)
    values = {k: folder for k in FILTER_KEYS}
    for key, label in (("perimeter", "core.perimeter"), ("compliance_assessment", "core.complianceassessment"),
                       ("risk_assessment", "core.riskassessment"), ("framework", "core.framework"),
                       ("assets", "core.asset"), ("entity", "tprm.entity")):
        if label in other["objects"]:
            values[key] = str(other["objects"][label].pk)
    values["search"] = values["q"] = other["mark"]
    return values


# ---------------------------------------------------------------------------------- requests

class Caller:
    """Calls the API as one user with one selected tenant (and, Phase 6, optionally one selected
    entity); a fresh token after a logout."""

    def __init__(self, user, tenant=None, entity=None):
        self.user, self.tenant, self.entity = user, tenant, entity
        self.client = self._client()

    def _client(self):
        client = token_client(self.user, self.tenant)
        if self.entity is not None:
            client.defaults["HTTP_X_ENTITY_ID"] = str(self.entity.pk)
        return client

    def __call__(self, method, path, data=None):
        kwargs = {"format": "json"} if method != "get" else {}
        try:
            response = getattr(self.client, method)(path, data, **kwargs)
        except Exception as exc:  # noqa: BLE001 - an unhandled exception is a 500 of the route
            return 599, f"{type(exc).__name__}: {exc}".encode()
        if response.status_code == 401:
            self.client = self._client()
        return response.status_code, _content(response)


def _content(response) -> bytes:
    content = b"".join(response.streaming_content) if getattr(response, "streaming", False) \
        else response.content
    if content[:2] == b"PK":  # xlsx / docx / zip exports: search the members
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                content += b"".join(archive.read(n) for n in archive.namelist())
        except zipfile.BadZipFile:
            pass
    return content


def _leaks(content: bytes, other, sent: set) -> list[str]:
    text = content.decode("utf-8", errors="ignore")
    found = [other["mark"]] if other["mark"] in text else []
    found += sorted(i for i in other["ids"] - sent if i in text)
    found += sorted(e for e in other["emails"] if e in text)
    return found


def _sent(path: str, data) -> set:
    return set(re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
                          path + json.dumps(data or {}, default=str)))


# ------------------------------------------------------------------------------- integrity

def _relations(models_):
    for model in models_:
        for field in model._meta.concrete_fields:
            if field.is_relation and field.related_model is not None:
                yield model, field.attname, False
        for field in model._meta.local_many_to_many:
            yield model, field.name, True


def _state(other):
    """Rows of the other tenant (values) and every row linking to one of its ids."""
    from django.apps import apps

    rows = {}
    for label, obj in other["objects"].items():
        values = type(obj).objects.filter(pk=obj.pk).values().first()
        rows[label] = json.dumps(values, default=str, sort_keys=True)
    links = set()
    ids = {uuid.UUID(i) for i in other["ids"]}
    for model, name, many in _relations(apps.get_models()):
        if model._meta.proxy or not model._meta.managed:
            continue
        try:
            if many:
                pairs = model.objects.filter(**{f"{name}__in": ids}).values_list("pk", name)
            else:
                pairs = model.objects.filter(**{f"{name}__in": ids}).values_list("pk", name)
            links |= {(model._meta.label_lower, name, str(a), str(b)) for a, b in pairs}
        except Exception:  # noqa: BLE001 - a column of another type (e.g. integer FK)
            continue
    return rows, links


def _integrity(before, after, other_ids: set):
    rows_b, links_b = before
    rows_a, links_a = after
    changed = sorted(k for k in rows_b if rows_b[k] != rows_a.get(k))
    new_links = sorted(l for l in links_a - links_b if l[2] not in other_ids)
    return changed, new_links


# --------------------------------------------------------------------------------------- tests

def _directions(world):
    s = world["side"]
    return [("bank", "ncsc", Caller(s["bank"]["admin"], s["bank"]["tenant"])),
            ("ncsc", "bank", Caller(s["ncsc"]["admin"], s["ncsc"]["tenant"]))]


def _report(name, items, limit=1000):
    lines = "\n".join(str(i) for i in items[:limit])
    return f"{name}: {len(items)}\n{lines}"


def test_world_covers_the_models():
    """Coverage of the generic builder (the sweep's records). The models it cannot build are
    listed in the assertion message when this fails; most models must be present."""
    world = _world()
    made = world["built"]["ncsc"].made
    total = len([m for m in _serialized_models()
                 if m._meta.label_lower not in SKIP_MODELS and not is_platform_catalogue(m)])
    print(f"\nbuilt {len(made)} of {total} serialized models in each tenant")
    print(_report("not built", sorted(world["built"]["ncsc"].failed.items()), 200))
    assert len(made) >= total * 0.8, world["built"]["ncsc"].failed


def test_p3_t2_list_endpoints_per_actor_and_switching():
    world = _world()
    s = world["side"]
    routes, skipped = _routes()
    lists = [r for r in routes if not r[1] and "get" in r[2]]
    actors = [  # (caller, tenants whose data it must never see)
        (Caller(s["bank"]["admin"], s["bank"]["tenant"]), ["ncsc"]),
        (Caller(s["ncsc"]["admin"], s["ncsc"]["tenant"]), ["bank"]),
        (Caller(world["both"], s["ncsc"]["tenant"]), ["bank"]),  # P3-T13: NCSC selected
        (Caller(world["both"], s["bank"]["tenant"]), ["ncsc"]),  # P3-T13: switched to Banking Group
        (Caller(world["admin"]), ["ncsc", "bank"]),  # platform administrator (B1, F2)
        (Caller(world["legacy_user"]), ["ncsc", "bank"]),  # legacy domain user
    ]
    leaks, own_seen = [], 0
    for caller, forbidden in actors:
        for path, _params, _methods, _model, _name in lists:
            for query in ({}, _filters(s[forbidden[0]])):
                status, content = caller("get", path, query)
                for key in forbidden:
                    found = _leaks(content, s[key], _sent(path, query))
                    if caller.user == world["admin"] and path.startswith(PLATFORM_ADMIN_DIRECTORY):
                        found = [x for x in found if x == s[key]["mark"]]  # B6 root exception, B7
                    if found:
                        leaks.append((caller.user.email.split("-")[0], path, bool(query), status, found[:3]))
                if caller.tenant is not None and caller.tenant == s["bank"]["tenant"] \
                        and caller.user == s["bank"]["admin"] and not query and MARK["bank"].encode() in content:
                    own_seen += 1
    print(f"\nlist routes: {len(lists)}; unparsed patterns: {len(skipped)}; "
          f"lists showing the caller's own marked records: {own_seen}")
    assert own_seen > 50, "the sweep must see the caller's own records (not a vacuous pass)"
    assert leaks == [], _report("leaks", leaks)


@pytest.mark.parametrize("attacker,victim", [("bank", "ncsc"), ("ncsc", "bank")])
def test_p3_t3_other_tenants_ids_in_path_body_and_filters(attacker, victim):
    world = _world()
    s = world["side"]
    me, other = s[attacker], s[victim]
    caller = Caller(me["admin"], me["tenant"])
    routes, skipped = _routes()
    before = _state(other)
    leaks, accepted, errors, calls = [], [], [], 0
    for path, params, methods, model, name in routes:
        if params:
            choices = [_candidates(p, model, other) for p in params]
            paths = []
            for i, values in enumerate(choices):
                for value in values:
                    filled = path
                    for j, p in enumerate(params):
                        filled = filled.replace("{" + p + "}", value if j == i else choices[j][0])
                    paths.append(filled)
            paths = sorted(set(paths))
        else:
            paths = [path]
        for method in methods:
            for filled in paths:
                if method == "get":
                    requests = [None, _filters(other)]
                elif method == "delete":
                    requests = [None]
                else:
                    requests = [_body(model, other)]
                for data in requests:
                    status, content = caller(method, filled, data)
                    calls += 1
                    found = _leaks(content, other, _sent(filled, data))
                    if found:
                        leaks.append((method, filled, status, found[:3]))
                    if status >= 500:
                        errors.append((method, filled, status, content[:160]))
                    elif status < 400 and content.strip() != REFUSED_BODY and any(v in filled for v in other["ids"]):
                        accepted.append((method, filled, status, content[:160]))
            # own record with the other tenant's ids in the body (update links)
            if params and method in ("put", "patch") and model is not None \
                    and model._meta.label_lower in me["objects"] and params[0] in ID_KEYS:
                own = path.replace("{" + params[0] + "}", str(me["objects"][model._meta.label_lower].pk))
                if "{" not in own:
                    status, content = caller(method, own, _body(model, other))
                    calls += 1
                    found = _leaks(content, other, _sent(own, _body(model, other)))
                    if found:
                        leaks.append((method, own, status, found[:3]))
                    if status >= 500:
                        errors.append((method, own, status, content[:160]))
    changed, new_links = _integrity(before, _state(other), other["ids"])
    print(f"\n{attacker}->{victim}: routes {len(routes)}, calls {calls}, unparsed {len(skipped)}")
    print(_report("server errors (not leaks; listed for review)", errors, 400))
    problems = [_report(name, items) for name, items in (
        ("leaks", leaks), ("rows of the other tenant changed", changed),
        ("new links to the other tenant", new_links),
        ("other tenant's id in the path accepted", accepted)) if items]
    assert not problems, "\n".join(problems)


def test_p5_t4_new_routes_in_the_sweep_and_marked_audit_entries():
    """Phase 5 design §9.1 P5-T4: the two read routes of the administration interface are in the
    resolver sweep above (P3-T2 lists, P3-T3 ids and filters); the organization rows of the world
    are written by the services, so each tenant has marked audit entries. Each tenant's
    administrator sees its own marked entries and never the other's; the platform administrator
    sees neither (§2)."""
    world = _world()
    s = world["side"]
    paths = {r[0] for r in _routes()[0]}
    assert {"/api/tenancy/audit-log/", "/api/tenancy/catalogue/"} <= paths
    for me, other in (("ncsc", "bank"), ("bank", "ncsc")):
        status, content = Caller(s[me]["admin"], s[me]["tenant"])("get", "/api/tenancy/audit-log/",
                                                                  {"limit": 10000})
        assert status == 200 and s[me]["mark"].encode() in content  # not a vacuous pass
        assert _leaks(content, s[other], set()) == []
        for query in ({"tenant": str(s[other]["tenant"].pk)}, _filters(s[other])):
            status, content = Caller(s[me]["admin"], s[me]["tenant"])("get", "/api/tenancy/audit-log/", query)
            assert status in (200, 400) and _leaks(content, s[other], _sent("", query)) == []
    status, content = Caller(world["admin"])("get", "/api/tenancy/audit-log/", {"limit": 10000})
    assert status == 200 and content.count(b'"object_type"') > 0
    assert MARK["ncsc"].encode() not in content and MARK["bank"].encode() not in content


def test_p3_t9_dashboard_folder_filter_in_scope_or_404():
    """Design §6 dashboards and reports: `?folder=` must be in scope (B3), otherwise 404;
    legacy domains with no tenant selected: unchanged."""
    admin = make_platform_admin()
    ncsc_admin, bank_admin = make_user("ncsc-admin"), make_user("bank-admin")
    modules = ["compliance", "dashboards_reports"]
    ncsc = services.provision_tenant(admin, name="NCSC", identifier="ncsc", initial_admin=ncsc_admin,
                                     default_entity_name="Ministry of Finance", modules=modules)
    bank = services.provision_tenant(admin, name="Banking Group", identifier="banking-group",
                                     initial_admin=bank_admin, default_entity_name="Bank A", modules=modules)
    legacy = make_folder("Legacy domain")
    root = Folder.get_root_folder()
    own, foreign = ncsc.default_entity.folder, bank.default_entity.folder

    def status(user, tenant, folder, url="/api/get_metrics/"):
        return token_client(user, tenant).get(url, {"folder": str(folder.pk)}).status_code

    for url in ("/api/get_metrics/", "/api/get_audits_metrics/"):
        assert status(ncsc_admin, ncsc, own, url) == 200
        assert status(ncsc_admin, ncsc, root, url) == 200  # shared root (B5)
        assert status(ncsc_admin, ncsc, foreign, url) == 404  # the other tenant's folder
        assert status(ncsc_admin, ncsc, legacy, url) == 404  # a selected tenant hides legacy domains
        assert status(admin, None, own, url) == 404  # tenant folder, no tenant selected (B1, F2)
        assert status(admin, None, legacy, url) == 200  # legacy: unchanged (D4)


UUID_RE = re.compile(rb"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def test_p6_t5_workspaces_route_and_entity_selection():
    """Phase 6 design §9.1 P6-T5, §6 S2: the workspaces route is in the resolver sweep above (P3-T2
    lists for six actors, P3-T3 ids and filters) and shows no other tenant to anyone; with an
    entity selected, every list route shows no Banking Group data and nothing (no id) that the
    same caller does not see with the tenant alone (the entity only narrows)."""
    world = _world()
    s = world["side"]
    routes, _skipped = _routes()
    assert "/api/tenancy/workspaces/" in {r[0] for r in routes}
    for user, forbidden in ((s["bank"]["admin"], ["ncsc"]), (s["ncsc"]["admin"], ["bank"]),
                            (world["admin"], ["ncsc", "bank"]), (world["legacy_user"], ["ncsc", "bank"])):
        status, content = Caller(user)("get", "/api/tenancy/workspaces/")
        assert status == 200
        for key in forbidden:
            assert _leaks(content, s[key], set()) == [], (user.email, key)
    ncsc, bank = s["ncsc"], s["bank"]
    mof = ncsc["tenant"].default_entity
    moh = TenantEntity.objects.get(tenant=ncsc["tenant"], name="Ministry of Health")
    whole = Caller(ncsc["admin"], ncsc["tenant"])
    lists = [r for r in routes if not r[1] and "get" in r[2]]
    leaks, widened, compared, own_mof = [], [], 0, 0
    everything = {"limit": "100000"}
    for entity in (mof, moh):
        narrowed = Caller(ncsc["admin"], ncsc["tenant"], entity)
        for path, _params, _methods, _model, _name in lists:
            for query in ({}, _filters(bank)):
                status, content = narrowed("get", path, query)
                found = _leaks(content, bank, _sent(path, query))
                if found:
                    leaks.append((entity.name, path, bool(query), status, found[:3]))
            status, content = narrowed("get", path, everything)
            if status != 200:
                continue
            base_status, base = whole("get", path, everything)
            extra = set(UUID_RE.findall(content)) - set(UUID_RE.findall(base)) - {
                str(entity.pk).encode(), str(ncsc["admin"].pk).encode()}
            if base_status == 200 and extra:
                widened.append((entity.name, path, sorted(extra)[:3]))
            compared += 1
            if entity == mof and MARK["ncsc"].encode() in content:
                own_mof += 1
    print(f"\nentity pass: list routes {len(lists)}, compared {compared}, "
          f"lists showing the caller's own records with MoF selected: {own_mof}")
    assert own_mof > 50, "the entity pass must see the caller's own records (not a vacuous pass)"
    problems = [_report(name, items) for name, items in (
        ("leaks with an entity selected", leaks), ("ids seen only with an entity selected", widened))
        if items]
    assert not problems, "\n".join(problems)
