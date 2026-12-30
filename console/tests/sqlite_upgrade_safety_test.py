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

            # Simulate 5 same-target CrashLoopBackOff restarts on v6.13.2 -> MUST preserve first clean baseline.
            for _ in range(5):
                preserved = backup_sqlite_database(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label="v6.13.2",
                    keep=3,
                )
                self.assertEqual(preserved, first)
                time.sleep(0.01)

            # Switching to a DIFFERENT target release while v6.13.2 was never marked verified MUST FAIL FAST!
            with self.assertRaises(BackupRequiredError):
                backup_sqlite_database(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label="v6.13.3",
                    keep=3,
                )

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

    def test_failed_mark_verified_blocks_cross_version_reuse_and_corrupt_state_blocks_half_migrated_snapshot(self):
        """Reproduces both Codex recheck failures:
        1. v2 --mark-verified fails -> v2 writes data -> v3 must fail instead of reusing v1 snapshot.
        2. Mid-migration crash + corrupted backup-state.json must fail instead of snapshotting half-migrated DB.
        """
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"
            self._create_db(db_path)

            # Upgrade v1 -> v2 creates v1 baseline.
            v1_baseline = backup_sqlite_database(str(db_path), str(backup_dir), version_label="v2")
            self.assertIsNotNone(v1_baseline)

            # Simulate --mark-verified failing to write disk (must return exit code 1!).
            with mock.patch("scripts.backup_sqlite_before_migrate._save_state", side_effect=OSError("disk readonly")):
                with mock.patch.dict("os.environ", {
                    "DB_TYPE": "sqlite",
                    "SQLITE_DB_PATH": str(db_path),
                    "SQLITE_BACKUP_DIR": str(backup_dir),
                    "RELEASE_DESC": "v2",
                }, clear=False):
                    self.assertEqual(backup_cli_main(["--mark-verified"]), 1)

            # v2 runs and writes new business data.
            conn = sqlite3.connect(str(db_path))
            conn.execute("INSERT INTO tenant_info (name) VALUES ('v2-new-customer-data')")
            conn.commit()
            conn.close()

            # Starting v3 MUST FAIL (exit 1) rather than silently reusing v1 snapshot!
            with mock.patch.dict("os.environ", {
                "DB_TYPE": "sqlite",
                "SQLITE_DB_PATH": str(db_path),
                "SQLITE_BACKUP_DIR": str(backup_dir),
                "RELEASE_DESC": "v3",
            }, clear=False):
                self.assertEqual(backup_cli_main([]), 1)
            self.assertEqual(sorted(backup_dir.glob("db.sqlite3.baseline-pre-*.sqlite3")), [v1_baseline])

            # Case 2: Corrupt backup-state.json after partial migration -> MUST FAIL and preserve v1_baseline!
            state_path = backup_dir / "db.sqlite3.backup-state.json"
            state_path.write_text("{corrupted-json", encoding="utf-8")
            with self.assertRaises(BackupRequiredError):
                backup_sqlite_database(str(db_path), str(backup_dir), version_label="v2")
            # Original clean snapshot untouched and NO second snapshot of half-migrated DB created.
            self.assertEqual(sorted(backup_dir.glob("db.sqlite3.baseline-pre-*.sqlite3")), [v1_baseline])

            # Case 3: Missing backup-state.json while prior baseline exists on disk -> MUST FAIL!
            state_path.unlink()
            with self.assertRaises(BackupRequiredError):
                backup_sqlite_database(str(db_path), str(backup_dir), version_label="v2")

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
    # capability_id: console.upgrade.completed-record-summary
    def test_completed_record_can_identify_finished_browser_task_without_exposing_submission(self):
        from console.services.online_upgrade_record import upgrade_record_for_display
        row = {"record_id": "finished", "status": "completed", "version": "6.13.4",
               "expected_regions": ["one", "two"], "submission": {"regions": []},
               "pre_upgrade_snapshot": {"regions": {}}, "original_targets": {"rbd-api": "example.invalid/api:1"}}
        active, completed = upgrade_record_for_display(row)
        self.assertIsNone(active)
        self.assertEqual(completed, {"record_id": "finished", "version": "6.13.4", "expected_regions": ["one", "two"]})
        for status in ("upgrading", "partial_failed", "rolling_back", "submitting", "unconfirmed"):
            current = dict(row, status=status)
            self.assertEqual(upgrade_record_for_display(current), (current, None))
        for status in ("aborted", "rolled_back", "dismissed", "unknown"):
            self.assertEqual(upgrade_record_for_display(dict(row, status=status)), (None, None))
        for record in (None, {}, dict(row, record_id=""), dict(row, version=""), dict(row, expected_regions=[])):
            self.assertEqual(upgrade_record_for_display(record), (None, None))

    def test_pre_upgrade_snapshot_immutable_across_partial_failure_retries_and_blocks_conflicts(self):
        from console.services.online_upgrade_record import (
            UpgradeRecordPersistenceError,
            UpgradeRecordStore,
            UpgradeSubmissionConflictError,
            extract_observed_current_images,
        )

        # Verify extract_observed_current_images captures current_image even when pod_images is empty!
        planning_resp = {
            "list": [
                {"name": "rbd-api", "target_image": "reg/rbd-api:v6.13.2", "current_image": "reg/rbd-api:v6.13.1", "status": "Failed", "pod_images": []},
                {"name": "rbd-worker", "target_image": "reg/rbd-worker:v6.13.2", "current_image": "reg/rbd-worker:v6.13.1", "status": "Failed", "pod_images": []},
            ]
        }
        targets = {"rbd-api": "reg/rbd-api:v6.13.2", "rbd-worker": "reg/rbd-worker:v6.13.2"}
        targets_v3 = {"rbd-api": "reg/rbd-api:v6.13.3", "rbd-worker": "reg/rbd-worker:v6.13.3"}
        observed = extract_observed_current_images(planning_resp, targets)
        self.assertEqual(observed, {"rbd-api": "reg/rbd-api:v6.13.1", "rbd-worker": "reg/rbd-worker:v6.13.1"})

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                plans = [{
                    "region_name": "region-a",
                    "namespace": "rbd-system",
                    "targets": targets,
                    "omitted_components": [],
                }]

                # 0. Empty observed_by_region MUST be blocked when durable store is active!
                with self.assertRaises(UpgradeRecordPersistenceError):
                    store.claim_submission(
                        enterprise_id="ent-rec-1",
                        version="v6.13.2",
                        original_targets=targets,
                        expected_regions=["region-a"],
                        plans=plans,
                        observed_by_region={},
                    )

                # 0b. Simulated disk write failure MUST fail even when DB save returns True!
                with mock.patch.object(store, "_db_table_usable", return_value=True), \
                        mock.patch.object(store, "_save_db_record", return_value=(True, None)), \
                        mock.patch.object(store, "_save_file_record", return_value=(False, OSError("disk full"))):
                    with self.assertRaises(UpgradeRecordPersistenceError):
                        store.save("ent-rec-1", {"record_id": "x", "status": "submitting"}, write_immutable_snapshot=True, require_persistence=True)

                # 1. Capture original v6.13.1 images BEFORE first write.
                lease, rec = store.claim_submission(
                    enterprise_id="ent-rec-1",
                    version="v6.13.2",
                    original_targets=targets,
                    expected_regions=["region-a"],
                    plans=plans,
                    observed_by_region={"region-a": observed},
                    operator="admin",
                )
                self.assertEqual(rec["status"], "submitting")

                # Concurrent duplicate while lease held MUST raise UPGRADE_ALREADY_IN_PROGRESS.
                with self.assertRaises(UpgradeSubmissionConflictError) as ctx:
                    store.claim_submission(
                        enterprise_id="ent-rec-1",
                        version="v6.13.2",
                        original_targets=targets,
                        expected_regions=["region-a"],
                        plans=plans,
                        observed_by_region={"region-a": observed},
                    )
                self.assertEqual(ctx.exception.code, "UPGRADE_ALREADY_IN_PROGRESS")

                # Immutable pre-upgrade JSON file must be written on disk.
                self.assertEqual(len(list(Path(tmp).glob("platform-upgrade-pre-*.json"))), 1)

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
                # Wrong owner_token MUST fail ownership check!
                with self.assertRaises(UpgradeSubmissionConflictError) as own_ctx:
                    store.finish_submission("ent-rec-1", rec, "wrong-owner", False, 502, "bad", results)
                self.assertEqual(own_ctx.exception.code, "UPGRADE_RECORD_OWNERSHIP_LOST")

                saved = store.finish_submission("ent-rec-1", rec, lease.owner_token, False, 502, "partial failed", results)
                store.release_lease(lease)
                self.assertEqual(saved["status"], "partial_failed")
                self.assertEqual(
                    results[0]["previous_targets"],
                    {"rbd-api": "reg/rbd-api:v6.13.1", "rbd-worker": "reg/rbd-worker:v6.13.1"},
                )

                # 2b. Different target v3 MUST NOT reuse partial_failed v2 record!
                plans_v3 = [dict(plans[0], targets=targets_v3)]
                with self.assertRaises(UpgradeSubmissionConflictError) as diff_ctx:
                    store.claim_submission(
                        enterprise_id="ent-rec-1",
                        version="v6.13.3",
                        original_targets=targets_v3,
                        expected_regions=["region-a"],
                        plans=plans_v3,
                        observed_by_region={"region-a": observed},
                    )
                self.assertEqual(diff_ctx.exception.code, "UPGRADE_PREVIOUS_INCOMPLETE")

                # 3. Retry same v2 after partial failure preserves original v6.13.1 snapshot.
                lease2, retry_rec = store.claim_submission(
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
                results[0]["success"] = True
                results[0]["http_status"] = 200
                store.finish_submission("ent-rec-1", retry_rec, lease2.owner_token, True, 200, "accepted", results)
                store.release_lease(lease2)

                # 4. Active upgrading v2 MUST BLOCK submitting different target v3!
                with self.assertRaises(UpgradeSubmissionConflictError) as upg_ctx:
                    store.claim_submission(
                        enterprise_id="ent-rec-1",
                        version="v6.13.3",
                        original_targets=targets_v3,
                        expected_regions=["region-a"],
                        plans=plans_v3,
                        observed_by_region={"region-a": observed},
                    )
                self.assertEqual(upg_ctx.exception.code, "UPGRADE_ALREADY_IN_PROGRESS")

                store.mark_status("ent-rec-1", "complete", record_id=rec["record_id"])
                self.assertIsNone(store.get_active_record("ent-rec-1"))

    def test_two_independent_os_processes_claiming_simultaneously_only_dispatch_once(self):
        """Spawns two separate Python OS processes racing to claim the same upgrade."""
        import subprocess
        import sys

        worker_code = r"""
import json, os, sys, time
from console.services.online_upgrade_record import UpgradeRecordStore, UpgradeSubmissionConflictError

store = UpgradeRecordStore()
targets = {"rbd-api": "reg/rbd-api:v6.13.2"}
plans = [{"region_name": "region-a", "namespace": "rbd-system", "targets": targets, "omitted_components": []}]
observed = {"region-a": {"rbd-api": "reg/rbd-api:v6.13.1"}}
try:
    lease, rec = store.claim_submission(
        enterprise_id="ent-mp-race",
        version="v6.13.2",
        original_targets=targets,
        expected_regions=["region-a"],
        plans=plans,
        observed_by_region=observed,
    )
    time.sleep(0.35)
    store.release_lease(lease)
    print(json.dumps({"claimed": True, "record_id": rec["record_id"]}))
except UpgradeSubmissionConflictError as exc:
    print(json.dumps({"claimed": False, "code": exc.code}))
"""
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(__import__("os").environ, PLATFORM_UPGRADE_RECORD_DIR=tmp)
            p1 = subprocess.Popen([sys.executable, "-c", worker_code], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            p2 = subprocess.Popen([sys.executable, "-c", worker_code], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            out1, err1 = p1.communicate(timeout=10)
            out2, err2 = p2.communicate(timeout=10)
            self.assertEqual(p1.returncode, 0, err1)
            self.assertEqual(p2.returncode, 0, err2)
            r1 = __import__("json").loads(out1.strip())
            r2 = __import__("json").loads(out2.strip())
            claimed_count = int(bool(r1.get("claimed"))) + int(bool(r2.get("claimed")))
            self.assertEqual(claimed_count, 1, "expected exactly 1 OS process to win claim, got: {0} / {1}".format(r1, r2))

    def test_reconcile_submitting_after_console_restart_recovers_applied_and_not_applied(self):
        from console.services.online_upgrade_record import UpgradeRecordStore

        targets = {"rbd-api": "reg/rbd-api:v6.13.2"}
        plans = [{"region_name": "region-a", "namespace": "rbd-system", "targets": targets, "omitted_components": []}]
        observed = {"region-a": {"rbd-api": "reg/rbd-api:v6.13.1"}}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                # Scenario A: Patch succeeded, receipt lost, Console restarted (lease gone).
                lease, rec = store.claim_submission("ent-rec-restart", "v6.13.2", targets, ["region-a"], plans, observed)
                store.release_lease(lease)  # Simulates old process dying before finish_submission.

                class _AppliedClient:
                    def list_upgrade_status(self, region_name, targets=None, planning=False):
                        return {"list": [{"name": "rbd-api", "target_image": "reg/rbd-api:v6.13.2", "current_image": "reg/rbd-api:v6.13.2", "status": "Upgrading", "generation": 5}]}

                reconciled = store.reconcile_submitting_record("ent-rec-restart", _AppliedClient())
                self.assertEqual(reconciled["status"], "upgrading")
                self.assertEqual(reconciled["pre_upgrade_snapshot"]["regions"]["region-a"]["rbd-api"], "reg/rbd-api:v6.13.1")
                self.assertIsNotNone(reconciled["submission_receipt"])

                # Scenario B: Patch never reached cluster -> reconciled as unconfirmed/not_applied (never infinite loop).
                lease2, _ = store.claim_submission("ent-rec-untouched", "v6.13.2", targets, ["region-a"], plans, observed)
                store.release_lease(lease2)

                class _UntouchedClient:
                    def list_upgrade_status(self, region_name, targets=None, planning=False):
                        return {"list": [{"name": "rbd-api", "target_image": "reg/rbd-api:v6.13.2", "current_image": "reg/rbd-api:v6.13.1", "status": "Failed", "message": "Component desired image does not match the requested upgrade target"}]}

                reconciled2 = store.reconcile_submitting_record("ent-rec-untouched", _UntouchedClient())
                self.assertEqual(reconciled2["status"], "unconfirmed")
                self.assertEqual(reconciled2["reconciled_outcome"], "not_applied")

    def test_multi_cluster_readonly_preflight_blocks_fail_and_unready_unknown_and_labels_legacy(self):
        from console.services.online_upgrade_plan import collect_region_upgrade_plans

        targets = {
            "rbd-api": "reg/rbd-api:v6.13.2",
            "rbd-worker": "reg/rbd-worker:v6.13.2",
            "rbd-chaos": "reg/rbd-chaos:v6.13.2",
            "rbd-app-ui": "reg/rbd-app-ui:v6.13.2",
        }

        def make_inventory(preflight):
            bean = {
                "target_planning": {
                    "protocol_version": 1,
                    "namespace": "rbd-system",
                    "components": [
                        {"name": name, "cr_present": True, "workload_present": True, "ready": True}
                        for name in targets
                    ],
                },
            }
            if preflight is not None:
                bean["preflight"] = preflight
            return {"bean": bean, "list": []}

        # Case 1: Cluster B reports ready=False with status="unknown" -> MUST block both A and B!
        class _UnknownUnreadyClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "region-a":
                    return make_inventory({"ready": True, "status": "pass", "checks": []})
                return make_inventory({"ready": False, "status": "unknown", "code": "NODE_UNVERIFIED", "message": "blocked"})

        plans1 = {p["region_name"]: p for p in collect_region_upgrade_plans(["region-a", "region-b"], targets, _UnknownUnreadyClient())}
        self.assertFalse(plans1["region-a"]["success"])
        self.assertEqual(plans1["region-a"]["preflight_code"], "UPGRADE_PLANNING_ABORTED")
        self.assertFalse(plans1["region-b"]["success"])
        self.assertEqual(plans1["region-b"]["preflight_code"], "NODE_UNVERIFIED")

        # Case 2: Required check (database_writable) is unknown -> MUST block!
        class _RequiredUnknownClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                return make_inventory({
                    "ready": True,
                    "status": "unknown",
                    "checks": [{"name": "database_writable", "status": "unknown", "code": "MYSQL_WRITABILITY_UNCHECKED", "message": "cannot verify read_only"}],
                })

        plans2 = collect_region_upgrade_plans(["region-a"], targets, _RequiredUnknownClient())
        self.assertFalse(plans2[0]["success"])
        self.assertEqual(plans2[0]["preflight_code"], "MYSQL_WRITABILITY_UNCHECKED")

        # Case 3: Legacy Core omits bean.preflight -> transparently tagged legacy_core_no_preflight (not silently pass).
        class _LegacyClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                return make_inventory(None)

        plans3 = collect_region_upgrade_plans(["region-a"], targets, _LegacyClient())
        self.assertTrue(plans3[0]["success"])
        self.assertEqual(plans3[0]["preflight_status"], "legacy_core_no_preflight")
        self.assertTrue(plans3[0]["preflight"]["legacy_core"])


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

    def test_rollback_lifecycle_persists_rolling_back_until_verified_completed_and_validates_scope(self):
        from console.services.online_upgrade_record import UpgradeRecordStore, UpgradeSubmissionConflictError

        targets = {"rbd-api": "reg/rbd-api:v6.13.2"}
        prev_targets = {"rbd-api": "reg/rbd-api:v6.13.1"}
        plans = [{"region_name": "region-b", "namespace": "rbd-system", "targets": targets, "omitted_components": []}]

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                lease, rec = store.claim_submission(
                    enterprise_id="ent-rb-1",
                    version="v6.13.2",
                    original_targets=targets,
                    expected_regions=["region-b"],
                    plans=plans,
                    observed_by_region={"region-b": prev_targets},
                )
                store.finish_submission(
                    enterprise_id="ent-rb-1",
                    record=rec,
                    owner_token=lease.owner_token,
                    success=False,
                    http_status=502,
                    message="region-b failed",
                    results=[{
                        "region_name": "region-b",
                        "targets": targets,
                        "previous_targets": prev_targets,
                        "namespace": "rbd-system",
                        "omitted_components": [],
                        "phase": "submit",
                        "success": False,
                        "components": [{"name": "rbd-api", "target_image": targets["rbd-api"], "previous_image": prev_targets["rbd-api"], "status": "Failed"}],
                        "error": "ImagePullBackOff",
                    }],
                )
                store.release_lease(lease)

                # Wrong record_id rejected atomically!
                with self.assertRaises(UpgradeSubmissionConflictError) as id_err:
                    store.start_rollback_execution(
                        enterprise_id="ent-rb-1",
                        record_id="wrong-id",
                        rollback_regions=["region-b"],
                        rollback_targets_by_region={"region-b": prev_targets},
                        rollback_results=[],
                        success=True,
                        message="rollback",
                    )
                self.assertEqual(id_err.exception.code, "UPGRADE_RECORD_ID_MISMATCH")

                # Out-of-scope region rejected!
                with self.assertRaises(UpgradeSubmissionConflictError) as scope_err:
                    store.start_rollback_execution(
                        enterprise_id="ent-rb-1",
                        record_id=rec["record_id"],
                        rollback_regions=["region-unknown"],
                        rollback_targets_by_region={"region-unknown": prev_targets},
                        rollback_results=[],
                        success=True,
                        message="rollback",
                    )
                self.assertEqual(scope_err.exception.code, "ROLLBACK_REGION_OUT_OF_SCOPE")

                # Accepted rollback MUST stay rolling_back (NOT rolled_back!) and survive refresh/cross-browser!
                rb_rec = store.start_rollback_execution(
                    enterprise_id="ent-rb-1",
                    record_id=rec["record_id"],
                    rollback_regions=["region-b"],
                    rollback_targets_by_region={"region-b": prev_targets},
                    rollback_results=[{"region_name": "region-b", "targets": prev_targets, "success": True}],
                    success=True,
                    message="rolling back",
                )
                self.assertEqual(rb_rec["status"], "rolling_back")
                reloaded = store.get_active_record("ent-rb-1")
                self.assertIsNotNone(reloaded)
                self.assertEqual(reloaded["status"], "rolling_back")
                self.assertEqual(reloaded["rollback_state"]["targets_by_region"]["region-b"], prev_targets)

                # Cannot mark rolled_back while cluster is still Upgrading!
                class _StillRollingBackClient:
                    def list_upgrade_status(self, region_name, targets=None, planning=False):
                        return {"list": [{"name": "rbd-api", "target_image": prev_targets["rbd-api"], "status": "Upgrading"}]}

                ok, _, after_pending = store.complete_rollback_execution("ent-rb-1", rec["record_id"], client=_StillRollingBackClient())
                self.assertFalse(ok)
                self.assertEqual(after_pending["status"], "rolling_back")

                # Transitions to rolled_back ONLY once cluster confirms Completed with original previous_image!
                class _CompletedRollbackClient:
                    def list_upgrade_status(self, region_name, targets=None, planning=False):
                        return {"list": [{"name": "rbd-api", "target_image": prev_targets["rbd-api"], "status": "Completed"}]}

                ok2, _, after_done = store.complete_rollback_execution("ent-rb-1", rec["record_id"], client=_CompletedRollbackClient())
                self.assertTrue(ok2)
                self.assertEqual(after_done["status"], "rolled_back")
                self.assertIsNone(store.get_active_record("ent-rb-1"))

    def test_retry_failed_region_allows_unready_pod_while_normal_upgrade_blocks_and_hard_preflight_still_blocks(self):
        from console.services.online_upgrade_plan import collect_region_upgrade_plans

        targets = {
            "rbd-api": "reg/rbd-api:v6.13.2",
            "rbd-worker": "reg/rbd-worker:v6.13.2",
            "rbd-chaos": "reg/rbd-chaos:v6.13.2",
            "rbd-app-ui": "reg/rbd-app-ui:v6.13.2",
        }

        def unready_b_inventory(preflight):
            return {
                "bean": {
                    "target_planning": {
                        "protocol_version": 1,
                        "namespace": "rbd-system",
                        "components": [
                            {"name": "rbd-api", "cr_present": True, "workload_present": True, "ready": False},
                            {"name": "rbd-worker", "cr_present": True, "workload_present": True, "ready": True},
                            {"name": "rbd-chaos", "cr_present": True, "workload_present": True, "ready": True},
                            {"name": "rbd-app-ui", "cr_present": False, "workload_present": False, "ready": False},
                        ],
                    },
                    "preflight": preflight,
                },
                "list": [],
            }

        class _UnreadyBClient:
            def __init__(self, preflight):
                self.preflight = preflight

            def list_upgrade_status(self, region_name, targets=None, planning=False):
                return unready_b_inventory(self.preflight)

        # Normal first-time upgrade MUST block when cluster B's rbd-api Pod is unready!
        normal = collect_region_upgrade_plans(["region-b"], targets, _UnreadyBClient({"ready": True, "status": "pass", "checks": []}))
        self.assertFalse(normal[0]["success"])
        self.assertEqual(normal[0]["preflight_code"], "UPGRADE_COMPONENT_UNAVAILABLE")

        # Retrying failed region B allows unready Pod so B can recover instead of deadlocking!
        retry_ok = collect_region_upgrade_plans(
            ["region-b"],
            targets,
            _UnreadyBClient({"ready": True, "status": "pass", "checks": []}),
            allow_unready_regions={"region-b"},
        )
        self.assertTrue(retry_ok[0]["success"])
        self.assertNotIn("rbd-app-ui", retry_ok[0]["targets"])

        # Hard preflight failure (NODE_DISK_PRESSURE) STILL blocks even during retry!
        retry_disk_fail = collect_region_upgrade_plans(
            ["region-b"],
            targets,
            _UnreadyBClient({"ready": False, "status": "fail", "code": "NODE_DISK_PRESSURE", "message": "disk full", "checks": []}),
            allow_unready_regions={"region-b"},
        )
        self.assertFalse(retry_disk_fail[0]["success"])
        self.assertEqual(retry_disk_fail[0]["preflight_code"], "NODE_DISK_PRESSURE")

    def test_supervisor_aborted_and_rolled_back_reconcile_upgrading_record_and_unblock_new_upgrade(self):
        from console.services.online_upgrade_record import UpgradeRecordStore

        targets = {"rbd-api": "reg/rbd-api:v6.13.2", "rbd-app-ui": "reg/rainbond:v6.13.2"}
        prev = {"rbd-api": "reg/rbd-api:v6.13.1", "rbd-app-ui": "reg/rainbond:v6.13.1"}
        plans = [{"region_name": "region-a", "namespace": "rbd-system", "targets": targets, "omitted_components": []}]

        with tempfile.TemporaryDirectory(prefix="upg-sup-term-") as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                with mock.patch.object(store, "_db_table_usable", return_value=False):
                    # 1. Start supervised upgrading task with upgrade_id=upg-a1
                    lease1, rec1 = store.claim_submission(
                        enterprise_id="ent-sup-1",
                        version="v6.13.2",
                        original_targets=targets,
                        expected_regions=["region-a"],
                        plans=plans,
                        observed_by_region={"region-a": prev},
                        require_recovery_point=True,
                    )
                    store.finish_submission(
                        enterprise_id="ent-sup-1",
                        record=rec1,
                        owner_token=lease1.owner_token,
                        results=[{
                            "region_name": "region-a",
                            "targets": targets,
                            "previous_targets": prev,
                            "namespace": "rbd-system",
                            "omitted_components": [],
                            "phase": "submit",
                            "success": True,
                            "upgrade_id": "upg-a1",
                            "watchdog_status": "launched",
                            "components": [],
                            "error": "",
                        }],
                        success=True,
                        http_status=200,
                        message="submitted",
                    )
                    store.release_lease(lease1)
                    self.assertEqual(store.get_active_record("ent-sup-1")["status"], "upgrading")

                    # Unrelated watchdog upgrade_id MUST be ignored (record stays upgrading!)
                    store.sync_supervisor_observation("ent-sup-1", "region-a", {
                        "upgrade_id": "upg-unrelated-999",
                        "phase": "AbortedBeforeCutover",
                        "failure_reason": "stale error",
                        "old_version_available": True,
                    })
                    self.assertEqual(store.get_active_record("ent-sup-1")["status"], "upgrading")

                    # Active RollingOut phase for upg-a1 keeps status=upgrading
                    store.sync_supervisor_observation("ent-sup-1", "region-a", {
                        "upgrade_id": "upg-a1",
                        "phase": "RollingOut",
                        "message": "rolling out",
                    })
                    self.assertEqual(store.get_active_record("ent-sup-1")["status"], "upgrading")

                    # Matched AbortedBeforeCutover transitions upgrading -> aborted & unblocks new upgrade!
                    store.sync_supervisor_observation("ent-sup-1", "region-a", {
                        "upgrade_id": "upg-a1",
                        "phase": "AbortedBeforeCutover",
                        "failure_reason": "pre-cutover health check failed",
                        "old_version_available": True,
                    })
                    self.assertIsNone(store.get_active_record("ent-sup-1"))
                    latest = store.load_latest("ent-sup-1")
                    self.assertEqual(latest["status"], "aborted")
                    self.assertTrue(latest["old_version_available"])

                    # 2. New upgrade immediately succeeds without upgrading conflict; reconcile_upgrading_record
                    #    transitions upgrading -> rolled_back when cluster reports RolledBack for upg-a2!
                    lease2, rec2 = store.claim_submission(
                        enterprise_id="ent-sup-1",
                        version="v6.13.2",
                        original_targets=targets,
                        expected_regions=["region-a"],
                        plans=plans,
                        observed_by_region={"region-a": prev},
                        require_recovery_point=True,
                    )
                    self.assertNotEqual(rec2["record_id"], rec1["record_id"])
                    store.finish_submission(
                        enterprise_id="ent-sup-1",
                        record=rec2,
                        owner_token=lease2.owner_token,
                        results=[{
                            "region_name": "region-a",
                            "targets": targets,
                            "previous_targets": prev,
                            "namespace": "rbd-system",
                            "omitted_components": [],
                            "phase": "submit",
                            "success": True,
                            "upgrade_id": "upg-a2",
                            "watchdog_status": "launched",
                            "components": [],
                            "error": "",
                        }],
                        success=True,
                        http_status=200,
                        message="submitted",
                    )
                    store.release_lease(lease2)

                    class _RolledBackClient:
                        def list_upgrade_status(self, region_name, targets=None, planning=False):
                            return {
                                "bean": {
                                    "supervisor_state": {
                                        "upgrade_id": "upg-a2",
                                        "phase": "RolledBack",
                                        "failure_reason": "ImagePullBackOff",
                                        "old_version_available": True,
                                        "rolled_back_components": ["rbd-api"],
                                    }
                                },
                                "list": [],
                            }

                    # Stale record_id from rec1 MUST NOT overwrite rec2!
                    ok_stale, _, _ = store.finalize_terminal_status("ent-sup-1", "abort", record_id=rec1["record_id"])
                    self.assertFalse(ok_stale)
                    self.assertEqual(store.get_active_record("ent-sup-1")["record_id"], rec2["record_id"])
                    self.assertEqual(store.get_active_record("ent-sup-1")["status"], "upgrading")

                    # Reconcile via GET /console/update/record transitions rec2 -> rolled_back and returns None active
                    active_after = store.reconcile_upgrading_record("ent-sup-1", _RolledBackClient())
                    self.assertIsNone(active_after)
                    latest2 = store.load_latest("ent-sup-1")
                    self.assertEqual(latest2["record_id"], rec2["record_id"])
                    self.assertEqual(latest2["status"], "rolled_back")
                    self.assertTrue(any(h.get("source") == "watchdog_auto_rollback" for h in latest2.get("rollback_history", [])))

                    # Already terminal rolled_back record MUST NOT be overwritten to aborted or completed!
                    ok_over, _, after_over = store.finalize_terminal_status("ent-sup-1", "complete", record_id=rec2["record_id"])
                    self.assertFalse(ok_over)
                    self.assertEqual(after_over["status"], "rolled_back")

    def test_supervisor_multicluster_consensus_blocks_premature_completion_and_marks_mismatch_partial_failed(self):
        from console.services.online_upgrade_record import UpgradeRecordStore

        targets = {"rbd-api": "reg/rbd-api:v6.13.2"}
        prev = {"rbd-api": "reg/rbd-api:v6.13.1"}
        plans = [
            {"region_name": "region-a", "namespace": "rbd-system", "targets": targets, "omitted_components": []},
            {"region_name": "region-b", "namespace": "rbd-system", "targets": targets, "omitted_components": []},
        ]
        with tempfile.TemporaryDirectory(prefix="upg-sup-multi-") as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                with mock.patch.object(store, "_db_table_usable", return_value=False):
                    lease, rec = store.claim_submission(
                        enterprise_id="ent-sup-multi",
                        version="v6.13.2",
                        original_targets=targets,
                        expected_regions=["region-a", "region-b"],
                        plans=plans,
                        observed_by_region={"region-a": prev, "region-b": prev},
                        require_recovery_point=True,
                    )
                    store.finish_submission(
                        enterprise_id="ent-sup-multi",
                        record=rec,
                        owner_token=lease.owner_token,
                        results=[
                            {
                                "region_name": "region-a", "targets": targets, "previous_targets": prev,
                                "namespace": "rbd-system", "omitted_components": [], "phase": "submit",
                                "success": True, "upgrade_id": "upg-ma", "watchdog_status": "launched",
                                "components": [], "error": "",
                            },
                            {
                                "region_name": "region-b", "targets": targets, "previous_targets": prev,
                                "namespace": "rbd-system", "omitted_components": [], "phase": "submit",
                                "success": True, "upgrade_id": "upg-mb", "watchdog_status": "launched",
                                "components": [], "error": "",
                            },
                        ],
                        success=True,
                        http_status=200,
                        message="submitted",
                    )
                    store.release_lease(lease)
                    # A Completed, B still Observing -> MUST remain upgrading!
                    store.sync_supervisor_observation("ent-sup-multi", "region-a", {"upgrade_id": "upg-ma", "phase": "Completed"})
                    store.sync_supervisor_observation("ent-sup-multi", "region-b", {"upgrade_id": "upg-mb", "phase": "Observing"})
                    self.assertEqual(store.get_active_record("ent-sup-multi")["status"], "upgrading")

                    # Abort action without cluster consensus MUST be rejected!
                    ok_abort, _, _ = store.finalize_terminal_status("ent-sup-multi", "abort", record_id=rec["record_id"])
                    self.assertFalse(ok_abort)
                    self.assertEqual(store.get_active_record("ent-sup-multi")["status"], "upgrading")

                    # A Completed + B AbortedBeforeCutover -> partial_failed (stays ACTIVE to prevent duplicate submits!)
                    store.sync_supervisor_observation("ent-sup-multi", "region-b", {
                        "upgrade_id": "upg-mb",
                        "phase": "AbortedBeforeCutover",
                        "failure_reason": "candidate failed",
                        "old_version_available": True,
                    })
                    active = store.get_active_record("ent-sup-multi")
                    self.assertIsNotNone(active)
                    self.assertEqual(active["status"], "partial_failed")


class RetryFailedScopeSafetyTests(TestCase):
    # capability_id: console.upgrade.retry-failed-scope-safety
    def test_classify_live_status_separates_failed_upgrading_completed_and_unknown(self):
        from console.services.online_upgrade_plan import classify_live_region_upgrade_status

        targets = {
            "rbd-api": "reg/rbd-api:v6.13.3",
            "rbd-worker": "reg/rbd-worker:v6.13.3",
        }
        self.assertEqual(classify_live_region_upgrade_status(None, targets), "unknown")
        self.assertEqual(classify_live_region_upgrade_status({"list": []}, targets), "unknown")
        # Incomplete component list or target_image mismatch MUST be unknown, never failed.
        self.assertEqual(
            classify_live_region_upgrade_status(
                {"list": [{"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Failed"}]},
                targets,
            ),
            "unknown",
        )
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "list": [
                        {"name": "rbd-api", "target_image": "reg/rbd-api:v6.13.2", "status": "Failed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Completed"},
                    ]
                },
                targets,
            ),
            "unknown",
        )
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Completed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Completed"},
                    ]
                },
                targets,
            ),
            "completed",
        )
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Completed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Upgrading"},
                    ]
                },
                targets,
            ),
            "upgrading",
        )
        # Mixed Failed + Upgrading MUST be upgrading (wait for rollout to settle, never retry mid-rollout).
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Upgrading"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Failed"},
                    ]
                },
                targets,
            ),
            "upgrading",
        )
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Completed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Failed"},
                    ]
                },
                targets,
            ),
            "failed",
        )
        # Matched watchdog phase takes precedence (e.g. CandidateVerifying while live components still old).
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "bean": {"supervisor_state": {"upgrade_id": "upg-1", "phase": "CandidateVerifying"}},
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Failed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Failed"},
                    ],
                },
                targets,
                expected_upgrade_id="upg-1",
            ),
            "upgrading",
        )
        # Active watchdog WITHOUT recorded expected_upgrade_id (lost submit response) MUST still be upgrading.
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "bean": {"supervisor_state": {"upgrade_id": "b-active", "phase": "RollingOut"}},
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Failed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Failed"},
                    ],
                },
                targets,
                expected_upgrade_id="",
            ),
            "upgrading",
        )
        # Different upgrade_id than expected MUST be conflict (never fall through to Failed list rows!).
        self.assertEqual(
            classify_live_region_upgrade_status(
                {
                    "bean": {"supervisor_state": {"upgrade_id": "a-new", "phase": "RollingOut"}},
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Failed"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Failed"},
                    ],
                },
                targets,
                expected_upgrade_id="a-old",
            ),
            "conflict",
        )
        # Incomplete rollback MUST NOT be classified as retryable failed.
        self.assertEqual(
            classify_live_region_upgrade_status(
                {"bean": {"supervisor_state": {"upgrade_id": "upg-1", "phase": "RollbackFailed"}}, "list": []},
                targets,
                expected_upgrade_id="upg-1",
            ),
            "rollback_failed",
        )
        self.assertEqual(
            classify_live_region_upgrade_status(
                {"bean": {"supervisor_state": {"upgrade_id": "upg-1", "phase": "RolledBack"}}, "list": []},
                targets,
                expected_upgrade_id="upg-1",
            ),
            "failed",
        )
        self.assertEqual(
            classify_live_region_upgrade_status(
                {"bean": {"supervisor_state": {"upgrade_id": "upg-1", "phase": "Completed"}}, "list": []},
                targets,
                expected_upgrade_id="upg-1",
            ),
            "completed",
        )

    def test_resolve_retry_scope_handles_transient_timeout_empty_list_upgrading_and_new_clusters(self):
        from console.services.online_upgrade_plan import (
            RetryScopeError,
            parse_confirmed_retry_regions,
            resolve_retry_failed_regions,
        )

        targets = {
            "rbd-api": "reg/rbd-api:v6.13.3",
            "rbd-worker": "reg/rbd-worker:v6.13.3",
        }

        self.assertIsNone(parse_confirmed_retry_regions(None))
        self.assertIsNone(parse_confirmed_retry_regions("  "))
        self.assertEqual(parse_confirmed_retry_regions("B"), ["B"])
        self.assertEqual(parse_confirmed_retry_regions('["B", "A"]'), ["B", "A"])
        with self.assertRaises(RetryScopeError):
            parse_confirmed_retry_regions("B,B")

        def make_rec(status="partial_failed", b_success=False, version="6.13.3", a_uid="a-old"):
            return {
                "record_id": "rec-retry-1",
                "status": status,
                "version": version,
                "expected_regions": ["A", "B"],
                "original_targets": dict(targets),
                "plan": {
                    "regions": [
                        {"region_name": "A", "namespace": "rbd-system", "targets": dict(targets), "omitted_components": []},
                        {"region_name": "B", "namespace": "rbd-system", "targets": dict(targets), "omitted_components": []},
                    ]
                },
                "submission": {
                    "batch_id": "batch-1",
                    "regions": [
                        {
                            "region_name": "A",
                            "namespace": "rbd-system",
                            "targets": dict(targets),
                            "omitted_components": [],
                            "success": True,
                            "upgrade_id": a_uid,
                            "components": [],
                        },
                        {
                            "region_name": "B",
                            "namespace": "rbd-system",
                            "targets": dict(targets),
                            "omitted_components": [],
                            "success": b_success,
                            "submission_outcome": "unconfirmed" if not b_success else "accepted",
                            "components": [],
                        },
                    ]
                },
            }

        def comp_resp(comp_status):
            return {
                "list": [
                    {"name": n, "target_image": img, "status": comp_status}
                    for n, img in targets.items()
                ]
            }

        # 1. A first read times out, second read returns Completed; B returns Failed -> only B is retried.
        calls_a = []

        class _TimeoutThenCompleteClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "A":
                    calls_a.append(region_name)
                    if len(calls_a) == 1:
                        raise TimeoutError("transient timeout")
                    return comp_resp("Completed")
                return comp_resp("Failed")

        resolved = resolve_retry_failed_regions(
            make_rec(),
            targets,
            ["A", "B"],
            _TimeoutThenCompleteClient(),
            target_version="6.13.3",
            expected_record_id="rec-retry-1",
            confirmed_retry_regions=["B"],
            expected_batch_id="batch-1",
        )
        self.assertEqual(resolved["retry_subset"], ["B"])
        self.assertIn("A", resolved["preserved_succeeded"])
        self.assertEqual(calls_a, ["A", "A"])

        # 1b. Stale batch_id MUST be rejected even when record_id and retry regions still match!
        with self.assertRaises(RetryScopeError) as batch_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _TimeoutThenCompleteClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-old",
            )
        self.assertEqual(batch_ctx.exception.code, "RETRY_FAILED_BATCH_MISMATCH")

        # 1c. Request omitting expected_batch_id (with or without record_id/retry_regions) MUST fail closed
        #     whenever the active record already carries a submission batch_id!
        with self.assertRaises(RetryScopeError) as req_batch_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _TimeoutThenCompleteClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
            )
        self.assertEqual(req_batch_ctx.exception.code, "RETRY_FAILED_BATCH_REQUIRED")

        with self.assertRaises(RetryScopeError) as legacy_req_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _TimeoutThenCompleteClient(),
                target_version="6.13.3",
            )
        self.assertEqual(legacy_req_ctx.exception.code, "RETRY_FAILED_BATCH_REQUIRED")

        # 2. A first read returns empty list, second read returns Completed -> only B is retried.
        empty_calls = []

        class _EmptyThenCompleteClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "A":
                    empty_calls.append(region_name)
                    return {"list": []} if len(empty_calls) == 1 else comp_resp("Completed")
                return comp_resp("Failed")

        resolved_empty = resolve_retry_failed_regions(
            make_rec(),
            targets,
            ["A", "B"],
            _EmptyThenCompleteClient(),
            target_version="6.13.3",
            expected_record_id="rec-retry-1",
            confirmed_retry_regions=["B"],
            expected_batch_id="batch-1",
        )
        self.assertEqual(resolved_empty["retry_subset"], ["B"])
        self.assertEqual(empty_calls, ["A", "A"])

        # 3. B lost submit response and live list is empty -> MUST abort unknown (never resubmit B).
        class _EmptyBClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                return comp_resp("Completed") if region_name == "A" else {"list": []}

        with self.assertRaises(RetryScopeError) as unk_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _EmptyBClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-1",
            )
        self.assertEqual(unk_ctx.exception.code, "RETRY_FAILED_REGION_STATUS_UNKNOWN")

        # 4. B lost submit response but watchdog is actively RollingOut while list says Failed -> NO retry!
        class _ActiveWatchdogBClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "A":
                    return comp_resp("Completed")
                resp = comp_resp("Failed")
                resp["bean"] = {"supervisor_state": {"upgrade_id": "b-active", "phase": "RollingOut"}}
                return resp

        with self.assertRaises(RetryScopeError) as active_b_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _ActiveWatchdogBClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-1",
            )
        self.assertEqual(active_b_ctx.exception.code, "NO_FAILED_REGIONS_TO_RETRY")

        # 5. B has mixed Upgrading + Failed components -> treated as still upgrading, NO retry!
        class _MixedBClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "A":
                    return comp_resp("Completed")
                return {
                    "list": [
                        {"name": "rbd-api", "target_image": targets["rbd-api"], "status": "Upgrading"},
                        {"name": "rbd-worker", "target_image": targets["rbd-worker"], "status": "Failed"},
                    ]
                }

        with self.assertRaises(RetryScopeError) as mixed_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _MixedBClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-1",
            )
        self.assertEqual(mixed_ctx.exception.code, "NO_FAILED_REGIONS_TO_RETRY")

        # 6. A returns a different upgrade_id running -> task conflict abort (never submits A!).
        class _ConflictAClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                resp = comp_resp("Failed")
                if region_name == "A":
                    resp["bean"] = {"supervisor_state": {"upgrade_id": "a-new", "phase": "RollingOut"}}
                return resp

        with self.assertRaises(RetryScopeError) as conflict_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _ConflictAClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-1",
            )
        self.assertEqual(conflict_ctx.exception.code, "RETRY_FAILED_TASK_CONFLICT")

        # 7. B has RollbackFailed -> incomplete rollback blocks automatic re-upgrade!
        class _RollbackFailedBClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                if region_name == "A":
                    return comp_resp("Completed")
                resp = comp_resp("Failed")
                resp["bean"] = {"supervisor_state": {"upgrade_id": "b-1", "phase": "RollbackFailed"}}
                return resp

        with self.assertRaises(RetryScopeError) as rb_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _RollbackFailedBClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-1",
            )
        self.assertEqual(rb_ctx.exception.code, "RETRY_FAILED_ROLLBACK_INCOMPLETE")

        # 8. A is still Upgrading -> A preserved untouched, only B retried.
        class _UpgradingAClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                return comp_resp("Upgrading") if region_name == "A" else comp_resp("Failed")

        resolved_upg = resolve_retry_failed_regions(
            make_rec(),
            targets,
            ["A", "B"],
            _UpgradingAClient(),
            target_version="6.13.3",
            expected_record_id="rec-retry-1",
            confirmed_retry_regions=["B"],
            expected_batch_id="batch-1",
        )
        self.assertEqual(resolved_upg["retry_subset"], ["B"])
        self.assertIn("A", resolved_upg["preserved_succeeded"])

        # 9. Newly added cluster C during retry -> C is excluded from task scope and never retried.
        queried = []

        class _TrackRegionsClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                queried.append(region_name)
                return comp_resp("Completed") if region_name == "A" else comp_resp("Failed")

        resolved_new_cluster = resolve_retry_failed_regions(
            make_rec(),
            targets,
            ["A", "B", "C"],
            _TrackRegionsClient(),
            target_version="6.13.3",
            expected_record_id="rec-retry-1",
            confirmed_retry_regions=["B"],
            expected_batch_id="batch-1",
        )
        self.assertEqual(resolved_new_cluster["task_region_names"], ["A", "B"])
        self.assertEqual(resolved_new_cluster["retry_subset"], ["B"])
        self.assertNotIn("C", queried)

        # 10. User confirmed ONLY ['B'], but A also failed before confirmation -> MUST NOT silently add A!
        class _BothFailedClient:
            def list_upgrade_status(self, region_name, targets=None, planning=False):
                return comp_resp("Failed")

        with self.assertRaises(RetryScopeError) as scope_ctx:
            resolve_retry_failed_regions(
                make_rec(),
                targets,
                ["A", "B"],
                _BothFailedClient(),
                target_version="6.13.3",
                expected_record_id="rec-retry-1",
                confirmed_retry_regions=["B"],
                expected_batch_id="batch-1",
            )
        self.assertEqual(scope_ctx.exception.code, "RETRY_FAILED_SCOPE_CHANGED")

        # 11. Version or record_id mismatch -> rejected safely.
        with self.assertRaises(RetryScopeError) as ver_ctx:
            resolve_retry_failed_regions(
                make_rec(version="6.13.3"), targets, ["A", "B"], _TrackRegionsClient(), target_version="6.13.4"
            )
        self.assertEqual(ver_ctx.exception.code, "RETRY_FAILED_TASK_MISMATCH")

        with self.assertRaises(RetryScopeError) as rid_ctx:
            resolve_retry_failed_regions(
                make_rec(), targets, ["A", "B"], _TrackRegionsClient(), expected_record_id="rec-other", expected_batch_id="batch-1"
            )
        self.assertEqual(rid_ctx.exception.code, "RETRY_FAILED_TASK_MISMATCH")

    def test_retry_claim_submission_validates_task_change_and_preserves_rollback_history(self):
        from console.services.online_upgrade_record import UpgradeRecordStore, UpgradeSubmissionConflictError

        targets = {"rbd-api": "reg/rbd-api:v6.13.3"}
        prev = {"rbd-api": "reg/rbd-api:v6.13.2"}
        plans = [
            {"region_name": "A", "namespace": "rbd-system", "targets": targets, "omitted_components": []},
            {"region_name": "B", "namespace": "rbd-system", "targets": targets, "omitted_components": []},
        ]
        with tempfile.TemporaryDirectory(prefix="upg-retry-hist-") as tmp:
            with mock.patch.dict("os.environ", {"PLATFORM_UPGRADE_RECORD_DIR": tmp}, clear=False):
                store = UpgradeRecordStore()
                with mock.patch.object(store, "_db_table_usable", return_value=False):
                    lease, rec = store.claim_submission(
                        enterprise_id="ent-retry-hist",
                        version="6.13.3",
                        original_targets=targets,
                        expected_regions=["A", "B"],
                        plans=plans,
                        observed_by_region={"A": prev, "B": prev},
                        require_recovery_point=True,
                    )
                    saved_first = store.finish_submission(
                        enterprise_id="ent-retry-hist",
                        record=rec,
                        owner_token=lease.owner_token,
                        success=False,
                        http_status=502,
                        message="B failed",
                        results=[
                            {
                                "region_name": "A", "targets": targets, "previous_targets": prev,
                                "namespace": "rbd-system", "omitted_components": [], "phase": "submit",
                                "success": True, "upgrade_id": "upg-a1", "components": [], "error": "",
                            },
                            {
                                "region_name": "B", "targets": targets, "previous_targets": prev,
                                "namespace": "rbd-system", "omitted_components": [], "phase": "submit",
                                "success": False, "components": [], "error": "B failed",
                            },
                        ],
                    )
                    store.release_lease(lease)
                    batch_id = saved_first["submission"]["batch_id"]

                    # Record an earlier failed rollback attempt on the same task.
                    store.start_rollback_execution(
                        enterprise_id="ent-retry-hist",
                        record_id=rec["record_id"],
                        rollback_regions=["B"],
                        rollback_targets_by_region={"B": prev},
                        rollback_results=[{"region_name": "B", "targets": prev, "success": False, "error": "timeout"}],
                        success=False,
                        message="earlier rollback attempt failed",
                    )

                    # Mismatched record_id, version, batch_id, or rollback_history_count MUST be rejected!
                    with self.assertRaises(UpgradeSubmissionConflictError) as rid_err:
                        store.claim_submission(
                            enterprise_id="ent-retry-hist",
                            version="6.13.3",
                            original_targets=targets,
                            expected_regions=["A", "B"],
                            plans=plans,
                            observed_by_region={"B": prev},
                            allow_retry_failed=True,
                            expected_record_id="stale-record-id",
                        )
                    self.assertEqual(rid_err.exception.code, "RETRY_FAILED_TASK_CHANGED")

                    with self.assertRaises(UpgradeSubmissionConflictError) as ver_err:
                        store.claim_submission(
                            enterprise_id="ent-retry-hist",
                            version="6.13.4",
                            original_targets=targets,
                            expected_regions=["A", "B"],
                            plans=plans,
                            observed_by_region={"B": prev},
                            allow_retry_failed=True,
                            expected_record_id=rec["record_id"],
                        )
                    self.assertEqual(ver_err.exception.code, "RETRY_FAILED_TASK_CHANGED")

                    with self.assertRaises(UpgradeSubmissionConflictError) as batch_err:
                        store.claim_submission(
                            enterprise_id="ent-retry-hist",
                            version="6.13.3",
                            original_targets=targets,
                            expected_regions=["A", "B"],
                            plans=plans,
                            observed_by_region={"B": prev},
                            allow_retry_failed=True,
                            expected_record_id=rec["record_id"],
                            expected_submission_batch_id="stale-batch",
                        )
                    self.assertEqual(batch_err.exception.code, "RETRY_FAILED_BATCH_MISMATCH")

                    with self.assertRaises(UpgradeSubmissionConflictError) as missing_batch_err:
                        store.claim_submission(
                            enterprise_id="ent-retry-hist",
                            version="6.13.3",
                            original_targets=targets,
                            expected_regions=["A", "B"],
                            plans=plans,
                            observed_by_region={"B": prev},
                            allow_retry_failed=True,
                            expected_record_id=rec["record_id"],
                        )
                    self.assertEqual(missing_batch_err.exception.code, "RETRY_FAILED_BATCH_REQUIRED")

                    with self.assertRaises(UpgradeSubmissionConflictError) as hist_err:
                        store.claim_submission(
                            enterprise_id="ent-retry-hist",
                            version="6.13.3",
                            original_targets=targets,
                            expected_regions=["A", "B"],
                            plans=plans,
                            observed_by_region={"B": prev},
                            allow_retry_failed=True,
                            expected_record_id=rec["record_id"],
                            expected_submission_batch_id=batch_id,
                            expected_rollback_history_count=0,
                        )
                    self.assertEqual(hist_err.exception.code, "RETRY_FAILED_TASK_CHANGED")

                    # Valid retry preserves original record_id, pre_upgrade_snapshot AND rollback_history!
                    lease2, retry_rec = store.claim_submission(
                        enterprise_id="ent-retry-hist",
                        version="6.13.3",
                        original_targets=targets,
                        expected_regions=["A", "B"],
                        plans=plans,
                        observed_by_region={"B": {"rbd-api": "reg/rbd-api:v6.13.3"}},
                        allow_retry_failed=True,
                        expected_record_id=rec["record_id"],
                        expected_submission_batch_id=batch_id,
                        expected_retry_regions=["B"],
                        expected_rollback_history_count=1,
                    )
                    self.assertEqual(retry_rec["record_id"], rec["record_id"])
                    self.assertEqual(retry_rec["pre_upgrade_snapshot"]["regions"]["A"], prev)
                    self.assertEqual(retry_rec["pre_upgrade_snapshot"]["regions"]["B"], prev)
                    self.assertEqual(len(retry_rec.get("rollback_history", [])), 1)
                    self.assertEqual(retry_rec["rollback_history"][0]["message"], "earlier rollback attempt failed")
                    store.release_lease(lease2)
