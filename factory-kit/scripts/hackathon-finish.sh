#!/bin/bash
# hackathon-finish.sh: close down after the room says [DONE]. Run it yourself in Terminal.
#
#   ~/dark-factory/hackathon-finish.sh [room-id] ["room name"]
#
#   1. pauses the room's patrol routine (Steward stops being woken every 10 min),
#   2. stops the watchdog and the keep-awake process started by hackathon-go.sh (by PID only),
#   3. exports every room message to ~/dark-factory/room-export/,
#   4. shows what is left uncommitted in work/.
# It posts nothing in the room and stops no agent.
set -u
DF=~/dark-factory
B=~/.local/bin/band
ROOM=${1:-$(sed -n 1p "$DF/hackathon-room.txt" 2>/dev/null)}
NAME=${2:-$(sed -n 2p "$DF/hackathon-room.txt" 2>/dev/null)}
[ -n "$ROOM" ] || { echo "no room id (give it as the first argument)"; exit 1; }
echo "== finishing room $ROOM (${NAME:-name unknown})"

# 1. patrol routine
if [ -n "$NAME" ]; then
  msg=$("$B" routine pause "Dark Factory patrol ($NAME)" 2>&1)
  if [ $? -eq 0 ]; then
    echo "   patrol paused"
  elif echo "$msg" | grep -q 'no routine'; then
    echo "   no patrol routine for this room (patrol was off): nothing to pause"
  else
    echo "   $msg"
    echo "   pause failed: run 'band routine list' and then 'band routine pause <id>' for this room's patrol"
  fi
else
  echo "   room name unknown: run 'band routine list' and then 'band routine pause <id>' for this room's patrol"
fi

# 2. watchdog and caffeinate, by PID after checking what the PID is
stop_pid() { # <pidfile> <expected text in the command line>
  local f=$1 want=$2 pid cmd
  [ -f "$f" ] || { echo "   $(basename "$f"): none"; return; }
  pid=$(cat "$f")
  cmd=$(ps -p "$pid" -o command= 2>/dev/null)
  if [ -n "$cmd" ] && [[ "$cmd" == *"$want"* ]]; then
    kill "$pid" && echo "   stopped PID $pid ($want)"
  else
    echo "   PID $pid is not running $want; nothing to stop"
  fi
  mv "$f" "$f.done"
}
stop_pid "$DF/hackathon-watchdog.pid" hackathon-watchdog.sh
stop_pid "$DF/hackathon-caffeinate.pid" caffeinate

# 3. room export
mkdir -p "$DF/room-export"
OUT="$DF/room-export/room-$(date '+%Y%m%d-%H%M')"
/usr/bin/python3 -I "$DF/export-room.py" "$ROOM" "$OUT" || echo "   export failed; the BAND Desktop app's own export still works"

# 3b. model usage of the OpenCode seats since the start
SINCE=$(sed -n 3p "$DF/hackathon-room.txt" 2>/dev/null)
if [ -n "$SINCE" ]; then
  /usr/bin/python3 -I "$DF/opencode-usage.py" --since "$SINCE" --json "$OUT-usage.json" | tail -3
else
  echo "   start time unknown: run opencode-usage.py --since '<UTC start>' yourself"
fi

# 4. what is left
echo "== work/ HEAD: $(git -C "$DF/work" log --oneline -1)"
left=$(git -C "$DF/work" status --short)
if [ -n "$left" ]; then echo "   uncommitted:"; echo "$left" | sed 's/^/     /'; else echo "   nothing uncommitted"; fi
echo "== agents still busy (opencode acp): $(pgrep -f 'opencode acp' | wc -l | tr -d ' ')  (they go idle by themselves)"
cat <<'TXT'
Before you submit (participant guide):
  1. Stop the screen recording.
  2. Band Desktop: room menu > Open in Band > menu > Download > Download full session.
     Keep the downloaded file where it lands (~/Downloads/<room name>.json).
  3. ~/dark-factory/hackathon-package.sh <result> <track> ~/Downloads/<room name>.json
     (mandates, room.json copied unchanged, usage.json without non-seat sessions,
     usage-opencode.json, README/FACTORY drafts, harness check)
  4. Review README.md and FACTORY.md, fill in the numbers, delete the DRAFT line.
  5. ~/dark-factory/hackathon-package.sh <result> <track> --commit
  6. ~/dark-factory/hackathon-package.sh <result> <track> --verify   (fresh clone, isolated --all)
  7. Push to a public GitHub repository; submit its URL, the PDF presentation and the video.
TXT
