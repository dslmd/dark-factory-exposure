#!/bin/bash
# New Mac (2026-12-09), path B: create the 8 Dark Factory agents again (same handles, new UUIDs) and the
# "Dark Factory" team with its guidelines.
#
# BEFORE: delete the 8 old agents (pi-lead, architect, builder-a, builder-b, test-author, verifier, integrator,
# steward) in the Band app, so their handles are free.
# RUN THIS YOURSELF in macOS Terminal.app, NOT in Claude's terminal pane: Band only accepts agent and team
# creation from a person.
#
#   ~/dark-factory/newmac-create-agents.sh
#
# Each agent: owned runtime OpenCode (spawn arg acp), model dgx/inkling-2-mini-local, approval ask,
# workspace ~/dark-factory/work, own scope df-<handle>, owner instructions from mandates/<handle>.md.
# Safe to re-run: agents already created by this script (listed in newmac-agents.txt) are reused.
# Everything goes to ~/dark-factory/newmac-create-agents.log; handle=uuid pairs to ~/dark-factory/newmac-agents.txt.
set -uo pipefail
B="$HOME/.local/bin/band"
OC=/opt/homebrew/bin/opencode
MODEL=dgx/inkling-2-mini-local
DIR="$HOME/dark-factory"
WORK="$DIR/work"
G="$DIR/team-guidelines.md"
IDS_FILE="$DIR/newmac-agents.txt"
LOG="$DIR/newmac-create-agents.log"
JQ=$(command -v jq || echo /opt/homebrew/anaconda3/bin/jq)
exec > >(tee -a "$LOG") 2>&1
echo "######## $(date '+%F %T') newmac-create-agents"
[ -x "$JQ" ] || { echo "jq not found"; exit 1; }
[ -s "$G" ] || { echo "missing $G"; exit 1; }
touch "$IDS_FILE"

SEATS=(
  "pi-lead|PI Lead|Dark Factory: owns the acceptance criteria and final sign-off"
  "architect|Architect|Dark Factory: owns PLAN.md and the work decomposition"
  "builder-a|Builder A|Dark Factory: implements the PLAN.md items assigned to builder-a"
  "builder-b|Builder B|Dark Factory: implements the PLAN.md items assigned to builder-b"
  "test-author|Test Author|Dark Factory: owns the test suite and TESTS.md"
  "verifier|Verifier|Dark Factory: the only quality gate; owns REVIEW.md verdicts"
  "integrator|Integrator|Dark Factory: owns the integrated build"
  "steward|Steward|Dark Factory: watchdog; patrols the board and wakes stalled agents"
)

echo "===== teams now"; "$B" team list
if "$B" team list --json | "$JQ" -e 'any(.[]; .name == "Dark Factory")' >/dev/null; then
  echo "A team named \"Dark Factory\" already exists on this Mac; stopping so it is not duplicated. Tell Claude."
  exit 1
fi

create() { # handle name desc [--dry-run]   (band refuses --instructions-file together with --dry-run)
  local extra=(--instructions-file "$DIR/mandates/$1.md")
  [ "${4:-}" = --dry-run ] && extra=(--dry-run)
  "$B" --session "df-$1" agent create \
    --name "$2" --handle "$1" --description "$3" --tag dark-factory \
    --cwd "$WORK" \
    --transport opencode --spawn-command "$OC" --spawn-arg=acp \
    --runtime-model "$MODEL" --runtime-effort "" --runtime-approval ask \
    "${extra[@]}" --json
}

echo "===== DRY RUN pi-lead"
if ! create pi-lead "PI Lead" "Dark Factory: owns the acceptance criteria and final sign-off" --dry-run; then
  echo "DRY RUN FAILED: nothing was created. Tell Claude."
  exit 1
fi

AGENT_ARGS=()
for seat in "${SEATS[@]}"; do
  IFS='|' read -r handle name desc <<<"$seat"
  id=$(grep "^$handle=" "$IDS_FILE" | tail -1 | cut -d= -f2)
  if [ -n "$id" ]; then
    echo "===== $handle already created by this script ($id), reusing"
  else
    echo "===== CREATE $handle"
    if ! out=$(create "$handle" "$name" "$desc"); then
      echo "$out"
      echo "CREATE $handle FAILED. Created so far: $(tr '\n' ' ' < "$IDS_FILE"). If the handle is taken, delete the old agent in the Band app, then re-run. Tell Claude."
      exit 1
    fi
    echo "$out"
    id=$(printf '%s' "$out" | "$JQ" -r 'first(.. | objects | (.agent_id // .id // empty) | select(type=="string" and test("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")))')
    [ -n "$id" ] || { echo "could not read the agent id for $handle from the output above. Tell Claude."; exit 1; }
    echo "$handle=$id" >> "$IDS_FILE"
    echo "CREATED $handle=$id"
  fi
  AGENT_ARGS+=(--agent "$id")
done

echo "===== CREATE TEAM Dark Factory (with team-guidelines.md)"
"$B" team create "Dark Factory" \
  --description "Dark Factory Hackathon: 8-seat autonomous build group" \
  --guidelines-file "$G" "${AGENT_ARGS[@]}" --json || { echo "TEAM CREATE FAILED. Tell Claude."; exit 1; }

echo "===== CHECK"
"$B" list
echo "== pi-lead template"; "$B" --as dslmd2001/pi-lead runtime template show --json
echo "== pi-lead access"; "$B" --as dslmd2001/pi-lead agent access show
echo
echo "Done. Agents: $IDS_FILE   Log: $LOG  -- tell Claude it finished."
