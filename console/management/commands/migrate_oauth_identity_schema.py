# -*- coding: utf-8 -*-
"""Upgrade legacy identity tables after a generated initial migration is fake-applied."""
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections

from console.models.main import OAuthIdentityFlow, OAuthServices, UserOAuthServices


def migrate_oauth_identity_schema(connection, dry_run=False):
    """Add missing identity storage and widen bindings without dropping existing data.

    SQLite does not enforce varchar lengths, so only MySQL needs physical widening.
    Use additive SQLite DDL instead of rebuilding a table with unknown legacy columns.
    """
    if connection.vendor not in ("mysql", "sqlite"):
        raise CommandError("Unsupported database backend for identity schema")
    tables = set(connection.introspection.table_names())
    service_table, binding_table = OAuthServices._meta.db_table, UserOAuthServices._meta.db_table
    if not {service_table, binding_table} <= tables:
        raise CommandError("OAuth service or binding table is missing")
    with connection.cursor() as cursor:
        service_columns = {c.name: c for c in connection.introspection.get_table_description(cursor, service_table)}
        binding_columns = {c.name: c for c in connection.introspection.get_table_description(cursor, binding_table)}
    config_column = service_columns.get("provider_config")
    config_nullable = bool(config_column and config_column.null_ok)
    if config_column is not None:
        field_type = connection.introspection.get_field_type(config_column.type_code, config_column)
        if field_type not in ("JSONField", "TextField"):
            raise CommandError("OAuth provider_config column has an unexpected type")
        if config_nullable and connection.vendor == "sqlite":
            raise CommandError("Nullable SQLite provider_config column requires manual reconciliation")
    alterations = []
    for name in ("oauth_user_id", "oauth_user_email"):
        field, column = UserOAuthServices._meta.get_field(name), binding_columns.get(name)
        if column is None or column.null_ok != field.null:
            raise CommandError("OAuth binding column is missing or has different nullability: " + name)
        if connection.vendor == "sqlite":
            continue
        size = column.internal_size
        declared_type = column.data_type.lower()
        if declared_type.endswith("text"):
            continue  # Never shrink an already wider legacy field.
        if declared_type != "varchar" or not isinstance(size, int):
            raise CommandError("OAuth binding column is not varchar: " + name)
        if size < field.max_length:
            old, new = field.clone(), field.clone()
            for candidate in (old, new):
                candidate.set_attributes_from_name(name)
                candidate.model = UserOAuthServices
                candidate.db_collation = getattr(column, "collation", None)
                if column.default is not None:
                    candidate.db_default = column.default
            old.max_length = size
            alterations.append((name, old, new))
    flow_table = OAuthIdentityFlow._meta.db_table
    if flow_table in tables:
        with connection.cursor() as cursor:
            flow_columns = {c.name for c in connection.introspection.get_table_description(cursor, flow_table)}
        if not {field.column for field in OAuthIdentityFlow._meta.local_fields} <= flow_columns:
            raise CommandError("Identity flow table is incomplete; refusing a destructive rebuild")
    changed = (["provider_config"] if config_column is None or config_nullable else [])
    changed += [name for name, _, _ in alterations]
    if flow_table not in tables:
        changed.append(flow_table)
    if dry_run or not changed:
        return changed
    if config_column is None or config_nullable:
        table = connection.ops.quote_name(service_table)
        column = connection.ops.quote_name("provider_config")
        with connection.cursor() as cursor:
            if connection.vendor == "sqlite":
                cursor.execute("ALTER TABLE {} ADD COLUMN {} text NOT NULL DEFAULT '{{}}' "
                               "CHECK (JSON_VALID({}))".format(table, column, column))
            else:
                if config_column is None:
                    cursor.execute("ALTER TABLE {} ADD COLUMN {} json NULL".format(table, column))
                cursor.execute("UPDATE {} SET {} = %s WHERE {} IS NULL".format(table, column, column), ["{}"])
                cursor.execute("ALTER TABLE {} MODIFY COLUMN {} json NOT NULL".format(table, column))
    if alterations or flow_table not in tables:
        with connection.schema_editor() as schema:
            for _, old, new in alterations:
                schema.alter_field(UserOAuthServices, old, new)
            if flow_table not in tables:
                schema.create_model(OAuthIdentityFlow)
    return changed


class Command(BaseCommand):
    help = "Upgrade platform identity configuration, external subjects and short-lived login storage."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS)
        parser.add_argument("--plan", action="store_true")

    def handle(self, *args, **options):
        alias = options["database"]
        if alias not in connections.databases:
            raise CommandError('Unknown database alias "{}"'.format(alias))
        changed = migrate_oauth_identity_schema(connections[alias], dry_run=options["plan"])
        self.stdout.write("OAuth identity schema: {}".format(
            "upgrade planned" if changed and options["plan"] else "upgraded" if changed else "up to date"))
