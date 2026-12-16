#!/bin/bash
# Worked example of a finished check.sh (job "windmill"). Copy the shape, not the details.
set -u
cd "$(dirname "$0")"                       # runs inside jobs/windmill/
H=../../harness/bin
RUN=${DF_EVIDENCE:-evidence/run-$(date -u +%Y%m%dT%H%M%SZ)-$$}
J=jobs/windmill
FAIL=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; FAIL=1; }
manual() { only "$1" && echo "MANUAL $1: $2"; return 0; }
only() { [ -z "${DF_ONLY:-}" ] || [[ " $DF_ONLY " == *" $1 "* ]]; }
nice() { grep -Eq "^\|[[:space:]]*$1[[:space:]]*\|[[:space:]]*Nice" SPEC.md; }
check() {
  local ac=$1 desc=$2; shift 2
  only "$ac" || { echo "SKIP $ac $desc (not this item)"; return 0; }
  local out; out=$("$@" 2>&1); local rc=$?
  if [ $rc -eq 0 ]; then pass "$ac $desc"; echo "$out" | grep -E -m2 'look at the page|what moved' | sed 's/^ */    /'; return 0; fi
  if nice "$ac"; then echo "NICE-FAIL $ac $desc: exit $rc (Nice: does not fail the suite)"; else fail "$ac $desc" "exit $rc"; fi
  echo "$out" | tail -n 15 | sed 's/^/    /'
}

# build first: the deliverable is assembled from src/
[ -f src/index.html ] && { $H/df-bundle src/index.html dist/index.html >/dev/null || fail BUILD "df-bundle failed"; }

check AC1 "deliverable exists"                 test -f dist/index.html
check AC1 "one self-contained file"            bash -c '! grep -Eiq "<script[^>]*src=|<link[^>]*href=" dist/index.html'
check AC2 "opens offline, no errors, fills the window"  $H/web-check dist/index.html --expect-fit --out $RUN/ac2
check AC3 "animates, loop has no jump"         $H/web-check dist/index.html --expect-motion --only motion --out $RUN/ac3
check AC4 "sails turn"                         $H/web-check dist/index.html --expect-moving '#sails' --only elements --out $RUN/ac4
manual AC4 "sails turn about the hub: in $J/$RUN/ac3/motion.png the hub is grey and the sails red"
manual AC5 "windmill recognizable: harness/bin/df-look $J/$RUN/ac3/sheet.png names a windmill"
check AC6 "the bird moves"                     $H/web-check dist/index.html --expect-moving '#bird' --only elements --out $RUN/ac6
manual AC6 "bird recognizable: df-look $J/$RUN/ac3/sheet.png names a bird or a flying shape"
check AC7 "clouds drift"                       $H/web-check dist/index.html --expect-moving '#clouds' --only elements --out $RUN/ac7

[ $FAIL -eq 0 ] && echo "ALL PASS" || echo "SOME FAILED"
exit $FAIL
