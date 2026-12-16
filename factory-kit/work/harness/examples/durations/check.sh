#!/bin/bash
# Worked example of a finished check.sh for a command-line tool (job "durations"). Copy the shape, not the details.
# Its own test, against the finished tool in ref/: DUR=ref/dur harness/examples/durations/check.sh
set -u
cd "$(dirname "$0")"                       # runs inside jobs/durations/
H=../../harness/bin
[ -d "$H" ] || H=../../bin                 # (only for this example's own test inside harness/examples/)
DUR=${DUR:-dist/dur}                       # the deliverable; DUR=<path> runs the suite against another copy
TMP=$(mktemp -d "${TMPDIR:-/tmp}/check.XXXXXX"); trap 'rm -rf "$TMP"' EXIT
FAIL=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; FAIL=1; }
only() { [ -z "${DF_ONLY:-}" ] || [[ " $DF_ONLY " == *" $1 "* ]]; }
nice() { grep -Eq "^\|[[:space:]]*$1[[:space:]]*\|[[:space:]]*Nice" SPEC.md; }
check() {
  local ac=$1 desc=$2; shift 2
  only "$ac" || { echo "SKIP $ac $desc (not this item)"; return 0; }
  local out; out=$("$@" 2>&1); local rc=$?
  if [ $rc -eq 0 ]; then pass "$ac $desc"; return 0; fi
  if nice "$ac"; then echo "NICE-FAIL $ac $desc: exit $rc (Nice: does not fail the suite)"; else fail "$ac $desc" "exit $rc"; fi
  echo "$out" | tail -n 15 | sed 's/^/    /'
}
# limit <seconds> <command...>: run it in its own process group and kill that whole group when time is up (exit 137)
# or when the suite itself is stopped, so a program that hangs, and anything it started, never stalls the suite
limit() {
  perl -e 'my $t = shift; my $pid = fork // exit 127; if (!$pid) { setpgrp(0, 0); exec { $ARGV[0] } @ARGV or exit 127 }
    $SIG{ALRM} = sub { kill "KILL", -$pid }; $SIG{TERM} = $SIG{INT} = sub { kill "KILL", -$pid; exit 143 };
    alarm $t; waitpid($pid, 0); exit($? & 127 ? 128 + ($? & 127) : $? >> 8)' "$@"
}
# outputs <exit code> <stdout> <stderr> <command...>: run the command with empty stdin and a 10 s limit; pass when
# its exit code, stdout and stderr are exactly these (final newlines aside; stderr "-": not compared)
outputs() {
  local want_rc=$1 want_out=$2 want_err=$3; shift 3
  local out err rc
  out=$(limit 10 "$@" </dev/null 2>"$TMP/stderr"); rc=$?
  err=$(cat "$TMP/stderr")
  [ "$rc" = "$want_rc" ] && [ "$out" = "$want_out" ] && { [ "$want_err" = "-" ] || [ "$err" = "$want_err" ]; } && return 0
  echo "ran:  $(echo "$*" | cut -c1-150)"
  echo "want: exit $want_rc, stdout [$want_out], stderr [$want_err]"
  echo "got:  exit $rc, stdout [$out], stderr [$err]"
  return 1
}
USAGE='usage: dur DURATION... (e.g. dur 1h30m 45m 2h)'

check AC1 "dist/dur is executable"             test -x "$DUR"
check AC1 "runs with the network blocked"      outputs 0 "2h" - "$H/df-offline" "$DUR" 2h
check AC2 "the request's own example"          outputs 0 "4h15m" "" "$DUR" 1h30m 45m 2h
check AC3 "minutes carry into hours"           outputs 0 "1h15m" "" "$DUR" 45m 30m
check AC3 "90m is 1h30m"                       outputs 0 "1h30m" "" "$DUR" 90m
check AC3 "a zero part is left out"            outputs 0 "2h" "" "$DUR" 2h 0m
check AC3 "a zero total is 0m"                 outputs 0 "0m" "" "$DUR" 0h 0m
check AC3 "no days"                            outputs 0 "30h" "" "$DUR" 20h 10h
check AC4 "the request's list as one argument" outputs 0 "4h15m" "" "$DUR" "1h30m, 45m, 2h"
check AC4 "commas and arguments mixed"         outputs 0 "4h15m" "" "$DUR" "1h30m,45m" 2h
for bad in 1x 1.5h -5m 30m1h h 30 ２h; do
  check AC5 "rejects $bad"                     outputs 1 "" "dur: not a duration: $bad" "$DUR" 1h "$bad"
done
check AC6 "no arguments"                       outputs 2 "" "$USAGE" "$DUR"
check AC6 "only an empty argument"             outputs 2 "" "$USAGE" "$DUR" ""
check AC7 "10000 arguments within 10 s"        outputs 0 "166h40m" "" "$DUR" $(yes 1m | head -n 10000)
check AC8 "--help prints the usage"            outputs 0 "$USAGE" "" "$DUR" --help

[ $FAIL -eq 0 ] && echo "ALL PASS" || echo "SOME FAILED"
exit $FAIL
