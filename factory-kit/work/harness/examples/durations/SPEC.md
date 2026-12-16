# Duration adder (worked example: shows the expected level of detail; not a real job)

Job: `jobs/durations/`   Started: 2026-01-01T10:00Z   Time budget: 30 min   Owner of this file: PI Lead
Status: OPEN

## Request (the person's words, verbatim)

> A command-line tool `dur` that adds up time durations written like 1h30m, 45m, 2h and prints the total. Time budget: 30 minutes.

## Deliverable

- Path: `jobs/durations/dist/dur` (the request names no place, so the job's `dist/`): one executable Python 3 file, standard library only.
- How to run it: `jobs/durations/dist/dur 1h30m 45m 2h` prints `4h15m`.
- Must work offline: no network, no package installs.
- Interface (from the request and A1 to A5):
  - `dur DURATION...`: durations as arguments; one argument may hold several, separated by commas and/or spaces.
  - Success: the total on stdout, one line, written like the input (`4h15m`); exit 0; nothing on stderr.
  - A bad duration: nothing on stdout; one line on stderr, `dur: not a duration: <the bad duration>`; exit 1.
  - No durations at all: nothing on stdout; `usage: dur DURATION... (e.g. dur 1h30m 45m 2h)` on stderr; exit 2.
  - `dur --help` or `dur -h`: that usage line on stdout; exit 0.

## Assumptions (decided here so nobody waits; the person can override)

- A1: the durations are the command-line arguments: `dur 1h30m 45m 2h`. One argument may hold several, separated by commas and/or spaces, so the request's own list pasted as one argument works too: `dur "1h30m, 45m, 2h"`. Standard input is never read, so the tool never waits for input.
- A2: a duration is `<hours>h`, `<minutes>m` or `<hours>h<minutes>m`: digits 0-9 only, whole numbers, lowercase units, hours before minutes. Minutes may be 60 or more (`90m`). Anything else is a bad duration: seconds or days (`30s`, `1d`), decimals (`1.5h`), signs (`-5m`), minutes before hours (`30m1h`), a bare number (`30`), a unit alone (`h`), other digits (`２h`). The request shows only hours and minutes, so only those are accepted.
- A3: the total is written like the input: hours, then minutes, a zero part left out (`2h`, `45m`, `4h15m`); minutes carry into hours (`45m 30m` gives `1h15m`); no days (`20h 10h` gives `30h`); a zero total is `0m`.
- A4: one bad duration fails the whole command (exit 1) and prints no total, so a wrong sum is never shown; the message names the first bad duration. No durations at all is a usage error (exit 2). Codes 1 and 2 follow the usual command-line meaning (bad input, wrong usage).
- A5: `--help` and `-h` print the usage line on stdout (Nice).

## Acceptance criteria

| AC | Must/Nice | Criterion | How it is checked |
|----|-----------|-----------|-------------------|
| AC1 | Must | `dist/dur` exists, is executable and runs with the network blocked | `test -x dist/dur`; `harness/bin/df-offline dist/dur 2h` prints `2h`, exit 0 |
| AC2 | Must | the request's own example: `dur 1h30m 45m 2h` prints `4h15m`, exit 0, nothing on stderr | run it; compare stdout, stderr and exit code |
| AC3 | Must | totals are written as A3 says: `45m 30m` gives `1h15m`, `90m` gives `1h30m`, `2h 0m` gives `2h`, `0h 0m` gives `0m`, `20h 10h` gives `30h` | run each; compare |
| AC4 | Must | one argument may hold several durations: `dur "1h30m, 45m, 2h"` and `dur "1h30m,45m" 2h` print `4h15m` | run each; compare |
| AC5 | Must | each bad duration of A2 (`1x`, `1.5h`, `-5m`, `30m1h`, `h`, `30`, `２h`), given after a good `1h`: nothing on stdout, `dur: not a duration: <it>` on stderr, exit 1 | run each; compare stdout, stderr and exit code |
| AC6 | Must | no durations (`dur`, and `dur ""`): nothing on stdout, the usage line on stderr, exit 2 | run each; compare |
| AC7 | Must | large input: 10000 arguments `1m` print `166h40m`, within 10 s | run it with a 10 s limit; compare |
| AC8 | Nice | `dur --help` prints the usage line on stdout, exit 0 | run it; compare |

Nice-to-have criteria are built only after every Must is APPROVED, and only within the time budget.

## Out of scope

- Seconds, days, decimals, negative durations; reading standard input or files; other output formats.

## Change log

- 2026-01-01T10:00Z created
