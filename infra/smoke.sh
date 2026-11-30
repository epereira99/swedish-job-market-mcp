#!/usr/bin/env bash
# Smoke test a deployed server: one real skill_trends call over Streamable HTTP must return a non-empty series.
# Usage: infra/smoke.sh https://<service>.run.app
set -euo pipefail
url="${1%/}/mcp"
body='{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"skill_trends","arguments":{"skills":["python"],"from_month":"2024","granularity":"year"}}}'
response=$(curl -sf --retry 3 --retry-all-errors --max-time 60 "$url" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d "$body")
echo "$response" | jq -e '.result.isError == false and (.result.structuredContent.series | length) > 0' >/dev/null \
  || { echo "smoke test failed: $response" >&2; exit 1; }
echo "$response" | jq -c '{data_as_of: .result.structuredContent.data_as_of, series: [.result.structuredContent.series[] | {period, total_ads}]}'
