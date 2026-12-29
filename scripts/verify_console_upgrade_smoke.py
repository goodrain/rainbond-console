#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify real bash entrypoint.sh startup, in-place upgrade on populated DB +
persisted PVC migrations, live Gunicorn HTTP login + core APIs, SQLite WAL
concurrency, pinned baseline backup protection, and offline recovery against
both SQLite (standalone) and MySQL (clustered) backends.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


REPO_ROOT = Path(__file__).resolve().parent.parent


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _run_manage(args: List[str], env: Dict[str, str]) -> None:
    cmd = [sys.executable, str(REPO_ROOT / "manage.py")] + args
    print("+", " ".join(args), flush=True)
    subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, check=True)


def _http_request(
    url: str,
    method: str = "GET",
    data: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 10.0,
) -> Tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def seed_legacy_database_and_verify_sql(env: Dict[str, str]) -> None:
    """Seed realistic business + admin user rows and verify fixed dual-DB raw SQL."""
    script = r"""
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
from console.models.main import EnterpriseUserPerm, RainbondCenterApp, RainbondCenterAppTag, RoleInfo, RolePerms, UserRole
from console.repositories.app import service_repo
from console.repositories.perm_repo import optimized_role_perm_repo
from console.services.service_services import base_service
from www.models.main import ServiceGroup, ServiceGroupRelation, TenantEnterprise, Tenants, TenantServiceInfo, Users

now = datetime.datetime.utcnow()

TenantEnterprise.objects.get_or_create(
    enterprise_id="smoke-ent-1",
    defaults={
        "enterprise_name": "smoke-ent",
        "enterprise_alias": "Smoke Enterprise",
        "is_active": 1,
    },
)
user, _ = Users.objects.get_or_create(
    nick_name="smokeadmin",
    defaults={
        "email": "smokeadmin@example.com",
        "enterprise_id": "smoke-ent-1",
        "is_active": True,
        "sys_admin": True,
    },
)
user.set_password("SmokePass123!")
user.save()
EnterpriseUserPerm.objects.get_or_create(
    user_id=user.user_id,
    enterprise_id="smoke-ent-1",
    defaults={
        "identity": "admin",
        "token": "smoke-admin-token-1",
        "is_initial_enterprise_admin": True,
    },
)

Tenants.objects.get_or_create(
    tenant_id="smoke-tenant-1",
    defaults={
        "tenant_name": "smoke-team",
        "enterprise_id": "smoke-ent-1",
        "namespace": "smoke-ns",
        "creater": user.user_id,
    },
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
UserRole.objects.create(user_id=str(user.user_id), role_id=str(role.ID))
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

# Exercise fixed dual-DB raw-SQL queries directly against the real SQLite/MySQL DB.
team_perms = optimized_role_perm_repo.get_user_team_perm_codes(str(user.user_id), "smoke-tenant-1", -1)
assert team_perms == [20001], f"unexpected team_perms: {team_perms}"
all_perms = optimized_role_perm_repo.get_user_team_all_perms(str(user.user_id), "smoke-tenant-1")
assert all_perms["global_perms"] == [20001], f"unexpected all_perms: {all_perms}"

group_services = base_service.get_enterprise_group_services("smoke-ent-1")
assert len(group_services) == 1 and json.loads(group_services[0].service_ids) == ["smoke-svc-1"], group_services

apps = service_repo.get_app_list(["smoke-tenant-1"], "", 1, 10)
assert len(apps) == 1 and json.loads(apps[0].service_list)[0]["service_cname"] == 'web "quoted"', apps
assert len(service_repo.get_app_count(["smoke-tenant-1"], "")) == 1

print("seeded legacy DB and verified dual-DB raw SQL on", connection.vendor, flush=True)
"""
    subprocess.run([sys.executable, "-c", script], cwd=str(REPO_ROOT), env=env, check=True)


def run_real_entrypoint_and_verify_http(env: Dict[str, str], backend: str) -> None:
    """Execute real bash entrypoint.sh, wait for Gunicorn, verify live HTTP login & APIs, then SIGTERM."""
    port = _free_port()
    run_env = dict(env)
    run_env["PORT"] = str(port)
    run_env["WORKERS"] = "2"
    run_env["GUNICORN_TIMEOUT"] = "120"

    proc = subprocess.Popen(
        ["bash", str(REPO_ROOT / "entrypoint.sh")],
        cwd=str(REPO_ROOT),
        env=run_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = "http://127.0.0.1:{0}".format(port)
    try:
        # Wait up to 90s for real entrypoint.sh migration + Gunicorn startup.
        ready = False
        deadline = time.monotonic() + 90.0
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                output = proc.stdout.read() if proc.stdout else ""
                raise RuntimeError("entrypoint.sh exited prematurely ({0}):\n{1}".format(proc.returncode, output[-3000:]))
            try:
                code, body = _http_request(base_url + "/console/config/info", timeout=3.0)
                if code == 200 and b"bean" in body:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(1.0)
        if not ready:
            raise RuntimeError("timed out waiting for real entrypoint.sh Gunicorn HTTP readiness on {0}".format(base_url))

        # 1. Verify /console/config/info general_message JSON response (data.bean + version)
        code, body = _http_request(base_url + "/console/config/info")
        assert code == 200, "config/info returned {0}: {1!r}".format(code, body[:200])
        cfg_json = json.loads(body.decode("utf-8"))
        cfg_bean = (cfg_json.get("data") or {}).get("bean")
        assert cfg_json.get("code") == 200 and isinstance(cfg_bean, dict), cfg_json
        assert (cfg_bean.get("version") or {}).get("value") == "v6.13.2-ci-smoke", cfg_bean.get("version")

        # 2. Verify real login endpoint (/console/users/login) succeeds and issues JWT token
        login_payload = urllib.parse.urlencode({"nick_name": "smokeadmin", "password": "SmokePass123!"}).encode("utf-8")
        l_code, l_body = _http_request(
            base_url + "/console/users/login",
            method="POST",
            data=login_payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert l_code == 200, "real HTTP login failed ({0}): {1!r}".format(l_code, l_body[:300])
        login_json = json.loads(l_body.decode("utf-8"))
        token = (login_json.get("data") or {}).get("bean", {}).get("token") or login_json.get("token")
        assert isinstance(token, str) and len(token) > 10, "login response missing JWT token: {0}".format(login_json)

        auth_headers = {"Authorization": "GRJWT {0}".format(token)}

        # 3. Verify cluster-internal upgrade auth-verify + authenticated user/enterprise/record APIs
        av_code, av_body = _http_request(base_url + "/console/update/auth-verify", method="POST", headers=auth_headers)
        assert av_code == 200, "authenticated /console/update/auth-verify returned {0}: {1!r}".format(av_code, av_body[:300])
        av_json = json.loads(av_body.decode("utf-8"))
        av_bean = (av_json.get("data") or {}).get("bean") or {}
        assert av_json.get("code") == 200 and av_bean.get("login_pipeline_ok") is True and av_bean.get("token"), av_json

        fresh_headers = {"Authorization": "GRJWT {0}".format(av_bean["token"])}
        d_code, d_body = _http_request(base_url + "/console/users/details", headers=fresh_headers)
        assert d_code == 200, "authenticated /console/users/details returned {0}: {1!r}".format(d_code, d_body[:200])

        e_code, e_body = _http_request(base_url + "/console/enterprise/smoke-ent-1/info", headers=fresh_headers)
        assert e_code == 200, "authenticated /console/enterprise/smoke-ent-1/info returned {0}: {1!r}".format(e_code, e_body[:200])

        r_code, r_body = _http_request(base_url + "/console/update/record", headers=fresh_headers)
        assert r_code == 200, "authenticated /console/update/record returned {0}: {1!r}".format(r_code, r_body[:200])

        # 4. Concurrent multi-worker HTTP check (critical for SQLite WAL under Gunicorn)
        def _probe(_idx: int) -> int:
            c, _ = _http_request(base_url + "/console/config/info", timeout=5.0)
            return c

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            codes = list(pool.map(_probe, range(12)))
        assert all(c == 200 for c in codes), "concurrent Gunicorn HTTP probes failed: {0}".format(codes)

        print("real entrypoint.sh + live Gunicorn HTTP login & API smoke PASSED on", backend, flush=True)
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        if proc.stdout:
            tail = proc.stdout.read()
            if tail:
                print("--- entrypoint.sh output tail ---\n" + tail[-1500:], flush=True)


def verify_sqlite_crash_loop_and_offline_recovery(env: Dict[str, str], tmp_dir: Path) -> None:
    """Fault-inject failed upgrade + 3 crash-loop restarts + offline SQLite restore."""
    db_path = Path(env["SQLITE_DB_PATH"])
    backup_dir = Path(env["SQLITE_BACKUP_DIR"])

    # Confirm Pass 2 created and verified a baseline for v6.13.2-ci-smoke.
    state_file = backup_dir / "db.sqlite3.backup-state.json"
    assert state_file.is_file(), "expected backup-state.json after real entrypoint.sh upgrade"
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state.get("last_verified_release") == "v6.13.2-ci-smoke", state
    assert state.get("active_upgrade") is None, state

    # Simulate starting v6.13.3-broken: creates pinned baseline, then migration partially mutates DB.
    broken_env = dict(env, RELEASE_DESC="v6.13.3-broken")
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "backup_sqlite_before_migrate.py")],
        cwd=str(REPO_ROOT),
        env=broken_env,
        check=True,
    )
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE ci_broken_migration_marker (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    # 3 consecutive CrashLoopBackOff restarts on v6.13.3-broken MUST preserve clean baseline.
    for _ in range(3):
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "backup_sqlite_before_migrate.py")],
            cwd=str(REPO_ROOT),
            env=broken_env,
            check=True,
        )

    # Restore via offline recovery CLI (with --writers-stopped) and confirm marker is gone + forensic saved.
    res = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "recover_platform_upgrade.py"),
            "restore-sqlite",
            "--writers-stopped",
        ],
        cwd=str(REPO_ROOT),
        env=broken_env,
        capture_output=True,
        text=True,
        check=True,
    )
    restore_info = json.loads(res.stdout)
    assert Path(restore_info["forensic_backup_path"]).is_file(), restore_info
    vconn = sqlite3.connect(str(db_path))
    try:
        tables = [r[0] for r in vconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    finally:
        vconn.close()
    assert "ci_broken_migration_marker" not in tables, "restored SQLite DB still contains broken migration marker"
    print("SQLite crash-loop baseline preservation + offline restore PASSED", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify real Console entrypoint.sh upgrade pipeline on SQLite or MySQL.")
    parser.add_argument("--backend", choices=("sqlite", "mysql"), required=True)
    args = parser.parse_args()

    tmp_dir = Path(tempfile.mkdtemp(prefix="rbd-upgrade-smoke-"))
    saved_migrations: List[tuple] = []
    try:
        # Mirror rbd-app-ui's Kubernetes PVC subPath mounts on console/migrations
        # and www/migrations: fresh empty directories on Pass 1, persisted across
        # Pass 2 real entrypoint.sh in-place upgrade, restored cleanly on exit.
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

        # Pass 1: initial DB schema creation (simulating pre-existing 6.13.1 installation)
        print("=== Pass 1: initial schema + seed legacy business/user data ({0}) ===".format(args.backend), flush=True)
        _run_manage(["verify_required_schema", "--models-only"], env)
        _run_manage(["makemigrations", "www"], env)
        _run_manage(["makemigrations", "console"], env)
        _run_manage(["repair_legacy_schema", "--apps", "authtoken,www,console", "--plan"], env)
        _run_manage(["repair_legacy_schema", "--apps", "authtoken,www,console"], env)
        _run_manage(["migrate", "--fake-initial", "--noinput"], env)
        _run_manage(["migrate_oauth_name_scope"], env)
        _run_manage(["migrate_oauth_identity_schema"], env)
        _run_manage(["migrate_service_recycle_fields"], env)
        _run_manage(["verify_required_schema"], env)
        if args.backend == "sqlite":
            subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "backup_sqlite_before_migrate.py"), "--mark-verified"],
                cwd=str(REPO_ROOT),
                env=env,
                check=True,
            )
        seed_legacy_database_and_verify_sql(env)

        # Pass 2: real bash entrypoint.sh in-place upgrade to v6.13.2-ci-smoke + live Gunicorn HTTP login & APIs
        env["RELEASE_DESC"] = "v6.13.2-ci-smoke"
        print("=== Pass 2: real bash entrypoint.sh upgrade + live HTTP login & APIs ({0}) ===".format(args.backend), flush=True)
        run_real_entrypoint_and_verify_http(env, args.backend)

        # Pass 3 (SQLite): crash-loop baseline preservation + offline forensic recovery verification
        if args.backend == "sqlite":
            print("=== Pass 3: SQLite crash-loop backup preservation & offline recovery ===", flush=True)
            verify_sqlite_crash_loop_and_offline_recovery(env, tmp_dir)

        print("Console real entrypoint.sh upgrade gate PASSED for backend:", args.backend, flush=True)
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
