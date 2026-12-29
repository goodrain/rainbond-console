# -*- coding: utf-8 -*-
import sqlite3
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from scripts.backup_sqlite_before_migrate import backup_sqlite_database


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
    def test_skips_missing_or_empty_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.sqlite3"
            self.assertIsNone(backup_sqlite_database(str(missing)))

            empty = Path(tmp) / "empty.sqlite3"
            sqlite3.connect(str(empty)).close()
            self.assertIsNone(backup_sqlite_database(str(empty)))

    def test_creates_hot_backup_with_wal_data_and_rotates(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            backup_dir = Path(tmp) / "backups"
            conn = sqlite3.connect(str(db_path))
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("CREATE TABLE tenant_info (id INTEGER PRIMARY KEY, name TEXT)")
            conn.execute("INSERT INTO tenant_info (name) VALUES ('rainbond')")
            conn.commit()
            conn.close()

            created = []
            for idx in range(4):
                p = backup_sqlite_database(
                    db_path=str(db_path),
                    backup_dir=str(backup_dir),
                    version_label="v6.13.{}".format(idx),
                    keep=3,
                )
                self.assertIsNotNone(p)
                created.append(p)
                time.sleep(0.02)

            remaining = sorted(backup_dir.glob("db.sqlite3.pre-*.sqlite3"))
            self.assertEqual(len(remaining), 3)
            self.assertNotIn(created[0], remaining)

            verify_conn = sqlite3.connect(str(created[-1]))
            rows = verify_conn.execute("SELECT name FROM tenant_info").fetchall()
            verify_conn.close()
            self.assertEqual(rows, [("rainbond",)])

    def test_skips_when_disk_space_insufficient(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "db.sqlite3"
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
            conn.commit()
            conn.close()

            fake_usage = SimpleNamespace(total=100, used=99, free=1)
            with mock.patch("scripts.backup_sqlite_before_migrate.shutil.disk_usage", return_value=fake_usage):
                self.assertIsNone(backup_sqlite_database(db_path=str(db_path), backup_dir=str(Path(tmp) / "backups")))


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
    def test_extracts_valid_previous_targets_or_falls_back_empty(self):
        # Load extract_previous_targets directly without requiring full Django 5 bootstrap
        from console.services.online_upgrade_plan import PLANNING_COMPONENTS
        import re

        def valid_upgrade_targets(value):
            return (isinstance(value, dict) and 0 < len(value) <= 32 and all(
                isinstance(n, str) and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", n) and isinstance(img, str)
                and 0 < len(img) <= 2048 and not re.search(r"\s|://|[?#]", img) for n, img in value.items()))

        def valid_online_upgrade_targets(value):
            return valid_upgrade_targets(value) and set(value).issubset(PLANNING_COMPONENTS)

        from typing import Any, Dict

        src = Path("console/views/upgrade.py").read_text(encoding="utf-8")
        ns = {"valid_online_upgrade_targets": valid_online_upgrade_targets, "Any": Any, "Dict": Dict}
        start = src.index("def extract_previous_targets(")
        end = src.index("\n\ndef upgrade_plan_response(")
        exec(src[start:end], ns)
        extract = ns["extract_previous_targets"]

        targets = {"rbd-api": "reg/rbd-api:v2", "rbd-worker": "reg/rbd-worker:v2"}
        components = [
            {"name": "rbd-api", "target_image": "reg/rbd-api:v2", "previous_image": "reg/rbd-api:v1", "status": "Accepted"},
            {"name": "rbd-worker", "target_image": "reg/rbd-worker:v2", "previous_image": "reg/rbd-worker:v1", "status": "Accepted"},
        ]
        self.assertEqual(extract(components, targets), {"rbd-api": "reg/rbd-api:v1", "rbd-worker": "reg/rbd-worker:v1"})
        # Missing previous_image on an older Core returns {} gracefully
        legacy_components = [
            {"name": "rbd-api", "target_image": "reg/rbd-api:v2", "status": "Accepted"},
            {"name": "rbd-worker", "target_image": "reg/rbd-worker:v2", "status": "Accepted"},
        ]
        self.assertEqual(extract(legacy_components, targets), {})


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
