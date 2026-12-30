#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SQLITE_DB_FILE="${SQLITE_DB_PATH:-/app/data/db.sqlite3}"

RED='\033[0;31m'
GREEN='\033[32;1m'
YELLOW='\033[33;1m'
NC='\033[0m' # No Color

function database_empty() {
  # Check if database is empty
  if [ "${DB_TYPE}" == "mysql" ]; then
    tables=$(mysql -h"${MYSQL_HOST:-127.0.0.1}" -P"${MYSQL_PORT:-3306}" -u"${MYSQL_USER}" -p"${MYSQL_PASS}" -D"${MYSQL_DB}" -e "SHOW TABLES;" 2>/dev/null | wc -l)
    if [ "$tables" -le 1 ]; then
      return 0 # Database is empty
    fi
    return 1 # Database is not empty
  else
    tables=$(sqlite3 "${SQLITE_DB_FILE}" "SELECT count(*) FROM sqlite_master WHERE type='table';")
    if [ "$tables" -eq 0 ]; then
      return 0 # Database is empty
    fi
    return 1 # Database is not empty
  fi
}

function init_database() {
  # Wait for database to be ready
  if [ "${DB_TYPE}" == "mysql" ]; then
    while true; do
      if mysql -h"${MYSQL_HOST:-127.0.0.1}" -P"${MYSQL_PORT:-3306}" -u"${MYSQL_USER}" -p"${MYSQL_PASS}" -e "use ${MYSQL_DB};" >/dev/null; then
        break
      else
        echo -e "${RED}ERROR: Database not ready, will waiting${NC}"
        sleep 3
      fi
    done
  else
    sqlite3 "${SQLITE_DB_FILE}" "PRAGMA busy_timeout = 30000; PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL;"
  fi

  # Model registration must be complete before makemigrations can infer deletions.
  if ! python manage.py verify_required_schema --models-only; then
    echo -e "${RED}ERROR: required database models are not registered${NC}"
    exit 1
  fi

  # Capture and verify a pinned pre-upgrade baseline before any migration mutates schema.
  if [ "${DB_TYPE}" != "mysql" ]; then
    if ! python "${SCRIPT_DIR}/scripts/backup_sqlite_before_migrate.py"; then
      echo -e "${RED}ERROR: failed to secure verified pre-upgrade SQLite baseline backup${NC}"
      exit 1
    fi
  fi

  # Initialize database schema
  echo -e "${GREEN}INFO: Start initializing database${NC}"
  if ! python manage.py makemigrations www; then
    echo -e "${RED}ERROR: failed to makemigrations www${NC}"
    exit 1
  fi
  if ! python manage.py makemigrations console; then
    echo -e "${RED}ERROR: failed to makemigrations console${NC}"
    exit 1
  fi
  if ! python manage.py repair_legacy_schema --apps authtoken,www,console --plan; then
    echo -e "${RED}ERROR: failed to plan legacy schema repair${NC}"
    exit 1
  fi
  if ! python manage.py repair_legacy_schema --apps authtoken,www,console; then
    echo -e "${RED}ERROR: failed to repair legacy schema${NC}"
    exit 1
  fi
  if ! python manage.py migrate --fake-initial --noinput; then
    echo -e "${RED}ERROR: failed to migrate${NC}"
    exit 1
  fi
  if ! python manage.py migrate_oauth_name_scope; then
    echo -e "${RED}ERROR: failed to upgrade OAuth name scope${NC}"
    exit 1
  fi
  if ! python manage.py migrate_oauth_identity_schema; then
    echo -e "${RED}ERROR: failed to upgrade OAuth identity schema${NC}"
    exit 1
  fi
  if ! python manage.py migrate_service_recycle_fields; then
    echo -e "${RED}ERROR: failed to upgrade service recycle fields${NC}"
    exit 1
  fi
  if ! python manage.py verify_required_schema; then
    echo -e "${RED}ERROR: required database schema is incomplete${NC}"
    exit 1
  fi
  if [ "${DB_TYPE}" != "mysql" ]; then
    if ! python "${SCRIPT_DIR}/scripts/backup_sqlite_before_migrate.py" --mark-verified; then
      echo -e "${RED}ERROR: failed to persist SQLite upgrade verification state${NC}"
      exit 1
    fi
  fi
  echo -e "${GREEN}INFO: Database initialization completed${NC}"
}

function init_region() {
  init_database
  # Initialize default region data
  if [ "${DB_TYPE}" == "mysql" ]; then
    if ! (python default_region.py 2> /dev/null); then
      echo -e "${RED}ERROR: failed to default_region${NC}"
      exit 1
    fi
  else
    if ! (python default_region_sqlite.py 2> /dev/null); then
      echo -e "${YELLOW}WARN: failed to default_region${NC}"
    fi
  fi
}

if [ "$1" = "debug" -o "$1" = "bash" ]; then
  exec /bin/bash
elif [ "$1" = "version" ]; then
  echo "${RELEASE_DESC}"
else
  if (database_empty); then
    init_region
  else
    init_database
  fi
  # python upgrade.py
  exec python -m console.vm_job_supervisor -- gunicorn goodrain_web.wsgi --no-control-socket -b 0.0.0.0:${PORT:-7070} --max-requests=${MAX_REQUESTS:-5000} -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker --workers=${WORKERS:-4} --timeout=${GUNICORN_TIMEOUT:-3700} --log-file - --access-logfile - --error-logfile -
fi
