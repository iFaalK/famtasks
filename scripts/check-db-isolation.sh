#!/usr/bin/env bash
# Verifies the per-service Postgres isolation set up by infra/postgres/init/01-init-schemas.sh:
# each service role has search_path pinned to its own schema, can create objects there,
# and has neither USAGE nor CREATE on any other service schema or on "public".
#
#   ./scripts/check-db-isolation.sh
#   COMPOSE="docker compose -f docker-compose.yml" ./scripts/check-db-isolation.sh
#
# Runs psql inside the postgres container over the unix socket, so it needs a running stack
# but no published ports. Role and database names come from env, then .env, then defaults.
# Nothing is left behind: the write probe runs in a rolled-back transaction.

set -euo pipefail

cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    . ./.env
    set +a
fi

read -r -a COMPOSE_CMD <<<"${COMPOSE:-docker compose}"
DB_NAME="${POSTGRES_DB:-famtasks}"

# role:schema
SERVICES=(
    "${USER_SERVICE_DB_USER:-user_svc}:users"
    "${TASK_SERVICE_DB_USER:-task_svc}:tasks"
    "${COLLAB_SERVICE_DB_USER:-collab_svc}:collab"
    "${CALENDAR_SERVICE_DB_USER:-calendar_svc}:calendar"
    "${ANALYTICS_SERVICE_DB_USER:-analytics_svc}:analytics"
)
ALL_SCHEMAS=(users tasks collab calendar analytics)

failures=0
pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; failures=$((failures + 1)); }
# check <actual> <expected> <pass message> <fail message>
check() { if [[ "$1" == "$2" ]]; then pass "$3"; else fail "$4"; fi; }

psql_as() {
    local role="$1" sql="$2"
    "${COMPOSE_CMD[@]}" exec -T postgres \
        psql -X -q -A -t -v ON_ERROR_STOP=1 -U "$role" -d "$DB_NAME" -c "$sql"
}

if ! "${COMPOSE_CMD[@]}" exec -T postgres pg_isready -q -d "$DB_NAME" >/dev/null 2>&1; then
    echo "postgres container is not running or not ready (${COMPOSE_CMD[*]})" >&2
    exit 1
fi

for entry in "${SERVICES[@]}"; do
    role="${entry%%:*}"
    own="${entry##*:}"
    echo "Role ${role} (schema ${own})"

    others=()
    for schema in "${ALL_SCHEMAS[@]}"; do
        [[ "$schema" != "$own" ]] && others+=("'${schema}'")
    done
    others_sql="$(IFS=,; echo "${others[*]}")"

    # One row: search_path ok | create own | foreign schemas reachable | create in public
    result="$(psql_as "$role" "
        SELECT
            current_schema() = '${own}',
            has_schema_privilege('${own}', 'CREATE'),
            coalesce((SELECT string_agg(s, ',') FROM unnest(ARRAY[${others_sql}]) AS s
                      WHERE has_schema_privilege(s, 'USAGE') OR has_schema_privilege(s, 'CREATE')), ''),
            has_schema_privilege('public', 'CREATE');
    " 2>&1)" || {
        fail "cannot connect as ${role}: ${result}"
        continue
    }

    IFS='|' read -r search_path_ok own_create foreign public_create <<<"$result"

    check "$search_path_ok" t "search_path is ${own}" "search_path is not ${own}"
    check "$own_create" t "CREATE on own schema" "no CREATE on own schema ${own}"
    check "$foreign" "" "no access to other service schemas" "has access to: ${foreign}"
    check "$public_create" f "no CREATE on public" "can CREATE in public"

    # Real write probe in the own schema, rolled back.
    if probe="$(psql_as "$role" "BEGIN; CREATE TABLE ${own}.isolation_probe (id int); ROLLBACK;" 2>&1)"; then
        pass "can create a table in ${own}"
    else
        fail "cannot create a table in ${own}: ${probe}"
    fi
done

echo
if ((failures > 0)); then
    echo "DB isolation check FAILED: ${failures} check(s)"
    exit 1
fi
echo "DB isolation check passed"
