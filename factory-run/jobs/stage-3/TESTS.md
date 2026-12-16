# Tests: Exposure stage 3

Owner: Test Author. Tests come from SPEC.md and PLAN.md interfaces, never from reading the builders' code.

Run everything: `harness/bin/df-check stage-3` (runs `jobs/stage-3/check.sh`; exit 0 only if every group passes)
Run one item: `harness/bin/df-check stage-3 W1` (only the groups of the ACs in W1's Covers column — `T1` covers every AC)

`check.sh` copies the deliverable into a temp dir (off the deliverable folder), starts the
service there with its own process group and `df-offline` when present, then
`tests/suite.py --app <tempdir> --port <port> --only <ACs>` runs each group once and prints
one PASS/FAIL/SKIP/MANUAL line per group. A missing deliverable, an unreachable service, or
a failing Must group makes the suite exit non-zero.

## Continuation (stage-1 and stage-2 requirements, re-checked — AC1)

Every stage-1/stage-2 group is re-run on this stage's service (grouped under `AC1`): health,
reset, auth, tokens, releases, advisories, scans, exposures, plans, summary, idempotency,
stale_time, validation, export/import (foreign doc → 422), concurrency, restart persistence,
ecosystem-on-releases/advisories, unknown ecosystem → 422, ecosystem-scoped package
identity, record shapes (release/advisory/deployment/exposure/plan upgrade — the release
shape gains `requires: []` per this stage), ecosystem-then-package ordering, exposures
ecosystem filter, unknown (ecosystem, package, version) scan → 409, the four ecosystems'
version texts and order, same-version semantics, records-as-written, number definition,
shared/plain slots, slots counted not upgrades, yanks (example, errors, idempotency,
exclusion), freezes (example, validation, auth, frozen exclusion), stage-1/stage-2 document
import, dashboard, starting policy. Nothing those ACs required is weakened; a change to any of
those is a stage-1/2 requirement being violated in this stage.

## Stage-3 groups

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC6` | AC6 | the shared requires machinery: `deps.validate_requires` — valid lists (0..10), own package, duplicates, bad package names, bad shapes, inverted ranges, ranges in another ecosystem, >10 | helper import of `parts/deps.py` (interface from PLAN.md) |
| `AC2` | AC2 | a release may carry `requires`: up to 10, shape rules (each entry `{package, range}`, exactly two keys) | 201 + record shape |
| `AC3` | AC3 | ranges are in the release's ecosystem and compare in its order (wren pre-release order) | 201 / 422 |
| `AC4` | AC4 | a requirement names a package other than the release's own, at most once per release; the named package need not have a release yet | 201 / 422 |
| `AC5` | AC5 | the release record always shows `requires`, `[]` when there is none; replay identical | record shape on POST |
| `AC7` | AC7 | a package a deployment runs is top-level when no other package the deployment runs requires it (also: the package itself when it is top-level) | exposures `via` |
| `AC8` | AC8 | every exposure gains `via` (plain and wren) | exposures body |
| `AC9` | AC9 | `via` is in package order, no repeats, `[]` when no top-level package reaches it (cycle case) | exposures body |
| `AC13` | AC13 | `GET /exposures`, `GET /summary`, `GET /deployments/{id}` accept `as_of` (200) | 200 |
| `AC14` | AC14 | anything else for `as_of` is `422`: non-numeric, negative, out of range; checked after `limit` and `after` | 422 |
| `AC15` | AC15 | with `as_of`, exposures open at the end of that day carry the `version` and `via` they had then | exposures as_of |
| `AC16` | AC16 | `exploited` = the advisory's `exploited_day` ≤ as_of; `overdue` = as_of > fix_by | exposures as_of |
| `AC17` | AC17 | summary `day` = as_of; counts and risk from exposures open at the end of that day (weights per §11) | summary as_of |
| `AC18` | AC18 | every other `GET /exposures` query parameter (`deployment_id`, `limit`, `after`, `ecosystem`) applies with `as_of` | exposures as_of |
| `AC19` | AC19 | `GET /deployments/{id}` — criticality/windows as then, latest scan ≤ as_of, that scan's `day` as `last_scan_day` | deployment as_of |
| `AC20` | AC20 | `POST /_test/import` also accepts a stage-2 document: releases require nothing, packages keep their ecosystem, the quarter continues from the export | real stage-2 service → export → import |
| `AC21` | AC21 | a response completed before the export is repeated exactly as it was (raw body and status) | real stage-2 service → export → import |
| `AC22` | AC22 | after a stage-2 document import, `as_of` is at least the highest `day` the document records (1→422, at the floor→200) | real stage-2 service → export → import |
| `AC23` | AC23 | starting policy: an upgrade is added only when rule 3 allows it; the version is the oldest closing version rule 3 allows | plan 201, exact upgrades |
| `AC24` | AC24 | fallback set (fewest upgrades, set order: exposure's package first, then package order); walk again after each added upgrade; stop when there is none | plan 201, exact upgrades |
| `AC10` | AC10 | rule 3: a deployment's upgrades in a plan are carried out together (libz alone forbidden by the clients' requirements) | spec example |
| `AC11` | AC11 | rule 4: fewer than `slots` slots only when no set of one deployment would close an open exposure | spec example, slots=2 |
| `AC12` | AC12 | a deployment's upgrades on one day are carried out at the same time | plan, exact upgrades |

## Polish: P2 — the stage-3 spec's §Plans example, exactly as written

The spec's own example (verbatim, stage-3 §Plans):

> For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. Both clients
> require `libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. The released
> `api 2.0.0` requires `libz` at `1.1.0` or newer. The released `worker 2.0.0` requires
> `libz` from `1.1.0` up to, but excluding, `2.0.0`. When the deployment has a window and
> three slots are available, moving both clients to `2.0.0` and `libz` to `1.1.0` together
> closes the exposure, so rule 4 requires a plan that takes fewer than three slots to close
> it. Moving to the also released `libz 2.0.0` would break the worker's requirement. With
> two slots no set fits, and the exposure may stay open.

`test_ac24_spec_example_scenario` asserts it end-to-end via the HTTP API on the fixture
deployment `d1` (windows `[0, 3]`, so day 0 is in the window):

- (a) with a window and 3 slots the plan moves both clients and `libz` together: exact
  upgrades `[(d1, libz, 1.1.0), (d1, api, 2.0.0), (d1, worker, 2.0.0)]` (exposure's package
  first, then package order), 3 plain upgrades = 3 slots exactly.
- (b) moving to the also-released `libz 2.0.0` is rejected: the exact set above excludes
  it, and it would break the worker's requirement (`libz` from `1.1.0` up to, excluding
  `2.0.0`).
- (c) with 2 slots no set fits: empty plan, and the exposure is unchanged (still open on
  libz 1.0.0, verified via `GET /exposures?deployment_id=d1`).

This group is the P2 item (polish) and runs under `df-check stage-3 P2` (it covers
AC10/AC11/AC12/AC23/AC24); it deliberately re-uses the AC24 fixture and is handed off with
the P2 evidence, not as an AC24 change.

## Current failures / known state

- `AC14`: the group asserts that an `as_of=` query value (empty) is `422 validation_failed`
  — anything that is not `^[0-9]+$` is rejected (PLAN.md: "A value that is not `^[0-9]+$` … is
  `422 validation_failed`"). The service currently treats a present-but-empty `as_of=` as
  absent and returns 200. Tracked as W2 work; the other AC14 cases pass.

## Test corrections

(When a test was wrong rather than the code: what changed and why.)

- 2026-12-16 (Test Author): `test_ac14_as_of_rejections` — dropped the `"1 "` (space) case
  (an HTTP client cannot send a raw space in a query string; the `abc`/`1.5`/`-1`/empty
  cases still pin the regex rule) and added `after` to the order-of-checks pin.
- 2026-12-16 (Test Author): `test_ac16_as_of_exploited_overdue` and `test_ac17_summary_as_of`
  — the exploited flag is posted after the scan/change (not before): the exploited request
  carries a `day` that raises the highest accepted `day`, so an earlier day-0 scan would be
  refused (`409 stale_time`). The fixture now posts the flag at day 5 and the change at day 8.
- 2026-12-16 (Test Author): `test_ac23b_walk_again` — `post_advisory(... severity=, likelihood=)`
  → `sev=` (the helper's parameter name; the first run crashed on the wrong keyword).
