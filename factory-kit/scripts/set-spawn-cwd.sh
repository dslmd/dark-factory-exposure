#!/bin/bash
# New Mac (2026-12-09): make Band start each Dark Factory agent's `opencode acp` with cwd ~/dark-factory/work
# (Band 0.6.3 started them with cwd "/", so the bench's team runner could not see them).
#
# RUN THIS YOURSELF in macOS Terminal.app, NOT in Claude's terminal pane (runtime templates are person-only).
#
#   ~/dark-factory/newmac-spawn-cwd.sh        pi-lead only (the test)
#   ~/dark-factory/newmac-spawn-cwd.sh all    all 8 agents, after Claude confirmed the test worked
#
# Changes only --spawn-cwd ("Omitted flags preserve their current values"); does not start any agent.
set -uo pipefail
B="$HOME/.local/bin/band"
WORK="$HOME/dark-factory/work"
LOG="$HOME/dark-factory/newmac-spawn-cwd.log"
exec > >(tee -a "$LOG") 2>&1
echo "######## $(date '+%F %T') newmac-spawn-cwd ${1:-pi-lead}"
case "${1:-}" in
  '') HANDLES="pi-lead" ;;
  all) HANDLES="pi-lead architect builder-a builder-b test-author verifier integrator steward" ;;
  *) echo "usage: $0 [all]"; exit 2 ;;
esac
FAILED=""
for h in $HANDLES; do
  echo "===== $h"
  if "$B" --as "dslmd2001/$h" runtime template set --spawn-cwd "$WORK"; then
    echo "SET $h: OK"
  else
    echo "SET $h: FAILED"; FAILED="$FAILED $h"
  fi
  "$B" --as "dslmd2001/$h" runtime template show --json
done
echo
echo "failed:${FAILED:- none}   Log: $LOG  -- tell Claude it finished."
