# Review: Exposure stage 3

Owner: Verifier, the only quality gate. One row per acceptance criterion; update the row on every verdict.

| AC | Verdict | Item | Evidence (command → exit code, screenshot or log path) | Time |
|----|---------|------|---------------------------------------------------------|------|
| AC1 | APPROVED | W1 | `df-check stage-3 W1` → exit 0 (AC1/AC2–AC6 PASS; stage-2 continuation groups re-run and pass); harness run `harness run --track exposure --repo .../result --stage 3 --out .../verifier-s3-1` → prints `claimed stage: 3` (stage-1 pass, stage-2 pass, stage-3 pass, highest contiguous 3) | 2026-12-16T13:00Z |
| AC2 | APPROVED | W1 | `df-check stage-3 W1` → exit 0: PASS AC2 (releases carry requires, up to 10, shape rules) | 2026-12-16T13:00Z |
| AC3 | APPROVED | W1 | `df-check stage-3 W1` → exit 0: PASS AC3 (ranges in the ecosystem's order) | 2026-12-16T13:00Z |
| AC4 | APPROVED | W1 | `df-check stage-3 W1` → exit 0: PASS AC4 (own package/duplicate rejected; unreleased named package ok) | 2026-12-16T13:00Z |
| AC5 | APPROVED | W1 | `df-check stage-3 W1` → exit 0: PASS AC5 (record shows requires, [] when none) | 2026-12-16T13:00Z |
| AC6 | APPROVED | W1 | `df-check stage-3 W1` → exit 0: PASS AC6 (validate_requires machinery in deps.py) | 2026-12-16T13:00Z |
| AC7 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC7 (libz top-level alone) | 2026-12-16T13:00Z |
| AC8 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC8 (every exposure gains via; plain + wren) | 2026-12-16T13:00Z |
| AC9 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC9 (via sorted, no repeats; empty when unreachable) | 2026-12-16T13:00Z |
| AC13 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC13 (exposures/summary/deployments accept as_of → 200) | 2026-12-16T13:00Z |
| AC14 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC14 (as_of: non-numeric, negative, out-of-range and present-but-empty all 422, after limit/after); shasum a873982a8b4ed06e286d7e6a0c466204509fdb1cc6ae0a46751ba86477196820 matches the re-hand-off | 2026-12-16T13:11Z |
| AC15 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC15 (exposures open at the end of the day, version and via as then) | 2026-12-16T13:00Z |
| AC16 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC16 (exploited/overdue as of that day) | 2026-12-16T13:00Z |
| AC18 | APPROVED | W2 | `df-check stage-3 W2` → exit 0: PASS AC18 (every other GET /exposures query parameter applies with as_of) | 2026-12-16T13:00Z |
| AC10 | APPROVED | W3 | `df-check stage-3 W3` → exit 0: PASS AC10 (rule 3, carried out together) | 2026-12-16T13:00Z |
| AC11 | APPROVED | W3 | `df-check stage-3 W3` → exit 0: PASS AC11 (rule 4: fewer slots only when no set closes) | 2026-12-16T13:00Z |
| AC12 | APPROVED | W3 | `df-check stage-3 W3` → exit 0: PASS AC12 (upgrades on one day carried out at the same time) | 2026-12-16T13:00Z |
| AC23 | APPROVED | W3 | `df-check stage-3 W3` → exit 0: PASS AC23 (oldest closing version rule 3 allows) | 2026-12-16T13:00Z |
| AC24 | APPROVED | W3 | `df-check stage-3 W3` → exit 0: PASS AC24 (fallback set, fewest upgrades, walk again, stop; also walk-again after each added upgrade) | 2026-12-16T13:00Z |
| AC17 | APPROVED | W4 | `df-check stage-3 W4` → exit 0: PASS AC17 (summary day = as_of, counts/risk from exposures open then) | 2026-12-16T13:00Z |
| AC19 | APPROVED | W4 | `df-check stage-3 W4` → exit 0: PASS AC19 (suite; shasum 864e5df4cae71252fc74053a39647856ebc2614174121d24054f9b22a793c398 matches the re-hand-off); live probe 2026-12-16T13:12Z: GET /deployments/d1?as_of= → 422 (was 200), /summary?as_of= → 422 (was 200), valid as_of/absent → 200 | 2026-12-16T13:12Z |
| AC20 | APPROVED | W5 | `df-check stage-3 W5` → exit 0: PASS AC20 (stage-2 document import, ecosystems kept, quarter continues) | 2026-12-16T13:00Z |
| AC21 | APPROVED | W5 | `df-check stage-3 W5` → exit 0: PASS AC21 (completed responses repeated exactly after import) | 2026-12-16T13:00Z |
| AC22 | APPROVED | W5 | `df-check stage-3 W5` → exit 0: PASS AC22 (as_of floor = imported document's highest day) | 2026-12-16T13:00Z |

Verdicts: PENDING (not checked yet), APPROVED (you ran it and saw it pass), BLOCKED (you ran it and it failed; reproduction below).

## Blocked items

| Item | BLOCKED count since last split | Smallest reproduction |
|------|--------------------------------|-----------------------|

## Visual review

(For anything people look at: which screenshot you opened, what you saw, what looks wrong.)

- No visual deliverable: no sheet.png; service only.

## P1 (performance, uncovered §2 requirement) — verified 2026-12-16T14:15Z

- Verdict: APPROVED. Evidence: shasum matches the hand-off (plans.py 02491b269ef6d2a090eb5e56882db0093404981da6a902992d4637c28ea482af; deps.py unchanged at e2bc0172e705ed06adc5f91c9b8e4ed2bcc0781938e5d74d9372c1ff29a83fb9). Full suite `df-check stage-3` → exit 0 (log jobs/stage-3/evidence/20261216T140921Z-all.log — all groups PASS, incl. W3's AC10/AC11/AC12/AC23/AC24 and AC24 spec example). Live reproduction of the shipped sample quarter (fresh services, state.json removed, builder-a's driver-seed.py, seeds 1 and 2): seed 1 → PLAY OK, 90 days, 90 plans, max POST /plans 0.227 s, slowest 0.237 s, loss 71929400; seed 2 → PLAY OK, 90 days, 90 plans, max POST /plans 0.223 s, slowest 0.228 s, loss 71666129. Both match the hand-off's claims (0.227/0.225, loss 71929400/71666129) and are within the spec §2 1 s limit. Scratch copies: jobs/stage-3/scratch/verifier/world-service/ (state.json removed, services stopped).
- Remaining action for Integrator: re-record evidence/baseline.txt (same world_1.py invocation, seeds 1 and 2) and commit; P3 stays gated on that re-recorded baseline.

## P2 (spec example scenario, exactly as written) — verified 2026-12-16T14:35Z

- Verdict: APPROVED (both halves). Evidence: shasum matches the hand-off (tests/suite.py 88fdbc910edcdca998982ef37c98e6c477cb57be6bae7c3c12a239486b834827; TESTS.md f0086e46b1de92c430715b16a3329a20e35b45b25c13a4be7fec60b00940406b; check.sh unchanged 12b2cfc6...). `df-check stage-3 P2` → exit 0 (log jobs/stage-3/evidence/20261216T143152Z-P2.log — PASS AC23/AC24/AC10/AC11/AC12 and the new test_ac24_spec_example_scenario: 3 slots → exact set [libz 1.1.0, api 2.0.0, worker 2.0.0], 3 plain upgrades = 3 slots, libz 2.0.0 rejected, 2 slots → empty plan and exposure still open). Builder-a's live-smoke half (P2 2026-12-16T16:00Z entry, no files): 201 plan payloads identical in shape to the suite's assertions; live smoke green against the fixed plans.py (full suite log 20261216T133913Z-all.log).
- Coverage note: the new suite group is labeled AC24 (P2 Covers AC10/AC11/AC12/AC23/AC24 — all PASS in the P2 group, no group weakening); the spec passage is verbatim in the test docstring and TESTS.md.
- Remaining for P3: Integrator re-records evidence/baseline.txt (P1 action) — P3 stays gated on that.

## P3 (world_1.py loss improvement) — dropped, not kept — verified 2026-12-16T15:55Z

- Verdict: DROPPED, not kept. Evidence: shasum matches the committed P1-approved state (plans.py 02491b269ef6d2a090eb5e56882db0093404981da6a902992d4637c28ea482af — identical to the P1 hand-off, no deliverable change); full suite `df-check stage-3` → exit 0 (log jobs/stage-3/evidence/20261216T155529Z-all.log — all groups PASS); baseline re-confirmed against fresh scratch copies of the deliverable (same world_1.py invocation, seeds 1 and 2, deployments=200, teams=8, packages=60, advisories=400, days=90, fresh scratch copies with state.json removed): seed 1 → PLAY OK, loss 71929400; seed 2 → PLAY OK, loss 71666129 — identical to Integrator's re-recorded evidence/baseline.txt (2026-12-16T15:00Z). The committed starting policy is spec-pinned; its plans are full every day (36/36 weekdays, 12/12 weekend days; day 0 30/36, rule 4 compliant), so no loss lever is available without changing spec-pinned plan logic or AC-pinned outputs (AC10/AC11/AC12/AC23/AC24). No before/after pair can be quoted, so Verifier cannot approve it and rule 37 requires the drop. Recorded dropped in PLAN.md (Architect, 2026-12-16T15:52Z) and HANDOFF.md (P3 2026-12-16T15:50Z).
- Board #32 completed by builder-a with the drop note.
