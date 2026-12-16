#!/bin/bash
# Dark Factory: give the team its room rules (BAND team guidelines, from team-guidelines.md).
#
# RUN THIS YOURSELF in a normal terminal (team changes come from the account owner).
#
#   ./apply-team-guidelines.sh              re-save the "Dark Factory" team with the guidelines
#   ./apply-team-guidelines.sh <room-id>    ... and add the team to that room afterwards
#
# Why: BAND has no "team update", and team names must be unique, so the script saves the current
# team to apply-team-guidelines.log, deletes it, and creates it again with the same 8 agents and
# description plus --guidelines-file. Agents are not touched (team delete keeps them).
# A room keeps a snapshot of the guidelines from when the team was added to it: use a NEW room
# (create it in the app, then run this script with its id), so every agent starts fresh with them.
# The room must not have a team yet: "A room has one team", and team add into it fails.
set -uo pipefail
B="$HOME/.local/bin/band"
DIR=/Users/yuweisun/dark-factory
G="$DIR/team-guidelines.md"
NAME="Dark Factory"
ROOM="${1:-}"
LOG="$DIR/apply-team-guidelines.log"
exec > >(tee -a "$LOG") 2>&1
echo "######## $(date '+%F %T') apply-team-guidelines ${ROOM:+room=$ROOM}"
[ -s "$G" ] || { echo "missing $G"; exit 1; }

OLD_JSON=$("$B" team list --json) || { echo "team list failed"; exit 1; }
echo "== current teams (saved here as the record before the change)"; echo "$OLD_JSON"
PARSED=$(printf '%s' "$OLD_JSON" | /usr/bin/python3 -I -c '
import json, sys
teams = [t for t in json.load(sys.stdin) if t.get("name") == sys.argv[1]]
if len(teams) != 1: sys.exit(f"expected exactly one team named {sys.argv[1]!r}, found {len(teams)}")
t = teams[0]
print("\t".join([t["id"], " ".join((t.get("description") or "").split()), ",".join(t["agent_ids"])]))
' "$NAME") || { echo "could not read the current team; nothing changed"; exit 1; }
IFS=$'\t' read -r OLD_ID DESC AGENTS <<<"$PARSED"
IFS=, read -r -a IDS <<<"$AGENTS"
[ ${#IDS[@]} -eq 8 ] || { echo "expected 8 agents in the team, found ${#IDS[@]}; nothing changed"; exit 1; }
AGENT_ARGS=(); for a in "${IDS[@]}"; do AGENT_ARGS+=(--agent "$a"); done

echo "== delete old team $OLD_ID (its agents stay)"
"$B" team delete "$OLD_ID" || { echo "delete failed; nothing changed"; exit 1; }

echo "== create the team again with the guidelines"
if ! NEW_JSON=$("$B" team create "$NAME" --description "$DESC" --guidelines-file "$G" "${AGENT_ARGS[@]}" --json); then
  echo "CREATE FAILED. The old team is deleted; to restore it without guidelines run:"
  printf '%q ' "$B" team create "$NAME" --description "$DESC" "${AGENT_ARGS[@]}"; echo
  exit 1
fi
echo "$NEW_JSON"
NEW_ID=$(printf '%s' "$NEW_JSON" | /usr/bin/python3 -I -c '
import json, sys
t = json.load(sys.stdin); t = t.get("team", t)
same = (t.get("guidelines") or "").strip() == open(sys.argv[1], encoding="utf-8").read().strip()
print(t["id"]); print("guidelines match team-guidelines.md:", same, file=sys.stderr)
' "$G") || { echo "could not read the new team id; check: $B team list"; exit 1; }
echo "new team id: $NEW_ID"

if [ -n "$ROOM" ]; then
  echo "== add the team to room $ROOM"
  # A room holds one team binding, snapshotted when the team was added: a room that already has the
  # team (even the old, deleted one) keeps its old guidelines. Use a room with no team in it.
  "$B" team add --room "$ROOM" "$NEW_ID" || { echo "team add failed. If the room already has a team, create a new empty room, then: $B team add $NEW_ID --room <new-room-id>"; exit 1; }
fi
echo "done (log: $LOG)"
