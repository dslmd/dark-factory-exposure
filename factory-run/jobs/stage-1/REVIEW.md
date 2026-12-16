# Review: Exposure stage 1

Owner: Verifier, the only quality gate. One row per acceptance criterion; update the row on every verdict.

| AC | Verdict | Item | Evidence (command → exit code, screenshot or log path) | Time |
|----|---------|------|---------------------------------------------------------|------|
| AC1 | APPROVED | W1 | re-verified 2026-12-16T04:20Z: `harness/bin/df-check stage-1 W1` → exit 0 (evidence: jobs/stage-1/evidence/20261216T035452Z-W1.log); app.py now 387efc07… (W2 fix, matches HANDOFF.md), Dockerfile c167f8c4…, RUN.md cda0590a…, parts/__init__.py e3b0c442… all match; harness run `claimed stage: 1` | 2026-12-16T04:20Z |
| AC3 | APPROVED | W1 | re-verified 2026-12-16T04:20Z: `harness/bin/df-check stage-1 W1` → exit 0 (evidence: jobs/stage-1/evidence/20261216T035452Z-W1.log); app.py now 387efc07… (W2 fix, matches HANDOFF.md), Dockerfile c167f8c4…, RUN.md cda0590a…, parts/__init__.py e3b0c442… all match; harness run `claimed stage: 1` | 2026-12-16T04:20Z |
| AC15 | APPROVED | W1 | re-verified 2026-12-16T04:20Z: `harness/bin/df-check stage-1 W1` → exit 0 (evidence: jobs/stage-1/evidence/20261216T035452Z-W1.log); app.py now 387efc07… (W2 fix, matches HANDOFF.md), Dockerfile c167f8c4…, RUN.md cda0590a…, parts/__init__.py e3b0c442… all match; harness run `claimed stage: 1` | 2026-12-16T04:20Z |
| AC2 | APPROVED | W2 | `harness/bin/df-check stage-1 W2` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W2.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` | 2026-12-16T03:43Z |
| AC4 | APPROVED | W2 | `harness/bin/df-check stage-1 W2` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W2.log); tokens.py fc1fd4a8… matches HANDOFF.md; harness run `claimed stage: 1`; Architect ruling 2026-12-16: the §5 example block governs (no [TEST WRONG]) | 2026-12-16T04:00Z |
| AC11 | APPROVED | W2 | `harness/bin/df-check stage-1 W2` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W2.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` | 2026-12-16T03:43Z |
| AC13 | APPROVED | W2 | `harness/bin/df-check stage-1 W2` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W2.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` | 2026-12-16T03:43Z |
| AC5 | APPROVED | W3 | `harness/bin/df-check stage-1 W3` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W3.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC6 | APPROVED | W3 | `harness/bin/df-check stage-1 W3` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W3.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC14 | APPROVED | W3 | `harness/bin/df-check stage-1 W3` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034310Z-W3.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC7 | APPROVED | W4 | `harness/bin/df-check stage-1 W4` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034311Z-W4.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC8 | APPROVED | W4 | `harness/bin/df-check stage-1 W4` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034311Z-W4.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC9 | APPROVED | W5 | `harness/bin/df-check stage-1 W5` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034312Z-W5.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC10 | APPROVED | W5 | `harness/bin/df-check stage-1 W5` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034312Z-W5.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| AC12 | APPROVED | W6 | `harness/bin/df-check stage-1 W6` → exit 0 (evidence: jobs/stage-1/evidence/20261216T034313Z-W6.log); hashes match HANDOFF.md; harness run: `claimed stage: 1` (/Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log) | 2026-12-16T03:43Z |
| P1 | APPROVED | tests/suite.py, TESTS.md (check.sh unchanged) | `harness/bin/df-check stage-1 P1` → exit 0 (evidence: jobs/stage-1/evidence/20261216T043632Z-P1.log); hashes match HANDOFF.md (suite.py d8fc8875…, TESTS.md 7afaef4b…, check.sh 7037db9f…); 13 new example-exact groups PASS; full suite 28 groups exit 0 | 2026-12-16T04:36Z |
| P2 | APPROVED | app.py (shared helpers only) | `harness/bin/df-check stage-1 P2` → exit 0 (evidence: jobs/stage-1/evidence/20261216T044227Z-P2.log); harness run → stage 1 pass, `claimed stage: 1` (s1-verifier-2/stage-1.log); app.py sha256 caaa450b… matches HANDOFF.md; full df-check stage-1 exit 0 | 2026-12-16T04:42Z |
| P3 | APPROVED | parts/plans.py | `harness/bin/df-check stage-1 P3` → exit 0 (evidence: jobs/stage-1/evidence/20261216T051803Z-P3.log); harness run → stage 1 pass, `claimed stage: 1` (s1-verifier-3/stage-1.log); hashes match HANDOFF.md (plans.py f6c4767f…); before/after loss reproduced (seed 1: 71,929,400 → 45,985,099 −36.1%; seed 2: 71,666,129 → 36,664,172 −48.9%; same inputs, audit() clean on every run, 90 days, ~5100-5200 calls, slowest ~0.2 s); full df-check stage-1 exit 0 (evidence/20261216T054056Z-all.log) | 2026-12-16T05:47Z |

Verdicts: PENDING (not checked yet), APPROVED (you ran it and saw it pass), BLOCKED (you ran it and it failed; reproduction below).

## Blocked items

| Item | BLOCKED count since last split | Smallest reproduction |
|------|--------------------------------|-----------------------|

## Visual review

(For anything people look at: which screenshot you opened, what you saw, what looks wrong.)

## Notes
- P3 verified 2026-12-16T05:47Z: hashes match HANDOFF.md; before/after numbers reproduced from world_1.py (fresh scratch copies, state.json removed, audit() clean, my own re-runs: seed 1 71,929,400 → 45,985,099, seed 2 71,666,129 → 36,664,172); df-check stage-1 P3 exit 0; full df-check stage-1 exit 0 (all groups); harness run → stage 1 pass, `claimed stage: 1` (s1-verifier-3).
- P2 verified 2026-12-16T04:42Z: `df-check stage-1 P2` exit 0 (AC2/AC3/AC11/AC13/AC14 + §12 examples PASS); harness run `claimed stage: 1` (s1-verifier-2); app.py caaa450b… matches HANDOFF.md. Full df-check stage-1 → exit 0 (all 27 groups) per HANDOFF.md.
- P1 verified 2026-12-16T04:36Z: `df-check stage-1 P1` exit 0 (13 example-exact groups PASS), hashes match HANDOFF.md; no service file touched.

- W1 re-verified 2026-12-16T04:20Z after app.py changed (387efc07…, W2 fix entry): rows refreshed to the new hash; W1 check → exit 0.
- W6 hashes verified at 2026-12-16T03:45Z vs HANDOFF.md entry (state_transfer.py 0a712579…) — match.
- W5 hashes verified at 2026-12-16T03:40Z vs HANDOFF.md entry (plans.py 00dddcb1…, summary.py 866f4246…) — match.
- W3 hashes verified at 2026-12-16T03:18Z vs HANDOFF.md entry (releases.py d544b939…, advisories.py d952ccdd…) — match.
- W4 hashes verified at 2026-12-16T03:18Z vs HANDOFF.md entry (deployments.py 9150e855…, exposures.py 98be6e2a…) — match.
- W2 re-hash at 2026-12-16T03:18Z after the later W2 fix (app.py now stores base_criticality/base_windows + exposures): app.py 387efc07…, tokens.py 3cc13188… — match the current HANDOFF.md entry (W1's app.py 22fd75f2… is stale; superseded by the W2 fix entry).
- W2 re-hand-off at 2026-12-16T04:05Z (corrected §5 body shape): tokens.py fc1fd4a8… — match HANDOFF.md. AC4 APPROVED on Architect's ruling (example block governs, 2026-12-16); AC2/AC11/AC13 already APPROVED.
- Full suite (`harness/bin/df-check stage-1`) → exit 0, 16 groups PASS (jobs/stage-1/evidence/20261216T034257Z-all.log). Harness run for stage 1 (`.venv/bin/python -m harness run --track exposure --repo ... --stage 1 --out .../s1-verifier-1`) → `claimed stage: 1`, exit 0 (log: /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s1-verifier-1/stage-1.log).
- W1 hashes verified at 2026-12-16T02:45Z vs HANDOFF.md entry: app.py 22fd75f2…, Dockerfile c167f8c4…, RUN.md cda0590a…, parts/__init__.py e3b0c442… — all match.
- W2 hashes verified at 2026-12-16T03:00Z vs HANDOFF.md entry: parts/tokens.py 3cc13188…, app.py 66dbdc87… — match.
