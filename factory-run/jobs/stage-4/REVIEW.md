# Review: Exposure stage 4

Owner: Verifier, the only quality gate. One row per acceptance criterion; update the row on every verdict.

| AC | Verdict | Item | Evidence (command → exit code, screenshot or log path) | Time |
|----|---------|------|---------------------------------------------------------|------|
| AC1 | APPROVED | | df-check stage-4 -> exit 0 (evidence jobs/stage-4/evidence/20261216T194505Z-all.log; every AC group passes); harness run (s4-verifier-5, exit 0): stages 1-4 pass, highest contiguous stage 4, 'claimed stage: 4 on the shipped checks' — no out-of-scope failures | 2026-12-16T19:32Z |
| AC2 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC3 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC4 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC5 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC6 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC7 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC8 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC9 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC10 | APPROVED | W1 | df-check stage-4 W1 -> exit 0 (all AC2-AC10 pass); hashes match re-hand-off (app.py 89af23d1..., parts/advisories.py 85b2b0...); harness run s4-verifier-3 stage-4: the AC13/AC15/AC21 gap is closed; evidence jobs/stage-4/evidence/20261216T185458Z-W1.log | 2026-12-16T19:10Z |
| AC11 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC12 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC13 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC14 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC15 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC16 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC18 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC20 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC21 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC27 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC28 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC29 | APPROVED | W2 | df-check stage-4 W2 -> exit 0 (all W2 groups pass); hashes match re-hand-off (exposures_core.py 27609127..., exposures.py 80da6f60..., summary.py 25d95c79...); evidence jobs/stage-4/evidence/20261216T192710Z-W2.log | 2026-12-16T19:27Z |
| AC22 | APPROVED | W4 | df-check stage-4 W4 -> exit 0 (AC22-AC26 pass); acceptances.py hash 09242ae7... matches hand-off; route registered in app.py (W1 re-hand-off); evidence jobs/stage-4/evidence/20261216T190503Z-W4.log | 2026-12-16T19:11Z |
| AC23 | APPROVED | W4 | df-check stage-4 W4 -> exit 0 (AC22-AC26 pass); acceptances.py hash 09242ae7... matches hand-off; route registered in app.py (W1 re-hand-off); evidence jobs/stage-4/evidence/20261216T190503Z-W4.log | 2026-12-16T19:11Z |
| AC24 | APPROVED | W4 | df-check stage-4 W4 -> exit 0 (AC22-AC26 pass); acceptances.py hash 09242ae7... matches hand-off; route registered in app.py (W1 re-hand-off); evidence jobs/stage-4/evidence/20261216T190503Z-W4.log | 2026-12-16T19:11Z |
| AC25 | APPROVED | W4 | df-check stage-4 W4 -> exit 0 (AC22-AC26 pass); acceptances.py hash 09242ae7... matches hand-off; route registered in app.py (W1 re-hand-off); evidence jobs/stage-4/evidence/20261216T190503Z-W4.log | 2026-12-16T19:11Z |
| AC26 | APPROVED | W4 | df-check stage-4 W4 -> exit 0 (AC22-AC26 pass); acceptances.py hash 09242ae7... matches hand-off; route registered in app.py (W1 re-hand-off); evidence jobs/stage-4/evidence/20261216T190503Z-W4.log | 2026-12-16T19:11Z |
| AC17 | APPROVED | W3 | df-check stage-4 W3 -> exit 0 (AC17, AC19, AC31 pass); hash matches the W3 fix re-hand-off (parts/deployments.py 9d88031eae344df7adedfee25dc2c7bcb056f395a7b1911a833399311a297997); evidence jobs/stage-4/evidence/20261216T195331Z-W3.log; full suite exit 0 (jobs/stage-4/evidence/20261216T195335Z-all.log); harness s4-verifier-6 green (stages 1-4, claimed stage: 4) | 2026-12-16T19:54Z |
| AC19 | APPROVED | W3 | df-check stage-4 W3 -> exit 0 (AC17, AC19, AC31 pass); hash matches the W3 fix re-hand-off (parts/deployments.py 9d88031eae344df7adedfee25dc2c7bcb056f395a7b1911a833399311a297997); evidence jobs/stage-4/evidence/20261216T195331Z-W3.log; full suite exit 0 (jobs/stage-4/evidence/20261216T195335Z-all.log); harness s4-verifier-6 green (stages 1-4, claimed stage: 4) | 2026-12-16T19:54Z |
| AC30 | APPROVED | W5 | df-check stage-4 W5 -> exit 0 (AC30 passes); hash matches hand-off (parts/plans.py 50a13d3c147a685c62412942d64ff2029b445ffe5a2f3b499a7e3bd3ae6522d8); evidence jobs/stage-4/evidence/20261216T193210Z-W5.log | 2026-12-16T19:32Z |
| AC33 | APPROVED | W5 | df-check stage-4 W5 -> exit 0 (AC33 passes); hash matches hand-off (parts/plans.py 50a13d3c...); evidence jobs/stage-4/evidence/20261216T193210Z-W5.log | 2026-12-16T19:32Z |
| AC31 | APPROVED | W3 | df-check stage-4 W3 -> exit 0 (AC17, AC19, AC31 pass); hash matches the W3 fix re-hand-off (parts/deployments.py 9d88031eae344df7adedfee25dc2c7bcb056f395a7b1911a833399311a297997); evidence jobs/stage-4/evidence/20261216T195331Z-W3.log; full suite exit 0 (jobs/stage-4/evidence/20261216T195335Z-all.log); harness s4-verifier-6 green (stages 1-4, claimed stage: 4) | 2026-12-16T19:54Z |
| AC32 | APPROVED | W6 | harness run (s4-verifier-5, exit 0): stages 1-4 pass, highest contiguous stage 4, 'claimed stage: 4 on the shipped checks'; df-check stage-4 W6 -> exit 0 (evidence jobs/stage-4/evidence/20261216T194501Z-W6.log); hash matches re-hand-off and the commit (parts/state_transfer.py 1bcdb139683c8377d6644493dda037ef705df8842b6d4eba5f8089725735ea31, 60d2631); full suite exit 0 (evidence jobs/stage-4/evidence/20261216T194505Z-all.log) | 2026-12-16T19:46Z |

Verdicts: PENDING (not checked yet), APPROVED (you ran it and saw it pass), BLOCKED (you ran it and it failed; reproduction below).

## Blocked items

| Item | BLOCKED count since last split | Smallest reproduction |
|------|--------------------------------|-----------------------|

## Visual review

(For anything people look at: which screenshot you opened, what you saw, what looks wrong.)

## Caveats (W6, carried forward)

- All W items are built and verified: W1/W3 committed (79a5939, 79a8e1b); W2 committed (1614d2c); W4 committed (5308df5); W5 handed off and verified (plans.py 50a13d3c, AC30/AC33); W6 verified (state_transfer.py 1bcdb139, not yet committed). Harness run s4-verifier-4 green: stages 1-4 pass, claimed stage: 4. Nothing left in flight except W6's commit and the integration queue.
- Import re-sequences seqs deterministically (scans, advisories, changes, acceptances, starting at 1) — documented in PLAN.md; a stage-4 roundtrip therefore changes seqs but preserves semantic state (records, amendment history, acceptances order, floor). Expected.
