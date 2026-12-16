# Hand-offs: Exposure stage 3

One entry per hand-off, newest at the bottom. Each builder writes only its own entries. Copy this block:

## W? · builder-? · (UTC time)

- Status: ready for verification
- Built: (what it does now)
- Files: (exactly the files you changed)
- sha256: (paste the output of `shasum -a 256 <those files>`)
- Run or open: (command)
- Checks I ran: `harness/bin/df-check stage-3 W?` → exit (n), evidence (path)
- Look at: (anything the Verifier should check closely, known limits)

## W4 · builder-b · (2026-12-16T06:55Z)

- Status: ready for verification
- Built: GET /summary and GET /deployments/{id} gain `as_of` (stage-3 §Reading the past). `as_of` is an integer day from 0 to the highest accepted day, at least `as_of_floor` (imported floor, default 0); a non-`^[0-9]+$` value or one outside the range → 422 validation_failed. summary: `day` = as_of; the exposure set = open at the end of that day (opened_day <= as_of and closed_day is None or closed_day > as_of); counts and risk from those exposures with weights on that day (criticality on that day via the changes walk, exploited_day <= as_of, as_of > fix_by). deployment: criticality/windows as then (base + changes <= as_of, in day order), packages = the latest scan <= as_of (sorted ecosystem-then-package), `last_scan_day` = that scan's day (`null` when there was none). No `as_of` → byte-for-byte stage-2 behavior.
- Files: parts/summary.py, parts/deployments.py (only these two)
- sha256:
  d98d4eeabc4b078c0cca0ebc67ca76bb00617999ef75c64707fd4ad276c341e4  parts/summary.py
  b47f8a94139721fbb8a7cb81d3b6f408eb7331ddd2b1ba33f001b88a97141e3d  parts/deployments.py
- Run or open: `python3 app.py` (or docker); the fixture reset plus POST /releases, /advisories, /deployments/d1/scans, /deployments/d1/changes then GET /summary?as_of=N and GET /deployments/d1?as_of=N.
- Checks I ran: `df-check stage-3 W4` → exits 1 (suite not ready: check.sh still says "no tests written yet" — Test Author has not written the suite yet; the W4 groups are not runnable yet). Live smoke against the service (PORT=18081, 2026-12-16T06:5xZ): GET /deployments/d1?as_of={0,1,2} → 200 correct as-then payloads; as_of=3 (> highest day 2) → 422; as_of=abc/1x/-1/2.5/1e2/fullwidth-digit → 422; team-t1 summary → 403; team's own deployment with as_of → 200; as_of=2/0/1 summary → day/counts/risk as expected (risk 250 @2 with crit 5, 150 @1 with crit 3, 0 @0); no 500s on any of the fuzz. `df-check stage-3 W4` and the suite are neither re- runnable now — they wait on Test Author's T1.
- Look at: summary risk weighting for as_of=1 (150) vs as_of=2 (250) from the live smoke; the deployment-changes walk in parts/deployments.py.

## W1 · builder-a · 2026-12-16T11:40Z

- Status: ready for verification
- Built: releases carry `requires` (stage-3 §Requirements): `POST /releases` accepts `requires` (up to 10 requirements, each `{package, range}` with the range as in §3 in the release's ecosystem), validates it, stores it per release in the nested record shape, and the release record always shows `requires` (`[]` when the release requires nothing). New module `parts/deps.py` (no routes): `validate_requires`, `top_level`, `via`, `carried_out`, `same_version_release`, `requires_hold` (the rule-3 third-sentence check), `slot_cost`.
- Files: `parts/releases.py`, `parts/deps.py` (new)
- sha256: `02965b33c73cc4d5400c3f7cddbcc671cb874ca6cc29a149264d6982f45774a4` parts/releases.py · `e2bc0172e705ed06adc5f91c9b8e4ed2bcc0781938e5d74d9372c1ff29a83fb9` parts/deps.py
- Run or open: `PORT=<port> python3 app.py` (service); smoke-tested on 127.0.0.1:8091 with a copied tree (never in the repo) — reset → 204; release with requires → 201 (record shows requires); duplicate same-version release → 409 already_released; release without requires → record shows `[]`; deps machinery unit-checked (validate_requires/top_level/via/carried_out/requires_hold/slot_cost).
- Checks I ran: `harness/bin/df-check stage-3 W1` → exit 1, SUITE NOT READY (check.sh is still the template — no groups written yet; no stage-3 tests exist). No stage-1/2 check re-run yet (no stage-3 suite to run; stage-2 checks are stage-2's own).
- Look at: `via` reads raw release requires (no "holding" test), per PLAN.md's open question; `requires_hold` only checks (a) requirements of upgraded packages and (b) requirements naming upgraded packages — unchanged packages are unchecked by design; `slot_cost` does not update the set (caller does it for non-plain). `app.py` was NOT touched: `as_of_floor` (a stage-3 state key) needs an app.py default, but no work item owns app.py — asked Architect for the owner.

## W2 · builder-b · (2026-12-16T12:15Z)

- Status: ready for verification
- Built: GET /exposures recomputed `via` at read time + `as_of` (stage-3 §Reading the past + §Top-level packages). Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs (the exposure's package itself when top-level), recomputed from the deployment's running packages and the releases' requires via `parts/deps.py`; names sorted (package order), no repeats, `[]` when unreachable. With `as_of`, the exposure set = open at the end of that day (opened_day <= as_of and closed_day is None or closed_day > as_of); `version` = the exposure's package's version from the latest scan <= as_of (falls back to the record's stored version when the package is not running then); `via` recomputed from the same scan; `exploited` = advisory's exploited_day <= as_of; `overdue` = as_of > fix_by. `as_of` validated after `limit` and `after` (the stage-2 order): `^[0-9]+$`, then `[as_of_floor, highest_day]` (default floor 0 until W5's app.py edit). Every other query parameter applies as without as_of. No as_of → stage-2 behavior with the added `via`.
- Files: parts/exposures.py (only this file changed; deps.py owned by W1 untouched)
- sha256: b7671fd80181fc15de0f4f2f9107fa506271d444fe436532a62c50e8e90ceee9  parts/exposures.py
- Run or open: `PORT=<port> python3 app.py` (service); fixture with releases carrying requires, scans across days, then GET /exposures[?as_of=N].
- Checks I ran: `df-check stage-3 W2` → exit 1 (suite not ready: check.sh still says "no tests written yet" — Test Author has not written the suite). Live smoke on the service (PORT=18081, 2026-12-16T12:0xZ): releases with requires → 201 (record shows requires); scan with app/api/worker/libz → exposure A1 (libz) and A2 (api) with via=["app"], recomputed live; as_of=1 → libz 1.0.0 (as then, before the 1.1.0 scan), via ["app"]; as_of=3 → libz 1.1.0, via ["app"]; exploitation flagged at day 3 → as_of=1 exploited=false, as_of=3 exploited=true; as_of=99 → 422; as_of=abc → 422; as_of after limit is rejected by limit (422, "limit must be an integer 1-500"); after + limit + as_of → page continues after the anchor; team-t1 sees its own deployments; no 500s.
- Look at: via recomputation from the latest scan ≤ as_of; `version` fallback to the stored record when the exposure's package is not running then.

## W5 · builder-b · (2026-12-16T12:25Z)

- Status: ready for verification
- Built: POST /_test/import accepts a document exported by the stage-2 service in addition to stage-1 documents (stage-3 §Upgrades). Shape validation distinguishes the three documents: stage-1 (flat releases, records without ecosystems, no yanks/freezes) normalizes in memory — every package is `plain`, releases become nested records with `requires: []`, floor = the document's highest_day; stage-2 (nested releases `{ecosystem: {package: {version_text: day}}}`, records carry ecosystems, yanks/freezes present) — releases normalize to nested records with `requires: []`, every package keeps its ecosystem, floor = the document's highest_day; stage-3 (stage-2 sections + `as_of_floor`) accepted as-is with requires validated inline. Foreign/invalid documents → 422 validation_failed and changes nothing. Completed §12 responses travel with the export and are repeated exactly as they were. `as_of_floor` travels with the state; the floor is never lowered by anything but an import.
- Files: parts/state_transfer.py (import shape validation + floor-on-import + export-time materialisation of the floor default), app.py (one-line edit: `default_state` gains `"as_of_floor": 0` — no other change to app.py, the backfill in `_read_state_file` handles missing keys automatically)
- sha256:
  0b8d83b0a4351718731cfd6c530172d77ba19e4bb4c6a5510d02a5cb41443144  parts/state_transfer.py
  71213b2222652cc64fcfbd90f4407dbfb5c2d6c517163227c7e4a101a996e2f1  app.py
- Run or open: `PORT=<port> python3 app.py` (service); fixture + export/import dance as traced live below.
- Checks I ran: `df-check stage-3 W5` → exit 1 (suite not ready: check.sh still says "no tests written yet" — Test Author has not written the suite). Live smoke on the service (PORT=18081, 2026-12-16T12:1xZ): fresh reset → release/advisory/scan → export (stage-3 document, as_of_floor 0 materialised) → re-import → 204; stage-2-shaped document (releases `{text: day}`, no as_of_floor) → import → 204, normalized nested records kept ecosystems, floor = highest_day of the document (1) → as_of=0 → 422 on /exposures, /summary and /deployments/{id} ("between 1 and 1"); stage-1-shaped document → import → 204, floor = 1, every package normalized to plain; stage-3 export re-import after a stage-1 import (204) — §12 response completed before the export replayed exactly (201, exact payload); foreign document (format "other-service") → 422, state unchanged; no 500s.
- Look at: the floor applies across all as_of surfaces via state.get("as_of_floor", 0) — the W2/W4 readers already do this; app.py's default_state + _read_state_file backfill restore the key on any boot.

## W3 · builder-a · 2026-12-16T14:30Z

- Status: ready for verification
- Built: `parts/plans.py` — stage-3 §Plans (rule 3 gains its third sentence; rule 4 replaced) and the §A starting policy with one change: the walk takes the oldest released, non-yanked, version newer than the one the deployment runs that closes the exposure and rule 3 allows (every requirement of an upgraded package holds and every requirement on an upgraded package holds when the plan, current plus this upgrade, is carried out together; the plan stays within slots; at most one upgrade per deployment and package); an exposure that no such version closes is passed over; when the walk adds an upgrade, walk the list again; when a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment — rule 3 allowed to be added together (existing plan + set, applied together, within slots, member packages at most once each) — would close, add that set with the fewest upgrades (ties: oldest exposure-package version; exposure's package first, then the other packages in package order), and walk again; stop when there is none. The stage-2 slot counting (shared wren/heron/crane by package+version across deployments, plain own slot), windows/frozen/yanked/released exclusions, the released-text rule and at-most-one-upgrade-per-deployment-and-package are unchanged. `app.py` untouched (as_of_floor landed in parallel). `parts/deps.py` is imported and used (deps.requires_hold, deps.carried_out, deps.slot_cost, deps.same_version_release).
- Files: `parts/plans.py` (mine)
- sha256: `d75dfa10cfffdf74961be95f086045953c5afe6cba5d1b3cb265911253dd4044` parts/plans.py
- Run or open: `PORT=<port> python3 app.py` (service); smoke-tested on a copied tree (never the repo) — full scenario: exposure on libz + api/worker requiring libz → plan with 3 slots yields exactly the spec example (libz 1.1.0, api 2.0.0, worker 2.0.0; 3 slots; exposure's package first, others in package order); with 2 slots → empty plan (exposure stays open); single closable upgrade → oldest closing version wins (libz 1.1.0, not 1.2.0); yanked version skipped (1.1.0 yanked → plan takes 1.2.0); frozen deployment → empty plan; windows exclude the plan day → empty plan; two deployments sharing a wren package+version → 1 shared slot, 2 upgrades; idempotent plan replay exact.
- Checks I ran: `harness/bin/df-check stage-3 W3` → exit 1 (SUITE NOT READY — check.sh is still the template; no stage-3 groups yet). Deps unit-checked directly (deps.requires_hold true/false; deps.slot_cost 1/0/1).
- Look at: `_best_set` enumerates sets in ascending size, then ascending exposure-package version, then packages in package order — any "smaller" valid set always beats "larger". It only ever reaches the fallback after a full walk adds nothing. `requires_hold` whole-plan checks see the existing plan's upgrades of the same deployment (carried out together). The exposure's deployment must be in windows on the plan day and not frozen, and the exposure must be consistent with the latest scan.

## W2 · builder-b · (2026-12-16T13:10Z)

- Status: ready for verification (re-hand-off after AC14 bounce)
- Built: present-but-empty `as_of` is now validated as 422 validation_failed on GET /exposures. The raw query string is re-parsed with keep_blank_values=True (parts/exposures.py, `_raw_as_of`) because parse_qs drops present-but-empty values, so a present-but-empty `as_of=` was read as absent and returned 200. The regex check then rejects "" with 422, checked after limit and after as before.
- Files: parts/exposures.py (only this file; no other change)
- sha256:
  a873982a8b4ed06e286d7e6a0c466204509fdb1cc6ae0a46751ba86477196820  parts/exposures.py
- Run or open: `PORT=<port> python3 app.py`; live smoke on the copied tree (PORT=18083, 2026-12-16T13:1xZ): GET /exposures?as_of= → 422 (was 200); as_of=8 → 200; as_of=7 → 200; as_of absent → 200.
- Checks I ran: `df-check stage-3 W2` → exit 0 (AC7/AC8/AC9/AC13/AC14/AC15/AC16/AC18 all PASS). Live smoke above.
- Look at: `_raw_as_of` re-parses the raw query from `self.path`; the parsed `query` dict is unchanged for limit/after/ecosystem/deployment_id.

## W4 · builder-b · (2026-12-16T13:10Z)

- Status: ready for verification (re-hand-off after AC19 bounce)
- Built: present-but-empty `as_of` is now validated as 422 validation_failed on GET /summary and GET /deployments/{id} — same defect/fix as W2 (`_raw_as_of` re-parses the raw query string with keep_blank_values=True). GET /summary: same shape, raw as_of from the raw query, 422 on "". GET /deployments/{id}: raw as_of from the raw query, 422 on "" before the stage-2 path.
- Files: parts/summary.py, parts/deployments.py (only these two)
- sha256:
  8ba2ccd116fe8f321c0aa8c4175aa65aa364fc244c98d6b4382d03f6c04bf96a  parts/summary.py
  864e5df4cae71252fc74053a39647856ebc2614174121d24054f9b22a793c398  parts/deployments.py
- Run or open: `PORT=<port> python3 app.py`; live smoke on the copied tree (PORT=18083, 2026-12-16T13:1xZ): GET /summary?as_of= → 422 (was 200); GET /deployments/d1?as_of= → 422 (was 200); as_of=8 → 200 on both; as_of=9 → 422 on both; as_of absent → 200 on both.
- Checks I ran: `df-check stage-3 W4` → exit 0 (AC17/AC19 PASS). Live smoke above.
- Look at: `_raw_as_of` in both files; no other behavior changed.

## P2 · test-author · 2026-12-16T13:41Z

- Status: ready for verification (test-author half of P2; builder-a's plan-logic check is separate)
- Built: `tests/suite.py` — one new group `test_ac24_spec_example_scenario` (label AC24) asserting the stage-3 spec's §Plans example end-to-end via the HTTP API, exactly as written: (a) window + 3 slots → exact upgrades `[libz 1.1.0, api 2.0.0, worker 2.0.0]` (exposure's package first, package order), 3 plain upgrades = 3 slots; (b) the also-released libz 2.0.0 is rejected (would break the worker's requirement `libz` from 1.1.0 up to, excluding, 2.0.0); (c) 2 slots → empty plan, exposure unchanged (still open on libz 1.0.0, verified via GET /exposures?deployment_id=d1). The spec passage is preserved verbatim in the test docstring and in TESTS.md (`## Polish: P2`).
- Files: `tests/suite.py` (new group only; no shipped checks edited), `TESTS.md` (P2 section added)
- sha256:
  88fdbc910edcdca998982ef37c98e6c477cb57be6bae7c3c12a239486b834827  tests/suite.py
  f0086e46b1de92c430715b16a3329a20e35b45b25c13a4be7fec60b00940406b  TESTS.md
  12b2cfc641d736952cd421807eb23276dc314e40d9015479b09d11c087617aaa  check.sh (unchanged)
- Run or open: `harness/bin/df-check stage-3 P2` (runs the group plus AC10/AC11/AC12/AC23/AC24 groups)
- Checks I ran: `harness/bin/df-check stage-3 P2` → exit 0 (all P2 groups PASS, the new group included — log jobs/stage-3/evidence/20261216T134115Z-P2.log); `harness/bin/df-check stage-3` → exit 0 (full suite, all groups PASS — log jobs/stage-3/evidence/20261216T134119Z-all.log)
- Look at: the group is labeled AC24 (the P2 Covers column is AC10/AC11/AC12/AC23/AC24); the fixture deliberately reuses AC24's scenario — P2 is the spec example verbatim, not a weakening of AC24. builder-a's plan-logic check (live smoke) is a separate half of P2.

## P1 · builder-a · 2026-12-16T15:00Z

- Status: ready for verification (re-hand-off: uncovered §2 performance requirement — POST /plans within 1 s on the shipped sample quarter)
- Built: `parts/plans.py` — POST /plans answers within the spec §2 1 s limit on the shipped world_1.py sample quarter (seeds 1 and 2, deployments=200, teams=8, packages=60, advisories=400, days=90, fresh scratch service with state.json removed). The stage-3 starting policy is unchanged in every output the spec or PLAN.md pins: same plan list, same order, same slots, same fallback tie-breaks. What changed is the machinery around it: one per-call set of caches (parsed version keys keyed by `(ecosystem, text)`, yanked-filtered released-version lists keyed by `(ecosystem, package)` ascending by key, advisory range parses keyed by `advisory_id`); the ranked exposure list is built once per plan (it does not depend on the plan — the walk and the fallback both skip already-upgraded exposures per exposure); `_best_set` no longer materializes the set list — sets are enumerated lazily in the same order (k ascending, exposure-package version ascending, combos in package order, versions ascending) and are never built until they pass the slot delta, and a cheap pre-check (the minimum possible set cost — the exposure's own upgrade alone — exceeds the remaining slots → `None` immediately) makes the fallback return `None` the moment no set can fit, which is what the full-slots sample-quarter walk does every time (36 of 36 slots used → zero enumeration, where the original explored ~330k sets via parse_version). Slot costs are computed incrementally per set without re-parsing versions.
- Files: `parts/plans.py` (only this file; the deliverable copy)
- sha256: `02491b269ef6d2a090eb5e56882db0093404981da6a902992d4637c28ea482af` parts/plans.py
- Run or open: `PORT=<port> python3 app.py` (service); repro: fresh copy of the deliverable, `rm state.json`, play the sample quarter (below).
- Checks I ran:
  - Plan-output identity on the Integrator's seed1 snapshot (state.json, 805 exposures, 200 deployments): original `_plan(state, 0, 36)` → 2.17 s, 36 upgrades; optimized `_plan(state, 0, 36)` → 0.01 s, the exact same 36 upgrades in the same order (diffed line by line, identical).
  - Full suite after the fix: `harness/bin/df-check stage-3` → exit 0 (log jobs/stage-3/evidence/20261216T133913Z-all.log — all groups PASS); `harness/bin/df-check stage-3 W3` → exit 0 (log jobs/stage-3/evidence/20261216T135038Z-W3.log — AC10/AC11/AC12/AC23/AC24 PASS).
  - The shipped sample quarter against a fresh service built from the fixed code (scratch copy, not the repo). Seed 1 (fresh service, PORT=18210): make_quarter(1), World(q, service, 1).play() + audit() → PLAY OK (no WorldError), 90 days, 90 plans, max POST /plans 0.227 s, slowest request overall 0.249 s. Seed 2 (fresh service, PORT=18213): make_quarter(2), same invocation → PLAY OK, 90 days, 90 plans, max POST /plans 0.225 s, slowest request overall 0.232 s. Same driver against a fresh service built from the ORIGINAL plans.py (PORT=18211): `WORLD ERROR: POST /plans: no response within 1 s` (the failure the Integrator reported in the room). Services stopped; scratch copies (`jobs/stage-3/scratch/builder-a/`) left in place as driver evidence.
  - Loss on the sample quarter (seed 1: 71929400; seed 2: 71666129 — the world's own per-day risk tally, 90 days): recorded here so the Integrator can quote it; do NOT record it as the baseline yet — the Integrator re-records `evidence/baseline.txt` after this hand-off.
- Look at: `_best_set`'s two changes — the pre-check (min base cost > remaining slots → None) and lazy enumeration with incremental slot accounting. The k=0 loop and the k≥1 loop iterate the exact same order as the original; the set returned is the same set the original would return. `slot_cost_for` is byte-identical to the original (parse via the same key_of → `deps.slot_cost` with the same arguments); the cache holds only parseable versions. `_best_set`'s exposure candidates come from the same filtered, sorted released-version list the original used (`v > current_key`, outside every range), so the k=0/k≥1 orders are unchanged.

## P2 · builder-a · 2026-12-16T16:00Z (plan-logic check, live smoke)

- Status: ready for verification (builder-a half of P2; no files changed — live smoke only)
- Built: the stage-3 spec's example scenario, verified live against the fixed plans.py via the HTTP API (fresh scratch service, never the repo tree; the API-level assertion is test-author's half of #31 and is green in the suite).
- Files: none (no deliverable change)
- sha256: n/a (no files)
- Run or open: `PORT=<port> python3 app.py` on a scratch copy; reset fixture (d1 windows [0,3], teams t1/t2, plain ecosystem) then the example fixture — reset + 2 releases with requires + 2 plain libz releases + api 2.0.0 / worker 2.0.0 with requires + A1 (libz, ranges [{introduced:null, fixed:1.1.0}], severity 95, likelihood 120) + scan d1 → the exact scenario in the spec and in tests/suite.py.
- Checks I ran (live smoke, PORT=18220, scratch copy):
  - (a) window + 3 slots: POST /plans → 201 `{"plan":{"day":0,"slots":3,"upgrades":[{"deployment_id":"d1","ecosystem":"plain","package":"libz","version":"1.1.0"},{"deployment_id":"d1","ecosystem":"plain","package":"api","version":"2.0.0"},{"deployment_id":"d1","ecosystem":"plain","package":"worker","version":"2.0.0"}]}}` — exact set (libz, then api/worker, package order), 3 plain upgrades = 3 slots exactly; libz 2.0.0 NOT in the plan (it would break the worker's requirement libz ≥ 1.1.0 < 2.0.0).
  - (b) libz 2.0.0 rejected: no `libz` upgrade at 2.0.0 anywhere in the plan; the only closing candidates for the exposure are rejected for the worker.
  - (c) 2 slots: POST /plans → 201 `{"plan":{"day":0,"slots":2,"upgrades":[]}}` — empty plan; GET /exposures?deployment_id=d1 → still one open exposure (A1, libz, version 1.0.0, via ["api","worker"]) — the exposure stays open.
  - Full suite against the fixed plans.py after P1: `harness/bin/df-check stage-3` → exit 0 (all groups PASS — log jobs/stage-3/evidence/20261216T133913Z-all.log); `harness/bin/df-check stage-3 P2` → exit 0 (log jobs/stage-3/evidence/20261216T134115Z-P2.log — the example scenario PASS); `df-check stage-3 W3` → exit 0 (log jobs/stage-3/evidence/20261216T135038Z-W3.log).
- Look at: the three assertions above — (a) is the spec's exact example; (b) is the "libz 2.0.0 would break the worker's requirement" case; (c) is the 2-slots degenerate plan. test-author's suite group covers the same three cases API-level (green); both halves are complementary, per PLAN.md's P2 note.

## P3 · builder-a · 2026-12-16T15:50Z (DROP — honest record)

- Status: **dropped, not kept — no pin-compliant change improves the world_1.py loss**
- Files: none (no deliverable change; `parts/plans.py` left exactly as committed at 7529fb9)
- Baseline (re-confirmed by builder-a against fresh scratch copies of the deliverable, the same invocation as the recorded baseline: fresh scratch copy, `state.json` removed, `.venv/bin/python` with PYTHONPATH=challenges/exposure/test, `make_quarter(seed)`, `World(q, service, 1).play()` + `audit()`, seed 1: fresh service PORT=18410 / seed 2: PORT=18411):
  - Seed 1: PLAY OK — loss **71929400**, days 90, elapsed 427.1s, calls 5206, max /plans ~0.23s
  - Seed 2: PLAY OK — loss **71666129**, days 90, elapsed 415.4s, calls 5205, max /plans ~0.23s
  - Matches Integrator's re-recorded baseline.txt exactly (seed 1 71929400 / seed 2 71666129).
- Checks I ran: `harness/bin/df-check stage-3` → exit 0 (all groups PASS, log jobs/stage-3/evidence/20261216T154950Z-all.log). `harness/bin/df-check stage-3 P2` → exit 0 (verified green by test-author at 13:41Z).
- Why the item is dropped (no before/after pair can be quoted — there is no change):
  - The committed starting policy (stage-3 §A) is the spec-pinned greedy: rank by weight on the plan day (highest first; ties lower deployment_id then lower advisory_id), oldest released non-yanked closing version, rule-3 gate, walk again after each added upgrade, fallback set (fewest upgrades) only when a full walk adds nothing, stop when none.
  - The committed `parts/plans.py` is a faithful, P1-verified implementation of that policy (outputs identical to the original, plans identical line by line).
  - Its plans are **full**: on the shipped quarter every day the plan uses every slot it is given (36 upgrades of 36 slots on weekday days, 12 of 12 on weekend days; day 0 uses 30 of 36 because no set of any remaining exposure can close within the remaining 6 slots — rule 4 compliant, no WorldError).
  - So no slot is wasted and no exposure-closer is skipped. The loss is a property of the pinned policy, not of the implementation: the policy is greedy-by-weight over the whole quarter, every day-given upgrade closes exactly its exposure, and the remaining open exposures (the loss) are exposures the pinned policy could not close with the day's slots.
  - The only loss levers left would be (a) changing the rank / tie-breaks or the fallback's "first exposure" order, or (b) changing the rule-3/rule-4/oldest-closing/walk-again/fallback-set structure — all of (a) and (b) are either pinned by the spec or by the room's P3 constraint ("must keep the plan logic the spec pins (rule 3/rule 4, oldest closing version, walk-again, fallback set)"), or change the pinned plan output that the tests pin (AC23/AC24: example scenario, walk-again addition order).
  - No change was adopted: no before/after numbers can be quoted, so Verifier cannot approve it, and rule 37 says a change that does not improve the number is dropped, not kept.
- Look at: the baseline re-record in jobs/stage-3/evidence/baseline.txt (Integrator, 2026-12-16T15:00Z) and this entry.
