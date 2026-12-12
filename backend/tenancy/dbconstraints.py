"""Multi-tenancy Phase 3, database constraints DB-1, DB-2, DB-3 (design §7).

They block invalid writes; they never change or delete rows. Every object created here is named
with the prefix `tenancy_` (functions) or `tnc_` (triggers), so the reverse migrations drop
exactly what was added.

- DB-1: an entity folder's parent is its tenant's folder (trigger on tenancy_tenantentity, and
  in DB-2 for a re-parented entity folder).
- DB-2: a folder never moves across tenants; tenant folders do not move (trigger on iam_folder).
- DB-3: for models with a direct `folder` column: (a) a record cannot change folder to another
  tenant; (b) an FK or many-to-many link between two such records joins two records of the
  same tenant, or a record and a shared catalogue record in the root. Generated from the model
  metadata; a table or column not (yet) in the database is skipped.
- Every trigger returns at once while no tenant exists, so installations without tenants
  behave exactly as before.
"""

from __future__ import annotations

import hashlib

ERR = "23514"  # check_violation: Django raises IntegrityError

FUNCTIONS_SQL = f"""
CREATE OR REPLACE FUNCTION tenancy_tenant_of(fid uuid) RETURNS uuid LANGUAGE sql STABLE AS $$
    WITH RECURSIVE chain(id, parent, depth) AS (
        SELECT id, parent_folder_id, 0 FROM iam_folder WHERE id = fid
        UNION ALL
        SELECT f.id, f.parent_folder_id, c.depth + 1
        FROM iam_folder f JOIN chain c ON f.id = c.parent WHERE c.depth < 64
    )
    SELECT t.id FROM chain c JOIN tenancy_tenant t ON t.folder_id = c.id ORDER BY c.depth LIMIT 1
$$;

CREATE OR REPLACE FUNCTION tenancy_root_folder() RETURNS uuid LANGUAGE sql STABLE AS $$
    SELECT id FROM iam_folder WHERE parent_folder_id IS NULL AND content_type = 'GL'
    ORDER BY created_at LIMIT 1
$$;

-- a link from a record in record_folder to a record in target_folder stays inside one tenant
CREATE OR REPLACE FUNCTION tenancy_link_ok(record_folder uuid, target_folder uuid)
RETURNS boolean LANGUAGE plpgsql STABLE AS $$
DECLARE rt uuid; tt uuid;
BEGIN
    rt := tenancy_tenant_of(record_folder);
    IF target_folder IS NULL THEN RETURN rt IS NULL; END IF;
    tt := tenancy_tenant_of(target_folder);
    RETURN rt IS NOT DISTINCT FROM tt OR (tt IS NULL AND target_folder = tenancy_root_folder());
END $$;

-- DB-1
CREATE OR REPLACE FUNCTION tenancy_entity_parent_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT parent_folder_id FROM iam_folder WHERE id = NEW.folder_id)
       IS DISTINCT FROM (SELECT folder_id FROM tenancy_tenant WHERE id = NEW.tenant_id) THEN
        RAISE EXCEPTION 'tenancy DB-1: an entity folder must be a child of its tenant''s folder'
            USING ERRCODE = '{ERR}';
    END IF;
    RETURN NEW;
END $$;

-- DB-2
CREATE OR REPLACE FUNCTION tenancy_folder_move_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE tenant_folder uuid;
BEGIN
    IF NEW.parent_folder_id IS NOT DISTINCT FROM OLD.parent_folder_id THEN RETURN NEW; END IF;
    IF NOT EXISTS (SELECT 1 FROM tenancy_tenant) THEN RETURN NEW; END IF;
    IF EXISTS (SELECT 1 FROM tenancy_tenant WHERE folder_id = OLD.id) THEN
        RAISE EXCEPTION 'tenancy DB-2: a tenant folder does not move' USING ERRCODE = '{ERR}';
    END IF;
    SELECT t.folder_id INTO tenant_folder FROM tenancy_tenantentity e
        JOIN tenancy_tenant t ON t.id = e.tenant_id WHERE e.folder_id = OLD.id;
    IF FOUND THEN
        IF NEW.parent_folder_id IS DISTINCT FROM tenant_folder THEN
            RAISE EXCEPTION 'tenancy DB-1: an entity folder must be a child of its tenant''s folder'
                USING ERRCODE = '{ERR}';
        END IF;
        RETURN NEW;
    END IF;
    IF tenancy_tenant_of(OLD.id) IS DISTINCT FROM tenancy_tenant_of(NEW.parent_folder_id) THEN
        RAISE EXCEPTION 'tenancy DB-2: a folder cannot move across tenants' USING ERRCODE = '{ERR}';
    END IF;
    RETURN NEW;
END $$;

-- DB-3 (a): TG_ARGV = none
CREATE OR REPLACE FUNCTION tenancy_record_move_check() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.folder_id IS NOT DISTINCT FROM OLD.folder_id THEN RETURN NEW; END IF;
    IF NOT EXISTS (SELECT 1 FROM tenancy_tenant) THEN RETURN NEW; END IF;
    IF tenancy_tenant_of(OLD.folder_id) IS DISTINCT FROM tenancy_tenant_of(NEW.folder_id) THEN
        RAISE EXCEPTION 'tenancy DB-3: a record of % cannot move to another tenant', TG_TABLE_NAME
            USING ERRCODE = '{ERR}';
    END IF;
    RETURN NEW;
END $$;

-- DB-3 (b), FK: TG_ARGV = (fk column, target table, target pk column)
CREATE OR REPLACE FUNCTION tenancy_fk_link_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE target_folder uuid; has_target boolean;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tenancy_tenant) THEN RETURN NEW; END IF;
    EXECUTE format('SELECT ($1).%I IS NOT NULL', TG_ARGV[0]) INTO has_target USING NEW;
    IF NOT has_target THEN RETURN NEW; END IF;
    EXECUTE format('SELECT t.folder_id FROM %I t WHERE t.%I = ($1).%I', TG_ARGV[1], TG_ARGV[2], TG_ARGV[0])
        INTO target_folder USING NEW;
    IF NOT tenancy_link_ok(NEW.folder_id, target_folder) THEN
        RAISE EXCEPTION 'tenancy DB-3: %.% links to a record of another tenant', TG_TABLE_NAME, TG_ARGV[0]
            USING ERRCODE = '{ERR}';
    END IF;
    RETURN NEW;
END $$;

-- DB-3 (b), many-to-many: TG_ARGV = (source column, source table, source pk,
--                                     target column, target table, target pk)
CREATE OR REPLACE FUNCTION tenancy_m2m_link_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE source_folder uuid; target_folder uuid;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM tenancy_tenant) THEN RETURN NEW; END IF;
    EXECUTE format('SELECT s.folder_id FROM %I s WHERE s.%I = ($1).%I', TG_ARGV[1], TG_ARGV[2], TG_ARGV[0])
        INTO source_folder USING NEW;
    EXECUTE format('SELECT t.folder_id FROM %I t WHERE t.%I = ($1).%I', TG_ARGV[4], TG_ARGV[5], TG_ARGV[3])
        INTO target_folder USING NEW;
    IF NOT tenancy_link_ok(source_folder, target_folder) THEN
        RAISE EXCEPTION 'tenancy DB-3: % links records of two tenants', TG_TABLE_NAME
            USING ERRCODE = '{ERR}';
    END IF;
    RETURN NEW;
END $$;
"""

DROP_FUNCTIONS_SQL = """
DROP FUNCTION IF EXISTS tenancy_m2m_link_check();
DROP FUNCTION IF EXISTS tenancy_fk_link_check();
DROP FUNCTION IF EXISTS tenancy_record_move_check();
DROP FUNCTION IF EXISTS tenancy_folder_move_check();
DROP FUNCTION IF EXISTS tenancy_entity_parent_check();
DROP FUNCTION IF EXISTS tenancy_link_ok(uuid, uuid);
DROP FUNCTION IF EXISTS tenancy_root_folder();
DROP FUNCTION IF EXISTS tenancy_tenant_of(uuid);
"""

DB1_DB2_SQL = """
CREATE TRIGGER tnc_db1_entity_parent BEFORE INSERT OR UPDATE OF folder_id, tenant_id
    ON tenancy_tenantentity FOR EACH ROW EXECUTE FUNCTION tenancy_entity_parent_check();
CREATE TRIGGER tnc_db2_folder_move BEFORE UPDATE OF parent_folder_id
    ON iam_folder FOR EACH ROW EXECUTE FUNCTION tenancy_folder_move_check();
"""

DROP_DB1_DB2_SQL = """
DROP TRIGGER IF EXISTS tnc_db2_folder_move ON iam_folder;
DROP TRIGGER IF EXISTS tnc_db1_entity_parent ON tenancy_tenantentity;
"""


def _name(*parts: str) -> str:
    return "tnc_db3_" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def direct_folder_models():
    """Models with a direct `folder` foreign key to iam.Folder (the Folder model itself excluded)."""
    from django.apps import apps

    from iam.models import Folder

    found = []
    for model in apps.get_models():
        if model is Folder or model._meta.proxy or not model._meta.managed:
            continue
        try:
            field = model._meta.get_field("folder")
        except Exception:
            continue
        if getattr(field, "many_to_one", False) and field.related_model is Folder and field.concrete:
            found.append(model)
    return found


def db3_plan(connection) -> list[tuple]:
    """The DB-3 triggers for the current models, as (trigger name, table, SQL). A table or column
    missing from the database is skipped."""
    with connection.cursor() as cursor:
        tables = set(connection.introspection.table_names(cursor))
        columns = {
            table: {c.name for c in connection.introspection.get_table_description(cursor, table)}
            for table in tables
        }
    owned = direct_folder_models()
    owned_set = set(owned)
    plan = []
    for model in sorted(owned, key=lambda m: m._meta.db_table):
        table = model._meta.db_table
        if table not in tables or "folder_id" not in columns[table]:
            continue
        name = _name("move", table)
        plan.append((name, table, f"CREATE TRIGGER {name} BEFORE UPDATE OF folder_id ON \"{table}\" "
                                  f"FOR EACH ROW EXECUTE FUNCTION tenancy_record_move_check();"))
        for field in model._meta.concrete_fields:
            target = getattr(field, "related_model", None)
            if not getattr(field, "many_to_one", False) and not getattr(field, "one_to_one", False):
                continue
            if field.name == "folder" or target not in owned_set:
                continue
            target_table = target._meta.db_table
            column, target_pk = field.column, field.target_field.column
            if column not in columns[table] or target_table not in tables:
                continue
            name = _name("fk", table, column)
            plan.append((name, table, f"CREATE TRIGGER {name} BEFORE INSERT OR UPDATE OF \"{column}\", folder_id "
                                      f"ON \"{table}\" FOR EACH ROW EXECUTE FUNCTION "
                                      f"tenancy_fk_link_check('{column}', '{target_table}', '{target_pk}');"))
        for field in model._meta.local_many_to_many:
            target = field.related_model
            through = field.remote_field.through
            if target not in owned_set or not through._meta.auto_created:
                continue
            through_table = through._meta.db_table
            if through_table not in tables:
                continue
            source_column = through._meta.get_field(field.m2m_field_name()).column
            target_column = through._meta.get_field(field.m2m_reverse_field_name()).column
            name = _name("m2m", through_table)
            plan.append((name, through_table, (
                f"CREATE TRIGGER {name} BEFORE INSERT OR UPDATE ON \"{through_table}\" FOR EACH ROW "
                f"EXECUTE FUNCTION tenancy_m2m_link_check('{source_column}', '{table}', "
                f"'{model._meta.pk.column}', '{target_column}', '{target._meta.db_table}', "
                f"'{target._meta.pk.column}');")))
    return plan


def violations_sql(connection) -> list[tuple[str, str]]:
    """Check queries for existing rows that DB-3 (b) would refuse; each returns a count."""
    from django.apps import apps  # noqa: F401  (models are loaded)

    queries = []
    owned_set = set(direct_folder_models())
    with connection.cursor() as cursor:
        tables = set(connection.introspection.table_names(cursor))
    for model in owned_set:
        table = model._meta.db_table
        if table not in tables:
            continue
        for field in model._meta.concrete_fields:
            target = getattr(field, "related_model", None)
            if field.name == "folder" or target not in owned_set or not field.is_relation:
                continue
            if target._meta.db_table not in tables:
                continue
            queries.append((f"{table}.{field.column}", (
                f'SELECT count(*) FROM "{table}" r JOIN "{target._meta.db_table}" t '
                f'ON t."{field.target_field.column}" = r."{field.column}" '
                f"WHERE NOT tenancy_link_ok(r.folder_id, t.folder_id)")))
        for field in model._meta.local_many_to_many:
            target, through = field.related_model, field.remote_field.through
            if target not in owned_set or not through._meta.auto_created or through._meta.db_table not in tables:
                continue
            source_column = through._meta.get_field(field.m2m_field_name()).column
            target_column = through._meta.get_field(field.m2m_reverse_field_name()).column
            queries.append((through._meta.db_table, (
                f'SELECT count(*) FROM "{through._meta.db_table}" l '
                f'JOIN "{table}" s ON s."{model._meta.pk.column}" = l."{source_column}" '
                f'JOIN "{target._meta.db_table}" t ON t."{target._meta.pk.column}" = l."{target_column}" '
                f"WHERE NOT tenancy_link_ok(s.folder_id, t.folder_id)")))
    return sorted(queries)


def install_functions(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(FUNCTIONS_SQL)


def install_db1_db2(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(DB1_DB2_SQL)


def install_db3(connection) -> int:
    plan = db3_plan(connection)
    with connection.cursor() as cursor:
        for _name_, _table, sql in plan:
            cursor.execute(sql)
    return len(plan)


def drop_db3(connection) -> None:
    """Drops every DB-3 trigger by name prefix (whatever model metadata says today)."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tgname, tgrelid::regclass::text FROM pg_trigger WHERE tgname LIKE 'tnc\\_db3\\_%%'"
        )
        for name, table in cursor.fetchall():
            cursor.execute(f'DROP TRIGGER IF EXISTS {name} ON {table}')


def drop_db1_db2(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(DROP_DB1_DB2_SQL)


def drop_functions(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(DROP_FUNCTIONS_SQL)
