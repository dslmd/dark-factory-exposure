# Plan: Duration adder (worked example)

Owner: Architect. Source of truth for work items, file ownership and interfaces. Builders edit only the files listed for their own items.

All paths in this file are relative to the job folder `jobs/durations/`.

## Approach

Recipe: `harness/patterns/program.md`. One executable Python 3 file, `dist/dur`, standard library only: split the
arguments into pieces, turn each piece into minutes, add them up, print the total. The whole tool is about 40 lines
that change together, so it is ONE item: a second builder in the same function would only collide. Builder B has no
item in this job. (A bigger program is split by command or by endpoint, one module each: see program.md.)

## Interfaces

- Command line exactly as SPEC.md "Interface" says: `dist/dur DURATION...`; stdout carries only the total; every
  message goes to stderr; exit codes 0 (total printed), 1 (bad duration), 2 (no durations).
- Splitting: each argument is split with `re.split(r'[,\s]+', arg)`; empty pieces are dropped.
- Inside `dist/dur` (the tests still go through the command line, never through these):
  - `minutes(text: str) -> int`: full match of `(?:([0-9]+)h)?(?:([0-9]+)m)?` with at least one part; `ValueError` otherwise.
    `[0-9]`, not `\d`: in Python `\d` also matches non-ASCII digits such as `２`.
  - `fmt(total: int) -> str`: `<h>h<m>m`, a zero part left out, `0m` for 0.
  - `main(args: list) -> int` returns the exit code; the file ends with `sys.exit(main(sys.argv[1:]))`.
- Messages, exactly: `dur: not a duration: <piece>` (the first bad piece; no total is printed) and
  `usage: dur DURATION... (e.g. dur 1h30m 45m 2h)`.
- First line `#!/usr/bin/env python3`, `chmod +x`; Python 3.9 compatible (no `match`, no `X | Y` types): `python3`
  on another machine may be older.

## Work items

| Item | Owner | Files (only the owner edits them) | Covers | Depends on | Done when |
|------|-------|-----------------------------------|--------|------------|-----------|
| W1 | builder-a | `dist/dur` | AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8 | - | walking skeleton first (`dist/dur 1h30m 45m 2h` prints `4h15m`), then A2 to A4; `harness/bin/df-check durations W1` exits 0 (AC8 is Nice: last) |
| T1 | test-author | `check.sh`, `TESTS.md` | all | - | `check.sh` has one group per AC |

## Open questions

- Should seconds (`90s`) count? Using: no, they are a bad duration (A2); the request shows only hours and minutes.

## Change log

- 2026-01-01T10:04Z plan written
