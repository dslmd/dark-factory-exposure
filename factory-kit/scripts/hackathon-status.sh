#!/bin/bash
# hackathon-status.sh: read-only snapshot of a running hackathon job. Changes nothing.
#   ./hackathon-status.sh            agents, DGX, work/ commits, last room messages
B=~/.local/bin/band
DF=~/dark-factory
GATEWAY=https://<GATEWAY_HOST>
ROOM=$(head -n 1 "$DF/hackathon-room.txt" 2>/dev/null)

echo "== $(date '+%F %T')  room ${ROOM:-unknown}"
echo "-- agents (all should say Connected running=true; if one is not, start it in the Band app)"
"$B" list 2>&1 | grep -E 'pi-lead|architect|builder|test-author|verifier|integrator|steward|factory-setup'
echo "-- busy agent processes: $(pgrep -f 'opencode acp' | wc -l | tr -d ' ')"
echo "-- DGX: $(/usr/bin/curl -s -m 10 "$GATEWAY/health" || echo 'NO ANSWER')"
echo "-- work/ last commits"
git -C "$DF/work" log --format='   %ci  %s' -8 2>/dev/null
echo "   uncommitted paths: $(git -C "$DF/work" status --short 2>/dev/null | wc -l | tr -d ' ')"
if [ -n "$ROOM" ]; then
  echo "-- last room messages"
  /usr/bin/python3 -I "$DF/watch-room.py" "$ROOM" --once 2>&1 | tail -12
fi
