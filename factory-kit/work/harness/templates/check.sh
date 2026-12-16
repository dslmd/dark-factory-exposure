#!/bin/bash
# One-command test suite for this job. Owner: Test Author. Run it with: harness/bin/df-check {{SLUG}} [Wn]
# Rules: non-interactive; one group per acceptance criterion, named AC1, AC2, ...; exit 1 if a Must group fails.
# Write tests from SPEC.md and the PLAN.md interfaces, never from reading the implementation.
set -u
cd "$(dirname "$0")"                       # runs inside jobs/{{SLUG}}/: paths below are relative to it
H=../../harness/bin                        # web-check, df-bundle, df-look, ...
RUN=${DF_EVIDENCE:-evidence/run-$(date -u +%Y%m%dT%H%M%SZ)-$$}   # this run's own screenshot folder
J=jobs/{{SLUG}}                            # this folder as seen from the workspace (for paths you print)
FAIL=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; FAIL=1; }
manual() { only "$1" && echo "MANUAL $1: $2"; return 0; }   # judged by Verifier from evidence (df-look, screenshots); never fails
only() { [ -z "${DF_ONLY:-}" ] || [[ " $DF_ONLY " == *" $1 "* ]]; }   # set by: df-check <slug> Wn (that item's ACs)
nice() { grep -Eq "^\|[[:space:]]*$1[[:space:]]*\|[[:space:]]*Nice" SPEC.md; }   # a Nice AC never fails the suite
check() { # check <AC> "<description>" <command...>  -> PASS/FAIL line, output kept on failure
  local ac=$1 desc=$2; shift 2
  only "$ac" || { echo "SKIP $ac $desc (not this item)"; return 0; }
  local out; out=$("$@" 2>&1); local rc=$?
  if [ $rc -eq 0 ]; then pass "$ac $desc"; echo "$out" | grep -E -m2 'look at the page|what moved' | sed 's/^ */    /'; return 0; fi
  if nice "$ac"; then echo "NICE-FAIL $ac $desc: exit $rc (Nice: does not fail the suite)"; else fail "$ac $desc" "exit $rc"; fi
  echo "$out" | tail -n 15 | sed 's/^/    /'
}

# ---- build first, when the page is assembled from src/ (see AGENTS.md) ----
# [ -f src/index.html ] && { $H/df-bundle src/index.html dist/index.html >/dev/null || fail BUILD "df-bundle failed"; }

# ---- groups (replace these examples; one per AC, Must and Nice alike: Nice is read from SPEC.md) ----
# check AC1 "deliverable exists"              test -f dist/index.html
# check AC2 "opens offline, no JS errors"      $H/web-check dist/index.html --expect-fit --out $RUN/ac2
# check AC3 "it animates and loops"            $H/web-check dist/index.html --expect-motion --only motion --out $RUN/ac3
# check AC4 "beam turns, boat bobs"            $H/web-check dist/index.html --expect '#lighthouse' --expect-moving '#beam' --expect-moving '#boat' --only elements --out $RUN/ac4
# check AC5 "one self-contained file"          bash -c '! grep -Eiq "<script[^>]*src=|<link[^>]*href=" dist/index.html'
# manual AC6 "subject recognizable: harness/bin/df-look $J/$RUN/ac3/sheet.png"
# A command with ! | && or > goes inside bash -c '...' (check runs its words as one command: "! grep" is exit 127).
# Offline is web-check's job: never grep for "http" (the SVG namespace http://www.w3.org/2000/svg contains it).
# Ids made by JavaScript are not in the file text: check them with web-check --expect, never grep.
# A program (command-line tool or service): compare exact stdout, stderr and exit code, or HTTP status and body
# (harness/patterns/program.md). Finished examples: harness/examples/windmill/check.sh (an animated page),
# harness/examples/durations/check.sh (a command-line tool).

echo "FAIL: no tests written yet"; exit 1   # Test Author: delete this line once the groups above exist

# ---- keep this last ----
[ $FAIL -eq 0 ] && echo "ALL PASS" || echo "SOME FAILED"
exit $FAIL
