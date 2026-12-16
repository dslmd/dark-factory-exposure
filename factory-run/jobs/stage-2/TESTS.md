# Tests: Exposure stage 2

Owner: Test Author. Tests come from SPEC.md and PLAN.md, never from reading the builders' code.

Run everything: `harness/bin/df-check stage-2` (runs `jobs/stage-2/check.sh`; exit 0 only if every group passes)

## How

`check.sh` copies the deliverable (`<result>/stage-2/`) into a temp dir, removes any `state.json` / `__pycache__`, picks a free port and starts the service there, offline via `df-offline` when present, under its own process group. `tests/suite.py` does all assertions (one group per AC, one PASS/FAIL line each) and prints MANUAL lines for what Verifier judges from the served page. The deliverable folder is never written to.

The stage-1 export/import test (AC26) runs the stage-1 service from a temp copy of `<result>/stage-1/` to produce a real stage-1 document; it imports that document into the stage-2 service and checks that the imported state behaves the same way (1 exposure, plain ecosystem).

## Groups

| Group | AC | What it checks |
|-------|----|----------------|
| health: 200 | AC1 | GET /health — stage-1 requirement, unchanged |
| reset: 204; invalid body -> 422 | AC1 | reset 204, duplicate windows 422, extra field 422 (stage-1, unchanged) |
| auth: 401/403/404 | AC1 | missing/unknown token 401, wrong role 403, other team's deployment 404 (stage-1, unchanged) |
| tokens: 200 shape, 404 | AC1 | POST /tokens — 200 shape, unknown team 404 (stage-1, unchanged) |
| releases: 201, 409 re-release, replay | AC1 | POST /releases — record carries ecosystem; re-release -> 409; replay exact |
| advisories: 201, range validation, 409, exploited | AC1 | POST /advisories — record carries ecosystem; bad range order -> 422; already_exists -> 409; exploited -> 200 |
| scans: 200, dup -> 422, unknown_release -> 409 | AC1 | POST /deployments/{id}/scans — replaces packages; duplicate -> 422; unknown release -> 409 |
| exposures: open, ecosystems, fields | AC1 | GET /exposures — 1 exposure, opened 4 / fix_by 34-ish math (sev 95 → +7), ecosystem + package + version as the scan wrote them |
| plans: 201, upgrade, already_planned 409 | AC1 | POST /plans — one upgrade to 1.2.0; second plan same day -> 409 |
| summary: 200, counts | AC1 | GET /summary — 5 keys, open_exposures counted |
| Idempotency-Key: replay exact, reuse -> 409 | AC1 | same key + same body -> first response exactly (status, body, raw); different body -> 409 |
| stale_time: 409 with the code | AC1 | a request whose day is below the highest accepted day -> 409 stale_time |
| validation: invalid plain versions, ecosystem | AC1 | plain INVALID versions all -> 422 (leading zero, 10-digit, wrong shape); bad ecosystem -> 422 |
| export/import: foreign doc -> 422 | AC1 | stage-2 export; foreign doc -> 422; stage-2 doc import -> 204, scan works after |
| ecosystem on releases (nested; plain+wren+heron libz distinct) | AC2 | wren/plain/heron libz are three packages (all released); re-release same ecosystem -> 409 |
| ecosystem on advisories (explicit + default plain) | AC2 | advisory carries ecosystem; default is plain |
| unknown ecosystem -> 422 (release, advisory, scan, yank) | AC3 | any other ecosystem value -> 422 on all four request types |
| unknown (ecosystem, package, version) scan -> 409 | AC7 | plain and wren libz 1.0.0 are different packages: a scan naming wren libz 1.0.0 against only a plain release -> 409; a plain release is not a wren release either |
| package = ecosystem and name | AC4 | plain advisory never opens a wren exposure; a wren scan is not affected |
| every package-naming record carries ecosystem | AC5 | releases, advisories, exposures, deployment packages carry ecosystem |
| example: spec record shapes (release/advisory/deployment/exposure/plan upgrade) | AC5 | the spec's §Ecosystems record shapes, exactly as printed: the release body `{"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}}` (exact), the advisory's `advisory_id`/`ecosystem`/`package`, the deployment's packages entry `{"ecosystem": "heron", "package": "libz", "version": "1.9"}` (exact), the exposure's `deployment_id`/`advisory_id`/`ecosystem`/`package`, and the plan upgrade record `{"deployment_id": "d1", "ecosystem": "heron", "package": "libz", "version": "2.0"}` (exact) |
| packages sorted by ecosystem then package (strings) | AC6 | crane b, plain a, wren b stored sorted as crane/b, plain/a, wren/b |
| GET /exposures?ecosystem= — filter, 422 on other values | AC7 | filter by wren/plain/crane; unknown value -> 422 |
| version texts: per-ecosystem, >64 rejected, ranges in advisory's ecosystem | AC8 | accepted: plain/wren/heron/crane texts; >64 chars -> 422; wrong shape -> 422; wren text on a plain package -> 422; wren range on a heron advisory -> 422 |
| same version, different text | AC9 | wren `1.4.0` == `1.4.0+exp.7` (409); heron `2.0` == `2.0.0` (409); crane `1.2-3` == `1.2-03` (409) |
| records keep versions as written | AC10 | release as released; ranges as published; packages as the scan wrote them; exposure version as the scan wrote |
| number definition: leading zero, 10 digits | AC11 | plain `1.02.3` -> 422; heron `01!0.3` -> 422; plain 10-digit component -> 422 |
| plain: MAJOR.MINOR.PATCH, component-wise order | AC12 | plain text validation; `1.10.0` newer than `1.9.0` (plan upgrades to 1.10.0) |
| wren: text + comparison (no-prerelease newer) | AC13 | wren text validation; plan upgrades from `1.4.0-rc.2` to `1.4.0` |
| heron: text + comparison (epoch, suffix order) | AC14 | heron text validation; plan upgrades past an epoch boundary (`2.0.post1` closes range) |
| crane: text + order | AC15 | crane text validation (epoch, upstream, revision shape) |
| shared slots for wren/heron/crane package+version | AC16 | slots=1 covers both deployments' upgrade to the same version (one shared slot) |
| example: heron 2.0 on d1, d2, d3 one slot; heron 2.1 on d4 second; crane 2.0 third | AC16 | the spec's §Plans example, exactly: d1/d2/d3 heron libz 1.9 → 2.0 (one slot, asserted at slots=1), d4 heron libz 2.0 → 2.1 (second slot, asserted at slots=2), d1 crane libz 1.0 → 2.0 (third slot, asserted at slots=3); upgrade records carry the spec's shape exactly |
| plain upgrades take own slots | AC16 | slots=1 → 1 plain upgrade; slots=2 → 2 plain upgrades |
| slots counted not upgrades (slots=0 -> empty plan) | AC17 | slots=0 → no upgrades at all |
| POST /yanks: 200, release named as it was released | AC18 | spec example verbatim: heron `2.0.0` → `200` naming `2.0` |
| yank: unknown_release -> 409, already_yanked -> 409 | AC19 | unreleased version -> 409; re-yank -> 409 |
| yank: Idempotency-Key required, replay | AC20 | missing key -> 422; replay -> first response |
| yanked release excluded from plans; scan may still report | AC21 | plan excludes yanked 2.0 (upgrades to 2.1); scan of a yanked release -> 200 |
| POST /freezes: 201, exact body | AC22 | spec example verbatim: `{"deployment_id":"d1","from":12,"until":15,"day":10}` → `201` |
| freeze: from >= day, until >= from -> 422 | AC23 | `from` < `day` -> 422; `until` < `from` -> 422 |
| freeze: 404 unknown/other team, Idempotency-Key, replay | AC24 | unknown/other team's deployment -> 404; missing key -> 422; replay -> first response |
| frozen deployment excluded from plans | AC25 | frozen d1 on a plan day → no d1 upgrade; d2 still upgraded |
| stage-1 document import (normalized to plain) | AC26 | real stage-1 export → 204; imported state behaves (1 exposure, plain ids) |
| stage-2 document import as-is | AC26 | stage-2 export → 204; imported exposure keeps its ecosystem |
| GET /dashboard: 200, controls, no fleet before open, no external refs | AC27 | page 200; control data-testids present; select has 5 options; no summary-*/exposure-* in the initial body; no external src/href/url/@import/@font-face |
| starting policy: per-ecosystem, oldest closing, released text | AC31 | wren plan: oldest closing released version (`1.4.0`), named as it was released, on d1 |

## P1 groups (polish)

P1 adds the spec's examples exactly as printed. The yank (`POST /yanks` → `200`, body naming the released `2.0`) and freeze (`POST /freezes` → `201`, exact body) examples are checked exactly by the AC18 and AC22 groups above. New example-exact groups:

- AC5 example: every §Ecosystems record shape as printed — the release body `{"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}}` (exact equality), the advisory's `advisory_id`/`ecosystem`/`package`, the deployment's packages entry (exact equality), the exposure's `deployment_id`/`advisory_id`/`ecosystem`/`package`, and the plan upgrade record `{"deployment_id", "ecosystem", "package", "version"}` (exact equality).
- AC16 example: the §Plans slots example — heron libz 2.0 on d1, d2, d3 one slot; heron libz 2.1 on d4 a second slot; crane libz 2.0 a third slot — asserted at slots=1/2/3 (reset between each), with the upgrade records carrying the spec's shape exactly.

Run only the P1 groups: `harness/bin/df-check stage-2 P1`.

Manual lines (not command-checkable): `AC1 stage-1 requirements` full spec sweep via the harness run; `AC28/AC29` dashboard fleet/error state and visibility before open (Verifier page check on the served page); `AC30` additional elements permitted (not a failure condition); `AC32` the harness check command (Verifier/Integrator); `AC2/AC11..AC15` helper-level version-order checks beyond the API (W1's check pins `versions.py`).

## Test corrections

- 2026-12-16 [TEST WRONG] (Builder B, W4): AC7 assertions — (1) GET /exposures?ecosystem= crane filter checked a stale `data` (the plain filter's) instead of the crane response (`st, _, _` dropped the body); now unpacks the crane response. (2) AC7b's second check expected 409 for a plain libz 1.0.0 scan while the plain 1.0.0 release existed (spec §Ecosystems: packages are (ecosystem, name) pairs; stage-1 §8: a released package+version is not an unknown_release -> 200); now resets and tests the symmetric case (only a wren release exists -> plain scan 409).
- 2026-12-16 [TEST WRONG] (Verifier): AC13 wren text group — `("1.4.0-rc.2-", False)` expected 422, but the spec's wren pre-release grammar (identifiers `0-9 A-Z a-z -`, dot-separated) accepts `rc.2-` ("rc" and "2-" are both valid identifiers). Corrected to expect 201. (spec: "A pre-release and build metadata are each one or more identifiers separated by dots. An identifier is one or more of the characters 0-9, A-Z, a-z and -")
- 2026-12-16 [TEST WRONG] (Verifier): AC13/AC14 plan-upgrade fixtures released only a pre-release/old version then required the plan to upgrade to a version never released (wren 1.4.0; heron 2.0.post1) — the correct plan is empty, so the assertions could never pass. Added post_release of the target version (wren 1.4.0; heron 2.0.post1, day 0, idempotent key) to each fixture before the plan step.
