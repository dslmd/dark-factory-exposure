#!/bin/bash
# hackathon-go.sh: one command to start the Dark Factory team on a job.
#
#   ./hackathon-go.sh --check                 only run the checks, start nothing
#   ./hackathon-go.sh <job.md> ["room name"] [budget hours, default 72]
#        run the checks, then open a room and post the job (plus its time budget) to PI Lead.
#        The team freezes extra work at 75% of the budget and sends [DONE] at 100% (team rule 23).
#        Also keeps the Mac awake for the budget plus 12 hours (caffeinate).
#
# Run it from Terminal (not from an AI session). It uses only the band CLI and new-room.sh.
set -uo pipefail
B=~/.local/bin/band
DF=~/dark-factory
PI_LEAD_ID=044b582b-9d2c-4271-9cba-18b11642be8c
GATEWAY=https://<GATEWAY_HOST>
MODEL=inkling-2-mini-local
AGENTS="pi-lead architect builder-a builder-b test-author verifier integrator steward factory-setup-gnjh"

fail=0
ok()  { printf '  [ok]   %s\n' "$*"; }
bad() { printf '  [FAIL] %s\n' "$*"; fail=1; }

echo "== checks $(date '+%F %T')"

# 1. every team agent is running
list=$("$B" list 2>&1)
for a in $AGENTS; do
  if printf '%s\n' "$list" | grep -q "^dslmd2001/$a .* Connected running=true"; then ok "agent $a running"
  else bad "agent $a NOT running -> start it in the Band app"; fi
done

# 2. no leftover agent process from an earlier run
procs=$(pgrep -fl 'opencode acp' || true)
if [ -z "$procs" ]; then ok "no busy opencode process"
else bad "opencode still busy: $(echo $procs) -> wait until it ends, or stop that agent in the Band app"; fi

# 3. DGX model is up
h=$(/usr/bin/curl -s -m 10 "$GATEWAY/health" || true)
if printf '%s' "$h" | grep -q '"ok"' && printf '%s' "$h" | grep -q "$MODEL"; then ok "DGX gateway ok, model $MODEL"
else bad "DGX gateway not ok: ${h:-no answer} -> check the DGX Spark / Tailscale"; fi

# 4. Docker (Colima) is up, for the offline container proof
if /opt/homebrew/bin/docker info >/dev/null 2>&1; then ok "docker (Colima) running"
else bad "docker not running -> run: colima start"; fi

# 5. show what is in work/ (the team's workspace)
if [ -d "$DF/work/.git" ]; then
  n=$(git -C "$DF/work" status --short | wc -l | tr -d ' ')
  ok "work/: HEAD $(git -C "$DF/work" log -1 --format='%h %s'), $n uncommitted paths"
fi

if [ "$fail" != 0 ]; then echo "== NOT ready: fix the [FAIL] lines above, then run again"; exit 1; fi
echo "== ready"
[ "${1:-}" = "--check" ] && exit 0

JOB=${1:?usage: ./hackathon-go.sh <job.md> [\"room name\"]   (or --check)}
[ -s "$JOB" ] || { echo "job file not found or empty: $JOB"; exit 1; }
NAME=${2:-"Hackathon $(date '+%m-%d %H:%M')"}
HOURS=${3:-72}
PATROL=${4:-0}   # patrol routine minutes; 0 = none (its posts come from your account and read as human input)
case "$HOURS" in ''|*[!0-9]*) echo "budget hours must be a whole number: $HOURS"; exit 1;; esac

echo
echo "About to open room \"$NAME\" and post $(wc -c < "$JOB" | tr -d ' ') bytes of $JOB to PI Lead, time budget $HOURS hours."
read -r -p "Type yes to start: " ans
[ "$ans" = "yes" ] || { echo "not started"; exit 1; }

out=$("$DF/new-room.sh" "$NAME" "Dark Factory" "$PATROL" 2>&1); echo "$out"
ROOM=$(printf '%s\n' "$out" | sed -n 's/^room: *//p' | head -n 1)
[ -n "$ROOM" ] || { echo "could not read the room id; nothing was posted"; exit 1; }

STARTED_UTC=$(date -u '+%Y-%m-%d %H:%M')
BODY="$(cat "$JOB")

Time budget: $HOURS hours from now (started $(date -u '+%F %H:%M') UTC). Use it in SPEC.md instead of the 90-minute default."
"$B" room send "$ROOM" "$BODY" --mention "$PI_LEAD_ID" || { echo "posting the job failed"; exit 1; }
echo
nohup /usr/bin/caffeinate -dims -t $(( (HOURS + 12) * 3600 )) >/dev/null 2>&1 & CAF=$!
printf '%s\n%s\n%s\n' "$ROOM" "$NAME" "$STARTED_UTC" > "$DF/hackathon-room.txt"
echo "$CAF" > "$DF/hackathon-caffeinate.pid"
nohup "$DF/hackathon-watchdog.sh" "$ROOM" 300 >/dev/null 2>&1 &
echo "   watchdog started (PID $!): restarts any dropped agent every 5 min; log ~/dark-factory/hackathon-watchdog.log"
echo "== started: room $ROOM ($NAME), budget $HOURS h. Mac and screen kept awake (caffeinate PID $CAF)."
echo "   Status any time: ~/dark-factory/hackathon-status.sh"
echo "   When the room says [DONE]: ~/dark-factory/hackathon-finish.sh  (pauses patrol, stops watchdog, exports the room)"
