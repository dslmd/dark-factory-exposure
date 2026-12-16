#!/bin/bash
# hackathon-watchdog.sh: keep the team's Band agents up during a long run. No human steering:
# it never posts in the room and never touches the job; it only brings a dropped agent back.
#
#   ./hackathon-watchdog.sh [room-id] [check every N seconds, default 300]
#
# hackathon-go.sh starts it for you (nohup). Log: ~/dark-factory/hackathon-watchdog.log
# Stop it: kill the PID in ~/dark-factory/hackathon-watchdog.pid
B=~/.local/bin/band
DF=~/dark-factory
ROOM=${1:-$(head -n 1 "$DF/hackathon-room.txt" 2>/dev/null)}
EVERY=${2:-300}
GATEWAY=https://<GATEWAY_HOST>
AGENTS="pi-lead architect builder-a builder-b test-author verifier integrator steward factory-setup-gnjh"
LOG="$DF/hackathon-watchdog.log"
[ -n "$ROOM" ] || { echo "no room id (pass it, or run hackathon-go.sh first)"; exit 1; }
echo $$ > "$DF/hackathon-watchdog.pid"
say() { printf '%s %s\n' "$(date '+%F %T')" "$*" >> "$LOG"; }
say "watchdog start room=$ROOM every=${EVERY}s pid=$$"

while true; do
  list=$("$B" list 2>&1)
  down=""
  for a in $AGENTS; do
    printf '%s\n' "$list" | grep -q "^dslmd2001/$a .* Connected running=true" || down="$down $a"
  done
  if [ -n "$down" ]; then
    say "down:$down"
    for a in $down; do
      # "In use by another client" (connection superseded) is fixed by reclaim; otherwise restart
      out=$("$B" reclaim --as "dslmd2001/$a" 2>&1)
      say "reclaim $a -> rc=$? ${out//$'\n'/ | }"
      if ! "$B" list 2>&1 | grep -q "^dslmd2001/$a .* Connected running=true"; then
        out=$("$B" restart --as "dslmd2001/$a" --host-session "default-$ROOM" 2>&1)
        say "restart $a -> rc=$? ${out//$'\n'/ | }"
      fi
    done
  fi
  h=$(/usr/bin/curl -s -m 10 "$GATEWAY/health" || true)
  printf '%s' "$h" | grep -q '"ok"' || say "DGX not ok: ${h:-no answer}"
  sleep "$EVERY"
done
