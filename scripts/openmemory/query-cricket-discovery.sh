#!/usr/bin/env bash
# Read prior cricket discovery solutions in the home namespace; no state changes.
set -euo pipefail
curl --connect-timeout 3 --max-time 10 -sS "${MCP_URL:-http://localhost:8080/mcp}" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"openmemory_query","arguments":{"query":"Adil cricket highlights temporal discovery evidence reuse corrections solved","namespace":"home","k":5}}}'
