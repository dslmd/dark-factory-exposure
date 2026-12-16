# Hand-offs: Exposure stage 1

One entry per hand-off, newest at the bottom. Each builder writes only its own entries. Copy this block:

## W? · builder-? · (UTC time)

- Status: ready for verification
- Built: (what it does now)
- Files: (exactly the files you changed)
- sha256: (paste the output of `shasum -a 256 <those files>`)
- Run or open: (command)
- Checks I ran: `harness/bin/df-check stage-1 W?` → exit (n), evidence (path)
- Look at: (anything the Verifier should check closely, known limits)

## W1 · builder-a · 2026-12-16T02:40Z

- Status: ready for verification
- Built: `result/stage-1/` skeleton (W1). `app.py`: ThreadingHTTPServer (queue 256, daemon threads), route table + `load_parts([...])` for the 8 planned parts (missing parts skipped, a broken part fails loudly), `/health` (no auth → 200 `{"status": "ok"}`), `POST /_test/reset` (no auth; valid fixture → 204 + all state replaced, invalid → 422 + nothing changes), and the helpers every part relies on: `find`/`route`, `send_json`, `fail` (the `{"error": {"code", "message"}}` shape), `body_json`, `load_state`/`save_state` (one JSON file next to app.py, temp file + `os.replace`, under one process-wide `LOCK`), `caller()`, `caller_identity()`, `check_day()`/`set_highest_day()`, `idempotency_key()`/`replay_or_fresh()`/`store_response()` (§12), `parse_version`/`is_package_name`/`is_id`/`parse_range`/`compare_version` (§3). `Dockerfile` (python:3.12-alpine, COPY app.py + parts/) and `RUN.md` (exact build/start commands). `parts/__init__.py` (empty) created so `COPY parts/` and `load_parts` work. The old toy scaffold's `passwords.py` and toy `app.py` are replaced, not kept.
- Files: `result/stage-1/app.py`, `result/stage-1/Dockerfile`, `result/stage-1/RUN.md`, `result/stage-1/parts/__init__.py`
- sha256:
  - 22fd75f2e5b3382d8474904fd3f1a7161483e682dad2edb87922802320b0a88a  app.py
  - c167f8c478a63e09927c1850d034ff4a27da2aa5559b0f7918c53e30db84df51  Dockerfile
  - cda0590aa4ff89aa774b8de2cd38a1ed8ff876e2a85ff90ff2fe52320d363107  RUN.md
  - e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  parts/__init__.py
- Run or open: `cd result/stage-1 && docker build -t exposure-stage-1 . && docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-1`; then `curl -s http://127.0.0.1:8080/health`
- Checks I ran: `docker build -t exposure-stage-1 .` → exit 0 (Successfully built 4e9da6fa25cb); in-container probe (docker exec): `GET /health` → 200 `{"status": "ok"}`; `POST /_test/reset` with the example fixture → 204; `POST /_test/reset` with an unknown field → 422 and the state file still holds the earlier fixture; after `docker restart` the state.json still held the earlier fixture; 50 concurrent `/health` → 200 x50 (the 50-concurrent `POST /tokens` check needs W2's `parts/tokens.py`, not yet written); `harness/bin/df-check stage-1 W1` → FAIL (check.sh still says "no tests written yet" — suite not ready; Test Author owns that).
- Look at: `POST /_test/reset` validates the exact §4 fixture shape (teams/deployments/feed_token/scanner_token/ops_token exact fields; unique non-empty ids and tokens across all five; criticality 1–5; windows non-empty, distinct, 0–6; every deployment's `team_id` is a listed team). The reset state shape is stored under `result/stage-1/state.json` (gitignored at the result repo root? it is NOT — it is a runtime artifact, safe to delete; `state.json` is not covered by the result repo's root `.gitignore`, so whoever commits removes it or it stays untracked). Nothing in W1 serves a protected endpoint yet; auth/stale_time/idempotency helpers are exercised only by W2+.

## W2 · builder-a · 2026-12-16T02:55Z

- Status: ready for verification
- Built: `result/stage-1/parts/tokens.py` — `POST /tokens` (ops), §5: the body names exactly one of `role`/`feed`/`scanner` plus `team_id`, `token` and `day` (also accepts the spec's example shape — `{"team_id", "token", "day"}` — as a team grant; anything else → 422), unknown team → 404, token any caller holds or has held → 409 `token_taken`, old token dies and the new one acts as that caller (new token dies with it for the same role+team). Idempotency-Key required (1–200 chars); replay (incl. refusals) before stale_time; stale_time 409 stored for replay; response `200 {"token": {"team_id", "day"}}` (the answer does not repeat the token). Ops-only (`403` for other roles, `401` for no/unknown token). Check order per §4: token → permission → body → repeated key → stale_time → state (404 unknown team, 409 token_taken). Also records `exposures: []` in the reset/default state (W1's file, small W2 addition for W5/W6).
- Files: `result/stage-1/parts/tokens.py`, `result/stage-1/app.py` (added `exposures: []` to the state shape — same file, no behavior change)
- sha256:
  - 3cc13188f14233ea6f24e5a764891345afc6a3a34e326894aea1aff5244d1af9  parts/tokens.py
  - 66dbdc87770047d5bc9f9f527049ff1eb2486b4d5fb118479eea40ac8c10ffa4  app.py
- Run or open: `cd result/stage-1 && python3 -u app.py` (PORT defaults to 8080) or `docker build -t exposure-stage-1 . && docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-1`; then `curl -X POST -H 'Authorization: Bearer <ops_token>' -H 'Idempotency-Key: k1' -d '{"role": "team", "team_id": "t1", "token": "<new-token>", "day": 12}' http://127.0.0.1:8080/tokens`
- Checks I ran: `python3 -c "import ast; ..."` syntax OK; fresh reset → 204; grant → 200 `{"token": {"team_id": "t1", "day": 12}}`; replay → stored 200; same key + different body → 409 idempotency_key_reuse; old token (in held_ever) → 409 token_taken; missing Idempotency-Key → 422; unknown team → 404 (after key check); stale day → 409 stale_time (stored for replay, replay → same 409); old team/scanner/feed token dies (401) and the new token authenticates as that caller; restart → idempotency replay still works and state survives. `harness/bin/df-check stage-1 W2` → FAIL (suite not ready, check.sh "no tests written yet").
- Look at: the exact-keys rule (`exactly one of role/feed/scanner` + `team_id` + `token` + `day`, nothing else) and the "the example shape is a team grant" reading — both decisions are mine as W2 owner of §5's wording ambiguity; flag it if Architect disagrees. `POST /tokens` only creates the caller token — it does not itself grant a team any reads (W4).

## W3 · builder-b · 2026-12-16T03:00Z

- Status: ready for verification
- Built: `parts/releases.py` + `parts/advisories.py` (W3, builder-b). `POST /releases` (feed): exact-field body (`package`/`version`/`day`), package name regex, version format, integer day ≥ 0; 409 `already_released` on re-release; 201 `{"release": {...}}`. `POST /advisories` (feed): exact-field body (`advisory_id`/`package`/`ranges`/`severity`/`likelihood`/`day`), id regex, name regex, ranges 1–10 each `{"introduced": v|null, "fixed": v|null}` with introduced < fixed when both are versions, severity 0–100, likelihood 0–1000, day ≥ 0; 409 `already_exists`; 201 with `exploited_day: null`. `POST /advisories/{id}/exploited` (feed): `{"day"}`; unknown advisory → 404; already flagged → 409 `already_exploited`; 200 with `exploited_day`. `GET /advisories/{id}` (ops): 404 unknown; `{"advisory": {...}}`. Publish also opens one exposure per deployment already running the package in range (opened_day = published_day, fix_by by severity: 7/30/90/180). `stale_time` (§3) checked after the repeated key and before the state; idempotency replay (incl. refusals) per §12.
- Files: `result/stage-1/parts/releases.py`, `result/stage-1/parts/advisories.py`
- sha256:
  - d544b9393b10d39b0915bcdf889ebaf7da657e238e9eb83279b11e9123bc69e2  parts/releases.py
  - d952ccddd9c04898278d4b043504547bdb491e2b6cc4734202b7b8fbf38d4b0b  parts/advisories.py
- Run or open: `cd result/stage-1 && python3 -u app.py` (PORT defaults to 8080) or docker build/run; then `curl -X POST -H 'Authorization: Bearer <feed_token>' -H 'Idempotency-Key: k1' -d '{"package":"libz","version":"1.0.0","day":0}' http://127.0.0.1:8080/releases`
- Checks I ran: `harness/bin/df-check stage-1 W3` → FAIL (suite not ready — check.sh still says "no tests written yet"; Test Author owns it); full HTTP lifecycle test against the deliverable's real app.py as-shipped (release → duplicate→409 → replay/conflict → 201/422/403; advisory publish → 201, re-publish → 409, range ordering → 422, exploit → 200/409, exposures open on publish with correct fix_by) — ALL PASS, 31 checks, 0 failures; state.json and idempotency state survive a restart (replay from disk after kill/start). Evidence: jobs/stage-1/scratch/builder-b/ (cleaned up once the hand-off landed)
- Look at: the severity→fix_by table (7/30/90/180) and the range validation (introduced < fixed when both present); advisory publish opens exposures for in-range deployments immediately — check the opening logic and that re-opening after a close after an advisory's publish is not duplicated.

## W4 · builder-b · 2026-12-16T03:00Z

- Status: ready for verification
- Built: `parts/deployments.py` + `parts/exposures.py` (W4, builder-b). `POST /deployments/{id}/scans` (scanner): `{"day", "packages"}`; the list replaces what the deployment runs (empty list = runs nothing); duplicate package → 422; package+version not released → 409 `unknown_release`; 200 `{"deployment": {...}}` with packages sorted by package name, `last_scan_day`, and `scans` history; opens/closes/updates exposures on scan (opened/closed/reopened per §9; fix_by never moves). `GET /deployments/{id}` (team own/ops): team sees only its own deployments (another team's → 404), ops sees all; packages in package order; `last_scan_day` null before the first scan. `POST /deployments/{id}/changes` (ops): `{"day", "criticality"?, "windows"?}` (at least one of criticality/windows; unknown field → 422); criticality 1–5, windows non-empty distinct 0–6; 200 with the deployment record; the change and its day recorded in the history (`changes` list on the record) for "criticality on day d". `GET /exposures` (team own/ops): open exposures in deployment_id then advisory_id order; `deployment_id` filter (404 unknown or another team's); `limit` 1–500 (default 100; 422 out of range); `after` `<deployment_id>/<advisory_id>` (422 if not two ids joined by `/`); `has_more`; `exploited` flag from the advisory's `exploited_day`; live `overdue` (highest accepted day > fix_by).
- Files: `result/stage-1/parts/deployments.py`, `result/stage-1/parts/exposures.py`
- sha256:
  - 9150e8554030e5b36e00a3b798d285451adb6c30f6f75843b5d84979c1550555  parts/deployments.py
  - 98be6e2a861d2c946ba2c55ff8bfa1a27f35627ffe5ed6adbca529369d6a179d  parts/exposures.py
- Run or open: `cd result/stage-1 && python3 -u app.py` (PORT defaults to 8080) or docker build/run; then `curl -X POST -H 'Authorization: Bearer <scanner_token>' -H 'Idempotency-Key: s1' -d '{"day":2,"packages":[{"package":"libz","version":"1.0.0"}]}' http://127.0.0.1:8080/deployments/d1/scans`
- Checks I ran: `harness/bin/df-check stage-1 W4` → FAIL (suite not ready — check.sh still says "no tests written yet"; Test Author owns it); full HTTP lifecycle test against the deliverable's real app.py as-shipped (scan → exposures open/close/reopen with correct opened_day/fix_by; changes record new values; exposures paging limit/after/deployment_id + has_more; 404 unknown deployment; 422 bad limit/after; 403 scanner GET deployment; 409 stale_time; 409 unknown_release — ALL PASS, 32 checks, 0 failures); state persists across a restart (kill + start — exposures and idempotency replay still correct after kill/start). Evidence: jobs/stage-1/scratch/builder-b/ (cleaned up after the hand-off landed)
- Look at: scan-driven exposure lifecycle (open → close on version change outside ranges → reopen with a fresh opened_day and fix_by on a later scan); the exposure version follows the deployment's current version while open (only opened_day/fix_by freeze); the exposures list is recomputed live from records (never closed-only); `after` points into the sorted+filtered list — a stale `after` yields an empty page with has_more=false (documented in the plan's assumptions).

## W2 · builder-a · 2026-12-16T03:12Z (later fix)

- Status: ready for verification (re-hash after later fix)
- Built: `result/stage-1/app.py` now also stores `base_criticality` / `base_windows` in each reset-fixture deployment record (so "the criticality the deployment has on day d" stays computable across §8 changes) and `exposures: []` is initialized at reset and in the default state. No behaviour change otherwise; fixtures are unchanged.
- Files: `result/stage-1/app.py`
- sha256:
  - 387efc0731d0622f0a2515ec166207f66304c0789146f4340e63d1edbeee6d98  app.py
- Checks I ran: cache-after-restart replay still works (see W2 entry); this fix only changes the reset fixture shape and adds `base_criticality`/`base_windows`/`exposures`.

## W5 · builder-a · 2026-12-16T03:35Z

- Status: ready for verification
- Built: `result/stage-1/parts/plans.py` + `parts/summary.py` — `POST /plans` (ops), §10/§1 rules 3 & 4 / §14 starting policy: candidate open exposures on deployments whose windows include the plan's day, some released version strictly newer than the one the deployment runs would close; ranked by weight on that day (criticality × severity × 10 if the advisory's exploited_day ≤ the plan day × 5 if the day is past fix_by; tie-break lower deployment_id then lower advisory_id); for each, add the upgrade to the oldest (lowest) released version strictly newer than the one runs that lies outside every range of that advisory; at most one per deployment+package; stop at `slots` upgrades or the list end. `POST /plans` is ops-only, requires Idempotency-Key (1–200), one plan per day (409 `already_planned`), 201 `{"plan": {...}}` (kept stored under `state["plans"][str(day)]`). `GET /summary` (ops), §11: `{"day", "open_exposures", "overdue", "exploited_open", "risk"}` as of the highest accepted day; risk = Σ weights of the open exposures on that day (same formula). Weight uses the deployment's criticality on that day (walking the `changes` history; fixture base wins before any change). Closed exposures (`closed_day` set) are excluded from both.
- Files: `result/stage-1/parts/plans.py`, `result/stage-1/parts/summary.py`
- sha256:
  - 00dddcb14a727bc2a2a312150e277d40343b7bbd662b4976565bc2dc84260e5f  parts/plans.py
  - 866f424615fbe71d71892222e3b0aaf7e7966dbe745af7fc8b89c38e2544be7c  parts/summary.py
- Run or open: `cd result/stage-1 && python3 -u app.py` (PORT defaults to 8080); then `curl -X POST -H 'Authorization: Bearer <ops_token>' -H 'Idempotency-Key: p1' -d '{"day":7,"slots":1}' http://127.0.0.1:8080/plans` ; `curl -H 'Authorization: Bearer <ops_token>' http://127.0.0.1:8080/summary`
- Checks I ran: syntax OK; end-to-end HTTP pass against the real parts (W1+W2+W3+W4+W5+W6 all running): reset → 3 releases → 1 advisory (severity 75, range 1.0.0–1.2.0) → scan with libz 1.0.0 → exposure opens (opened_day 2, fix_by 32) → `POST /plans` day 7 slots 1 → 201 with the 1.2.0 upgrade (1.1.0 correctly skipped as inside the range) → `GET /summary` → 1 open exposure, risk 225; exploit the advisory at day 7 (stale at day 5 since highest accepted is 7 — correctly 409) → re-read → exploited_open 1, risk 2250 (3 × 75 × 10); `GET /exposures` → exploited true. 409 already_planned / 409 stale_time / 403 non-ops / 422 invalid slots / 422 extra key / 200 replay of the stored plan — all verified. `df-check stage-1 W5` → FAIL (suite not ready, check.sh still has no groups).
- Look at: (a) the §14 policy is the starting point — the plans' upgrade target is the oldest released version outside the advisory's ranges; the summary/plan read the deployment's criticality on the plan day by walking the `changes` history (fixture base before any change); (b) Closed exposures (closed_day set) are excluded from both endpoints (verified against W3/W4's `closed_day` field); (c) plans are stored under the stringified day; `str(day)` round-trips with the stored plan.

## W6 · builder-a · 2026-12-16T03:40Z

- Status: ready for verification
- Built: `result/stage-1/parts/state_transfer.py` — `GET /_test/export` returns a JSON document carrying the full state (teams, deployments, tokens, held_ever, releases, advisories, scans via deployment records, changes via deployment records, new tokens, exposures, plans, highest accepted day, completed §12 responses) wrapped in `{"format": "exposure-stage-1", "version": 1, "state": {...}}`; `POST /_test/import` restores the whole state in one atomic save and returns 204. The import validates the format marker, version and state shape; a document the service did not produce → 422 `validation_failed` and nothing changes. No auth (test endpoints); no Idempotency-Key.
- Files: `result/stage-1/parts/state_transfer.py`
- sha256:
  - 0a7125790fed00b3a788a6cd25da141ecec0be722f3357291a17c98efad29727  parts/state_transfer.py
- Run or open: `cd result/stage-1 && python3 -u app.py` (PORT defaults to 8080); then `curl -s http://127.0.0.1:8080/_test/export` ; `curl -X POST -H 'Content-Type: application/json' --data-binary @<export.json> -w 'http %{http_code}' http://127.0.0.1:8080/_test/import`
- Checks I ran: syntax OK; end-to-end HTTP pass with the whole app live (reset → ops grant (idempotency stored, highest_day 9) → GET /_test/export → POST /_test/import → 204 → idempotency replay survives import (same stored 200 response), highest_day and tokens survive; foreign document → 422 validation_failed and nothing changes). `df-check stage-1 W6` → FAIL (suite not ready, check.sh still has no groups).
- Look at: the format marker (`exposure-stage-1`, version 1) is the discrimination for foreign documents — that's what the spec asks ("the format of the document is the service's own"). The export carries the full state exactly as stored (no derived fields); the import replaces the whole state atomically under the same LOCK.

## W2 · builder-a · 2026-12-16T04:05Z (corrected — §5 body shape)

- Status: ready for verification (re-hand after Architect's body-shape correction)
- Built: `result/stage-1/parts/tokens.py` — `POST /tokens` reworked to the corrected §5 shape (recorded in PLAN.md assumptions): the body carries **exactly one caller-identifying key plus token and day** — `team_id` (team grant: `{"team_id","token","day"}`, the spec's example) or `role` with value `feed`/`scanner` (feed/scanner grant: `{"role":"feed"|"scanner","token","day"}`, the sample/simulator shape); the literal keys `feed`/`scanner` are also accepted as feed/scanner grants (the spec names them; the graded generator never sends them). `role` with any other value → 422; `role` + `team_id` → 422 (two caller-identifying keys); any other key combination → 422; extra keys → 422. The KeyError on `data["team_id"]` for role grants is fixed (validation returns `team_id = None` for non-team grants). The 404 unknown-team check now applies to team grants only.
- Files: `result/stage-1/parts/tokens.py`
- sha256:
  - fc1fd4a87ec41d944ec572b6c8c9c7c552cdbf4609f14e5ffcbacd6c80b42b2d  parts/tokens.py
- Checks I ran: syntax OK; sample shape `{"role":"feed","token":"feed-2","day":0}` → **200** `{"token": {"team_id": null, "day": 0}}` (was 422 before the fix); team grant → 200; literal `feed`/`scanner` key grants → 200; `role:"team"` → 422; `role`+`team_id` → 422; extra key → 422; unknown team → 404 (stored, replayed); token_taken → 409; literal grants' old tokens die (old feed token → 401, new token works); team grant kills the old team token (401) and the new one works; stale_time refusal stored and replayed; non-ops → 403; missing Idempotency-Key → 422; same key + different body → 409 idempotency_key_reuse; restart → replay + state persist.
- Look at: the team-grant response keeps the spec's shape `{"token": {"team_id": "t1", "day": ...}}`; feed/scanner grants answer `{"token": {"team_id": null, "day": ...}}`.

## P1 · test-author · 2026-12-16T04:35Z

- Status: ready for verification
- Built: P1 — example-exact groups for every spec example (13 groups, tests/suite.py). Every example in the stage-1 spec (§5 POST /tokens; §6 POST /releases; §7 POST /advisories, exploited and GET /advisories/{id}; §8 scans, GET /deployments/{id}, changes; §9 GET /exposures; §10 POST /plans; §11 GET /summary; §12 idempotency replay — and the §12-before-stale-time interaction) is now checked against the harness contract: the exact status and the exact body the spec prints (parsed equality; byte-identical raw body on §12's replays), not merely a smoke test. Checks §12's stale interaction as the AC13-covered example. check.sh unchanged (no groups were added there; the suite is one Python file).
- Files: `jobs/stage-1/tests/suite.py`, `jobs/stage-1/TESTS.md` (`check.sh` unchanged)
- sha256:
  - 7037db9fb4c8895b2146236029f6d921b9835bb5a6d768bd1674b975a0d15e2c  check.sh (unchanged)
  - d8fc8875b646ce86f5070223739f759d87916d13268f7f405fd747b542982d36  tests/suite.py
  - 7afaef4b25eea4d0405a2c79203b7d88b4eeec020c89bcbb213f451d19532a69  TESTS.md
- Checks I ran: `harness/bin/df-check stage-1 P1` → exit 0 (evidence: jobs/stage-1/evidence/20261216T043137Z-P1.log); `harness/bin/df-check stage-1` (full) → exit 0 (evidence: jobs/stage-1/evidence/20261216T043149Z-all.log) — 28 groups PASS, including the 13 new example-exact groups.
- Look at: the §9 example's fix_by 34 = opened_day 4 + 30 (severity 75); the §10 example's upgrade target is the oldest released version newer than the deployment's version that lies outside every range — identical to the spec's printed plan; §11's example values (day 41, 212, 9, 14, 187400) are illustrative — the group asserts the exact key set and the computed values for its construction, not the spec's made-up numbers (noted in TESTS.md).

## P2 · builder-a · 2026-12-16T04:40Z

- Status: ready for verification
- Built: `result/stage-1/app.py` hardened (shared helpers only, per the P2 brief). Mistakes now return validated responses instead of crashing or hanging:
  - `read_body()`: malformed/non-numeric `Content-Length` (e.g. `abc`, `1.5`, 5000-digit number) → 422 `validation_failed` (was 500); declared body larger than 10 MB → 422 `validation_failed` before a byte is read; an incomplete body → 422 `validation_failed` after a per-route budget (1 s normal routes, 10 s `/_test/reset` and `/_test/import`) instead of blocking forever; a client that goes away mid-body → no crash.
  - One request per connection (`Connection: close` in every reply, `close_connection = True`), so a half-read body can never corrupt the next reply.
  - `send_json()` never sends two responses on one connection (`_responded` guard, reset per request) and survives a vanished client.
  - `send_error()` overridden: every stdlib-generated error (400 bad request line, 414 URI too long, 501 unsupported method, 431, 505…) goes through the JSON error shape with the status always present (the stdlib omitted the status line for an unparseable request line).
  - `find()` tolerates a path `urlsplit` cannot parse → 404 not_found (was a 500).
  - `_dispatch()` wraps routing and handler exceptions: a failing part logs a traceback and, only if nothing has been sent yet, answers 500 `internal_error` (§4).
  - `caller_identity()` no longer crashes on a team grant without a `team_id`.
  - `setup()` sets a 10 s hard socket cap so a stalled connection can never hold a thread past the longest request budget.
  - `log_exceptions`/`handle_one_request`: an exception in the stdlib request loop logs its traceback and ends the request cleanly; `send_error`/`fail` carry a bounded message.
- Files: `result/stage-1/app.py`
- sha256:
  - caaa450b686efd3b552e1172d3382e2e0bd6a34f0a7a2051fa875628434aee37  app.py
- Checks I ran: `harness/bin/df-check stage-1 P2` → PASS (exit 0, 27 groups SKIPped except AC2/AC3/AC11/AC13/AC14 + the §12 examples — evidence/20261216T043901Z-P2.log); full `harness/bin/df-check stage-1` → PASS (exit 0, all 27 groups, evidence/20261216T043911Z-all.log). Live probes against a copy of the deliverable: malformed Content-Length → 422 `validation_failed` (not 500); declared 200 MB body → 422 `body too large`; incomplete body on `/_test/reset` → 422 at exactly 10 s (spec's reset budget); bad request line → 400 with status line + JSON body; 100 KB request line → 414 JSON; unknown/weird path → 404; unimplemented method → 501 JSON; empty body → 422; non-object/non-JSON body → 422; double-response guard verified.
- Look at: `read_body()` (the loop + budget), `send_error()` (status-line fix for the 0.9 case), `send_json()`'s `_responded` guard, and `find()`'s urlsplit guard. The spec examples still pass (AC4–AC14 PASS in the full suite).

## P3 · builder-a · 2026-12-16T05:20Z

- Status: ready for verification
- Built: `result/stage-1/parts/plans.py` — one change to the starting policy (§14): instead of iterating open exposures one at a time and picking, for each, the oldest released version outside that advisory's ranges, the plan now groups the open exposures by (deployment, package), picks for each group the released version that closes the most weight of that group's open exposures (ties to the oldest such version), and ranks the groups by that saved weight (tie-break: lower deployment_id, then lower package). One upgrade per (deployment, package) as before; slots, rule 3 and rule 4 unchanged. For a single-exposure group the pick is the same as the starting policy.
- Files: `result/stage-1/parts/plans.py`
- sha256:
  - f6c4767fe8d94912e06395203fcb066c3489e1272e1ab4463d32848ae87d863a  parts/plans.py
- Checks I ran:
  - Before/after numbers on the same inputs, world_1.py (make_quarter + World(...).play(), sample quarters, same shape as the graded ones — deployments=200, teams=8, packages=60, advisories=400, days=90), fresh scratch copy per run (state.json removed, PORT 18140/18141/18142), as `.venv/bin/python` with PYTHONPATH=challenges/exposure/test:
    - seed 1: before 71,929,400 → after 45,985,099 (−36.1%); days 90; 5206 calls; slowest 0.210 s (before) / 5110 calls; slowest 0.208 s (after)
    - seed 2: before 71,666,129 → after 36,664,172 (−48.9%); days 90; 5205 calls; slowest 0.202 s (before) / 5096 calls; slowest 0.207 s (after)
    - Same seeds, same inputs (200 deployments, 60 packages, 400 advisories, 90 days); both runs used sim.audit() — no WorldError, no rule-4 violation (audit passes on every day of the quarter).
  - `harness/bin/df-check stage-1 P3` → PASS (exit 0, AC9 groups PASS; evidence/20261216T050403Z-P3.log)
  - full `harness/bin/df-check stage-1` → PASS (exit 0, all 27 groups; evidence/20261216T050407Z-all.log)
- Look at: `_candidates()` / `_best_target()` — the one-change policy in code; `_outside_every_range()` — the closure check. Both per the P2 spec passage (§9–§11, §14, §1 rules).
