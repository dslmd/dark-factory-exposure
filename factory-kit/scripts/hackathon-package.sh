#!/bin/bash
# hackathon-package.sh: turn a finished result repository into the submission layout.
#
#   hackathon-package.sh <result repo> <track> [room download .json]   prepare and check
#   hackathon-package.sh <result repo> <track> --commit                  commit the root files
#   hackathon-package.sh <result repo> <track> --verify                  fresh clone + isolated --all
#
# It never touches stage-N/ (the band's code), never pushes, and never edits room.json.
# README.md and FACTORY.md start as drafts with a DRAFT marker; --commit refuses while it is there.
set -u
DF=~/dark-factory
KICK=$DF/hack/starfield-buildathon-2026
PY=$KICK/.venv/bin/python
FACTORY_REPO=~/dslmd-dark-factory
WORK=$DF/work
MARK='<!-- DRAFT: written by hackathon-package.sh; review, edit, then delete this line -->'

RESULT=${1:?usage: hackathon-package.sh <result repo> <track> [room.json | --commit | --verify]}
TRACK=${2:?track: toy or exposure}
ARG=${3:-}
RESULT=$(cd "$RESULT" && pwd) || exit 1
case "$TRACK" in toy|exposure) ;; *) echo "track must be toy or exposure"; exit 1;; esac
git -C "$RESULT" rev-parse --git-dir >/dev/null 2>&1 || { echo "$RESULT is not a git repository"; exit 1; }
STAMP=$(date -u +%Y%m%d-%H%M)
CHECKS=$(dirname "$RESULT")/checks-package
mkdir -p "$CHECKS"

harness_busy() { pgrep -fl "harness run" >/dev/null; }

# ---------------------------------------------------------------- --commit
if [ "$ARG" = "--commit" ]; then
  for f in README.md FACTORY.md; do
    [ -f "$RESULT/$f" ] || { echo "missing $f"; exit 1; }
    grep -qF "$MARK" "$RESULT/$f" && { echo "$f still has the DRAFT line: review it first"; exit 1; }
  done
  [ -f "$RESULT/room.json" ] || { echo "missing room.json"; exit 1; }
  if git -C "$RESULT" status --porcelain -- 'stage-*' | grep -q .; then
    echo "stage folders have uncommitted changes; they belong to the band, not to this commit:"
    git -C "$RESULT" status --short -- 'stage-*'; exit 1
  fi
  git -C "$RESULT" add README.md FACTORY.md mandates room.json usage.json usage-opencode.json 2>/dev/null
  git -C "$RESULT" -c user.name=dslmd -c user.email=dslmd@users.noreply.github.com \
    commit -q -m "Submission: README, FACTORY, mandates, room log, usage" \
    -m "Co-authored-by: Yuwei <yuwei@example.com>" && git -C "$RESULT" log --oneline -1
  git -C "$RESULT" status --short
  exit 0
fi

# ---------------------------------------------------------------- --verify
if [ "$ARG" = "--verify" ]; then
  harness_busy && { echo "a harness run is going; wait for it"; exit 1; }
  CLONE=$(dirname "$RESULT")/clone-$STAMP
  git clone -q "$RESULT" "$CLONE" || exit 1
  echo "== fresh clone: $CLONE ($(git -C "$CLONE" log --oneline -1))"
  echo "== harness check on the clone"
  (cd "$KICK" && "$PY" -m harness check "$CLONE" --track "$TRACK"); echo "   exit $?"
  echo "== harness run --all --mode isolated (takes a while)"
  (cd "$KICK" && "$PY" -m harness run --track "$TRACK" --repo "$CLONE" --all --mode isolated \
     --out "$CHECKS/all-$STAMP") 2>&1 | tail -15
  echo "report: $CHECKS/all-$STAMP"
  exit 0
fi

# ---------------------------------------------------------------- prepare
echo "== 1. mandates from $FACTORY_REPO/mandates"
mkdir -p "$RESULT/mandates"
cp -R "$FACTORY_REPO/mandates/" "$RESULT/mandates/"
for m in "$RESULT"/mandates/*.md; do
  grep -q '^Harness:' "$m" && grep -q '^Model:' "$m" || echo "   [!] $(basename "$m") lacks Harness:/Model:"
done
echo "   $(ls "$RESULT"/mandates/*.md | wc -l | tr -d ' ') seat mandates, shared/: $(ls "$RESULT/mandates/shared" | tr '\n' ' ')"

echo "== 2. room.json"
if [ -n "$ARG" ]; then
  [ -f "$ARG" ] || { echo "   no such file: $ARG"; exit 1; }
  cp "$ARG" "$RESULT/room.json"
  a=$(shasum -a 256 < "$ARG" | cut -c1-64); b=$(shasum -a 256 < "$RESULT/room.json" | cut -c1-64)
  [ "$a" = "$b" ] && echo "   copied unchanged (sha256 $a)" || { echo "   [!] copy differs"; exit 1; }
fi
if [ -f "$RESULT/room.json" ]; then
  /usr/bin/python3 -I - "$RESULT/room.json" <<'PY'
import json, sys, collections
d = json.load(open(sys.argv[1]))
msgs = d.get("messages", d) if isinstance(d, dict) else d
print("   parses as JSON;", (len(msgs) if hasattr(msgs, "__len__") else "?"), "top-level entries")
PY
  echo "   private strings in room.json (counts; credentials must be rotated and [REDACTED]):"
  for p in ${PRIVATE_PATTERNS:-'<your-gateway-host-part>' '<your-email-domain>'} 'api_key' 'JAM_AGENT_CREDENTIAL' '(^|[^A-Za-z])sk-[A-Za-z0-9_-]{16,}'; do
    n=$(grep -oE "$p" "$RESULT/room.json" | wc -l | tr -d ' '); [ "$n" != 0 ] && echo "     $p: $n"
  done
else
  echo "   [!] no room.json yet: Band console > room > Download full session, then rerun with its path"
fi

echo "== 3. usage"
harness_busy && echo "   (a harness run is going; usage does not run checks, continuing)"
PROBE=$(mktemp -d ~/.df-ops/usage-probe.XXXX)
(cd "$KICK" && "$PY" -m harness usage "$WORK" --out "$PROBE/u.json") > "$PROBE/log" 2>&1
EXCL=""
for s in $(grep '^counted ' "$PROBE/log" | sed 's#.*/##; s#\.jsonl$##'); do EXCL="$EXCL --exclude $s"; done
[ -n "$EXCL" ] && echo "   excluding $(echo $EXCL | wc -w | awk '{print $1/2}') Claude/Codex session(s): no seat runs on those harnesses"
(cd "$KICK" && "$PY" -m harness usage "$WORK" --out "$RESULT/usage.json" $EXCL) 2>&1 | tail -2 | sed 's/^/   /'
SINCE=$(sed -n 3p "$DF/hackathon-room.txt" 2>/dev/null)
if [ -n "$SINCE" ]; then
  /usr/bin/python3 -I "$DF/opencode-usage.py" --since "$SINCE" --json "$RESULT/usage-opencode.json" | tail -3 | sed 's/^/   /'
else
  echo "   [!] start time unknown: run opencode-usage.py --since '<UTC start>' --json $RESULT/usage-opencode.json"
fi

echo "== 4. README.md / FACTORY.md"
CLAIMS=$(ls -d "$RESULT"/stage-* 2>/dev/null | xargs -n1 basename | tr '\n' ' ')
ROOMNAME=$(sed -n 2p "$DF/hackathon-room.txt" 2>/dev/null)
if [ ! -f "$RESULT/README.md" ]; then
  cat > "$RESULT/README.md" <<EOF
$MARK
# Dark Factory: $TRACK track

Team: dslmd (Mingda Li). Track: \`$TRACK\`. Stage folders: $CLAIMS

An eight-seat Band factory on OpenCode with one open-weights model on our own hardware
(see FACTORY.md). The room "$ROOMNAME" (\`room.json\`) holds the whole run; the only human
input was the dispatched task. Each \`stage-N/\` is a complete service (Dockerfile, RUN.md,
source), built by the band from that stage's spec, starting from the previous stage's code.

How to read this repository:
- \`FACTORY.md\`: seats, rules, costs and how a bad result is caught.
- \`mandates/\`: one mandate per seat (named after the seat), plus \`mandates/shared/\`,
  the standing rules every seat loads.
- \`room.json\`: the full Band session, downloaded unchanged.
- \`usage.json\`: the harness's usage report (empty: no seat runs Claude Code or Codex);
  \`usage-opencode.json\`: the seats' real model use, from OpenCode's own records.
- Git history: every commit under \`stage-N/\` was made by the band's Integrator,
  authored by the seat that wrote the item and reviewed by Verifier.
EOF
  echo "   wrote README.md draft"
else echo "   README.md exists, left as is"; fi
if [ ! -f "$RESULT/FACTORY.md" ]; then
  { echo "$MARK"; cat "$FACTORY_REPO/FACTORY.md"; echo; echo "## This run"; echo
    echo "- Room: $ROOMNAME, started $SINCE UTC. Track: $TRACK. Stage folders: $CLAIMS"
    echo "- Model use (OpenCode, inkling-2-mini-local on an NVIDIA DGX Spark): see usage-opencode.json;"
    echo "  fill in calls, tokens and model-seconds from it, and the wall-clock time from room.json."
    echo "- Spend: local hardware, no per-token cost."
    echo "- What failed and what we changed: (fill in)"; } > "$RESULT/FACTORY.md"
  echo "   wrote FACTORY.md draft (from $FACTORY_REPO/FACTORY.md plus a 'This run' section)"
else echo "   FACTORY.md exists, left as is"; fi

echo "== 5. harness check"
(cd "$KICK" && "$PY" -m harness check "$RESULT" --track "$TRACK") 2>&1 | tail -25 | sed 's/^/   /'

echo "== 6. git"
git -C "$RESULT" status --short | sed 's/^/   /'
echo
echo "Next: review README.md and FACTORY.md (delete the DRAFT line), then"
echo "  $0 $RESULT $TRACK --commit"
echo "  $0 $RESULT $TRACK --verify"
echo "then push to a public GitHub repository (ask first), and rerun --verify on a clone of the pushed URL if you like."
