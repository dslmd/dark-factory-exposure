#!/bin/bash
# One-command test suite for Exposure stage 3 (job jobs/stage-3).
# Owner: Test Author. Run it with: harness/bin/df-check stage-3 [Wn]
#
# The service runs from a temp copy (state.json and __pycache__ never leak into
# the deliverable), off the deliverable folder, with no outbound network
# (df-offline when present). Every AC group prints PASS/FAIL; a missing
# deliverable or a dead service fails loudly.
set -u
cd "$(dirname "$0")"

DELIVERABLE="${DF_DELIVERABLE:-/Users/yuweisun/dark-factory/hack/band-work/result/stage-3}"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/stage3-check.XXXXXX")
trap 'rm -rf "$TMP"' EXIT

if [ ! -d "$DELIVERABLE" ]; then
  echo "FAIL AC1 deliverable exists: $DELIVERABLE missing"
  echo "SOME FAILED"
  exit 1
fi
mkdir -p "$TMP/app"
cp -R "$DELIVERABLE/." "$TMP/app/"
find "$TMP/app" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null
rm -f "$TMP/app/state.json"

PORT=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
exec python3 tests/suite.py --app "$TMP/app" --port "$PORT" --only "${DF_ONLY:-}"
