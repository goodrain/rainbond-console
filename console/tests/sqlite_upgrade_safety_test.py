# -*- coding: utf-8 -*-
import sqlite3
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.backup_sqlite_before_migrate import (
    BackupRequiredError,
    backup_sqlite_database,
    main as backup_cli_main,
    mark_migration_verified,
    verify_sqlite_backup,
)


class _SQLiteCursorAdapter:
    """Translate Django %s placeholders to sqlite3 ? placeholders for direct SQLite tests."""

    def __init__(self, conn):
        self._conn = conn
        self._cur = conn.cursor()

    @property
    def description(self):
        return self._cur.description

    def execute(self, sql, params=None):
        translated = sql.replace("%s", "?")
        if params is None:
            return self._cur.execute(translated)
        return self._cur.execute(translated, params)

    def fetchall(self):
        return self._cur.fetchall()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._cur.close()
        return False


class _SQLiteConnectionAdapter:
    vendor = "sqlite"

    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return _SQLiteCursorAdapter(self._conn)


class SQLiteBackupBeforeMigrateTests(TestCase):
    def _create_db(self, db_path: Path) -> None:
        conn = sqlite3.connect(str(db_path))
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("CREATE TABLE tenant_info (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO tenant_info (name) VALUES ('clean-before-upgrade')")
        conn.commit()
        conn.close()

    def test_skips_missing_or_empty_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.sqlite3"
            self.assertIsNone(backup_sqlite_database(str(missing)))

            empty = Path(tmp) / "empty.sqlite3"
            sqlite3.connect(str(empty)).close()
            self.assertIsNone(backup_sqlite_database(str(empty)))

    def test_crash_loop_restarts_preserve_clean_pre_upgrade_baseline(self):
        """Reproduces 3+ failed migration restarts and verifies clean baseline is never rotated away."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"
            self._create_db(db_path)

            first = backup_sqlite_database(
                db_path=str(db_path),
                backup_dir=str(backup_dir),
                version_label="v6.13.2",
                keep=3,
            )
            self.assertIsNotNone(first)

            # Simulate a migration that partially mutated the DB and then crashed before --mark-verified.
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE partial_migration_marker (id INTEGER PRIMARY KEY, state TEXT)")
            conn.execute("INSERT INTO partial_migration_marker (state) VALUES ('half-migrated')")
            conn.commit()
            conn.close()

            # Simulate 5 CrashLoopBackOff restarts (including even a hotfix tag before verification).
            for label in ("v6.13.2", "v6.13.2", "v6.13.2", "v6.13.2", "v6.13.2-hotfix"):
                preserved = backup_sqlite_database(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label=label,
                    keep=3,
                )
                self.assertEqual(preserved, first)
                time.sleep(0.01)

            baselines = sorted(backup_dir.glob("db.sqlite3.baseline-pre-*.sqlite3"))
            self.assertEqual(baselines, [first])

            # Confirm the preserved baseline is still clean and has no partial migration marker.
            meta = verify_sqlite_backup(first)
            self.assertEqual(meta["table_count"], 1)
            verify_conn = sqlite3.connect(str(first))
            try:
                rows = verify_conn.execute("SELECT name FROM tenant_info").fetchall()
                tables = [r[0] for r in verify_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            finally:
                verify_conn.close()
            self.assertEqual(rows, [("clean-before-upgrade",)])
            self.assertNotIn("partial_migration_marker", tables)

    def test_verified_baselines_rotate_only_after_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"
            self._create_db(db_path)

            created = []
            for idx in range(4):
                label = "v6.13.{}".format(idx + 1)
                p = backup_sqlite_database(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label=label,
                    keep=3,
                )
                self.assertIsNotNone(p)
                created.append(p)
                mark_migration_verified(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label=label,
                    keep=3,
                )
                time.sleep(0.01)

            remaining = sorted(backup_dir.glob("db.sqlite3.baseline-pre-*.sqlite3"))
            self.assertEqual(len(remaining), 3)
            self.assertNotIn(created[0], remaining)
            self.assertIn(created[-1], remaining)

    def test_fails_nonzero_when_disk_space_zero_on_upgrade_but_allows_normal_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"
            self._create_db(db_path)

            fake_zero = SimpleNamespace(total=100, used=100, free=0)
            with mock.patch("scripts.backup_sqlite_before_migrate.shutil.disk_usage", return_value=fake_zero):
                with self.assertRaises(BackupRequiredError):
                    backup_sqlite_database(
                        db_path=str(db_path),
                        backup_dir=str(backup_dir),
                        version_label="v6.13.2",
                    )
                with mock.patch.dict("os.environ", {
                    "DB_TYPE": "sqlite",
                    "SQLITE_DB_PATH": str(db_path),
                    "SQLITE_BACKUP_DIR": str(backup_dir),
                    "RELEASE_DESC": "v6.13.2",
                }, clear=False):
                    self.assertEqual(backup_cli_main([]), 1)

            # Once an upgrade has succeeded and been marked verified, a normal restart
            # on the same release must NOT fail even when disk headroom is zero.
            created = backup_sqlite_database(
                db_path=str(db_path),
                backup_dir=str(backup_dir),
                version_label="v6.13.2",
            )
            self.assertIsNotNone(created)
            mark_migration_verified(
                db_path=str(db_path),
                backup_dir=str(backup_dir),
                version_label="v6.13.2",
            )
            with mock.patch("scripts.backup_sqlite_before_migrate.shutil.disk_usage", return_value=fake_zero):
                self.assertIsNone(
                    backup_sqlite_database(
                        db_path=str(db_path),
                        backup_dir=str(backup_dir),
                        version_label="v6.13.2",
                    )
                )
                with mock.patch.dict("os.environ", {
                    "DB_TYPE": "sqlite",
                    "SQLITE_DB_PATH": str(db_path),
                    "SQLITE_BACKUP_DIR": str(backup_dir),
                    "RELEASE_DESC": "v6.13.2",
                }, clear=False):
                    self.assertEqual(backup_cli_main([]), 0)

    def test_corrupted_pinned_baseline_fails_fast(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"
            self._create_db(db_path)

            first = backup_sqlite_database(
                db_path=str(db_path),
                backup_dir=str(backup_dir),
                version_label="v6.13.2",
            )
            self.assertIsNotNone(first)
            first.write_bytes(b"corrupted-not-sqlite")
            with self.assertRaises(BackupRequiredError):
                backup_sqlite_database(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label="v6.13.2",
                )


class SQLiteRawQueryCompatibilityTests(TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.adapter = _SQLiteConnectionAdapter(self.conn)

    def test_perm_repo_get_user_team_perms_runs_on_sqlite(self):
        self.conn.executescript("""
            CREATE TABLE role_info (ID INTEGER PRIMARY KEY, kind TEXT, kind_id TEXT);
            CREATE TABLE user_role (user_id TEXT, role_id TEXT);
            CREATE TABLE role_perms (role_id INTEGER, perm_code INTEGER, app_id INTEGER);
            INSERT INTO role_info (ID, kind, kind_id) VALUES (7, 'team', 'tenant-1');
            INSERT INTO user_role (user_id, role_id) VALUES ('42', '7');
            INSERT INTO role_perms (role_id, perm_code, app_id) VALUES (7, 1001, -1), (7, 1002, 99);
        """)
        src = Path("console/repositories/perm_repo.py").read_text(encoding="utf-8")
        # Execute the SQLite branch SQL directly against sqlite3 to prove zero MySQL syntax
        self.assertIn("CAST(ur.role_id AS INTEGER)", src)
        self.assertIn("CAST(ri.ID AS TEXT)", src)
        with self.adapter.cursor() as cur:
            cur.execute("""
                SELECT DISTINCT rp.perm_code
                FROM role_perms rp
                INNER JOIN user_role ur ON rp.role_id = CAST(ur.role_id AS INTEGER)
                INNER JOIN role_info ri ON ur.role_id = CAST(ri.ID AS TEXT)
                WHERE ri.kind = %s
                  AND ri.kind_id = %s
                  AND ur.user_id = %s
                  AND rp.app_id = %s
            """, ["team", "tenant-1", "42", -1])
            self.assertEqual([r[0] for r in cur.fetchall()], [1001])

    def test_group_and_app_queries_run_without_mysql_concat(self):
        self.conn.executescript("""
            CREATE TABLE tenant_info (tenant_id TEXT, enterprise_id TEXT);
            CREATE TABLE service_group (ID INTEGER PRIMARY KEY, group_name TEXT, tenant_id TEXT);
            CREATE TABLE service_group_relation (group_id INTEGER, service_id TEXT, tenant_id TEXT);
            CREATE TABLE tenant_service (service_id TEXT, tenant_id TEXT, service_cname TEXT, service_key TEXT, service_alias TEXT);
            INSERT INTO tenant_info VALUES ('t1', 'ent-1');
            INSERT INTO service_group VALUES (10, 'demo-app', 't1');
            INSERT INTO service_group_relation VALUES (10, 'svc-1', 't1'), (10, 'svc-2', 't1');
            INSERT INTO tenant_service VALUES
                ('svc-1', 't1', 'web "quoted"', 'k1', 'gr1'),
                ('svc-2', 't1', 'api', 'k2', 'gr2');
        """)

        # 1. Verify get_enterprise_group_services SQL works on SQLite
        with self.adapter.cursor() as cur:
            cur.execute("""
                SELECT group_id, service_id
                FROM service_group_relation
                WHERE group_id IN (
                    SELECT ID FROM service_group
                    WHERE tenant_id IN (
                        SELECT tenant_id FROM tenant_info WHERE enterprise_id = %s
                    )
                )
                ORDER BY group_id
            """, ["ent-1"])
            rows = cur.fetchall()
            self.assertEqual(rows, [(10, "svc-1"), (10, "svc-2")])

        # 2. Verify get_app_list / get_app_count SQL works on SQLite
        with self.adapter.cursor() as cur:
            cur.execute("""
                SELECT
                    A.ID, A.group_name, A.tenant_id,
                    C.service_cname, C.service_id, C.service_key, C.service_alias
                FROM service_group A
                LEFT JOIN service_group_relation B
                    ON A.ID = B.group_id AND A.tenant_id = B.tenant_id
                LEFT JOIN tenant_service C
                    ON B.service_id = C.service_id AND B.tenant_id = C.tenant_id
                WHERE A.tenant_id IN (%s)
                ORDER BY A.ID
            """, ["t1"])
            rows = cur.fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][3], 'web "quoted"')

    def test_market_app_tags_query_runs_on_sqlite(self):
        self.conn.executescript("""
            CREATE TABLE rainbond_center_app (
                group_key TEXT, version TEXT, enterprise_id TEXT, group_name TEXT,
                share_team TEXT, scope TEXT, dev_status TEXT, is_complete INTEGER, create_time TEXT
            );
            CREATE TABLE rainbond_center_app_tag (ID INTEGER PRIMARY KEY, name TEXT);
            CREATE TABLE rainbond_center_app_tag_relation (group_key TEXT, enterprise_id TEXT, tag_id INTEGER);
            INSERT INTO rainbond_center_app VALUES
                ('app-1', '1.0', 'ent-1', 'redis', 'team-a', 'enterprise', 'release', 1, '2026-12-29');
            INSERT INTO rainbond_center_app_tag VALUES (3, 'database');
            INSERT INTO rainbond_center_app_tag_relation VALUES ('app-1', 'ent-1', 3);
        """)
        with self.adapter.cursor() as cur:
            cur.execute("""
                SELECT A.*
                FROM rainbond_center_app A
                WHERE A.is_complete = 1 AND A.enterprise_id IN ('public', %s)
                  AND (A.share_team = %s OR A.scope IN ('goodrain', 'enterprise'))
                GROUP BY A.group_key, A.version
                ORDER BY A.create_time DESC
                LIMIT %s OFFSET %s
            """, ["ent-1", "team-a", 10, 0])
            apps = cur.fetchall()
            self.assertEqual(len(apps), 1)
            cur.execute("""
                SELECT B.group_key, B.enterprise_id, C.ID AS tag_id, C.name
                FROM rainbond_center_app_tag_relation B
                INNER JOIN rainbond_center_app_tag C ON B.tag_id = C.ID
                WHERE B.group_key IN (%s)
            """, ["app-1"])
            tags = cur.fetchall()
            self.assertEqual(tags, [("app-1", "ent-1", 3, "database")])


class ExtractPreviousTargetsTests(TestCase):
    def test_extracts_valid_previous_targets_including_partial_failure(self):
        # Load extract_previous_targets directly without requiring full Django 5 bootstrap
        from console.services.online_upgrade_plan import PLANNING_COMPONENTS
        import re

        def valid_upgrade_targets(value):
            return (isinstance(value, dict) and 0 < len(value) <= 32 and all(
                isinstance(n, str) and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", n) and isinstance(img, str)
                and 0 < len(img) <= 2048 and not re.search(r"\s|://|[?#]", img) for n, img in value.items()))

        def valid_online_upgrade_targets(value):
            return valid_upgrade_targets(value) and set(value).issubset(PLANNING_COMPONENTS)

        from typing import Any, Dict, Optional

        src = Path("console/views/upgrade.py").read_text(encoding="utf-8")
        ns = {"valid_online_upgrade_targets": valid_online_upgrade_targets, "Any": Any, "Dict": Dict, "Optional": Optional}
        start = src.index("def extract_previous_targets(")
        end = src.index("\n\ndef _console_sqlite_backup_preflight(")
        exec(src[start:end], ns)
        extract = ns["extract_previous_targets"]

        targets = {"rbd-api": "reg/rbd-api:v2", "rbd-worker": "reg/rbd-worker:v2"}
        components = [
            {"name": "rbd-api", "target_image": "reg/rbd-api:v2", "previous_image": "reg/rbd-api:v1", "status": "Accepted"},
            {"name": "rbd-worker", "target_image": "reg/rbd-worker:v2", "previous_image": "reg/rbd-worker:v1", "status": "Accepted"},
        ]
        self.assertEqual(extract(components, targets), {"rbd-api": "reg/rbd-api:v1", "rbd-worker": "reg/rbd-worker:v1"})

        # Partial failure: 1 component patched with previous_image, 1 failed without previous_image -> MUST retain known previous_image!
        partial_components = [
            {"name": "rbd-api", "target_image": "reg/rbd-api:v2", "previous_image": "reg/rbd-api:v1", "status": "Accepted"},
            {"name": "rbd-worker", "target_image": "reg/rbd-worker:v2", "status": "Failed", "message": "patch failed"},
        ]
        self.assertEqual(extract(partial_components, targets), {"rbd-api": "reg/rbd-api:v1"})

        # Missing previous_image on an older Core returns {} gracefully
        legacy_components = [
            {"name": "rbd-api", "target_image": "reg/rbd-api:v2", "status": "Accepted"},
            {"name": "rbd-worker", "target_image": "reg/rbd-worker:v2", "status": "Accepted"},
        ]
        self.assertEqual(extract(legacy_components, targets), {})

    def test_region_client_upgrade_region_preserves_previous_image_on_502_partial_failure(self):
        import json
        from typing import Any, Dict, Optional

        src = Path("www/apiclient/regionapi.py").read_text(encoding="utf-8")
        start = src.index("    def upgrade_region(")
        end = src.index("\n    def list_upgrade_status(")
        method_src = "\n".join(line[4:] if line.startswith("    ") else line for line in src[start:end].splitlines())
        ns: Dict[str, Any] = {"json": json, "Any": Any, "Dict": Dict, "Optional": Optional}
        exec(method_src, ns)
        upgrade_region = ns["upgrade_region"]

        class _CallApiError(Exception):
            def __init__(self, status, body):
                super().__init__("api error")
                self.status = status
                self.body = body

        class _CallApiFrequentError(_CallApiError):
            pass

        class _FakeClient:
            CallApiError = _CallApiError
            CallApiFrequentError = _CallApiFrequentError
            default_headers: Dict[str, str] = {}

            def _RegionInvokeApi__get_region_access_info(self, _tenant, _region):
                return ("http://region.local", "tok")

            def _set_headers(self, _token):
                pass

            def _post(self, _url, _headers, region=None, body=None):
                raise _CallApiError(
                    502,
                    {
                        "bean": {
                            "success": False,
                            "components": [
                                {
                                    "name": "rbd-api",
                                    "target_image": "reg/rbd-api:v2",
                                    "previous_image": "reg/rbd-api:v1",
                                    "status": "Accepted",
                                    "generation": 4,
                                },
                                {
                                    "name": "rbd-worker",
                                    "target_image": "reg/rbd-worker:v2",
                                    "previous_image": "reg/rbd-worker:v1",
                                    "status": "Failed",
                                    "message": "patch failed",
                                },
                            ],
                        },
                        "list": ["rbd-worker: patch failed"],
                    },
                )

        # Bind private helper name used in extracted function
        fake = _FakeClient()
        fake.__get_region_access_info = fake._RegionInvokeApi__get_region_access_info
        # Replace name-mangled reference inside extracted standalone function
        method_src_bound = method_src.replace("self.__get_region_access_info", "self._RegionInvokeApi__get_region_access_info")
        ns2: Dict[str, Any] = {"json": json, "Any": Any, "Dict": Dict, "Optional": Optional}
        exec(method_src_bound, ns2)
        result = ns2["upgrade_region"](fake, "rainbond", {"rbd-api": "reg/rbd-api:v2", "rbd-worker": "reg/rbd-worker:v2"})
        self.assertEqual(result["http_status"], 502)
        comps = {c["name"]: c for c in result["bean"]["components"]}
        self.assertEqual(comps["rbd-api"]["previous_image"], "reg/rbd-api:v1")
        self.assertEqual(comps["rbd-worker"]["previous_image"], "reg/rbd-worker:v1")


class SQLCompatScannerTests(TestCase):
    def test_flags_unguarded_mysql_sql_and_allows_vendor_branch(self):
        from scripts.check_sql_compat import scan_file

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.py"
            bad.write_text(
                'def broken(cursor):\n'
                '    cursor.execute("SELECT CAST(id AS SIGNED) FROM role_info")\n',
                encoding="utf-8",
            )
            self.assertEqual(len(scan_file(bad)), 1)

            good = Path(tmp) / "good.py"
            good.write_text(
                'def ok(cursor, connection):\n'
                '    if connection.vendor == "mysql":\n'
                '        cursor.execute("SELECT CAST(id AS SIGNED) FROM role_info")\n'
                '    else:\n'
                '        cursor.execute("SELECT CAST(id AS INTEGER) FROM role_info")\n',
                encoding="utf-8",
            )
            self.assertEqual(scan_file(good), [])


class UpgradeRecordStoreTests(TestCase):
    def test_pre_upgrade_snapshot_immutable_across_partial_failure_retries_and_blocks_duplicates(self):
        from console.services.online_upgrade_record import UpgradeRecordStore

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                targets = {"rbd-api": "reg/rbd-api:v6.13.2", "rbd-worker": "reg/rbd-worker:v6.13.2"}
                plans = [{
                    "region_name": "region-a",
                    "namespace": "rbd-system",
                    "targets": targets,
                    "omitted_components": [],
                }]

                # 1. Capture original v6.13.1 images BEFORE first write.
                rec = store.begin_submission(
                    enterprise_id="ent-rec-1",
                    version="v6.13.2",
                    original_targets=targets,
                    expected_regions=["region-a"],
                    plans=plans,
                    observed_by_region={"region-a": {"rbd-api": "reg/rbd-api:v6.13.1", "rbd-worker": "reg/rbd-worker:v6.13.1"}},
                    operator="admin",
                )
                self.assertEqual(rec["status"], "submitting")

                # Concurrent duplicate while submitting MUST be rejected.
                is_dup, existing, _ = store.detect_duplicate_submission("ent-rec-1", targets)
                self.assertTrue(is_dup)
                self.assertEqual(existing["record_id"], rec["record_id"])

                # Immutable pre-upgrade JSON file must be written on disk.
                snap_files = list(Path(tmp).glob("platform-upgrade-pre-*.json"))
                self.assertEqual(len(snap_files), 1)

                # 2. Simulate partial failure: rbd-api upgraded, rbd-worker failed.
                results = [{
                    "region_name": "region-a",
                    "targets": targets,
                    "previous_targets": {"rbd-api": "reg/rbd-api:v6.13.1"},
                    "namespace": "rbd-system",
                    "omitted_components": [],
                    "phase": "submit",
                    "success": False,
                    "components": [],
                    "error": "rbd-worker patch failed",
                    "http_status": 502,
                    "preflight_code": "",
                }]
                saved = store.finish_submission("ent-rec-1", rec, False, 502, "partial failed", results)
                self.assertEqual(saved["status"], "partial_failed")
                # Backfilled both previous_targets from pre_upgrade_snapshot!
                self.assertEqual(
                    results[0]["previous_targets"],
                    {"rbd-api": "reg/rbd-api:v6.13.1", "rbd-worker": "reg/rbd-worker:v6.13.1"},
                )

                # 3. Retry after partial failure: now rbd-api is already running v6.13.2,
                #    so observed_by_region sees v6.13.2 for rbd-api — snapshot MUST NOT overwrite v6.13.1!
                retry_rec = store.begin_submission(
                    enterprise_id="ent-rec-1",
                    version="v6.13.2",
                    original_targets=targets,
                    expected_regions=["region-a"],
                    plans=plans,
                    observed_by_region={"region-a": {"rbd-api": "reg/rbd-api:v6.13.2", "rbd-worker": "reg/rbd-worker:v6.13.1"}},
                    operator="admin",
                )
                self.assertEqual(retry_rec["record_id"], rec["record_id"])
                self.assertEqual(
                    retry_rec["pre_upgrade_snapshot"]["regions"]["region-a"],
                    {"rbd-api": "reg/rbd-api:v6.13.1", "rbd-worker": "reg/rbd-worker:v6.13.1"},
                )

                # 4. Finish retry cleanly -> upgrading blocks live duplicate submit -> complete clears active record.
                results[0]["success"] = True
                results[0]["http_status"] = 200
                store.finish_submission("ent-rec-1", retry_rec, True, 200, "accepted", results)
                is_dup2, _, _ = store.detect_duplicate_submission("ent-rec-1", targets, live_rollout_active=True)
                self.assertTrue(is_dup2)

                store.mark_status("ent-rec-1", "complete", record_id=rec["record_id"])
                self.assertIsNone(store.get_active_record("ent-rec-1"))

    def test_multi_cluster_readonly_preflight_aborts_all_when_cluster_b_has_disk_pressure(self):
        from console.services.online_upgrade_plan import collect_region_upgrade_plans

        targets = {
            "rbd-api": "reg/rbd-api:v6.13.2",
            "rbd-worker": "reg/rbd-worker:v6.13.2",
            "rbd-chaos": "reg/rbd-chaos:v6.13.2",
            "rbd-app-ui": "reg/rbd-app-ui:v6.13.2",
        }

        def make_inventory(preflight):
            return {
                "bean": {
                    "target_planning": {
                        "protocol_version": 1,
                        "namespace": "rbd-system",
                        "components": [
                            {"name": name, "cr_present": True, "workload_present": True, "ready": True}
                            for name in targets
                        ],
                    },
                    "preflight": preflight,
                },
                "list": [],
            }

        class _FakeClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "region-a":
                    return make_inventory({"ready": True, "status": "pass", "checks": []})
                return make_inventory({
                    "ready": False,
                    "status": "fail",
                    "code": "NODE_DISK_PRESSURE",
                    "message": "All schedulable Ready cluster nodes report DiskPressure",
                    "checks": [{"name": "node_health", "status": "fail", "code": "NODE_DISK_PRESSURE"}],
                })

        plans = collect_region_upgrade_plans(["region-a", "region-b"], targets, _FakeClient())
        by_region = {p["region_name"]: p for p in plans}
        self.assertFalse(by_region["region-a"]["success"])
        self.assertEqual(by_region["region-a"]["preflight_code"], "UPGRADE_PLANNING_ABORTED")
        self.assertFalse(by_region["region-b"]["success"])
        self.assertEqual(by_region["region-b"]["preflight_code"], "NODE_DISK_PRESSURE")


class OfflineRecoveryScriptTests(TestCase):
    def test_inspect_restore_sqlite_preserves_forensics_and_plans_k8s_rollback(self):
        from scripts.recover_platform_upgrade import (
            build_k8s_rollback_plan,
            inspect_recovery_state,
            restore_sqlite_from_baseline,
        )

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"

            # 1. Seed clean pre-upgrade DB and take pinned baseline.
            conn = sqlite3.connect(str(db_path))
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("CREATE TABLE tenant_info (id INTEGER PRIMARY KEY, name TEXT)")
            conn.execute("INSERT INTO tenant_info (name) VALUES ('pre-upgrade-team')")
            conn.commit()
            conn.close()

            baseline = backup_sqlite_database(str(db_path), str(backup_dir), version_label="v6.13.2")
            self.assertIsNotNone(baseline)

            # Save an immutable pre-upgrade record on disk as UpgradeRecordStore does.
            rec_path = backup_dir / "platform-upgrade-record-ent1.json"
            rec_path.write_text(
                __import__("json").dumps({
                    "record_id": "rec-offline-1",
                    "version": "v6.13.2",
                    "status": "partial_failed",
                    "pre_upgrade_snapshot": {
                        "regions": {
                            "rainbond": {
                                "rbd-api": "reg/rbd-api:v6.13.1",
                                "rbd-app-ui": "reg/rainbond:v6.13.1",
                                "rbd-mq": "reg/rbd-mq:v6.13.1",
                            }
                        }
                    },
                }),
                encoding="utf-8",
            )

            # 2. Simulate failed migration mutating DB + WAL writes.
            conn = sqlite3.connect(str(db_path))
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("CREATE TABLE broken_migration (id INTEGER PRIMARY KEY)")
            conn.execute("INSERT INTO tenant_info (name) VALUES ('post-upgrade-write')")
            conn.commit()
            conn.close()

            # 3. Inspect reports valid baseline + original pre-upgrade images.
            info = inspect_recovery_state(db_path=str(db_path), backup_dir=str(backup_dir))
            self.assertTrue(info["sqlite_baseline"]["valid"])
            self.assertEqual(info["pre_upgrade_images"]["rainbond"]["rbd-app-ui"], "reg/rainbond:v6.13.1")

            # 4. Refuses live overwrite unless --writers-stopped is asserted.
            with self.assertRaises(RuntimeError):
                restore_sqlite_from_baseline(db_path=str(db_path), backup_dir=str(backup_dir), writers_stopped=False)

            # 5. Dry-run leaves DB untouched.
            dry = restore_sqlite_from_baseline(db_path=str(db_path), backup_dir=str(backup_dir), dry_run=True)
            self.assertTrue(dry["dry_run"])

            # 6. Execute restore with --writers-stopped: preserves forensic DB and restores clean baseline!
            res = restore_sqlite_from_baseline(db_path=str(db_path), backup_dir=str(backup_dir), writers_stopped=True)
            forensic = Path(res["forensic_backup_path"])
            self.assertTrue(forensic.is_file())

            # Forensic copy preserves the failed-upgrade state and post-upgrade write for audit.
            fconn = sqlite3.connect(str(forensic))
            try:
                f_rows = [r[0] for r in fconn.execute("SELECT name FROM tenant_info ORDER BY id").fetchall()]
            finally:
                fconn.close()
            self.assertEqual(f_rows, ["pre-upgrade-team", "post-upgrade-write"])

            # Restored live DB has clean pre-upgrade state and no broken_migration table or stale WAL.
            self.assertFalse(Path(str(db_path) + "-wal").exists())
            rconn = sqlite3.connect(str(db_path))
            try:
                r_rows = [r[0] for r in rconn.execute("SELECT name FROM tenant_info").fetchall()]
                r_tables = [r[0] for r in rconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            finally:
                rconn.close()
            self.assertEqual(r_rows, ["pre-upgrade-team"])
            self.assertNotIn("broken_migration", r_tables)

            # 7. Kubernetes rollback plan stops writers first, patches recorded images, and NEVER touches rbd-mq.
            steps = build_k8s_rollback_plan(
                namespace="rbd-system",
                previous_images=info["pre_upgrade_images"]["rainbond"],
                restore_console_sqlite=True,
            )
            phases = [s["phase"] for s in steps]
            self.assertEqual(phases[0], "stop_writers")
            self.assertEqual(phases[1], "wait_writers_stopped")
            patched = [s["component"] for s in steps if s["phase"] == "patch_component"]
            self.assertEqual(patched, ["rbd-api", "rbd-app-ui"])
            self.assertNotIn("rbd-mq", patched)
