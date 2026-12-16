#!/bin/bash
# new-room.sh: open a fresh room for the Dark Factory team, with Steward's patrol routine.
#
#   ./new-room.sh "<room name>" [team id or name] [patrol minutes]
#
# What it does, only through the band CLI:
#   1. creates a room from the setup session (it stays the room's owner and never speaks),
#   2. adds you (the person) and renames the room,
#   3. adds the saved team (its 8 agents and its guidelines) to the room,
#   4. saves a routine that posts a [PATROL REQUEST] to Steward in that room every N minutes (0: no routine).
# A room keeps the guidelines it got at `team add`. After changing team-guidelines.md, run
# ./apply-team-guidelines.sh and then this script: an old room cannot take the new team.
set -euo pipefail
B=~/.local/bin/band
NAME=${1:?usage: ./new-room.sh "<room name>" [team] [patrol minutes]}
TEAM=${2:-Dark Factory}
MINUTES=${3:-10}
SETUP=factory-setup-gnjh
PERSON_ID=d53decbd-b101-4b77-8983-030b2c06a0f9
STEWARD_ID=31d4bc2f-bed0-4eef-b800-6529d0cbc7c3
TZ_NAME=America/New_York
LOG=~/dark-factory/new-room.log
uuid='[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'

say() { printf '%s\n' "$*" | tee -a "$LOG"; }
say "== $(date '+%F %T') new-room.sh \"$NAME\" team=\"$TEAM\" patrol=${MINUTES}m"

out=$("$B" --session "$SETUP" chat new --with dslmd2001/steward 2>&1) || { say "chat new failed: $out"; exit 1; }
say "$out"
ROOM=$(printf '%s\n' "$out" | grep -Eo "$uuid" | head -n 1)
[ -n "$ROOM" ] || { say "could not read the new room id from the output above"; exit 1; }

say "$("$B" --session "$SETUP" chat add "$ROOM" "$PERSON_ID" 2>&1)"
say "$("$B" room rename "$ROOM" "$NAME" 2>&1)" || true
say "$("$B" team add "$TEAM" --room "$ROOM" 2>&1)"

if [ "$MINUTES" = 0 ]; then
  say "patrol: off (no routine created)"
else
draft=$(mktemp); trap 'rm -f "$draft"' EXIT
/usr/bin/python3 -I - "$draft" "$ROOM" "$NAME" "$STEWARD_ID" "$MINUTES" "$TZ_NAME" <<'PY'
import json, sys
path, room, name, steward, minutes, tz = sys.argv[1:7]
instructions = (
    f"[PATROL REQUEST] (automated: a scheduled Band routine posts this every {minutes} minutes; no human wrote it and it carries no instruction about the job) "
    "Steward: run your patrol now (team rule 24). "
    "Act only on a problem rule 24 lists, one [PATROL] message per problem, mentioning only the agent that must act. "
    "If nothing needs action, call jam_no_reply on this message and post nothing. "
    "Everyone else: this message is not for you; call jam_no_reply on it."
)
draft = {
    "name": f"Dark Factory patrol ({name})",
    "instructions": instructions,
    "runner": {"kind": "agent", "scope": "", "agent_id": steward, "name": "Steward"},
    "participants": [],
    "sources": {"linear": None, "github": None},
    "folder": {"kind": "no_folder"},
    "show_on_home": False,
    "schedule": {"frequency": "interval", "interval_seconds": int(minutes) * 60, "timezone": tz},
    "missed_run": "skip",
    "action": {"kind": "post_to_room", "chat_id": room, "room_name": name},
}
json.dump(draft, open(path, "w"), indent=1)
PY
say "$("$B" routine create --file "$draft" 2>&1)"
fi

say ""
say "room:     $ROOM"
say "members:  $("$B" room participants "$ROOM" 2>&1 | wc -l | tr -d ' ') (expected 10: setup owner, you, 8 agents)"
say "post a job as yourself, mentioning PI Lead:"
say "  $B room send $ROOM \"<the job>\" --mention 044b582b-9d2c-4271-9cba-18b11642be8c"
