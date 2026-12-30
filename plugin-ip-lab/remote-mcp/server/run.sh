#!/usr/bin/env bash
# Start the remote thermal-stack MCP server for the lab.
set -euo pipefail
cd "$(dirname "$0")"
: "${CODEX_THERMAL_STACK_TOKEN:?set CODEX_THERMAL_STACK_TOKEN to a bearer token}"
python3 -m pip install --quiet --requirement requirements.txt
exec python3 server.py --host "${HOST:-127.0.0.1}" --port "${PORT:-7801}"
