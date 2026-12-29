#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify real entrypoint.sh migration pipeline, restart idempotency, legacy
in-place upgrades, SQLite hot backup, and core read/write smoke queries against
both SQLite (standalone) and MySQL (clustered) backends.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List


REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_manage(args: List[str], env: Dict[str, str]) -> None:
    cmd = [sys.executable, str(REPO_ROOT / "manage.py")] + args
    print("+", " ".join(args), flush=True)
    subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, check=True)


def run_entrypoint_migration_pipeline(env: Dict[str, str], backend: str) -> None:
    """Mirror the exact database initialization sequence in entrypoint.sh."""
    if backend == "sqlite":
        db_path = env["SQLITE_DB_PATH"]
        conn = sqlite3.connect(db_path, timeout=30)
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.close()

    _run_manage(["verify_required_schema", "--models-only"], env)
    if backend == "sqlite":
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "backup_sqlite_before_migrate.py")],
            cwd=str(REPO_ROOT),
            env=env,
            check=True,
        )
    _run_manage(["makemigrations", "www"], env)
    _run_manage(["makemigrations", "console"], env)
    _run_manage(["repair_legacy_schema", "--apps", "authtoken,www,console", "--plan"], env)
    _run_manage(["repair_legacy_schema", "--apps", "authtoken,www,console"], env)
    _run_manage(["migrate", "--fake-initial", "--noinput"], env)
    _run_manage(["migrate_oauth_name_scope"], env)
    _run_manage(["migrate_oauth_identity_schema"], env)
    _run_manage(["migrate_service_recycle_fields"], env)
    _run_manage(["verify_required_schema"], env)
    if backend == "sqlite":
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "backup_sqlite_before_migrate.py"), "--mark-verified"],
            cwd=str(REPO_ROOT),
            env=env,
            check=True,
        )


def run_in_process_smoke(env: Dict[str, str], backend: str) -> None:
    """Seed realistic rows via ORM, exercise raw-SQL + HTTP + concurrent SQLite reads."""
    script = r"""
import concurrent.futures
import datetime
import json
import os
import sys
from pathlib import Path

repo_root = Path.cwd()
sys.path.insert(0, str(repo_root))
for extra in (repo_root / "src" / "openapi-client", Path(os.environ.get("PIP_SRC", "/tmp/pip-src")) / "openapi-client"):
    if extra.is_dir():
        sys.path.insert(0, str(extra))

import django
django.setup()

from django.db import connection
from django.test import Client
from console.models.main import RainbondCenterApp, RainbondCenterAppTag, RoleInfo, RolePerms, UserRole
from console.repositories.app import service_repo
from console.repositories.perm_repo import perms_repo
from console.services.service_services import base_service
from www.models.main import ServiceGroup, ServiceGroupRelation, Tenants, TenantServiceInfo

now = datetime.datetime.utcnow()

# 1. Seed realistic rows through ORM models (schema-safe across SQLite & MySQL)
Tenants.objects.create(
    tenant_id="smoke-tenant-1",
    tenant_name="smoke-team",
    enterprise_id="smoke-ent-1",
    namespace="smoke-ns",
)
group = ServiceGroup.objects.create(
    tenant_id="smoke-tenant-1",
    group_name="smoke-app",
    region_name="rainbond",
    create_time=now,
    update_time=now,
)
TenantServiceInfo.objects.create(
    service_id="smoke-svc-1",
    tenant_id="smoke-tenant-1",
    service_key="k1",
    service_alias="grsmoke1",
    service_cname='web "quoted"',
    service_region="rainbond",
    category="application",
    version="1",
    image="nginx:latest",
)
ServiceGroupRelation.objects.create(
    service_id="smoke-svc-1",
    group_id=group.ID,
    tenant_id="smoke-tenant-1",
    region_name="rainbond",
)
role = RoleInfo.objects.create(name="smoke-role", kind="team", kind_id="smoke-tenant-1")
UserRole.objects.create(user_id="88", role_id=str(role.ID))
RolePerms.objects.create(role_id=role.ID, perm_code=20001, app_id=-1)

RainbondCenterAppTag.objects.create(enterprise_id="smoke-ent-1", name="smoke-tag", is_deleted=False)
RainbondCenterApp.objects.create(
    app_id="smoke-market-1",
    app_name="smoke-market",
    enterprise_id="smoke-ent-1",
    scope="enterprise",
    dev_status="release",
    create_team="smoke-team",
)

# 2. Exercise fixed raw-SQL paths directly against the real migrated SQLite/MySQL DB
team_perms = perms_repo.get_user_team_perm_codes("88", "smoke-tenant-1", -1)
assert team_perms == [20001], f"unexpected team_perms: {team_perms}"
all_perms = perms_repo.get_user_team_all_perms("88", "smoke-tenant-1")
assert all_perms["global_perms"] == [20001], f"unexpected all_perms: {all_perms}"

group_services = base_service.get_enterprise_group_services("smoke-ent-1")
assert len(group_services) == 1 and json.loads(group_services[0].service_ids) == ["smoke-svc-1"], group_services

apps = service_repo.get_app_list(["smoke-tenant-1"], "", 1, 10)
assert len(apps) == 1 and json.loads(apps[0].service_list)[0]["service_cname"] == 'web "quoted"', apps
assert len(service_repo.get_app_count(["smoke-tenant-1"], "")) == 1

# 3. Verify HTTP readiness endpoint responds 200
client = Client()
resp = client.get("/console/config/info")
assert resp.status_code == 200, f"/console/config/info returned {resp.status_code}: {resp.content[:200]}"
payload = resp.json()
assert "bean" in payload, payload

# 4. Exercise concurrent SQLite WAL requests (simulating multi-worker gunicorn)
if connection.vendor == "sqlite":
    def worker_check(_idx):
        return Client().get("/console/config/info").status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(worker_check, range(12)))
    assert all(code == 200 for code in codes), f"concurrent HTTP failed: {codes}"

print("in-process smoke passed on", connection.vendor, flush=True)
"""
    subprocess.run([sys.executable, "-c", script], cwd=str(REPO_ROOT), env=env, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify real Console startup upgrade pipeline on SQLite or MySQL.")
    parser.add_argument("--backend", choices=("sqlite", "mysql"), required=True)
    args = parser.parse_args()

    tmp_dir = Path(tempfile.mkdtemp(prefix="rbd-upgrade-smoke-"))
    saved_migrations: List[tuple] = []
    try:
        # Mirror rbd-app-ui's Kubernetes PVC subPath mounts on console/migrations
        # and www/migrations: fresh empty directories on Pass 1, persisted across
        # Pass 3 restart/re-upgrade, restored cleanly when the script exits.
        for app_name in ("console", "www"):
            mig_dir = REPO_ROOT / app_name / "migrations"
            backup_dir = tmp_dir / "orig_{0}_migrations".format(app_name)
            if mig_dir.exists():
                shutil.move(str(mig_dir), str(backup_dir))
                saved_migrations.append((mig_dir, backup_dir))
            else:
                saved_migrations.append((mig_dir, None))
            mig_dir.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        env["DISABLE_FIRST_DEPLOY_SWEEPER"] = "1"
        env["RAINBOND_TELEMETRY_DISABLED"] = "1"
        env["RAINBOND_ERROR_REPORTING_DISABLED"] = "1"
        env["DJANGO_SETTINGS_MODULE"] = "goodrain_web.settings"
        env["DATA_DIR"] = str(tmp_dir)
        env["RELEASE_DESC"] = "v6.13.1-ci-smoke"

        if args.backend == "sqlite":
            env["DB_TYPE"] = "sqlite"
            env["SQLITE_DB_PATH"] = str(tmp_dir / "db.sqlite3")
            env["SQLITE_BACKUP_DIR"] = str(tmp_dir / "backups")
        else:
            env["DB_TYPE"] = "mysql"

        # Pass 1: fresh migration pipeline (empty PVC migrations + empty DB)
        print("=== Pass 1: initial entrypoint.sh migration pipeline ({0}) ===".format(args.backend), flush=True)
        run_entrypoint_migration_pipeline(env, args.backend)

        # Seed realistic data + run raw-SQL & HTTP smoke checks
        print("=== Pass 2: seed data + raw-SQL & HTTP smoke ({0}) ===".format(args.backend), flush=True)
        run_in_process_smoke(env, args.backend)

        # Pass 3: repeat full entrypoint.sh pipeline on populated DB + persisted PVC migrations (new release)
        env["RELEASE_DESC"] = "v6.13.2-ci-smoke"
        print("=== Pass 3: restart / re-upgrade idempotency ({0}) ===".format(args.backend), flush=True)
        run_entrypoint_migration_pipeline(env, args.backend)

        if args.backend == "sqlite":
            backups = list((tmp_dir / "backups").glob("db.sqlite3.baseline-pre-*.sqlite3"))
            if not backups:
                raise RuntimeError("expected pre-upgrade SQLite baseline backup to be created on Pass 3")
            print("Verified SQLite hot baseline backup:", backups[-1].name, flush=True)

        print("Console upgrade smoke gate PASSED for backend:", args.backend, flush=True)
        return 0
    finally:
        for mig_dir, backup_dir in saved_migrations:
            if mig_dir.exists():
                shutil.rmtree(mig_dir, ignore_errors=True)
            if backup_dir is not None and backup_dir.exists():
                shutil.move(str(backup_dir), str(mig_dir))
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
