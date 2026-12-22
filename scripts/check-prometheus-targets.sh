#!/usr/bin/env bash
# Waits until Prometheus scrapes every target successfully (health "up").
# Env: PROMETHEUS_GET, a command that prints a URL fetched inside the Prometheus container
# (default: docker compose exec -T prometheus wget -qO-); TARGETS_TIMEOUT seconds (default 120).
# Needs jq.

set -uo pipefail

read -r -a get <<<"${PROMETHEUS_GET:-docker compose exec -T prometheus wget -qO-}"
deadline=$((SECONDS + ${TARGETS_TIMEOUT:-120}))

while true; do
    targets="$("${get[@]}" http://localhost:9090/api/v1/targets 2>/dev/null \
        | jq -r '.data.activeTargets[] | "\(.health) \(.labels.job) \(.scrapeUrl) \(.lastError)"')"
    if [[ -n "$targets" ]] && ! grep -qv '^up ' <<<"$targets"; then
        echo "All Prometheus targets are up:"
        echo "$targets"
        exit 0
    fi
    if ((SECONDS >= deadline)); then
        echo "Prometheus targets not up:" >&2
        echo "${targets:-<no targets>}" >&2
        exit 1
    fi
    sleep 5
done
