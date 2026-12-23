#!/usr/bin/env bash
# Smoke test of a running stack through the nginx gateway.
# Env: BASE_URL (default http://localhost), SMOKE_TIMEOUT seconds (default 120).

set -uo pipefail

BASE_URL="${BASE_URL:-http://localhost}"
BASE_URL="${BASE_URL%/}"
SMOKE_TIMEOUT="${SMOKE_TIMEOUT:-120}"

SERVICE_PREFIXES=(
    /api/users
    /api/tasks
    /api/collab
    /api/calendar
)

failures=0
body_file="$(mktemp)"
headers_file="$(mktemp)"
trap 'rm -f "$body_file" "$headers_file"' EXIT

pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; failures=$((failures + 1)); }

# request <path> [curl args...] -> sets $status, body in $body_file, headers in $headers_file
request() {
    local path="$1"
    shift
    status="$(curl -sS -o "$body_file" -D "$headers_file" -w '%{http_code}' \
        --max-time 10 "$@" "${BASE_URL}${path}" 2>/dev/null)" || status="000"
}

# expect_status <path> <expected code> [curl args...]
expect_status() {
    local path="$1" expected="$2"
    shift 2
    request "$path" "$@"
    if [[ "$status" == "$expected" ]]; then
        pass "GET ${path} -> ${status}"
    else
        fail "GET ${path} -> ${status}, expected ${expected}: $(head -c 200 "$body_file")"
    fi
}

body_contains() {
    local label="$1" needle="$2"
    if grep -q -- "$needle" "$body_file"; then
        pass "$label"
    else
        fail "${label}: body has no '${needle}': $(head -c 200 "$body_file")"
    fi
}

echo "Smoke test against ${BASE_URL}"

echo "Waiting for gateway (up to ${SMOKE_TIMEOUT}s)..."
deadline=$((SECONDS + SMOKE_TIMEOUT))
until curl -fsS --max-time 3 -o /dev/null "${BASE_URL}/healthz" 2>/dev/null; do
    if ((SECONDS >= deadline)); then
        echo "Gateway did not answer ${BASE_URL}/healthz within ${SMOKE_TIMEOUT}s" >&2
        exit 1
    fi
    sleep 2
done

# A pod that just became ready may not be routable for a moment (in Kubernetes the Service
# endpoints follow with a delay). A service still not ready fails its checks below.
echo "Waiting for services..."
for prefix in "${SERVICE_PREFIXES[@]}"; do
    until curl -fsS --max-time 3 -o /dev/null "${BASE_URL}${prefix}/ready" 2>/dev/null \
        || ((SECONDS >= deadline)); do
        sleep 2
    done
done

echo "Gateway"
expect_status /healthz 200
if grep -qi '^x-request-id:' "$headers_file"; then
    pass "X-Request-ID header is set"
else
    fail "X-Request-ID header is missing"
fi

expect_status /api/does-not-exist 404
body_contains "unknown API route uses the error format" '"error"'

for prefix in "${SERVICE_PREFIXES[@]}"; do
    echo "Service ${prefix}"
    expect_status "${prefix}/health" 200
    expect_status "${prefix}/ready" 200
done

echo "Auth"
expect_status /api/tasks 401
body_contains "401 uses the error format" '"error"'
expect_status /api/users/me 401
expect_status /api/users/me 401 -H "Authorization: Bearer not-a-jwt"
# Feed paths without a trailing slash must reach the service, not the /api/ fallback.
expect_status "/api/calendar?from=2026-01-01T00:00:00Z&to=2026-02-01T00:00:00Z" 401

echo "Public endpoints"
# The feed needs no JWT: an unknown token is 404 from calendar-service, not 401.
expect_status /api/calendar/ical/smoke-test-token.ics 404
body_contains "unknown iCal token uses the error format" '"not_found"'

echo
if ((failures > 0)); then
    echo "Smoke test FAILED: ${failures} check(s)"
    exit 1
fi
echo "Smoke test passed"
