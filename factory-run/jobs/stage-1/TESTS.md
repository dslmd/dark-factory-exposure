# Tests: Exposure stage 1

Owner: Test Author. Tests come from SPEC.md (verbatim, pasted in [PLAN 1/2] and [PLAN 2/2]) and from PLAN.md's interfaces — never from the implementation code.

Run everything: `harness/bin/df-check stage-1` (runs `jobs/stage-1/check.sh`; exit 0 only if every group passes). Per item: `harness/bin/df-check stage-1 W1` etc., which runs only the ACs in that item's Covers column.

How the suite runs: `check.sh` copies the deliverable (`/Users/yuweisun/dark-factory/hack/band-work/result/stage-1/`) into a temp folder (a fresh copy each run, with `state.json` and `__pycache__` removed), starts the copy in that folder with the port from the `PORT` env var (offline via `harness/bin/df-offline`), and `tests/suite.py` drives the groups from there. A restart test kills the service with SIGKILL (a restart that gives the process no chance to shut down) and starts it again on the same folder. The deliverable folder is never run from or written to, and no test consumes any shipped test file.

Fixtures: one reset fixture (teams t1/t2, deployments d1 (t1, crit 3, windows [0,3]) and d2 (t2, crit 2, windows [0]), tokens). Tests reset between groups so each group starts from a known state; state never leaks into later groups.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| AC1 | AC1 | service answers GET /health → 200 `{"status":"ok"}` | direct HTTP |
| AC3 | AC3 | `/_test/reset`: valid body → 204; invalid bodies (duplicate windows, criticality 6, deployment team not listed, extra field) → 422 and the previous fixture stays in effect | HTTP |
| AC2 | AC2 | auth: missing token → 401, unknown token → 401, scanner on `/releases` → 403, team on `/plans` → 403, team reading another team's deployment → 404 | HTTP |
| AC4 | AC4 | `POST /tokens` (spec's example shape `{"team_id","token","day"}`): 200 with `{"token":{"team_id","day"}}` and no repeat of the token; unknown team → 404; a token that is held/held before → 409 `token_taken`; old token → 401; new token → works | HTTP |
| AC5 | AC5 | `POST /releases` → 201; re-release with a new key → 409 `already_released`; re-release with the original key → the first 201 is replayed | HTTP |
| AC6 | AC6 | `POST /advisories` → 201 with `exploited_day` null; bad range order, 11 ranges, severity 101, likelihood 1001 → 422; known `advisory_id` → 409 `already_exists`; `GET /advisories/{id}` (ops) → 200; `POST /advisories/{id}/exploited` → 200, second flag with a new key → 409 `already_exploited` | HTTP |
| AC7 | AC7 | `POST /deployments/{id}/scans` → 200 with `packages` and `last_scan_day`; duplicate package → 422; unreleased version → 409 `unknown_release`; `GET /deployments/{id}` (team own/ops) → 200; `POST /deployments/{id}/changes` → 200 with new criticality/windows; empty change → 422; windows-only change keeps criticality | HTTP |
| AC8 | AC8 | exposure lifecycle: two exposures open after scans, in deployment order then advisory order; `opened_day` 0; `fix_by` per severity bands (95 → +7 = 7; 50 → +90 = 90); `exploited` false; `overdue` false; team view sees only own deployments; `deployment_id` filter; `limit`/`after` paging with `has_more`; `limit` 0/501 and malformed `after` → 422; unknown filter `deployment_id` → 404; exploited flag → true after flagging | HTTP |
| AC9 | AC9 | `POST /plans` → 201 with `day`/`slots`/`upgrades`; both upgrades present (libz → 1.2.0 out of [1.0.0,1.2.0), zlib → 2.1.0 out of [2.0.0,2.1.0)); the plan changes nothing a deployment runs; a second plan for the same day → 409 `already_planned`; slots 0 → 201 with empty upgrades; slots 1001 → 422 | HTTP |
| AC10 | AC10 | `GET /summary` → 200; `day` 0; `open_exposures` 2; `exploited_open` 1; `overdue` 0; `risk` = 3×95×10 + 2×50 = 2950 | HTTP |
| AC11 | AC11 | Idempotency-Key 1–200 chars: missing → 422; 201-char key → 422; same key + same body → the first response replayed; same key + different body → 409 `idempotency_key_reuse`; same key on a different path → 409; a refused response (422) is replayed as well | HTTP |
| AC12 | AC12 | `GET /_test/export` → 200 JSON document; foreign document → 422 and state unchanged; reset → `POST /_test/import` → 204; the imported service behaves as the exporting one (same two exposures, same deployments, same teams) | HTTP |
| AC13 | AC13 | highest accepted day rises only on 200/201; a day lower than the highest accepted → 409 `stale_time` (checked before state, `stale_time` in the body); the refusal changes nothing; a retry of an earlier request is recognised before the stale_time check (replay still returns its first response once the highest day has risen past it) | HTTP |
| AC14 | AC14 | version format (`1.2.3`, `0.0.0` valid; `1.2`, `1.2.3.4`, `v1.2.3`, `1.02.3`, `1.2.0-rc1`, `01.2.3`, `001.2.3`, empty, `1.2.x`, `-1.2.3` invalid); package name (`LibZ`, `-bad` invalid); extra body field → 422; unknown ids in path → 404; wrong-type `day` → 422 | HTTP |
| AC15 | AC15 | 50 concurrent requests (25 health 200s + 25 distinct-package releases 201s) all answered; restart persistence: state, idempotency records and the export are identical after a SIGKILL and a restart on the same folder (the spec: every response ever sent stays true) | HTTP + subprocess |
| AC16 | AC16 | (Stage gate) Verifier/Integrator run the request's check command (`harness run --track exposure ...`) and Integrator before [MERGED] with `--mode isolated`. Left manual here by design: the job suite is the per-item gate, the stage gate is the harness run. | — |

Nice-to-haves: none for stage 1 (per SPEC.md).


## P1 — spec examples, exactly as printed

Added by P1 (2026-12-16): one group per example in the stage-1 spec, asserting the exact status and (parsed, byte-identical where printed) body the spec prints. Keys are scratch-only and every group resets first, so the examples carry no fixed state.

| Group | AC | Example (spec §) | What it checks |
|-------|----|------------------|----------------|
| AC4 | AC4 | §5 POST /tokens `{"team_id":"t1","token":"...","day":12}` → 200 | exact body `{"token":{"team_id":"t1","day":12}}`; the token value is never repeated |
| AC5 | AC5 | §6 POST /releases `{"package":"libz","version":"1.2.0","day":0}` → 201 | exact body `{"release":{"package":"libz","version":"1.2.0","day":0}}` |
| AC6 | AC6 | §7 POST /advisories (A1, libz, ranges, severity 75, likelihood 120, day 3) → 201 | exact body `{"advisory":{"advisory_id":"A1","package":"libz","ranges":[{"introduced":"1.0.0","fixed":"1.2.0"}],"severity":75,"likelihood":120,"published_day":3,"exploited_day":null}}` |
| AC6 | AC6 | §7 POST /advisories/A1/exploited `{"day":9}` → 200 | exact body (the created advisory with `exploited_day` 9) |
| AC6 | AC6 | §7 GET /advisories/A1 (ops) → 200 | exact body (the created advisory, `exploited_day` null) |
| AC7 | AC7 | §8 POST /deployments/d1/scans (day 4, libz 1.0.0) → 200 | exact body = the spec's GET example: `last_scan_day` 4, packages `[{"package":"libz","version":"1.0.0"}]` |
| AC7 | AC7 | §8 GET /deployments/d1 (team own + ops) → 200 | exact body = the spec's GET example (criticality 3, windows [0,3], last_scan_day 4) |
| AC7 | AC7 | §8 POST /deployments/d1/changes (day 20, criticality 5, windows [1,4]) → 200 | exact body: criticality 5, windows [1,4], packages/last_scan_day unchanged |
| AC8 | AC8 | §9 GET /exposures (ops + team own) → 200 | exact body: one exposure `{"deployment_id":"d1","advisory_id":"A1","package":"libz","version":"1.0.0","opened_day":4,"fix_by":34,"exploited":false,"overdue":false}` — fix_by 34 = opened_day 4 + 30 (severity 75); `has_more` false |
| AC9 | AC9 | §10 POST /plans `{"day":7,"slots":12}` → 201 | exact body: `upgrades` = exactly `[{"deployment_id":"d1","package":"libz","version":"1.2.0"}]` (one open exposure, day 7's window 0 includes it) |
| AC10 | AC10 | §11 GET /summary (ops) → 200 | exact body: `{"day":0,"open_exposures":1,"overdue":0,"exploited_open":0,"risk":285}` — criticality 3 × severity 95, unexploited, not past fix_by |
| AC11 | AC11 | §12 idempotency replay → first response exactly | status and body (parsed and raw) identical on a same-key+same-body replay, and on a 422 refusal replay |
| AC13 | AC13 | §12 + §3: a stale retry is replayed, not refused | day-5 release replayed after the day-9 release: the first 201, same body, not a 409 |

Notes: the spec's examples carry illustrative values where the body is elided (`"..."`); where it prints a full body the check is exact (parsed equality; the replay groups also assert the raw bytes are identical). The summary's example values (`day 41`, `open_exposures 212`, ...) are illustrative — the group asserts the exact key set, int types and the computed values for the construction it uses, not the spec's made-up numbers.

## Test corrections

- The `POST /tokens` request body in AC4 is written from the spec's canonical example (`{"team_id": "t1", "token": "...", "day": 12}`). §5's two texts were reconciled (PLAN.md, open questions): the example block governs the endpoint's contract (request shape, response shape, refusal codes); the sentence governs the body's contents under the example-consistent reading — exactly one caller-identifying key (`team_id` | `role` with value `feed`|`scanner` | literal `feed`/`scanner` keys) + `token` + integer `day`, nothing else, anything else → 422. AC4's line asserts the worked example and stands as written; the [TEST WRONG] flow fixes this line if the shipped spec differs. Every other AC is written from spec text, or from behavior the spec pins down (status, body shape, refusal code, ordering, paging and idempotency), and no test encodes an implementation detail.
- `AC13`'s stale-time test first refused a day-4 release, then re-issued that same package at a valid day to show the refusal changed nothing (an honest negative, not just a 409).

## What the suite does not cover

- The quarter's loss computation (§11) is defined but not a shipped endpoint — there is no `GET /loss` in stage 1, so nothing to check.
- §14's starting policy is a starting point, not a requirement; AC9 checks the plan shape, the upgrades allowed by §1 rules 3–4 (newer released version outside the advisory's ranges, at most one per deployment and package, no upgrade that does not close an exposure), but not that a plan is optimal.
- AC16 is run by Verifier and Integrator (the stage gate).
