#!/usr/bin/env bash
# Creates one schema and one login role per service. Each role owns only its own schema,
# has search_path pinned to it and gets no access to other schemas or to "public".
#
# Runs once, when the postgres data volume is empty (docker-entrypoint-initdb.d).
# Passwords come from env, which is why this is a .sh and not a .sql file.
# The body runs in a subshell so the script is safe whether the entrypoint executes or sources it.

famtasks_init_schemas() (
    set -euo pipefail

    : "${POSTGRES_DB:?}" "${POSTGRES_USER:?}"

    run_sql() {
        psql -v ON_ERROR_STOP=1 --no-psqlrc --quiet \
            --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" "$@"
    }

    echo "famtasks-init: locking down database ${POSTGRES_DB}"
    run_sql -v dbname="$POSTGRES_DB" <<'SQL'
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SQL

    create_service_role() {
        local role="$1" password="$2" schema="$3"
        echo "famtasks-init: role ${role} -> schema ${schema}"
        run_sql -v dbname="$POSTGRES_DB" -v role="$role" -v password="$password" -v schema="$schema" <<'SQL'
CREATE ROLE :"role" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'password';
GRANT CONNECT, TEMPORARY ON DATABASE :"dbname" TO :"role";
CREATE SCHEMA :"schema" AUTHORIZATION :"role";
ALTER ROLE :"role" IN DATABASE :"dbname" SET search_path TO :"schema";
SQL
    }

    create_service_role "${USER_SERVICE_DB_USER:-user_svc}"           "${USER_SERVICE_DB_PASSWORD:?}"      users
    create_service_role "${TASK_SERVICE_DB_USER:-task_svc}"           "${TASK_SERVICE_DB_PASSWORD:?}"      tasks
    create_service_role "${COLLAB_SERVICE_DB_USER:-collab_svc}"       "${COLLAB_SERVICE_DB_PASSWORD:?}"    collab
    create_service_role "${CALENDAR_SERVICE_DB_USER:-calendar_svc}"   "${CALENDAR_SERVICE_DB_PASSWORD:?}"  calendar
    create_service_role "${ANALYTICS_SERVICE_DB_USER:-analytics_svc}" "${ANALYTICS_SERVICE_DB_PASSWORD:?}" analytics

    # Read-only monitoring role for postgres-exporter.
    local monitor="${POSTGRES_MONITOR_USER:-famtasks_monitor}"
    echo "famtasks-init: monitoring role ${monitor}"
    run_sql -v dbname="$POSTGRES_DB" -v role="$monitor" -v password="${POSTGRES_MONITOR_PASSWORD:?}" <<'SQL'
CREATE ROLE :"role" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'password';
GRANT pg_monitor TO :"role";
GRANT CONNECT ON DATABASE :"dbname" TO :"role";
SQL

    echo "famtasks-init: done"
)

famtasks_init_schemas
