# -*- coding: utf-8 -*-
"""Exercise legacy identity schema upgrades against a disposable database."""
import os
from contextlib import contextmanager
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "goodrain_web.test_settings")
import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402
from django.core.management.base import CommandError  # noqa: E402
from django.db import connection, connections  # noqa: E402
from django.db.migrations.state import ModelState, ProjectState  # noqa: E402
from console.models.main import OAuthIdentityFlow, OAuthServices, UserOAuthServices  # noqa: E402
from console.management.commands.migrate_oauth_identity_schema import migrate_oauth_identity_schema  # noqa: E402


# capability_id: console.oauth.identity-schema
class IdentitySchemaTests(TestCase):
    @contextmanager
    def legacy_database(self, existing_config=False):
        alias = "identity_schema_test"
        with TemporaryDirectory(prefix="identity-schema-") as directory:
            connections.databases[alias] = dict(connection.settings_dict, NAME=str(Path(directory) / "db.sqlite3"))
            database = connections[alias]
            state = ProjectState()
            for model in (OAuthServices, UserOAuthServices):
                state.add_model(ModelState.from_model(model))
            if not existing_config:
                state.remove_field("console", "oauthservices", "provider_config")
            state.models["console", "useroauthservices"].fields["oauth_user_id"].max_length = 64
            state.models["console", "useroauthservices"].fields["oauth_user_email"].max_length = 64
            try:
                with database.schema_editor() as schema:
                    for name in ("OAuthServices", "UserOAuthServices"):
                        schema.create_model(state.apps.get_model("console", name))
                service_model = state.apps.get_model("console", "OAuthServices")
                service = service_model.objects.using(alias).create(name="legacy",
                                                                    client_id="",
                                                                    client_secret="",
                                                                    redirect_uri="",
                                                                    eid="identity-upgrade")
                binding = state.apps.get_model("console", "UserOAuthServices").objects.using(alias).create(
                    service_id=service.pk, oauth_user_id="existing-subject", oauth_user_email="existing@example.invalid")
                with database.cursor() as cursor:
                    cursor.execute("ALTER TABLE oauth_service ADD COLUMN custom_legacy_value varchar(32)")
                    cursor.execute("UPDATE oauth_service SET custom_legacy_value = 'preserved'")
                yield database, service.pk, binding.pk
            finally:
                database.close()
                del connections[alias]
                del connections.databases[alias]

    def test_upgrade_adds_configuration_and_flow_without_losing_existing_values(self):
        with self.legacy_database() as (database, service_id, binding_id):
            changed = migrate_oauth_identity_schema(database)
            self.assertIn("provider_config", changed)
            self.assertIn("oauth_identity_flow", changed)
            service = OAuthServices.objects.using(database.alias).get(pk=service_id)
            self.assertEqual(service.provider_config, {})
            self.assertEqual(service.name, "legacy")
            binding = UserOAuthServices.objects.using(database.alias).get(pk=binding_id)
            self.assertEqual(binding.oauth_user_id, "existing-subject")
            with database.cursor() as cursor:
                cursor.execute("SELECT custom_legacy_value FROM oauth_service")
                self.assertEqual(cursor.fetchone()[0], "preserved")
            binding.oauth_user_id = "s" * 255
            binding.oauth_user_email = "a" * 105 + "@example.invalid"
            binding.save(using=database.alias)
            self.assertEqual(UserOAuthServices.objects.using(database.alias).get(pk=binding_id).oauth_user_id, "s" * 255)
            self.assertIn(OAuthIdentityFlow._meta.db_table, database.introspection.table_names())
            self.assertEqual(migrate_oauth_identity_schema(database), [])

    def test_plan_reports_changes_without_writing_then_partial_upgrade_is_idempotent(self):
        with self.legacy_database(existing_config=True) as (database, service_id, _):
            changes = migrate_oauth_identity_schema(database, dry_run=True)
            self.assertNotIn("provider_config", changes)
            self.assertIn("oauth_identity_flow", changes)
            self.assertNotIn("oauth_identity_flow", database.introspection.table_names())
            OAuthServices.objects.using(database.alias).filter(pk=service_id).update(provider_config={"preserve": "existing"})
            migrate_oauth_identity_schema(database)
            service = OAuthServices.objects.using(database.alias).get(pk=service_id)
            self.assertEqual(service.provider_config, {"preserve": "existing"})
            self.assertEqual(migrate_oauth_identity_schema(database), [])

    def test_command_supports_plan_and_rejects_unknown_database(self):
        with self.legacy_database() as (database, _, _):
            output = StringIO()
            call_command("migrate_oauth_identity_schema", database=database.alias, plan=True, stdout=output)
            self.assertIn("upgrade planned", output.getvalue())
            self.assertNotIn("oauth_identity_flow", database.introspection.table_names())
        with self.assertRaises(CommandError):
            call_command("migrate_oauth_identity_schema", database="missing_identity_database", stdout=StringIO())

    def test_startup_runs_identity_upgrade_after_oauth_scope_and_before_verification(self):
        source = (Path(__file__).resolve().parents[2] / "entrypoint.sh").read_text()
        self.assertLess(source.index("if ! python manage.py migrate_oauth_name_scope; then"),
                        source.index("if ! python manage.py migrate_oauth_identity_schema; then"))
        self.assertLess(source.index("if ! python manage.py migrate_oauth_identity_schema; then"),
                        source.index("if ! python manage.py verify_required_schema; then"))


# capability_id: console.oauth.identity-schema
class IdentityMysqlSchemaTests(TestCase):
    def database(self, subject_length=64, email_length=64):
        database = mock.Mock(vendor="mysql")
        database.alias = "identity_mysql_mock"
        database.introspection.table_names.return_value = ["oauth_service", "user_oauth_service", "oauth_identity_flow"]
        config = SimpleNamespace(name="provider_config", null_ok=False, type_code="json")
        subject = SimpleNamespace(name="oauth_user_id",
                                  null_ok=True,
                                  type_code="varchar",
                                  data_type="varchar",
                                  internal_size=subject_length,
                                  collation="utf8mb4_unicode_ci",
                                  default=None)
        email = SimpleNamespace(name="oauth_user_email",
                                null_ok=True,
                                type_code="varchar",
                                data_type="varchar",
                                internal_size=email_length,
                                collation="utf8mb4_unicode_ci",
                                default=None)
        database.introspection.get_table_description.side_effect = [[config], [
            subject, email
        ], [SimpleNamespace(name=f.column) for f in OAuthIdentityFlow._meta.local_fields]]
        database.introspection.get_field_type.return_value = "JSONField"
        database.cursor.return_value.__enter__ = mock.Mock(return_value=mock.Mock())
        database.cursor.return_value.__exit__ = mock.Mock(return_value=False)
        database.schema_editor.return_value.__enter__ = mock.Mock(return_value=mock.Mock())
        database.schema_editor.return_value.__exit__ = mock.Mock(return_value=False)
        return database

    def test_mysql_widening_preserves_nullability_and_collation_without_shrinking(self):
        database = self.database()
        self.assertEqual(migrate_oauth_identity_schema(database), ["oauth_user_id", "oauth_user_email"])
        calls = database.schema_editor.return_value.__enter__.return_value.alter_field.call_args_list
        self.assertEqual(len(calls), 2)
        for call, limit in zip(calls, (255, 128)):
            model, old, new = call.args
            self.assertIs(model, UserOAuthServices)
            self.assertEqual(old.max_length, 64)
            self.assertEqual(new.max_length, limit)
            self.assertTrue(new.null)
            self.assertEqual(new.db_collation, "utf8mb4_unicode_ci")
        larger = self.database(1024, 512)
        self.assertEqual(migrate_oauth_identity_schema(larger), [])
        larger.schema_editor.assert_not_called()

    def test_mysql_plan_reports_widening_without_ddl(self):
        database = self.database()
        self.assertEqual(migrate_oauth_identity_schema(database, dry_run=True), ["oauth_user_id", "oauth_user_email"])
        database.schema_editor.assert_not_called()
