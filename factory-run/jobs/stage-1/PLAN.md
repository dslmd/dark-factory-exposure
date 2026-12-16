# Plan: Exposure stage 1

Owner: Architect. Source of truth for work items, file ownership and interfaces. Builders edit only the files listed for their own items.

All paths in this file, HANDOFF.md and check.sh are relative to `jobs/stage-1/` — EXCEPT the deliverable files, which live in the result repository. Deliverable root: `/Users/yuweisun/dark-factory/hack/band-work/result/stage-1/` (from the workspace root: `result/stage-1/`). In this file, `result/stage-1/<path>` is written as `<path>`.

## Approach

Recipe: `harness/patterns/program.md` (local HTTP service). One Python 3 standard-library service in the deliverable folder: `app.py` (W1) holds the server, route table, shared helpers (error shape, auth, storage, idempotency, stale-time), and registers each part module; later items add `parts/*.py` and never edit `app.py`. Storage is one JSON file (`state.json`) next to `app.py`, written atomically (temp file + `os.replace`) after every state-changing request. The deliverable is a self-contained service (`app.py` + `parts/` + `Dockerfile` + `RUN.md`); no external tools at run time.

Stage-1 scope: the full API of the stage-1 spec (§5–§14). The toy signup/login scaffold is replaced, not kept: `passwords.py` and the old `app.py` are NOT kept in the deliverable.

## Interfaces

Deliverable: `result/stage-1/` (`<result>/stage-1/` in the request).

Files (deliverable-relative):

- `app.py` (W1, builder-a): the service skeleton. ThreadingHTTPServer (`request_queue_size=256`, `daemon_threads=True`), route table + `load_parts(['parts.releases', 'parts.advisories', 'parts.deployments', 'parts.exposures', 'parts.tokens', 'parts.plans', 'parts.summary', 'parts.state_transfer'])` (parts not written yet are skipped; a part that exists but throws on import must fail loudly). Helpers every part relies on:
  - `find(method, target)` → `(handler, path_groups, query, status)` (from program.md).
  - `route(method, pattern)` decorator; `from app import route` in parts.
  - `send_json(status, payload)` — `application/json; charset=utf-8`, exact `Content-Length`.
  - `fail(status, code, message=None)` — body `{"error": {"code": <code>, "message": <text>}}` (§4).
  - `body_json()` — parse the request body; a non-object or non-JSON body is the caller's `422 validation_failed`.
  - `load_state()` / `save_state()` — `state.json` next to `app.py`; temp file + `os.replace`; called under one process-wide lock; save before the response is sent.
  - `caller(request)` — parse `Authorization: Bearer <token>`; returns the caller (`{"role": "feed"|"scanner"|"team"|"ops", "token": ..., "team_id": <team id for team role>}`) or None; the handler answers 401 when None, 403 when known but not allowed.
  - `check_day(day)` — returns True, or answers 409 `stale_time` (§3).
  - `idempotent(key, body)` — returns the stored first response for a repeated (caller-scoped key + same body on the same path), or None (§12). Keys are scoped to the caller, never the token.
  - Validation helpers: `parse_version(text)` (§3), `is_package_name(text)`, `is_id(text)`, `parse_range(dict)` (§3).
  - `/health` (no auth): `200 {"status": "ok"}`.
  - `POST /_test/reset` (no auth): replace all state with the body; invalid body → 422 and changes nothing; else 204 (§4).
- `Dockerfile` (W1, builder-a): `FROM python:3.12-alpine`, `WORKDIR /app`, `COPY app.py ./`, `COPY parts/ ./parts/`, `ENV PORT=8080`, `CMD ["python", "-u", "app.py"]`. No host deps are needed (stdlib only).
- `RUN.md` (W1, builder-a): exact build/start commands (see Deliverable below).
- `parts/tokens.py` (W2, builder-a): `POST /tokens` (ops), §5.
- `parts/releases.py` (W3, builder-b): `POST /releases` (feed), §6.
- `parts/advisories.py` (W3, builder-b): `POST /advisories` (feed), `POST /advisories/{id}/exploited` (feed), `GET /advisories/{id}` (ops), §7.
- `parts/deployments.py` (W4, builder-b): `POST /deployments/{id}/scans` (scanner), `GET /deployments/{id}` (team-own/ops), `POST /deployments/{id}/changes` (ops), §8.
- `parts/exposures.py` (W4, builder-b): `GET /exposures` (team-own/ops), §9.
- `parts/plans.py` (W5, builder-a): `POST /plans` (ops), §10.
- `parts/summary.py` (W5, builder-a): `GET /summary` (ops), §11.
- `parts/state_transfer.py` (W6, builder-a): `GET /_test/export`, `POST /_test/import`, §13.

Data shapes (storage-internal, but the response JSON is fixed by the spec):

- Deployment record: `{"deployment_id", "team_id", "criticality", "windows", "packages": [{"package","version"}], "last_scan_day"}` for GET; the spec stores `criticality`/`windows` history (§8 changes) so "the criticality the deployment has on day d" is computable; exposures need the fix-by day set at open and never changed (§1, rule 5).
- Advisory record: `{"advisory_id", "package", "ranges": [{"introduced","fixed"}], "severity", "likelihood", "published_day", "exploited_day"}`.
- Releases are (package, version) → day; package names compare as strings.
- One plan per day; plans are stored, not rebuilt.
- Exposure records: `{"deployment_id", "advisory_id", "package", "version", "opened_day", "fix_by", "exploited_day" (from the advisory), "overdue" (live)}`; store the open exposures as records (opened_day/fix_by never change; `exploited` tracks the advisory's `exploited_day`; `overdue` is computed live from the highest accepted day). GET /exposures serializes them with `exploited` and `overdue` live.
- The store file holds, across restart: everything §13 lists (teams, deployments, tokens, releases, advisories, scans, changes, new tokens, exposures, plans, highest accepted day, completed §12 responses).

Check order (§4) for every request: token → what the caller may do → ids in the path → body → repeated key (§12) → stale_time (§3) → state the request needs. Part modules must implement this order.

Delivery/start contract (§2): `docker build -t exposure-stage-1 .` in the deliverable folder, then `docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-1`. `GET /health` → `200` once ready. State survives a restart (kill + start of the container) — every response ever sent stays true after it. Requests must be answered within 1 s (10 s for `POST /_test/reset` and `POST /_test/import`); the service must sustain up to 50 concurrent requests. No outbound network at run time.

Stage-1 spec sections pasted in the [PLAN]/[SPEC] messages (verbatim from `challenges/exposure/spec/stage-1.md`); the spec is authoritative over this plan wherever the two differ.

## Work items

| Item | Owner | Files (only the owner edits them) | Covers | Depends on | Done when |
|------|-------|-----------------------------------|--------|------------|-----------|
| W1 | builder-a | `app.py`, `Dockerfile`, `RUN.md` | AC1, AC3, AC15 | - | `docker build -t exposure-stage-1 .` exits 0; `curl /health` → 200; reset fixture accepted → 204, invalid fixture → 422; 50 concurrent `POST /tokens` answered; restart persistence |
| W2 | builder-a | `parts/tokens.py` | AC2, AC4, AC11, AC13 | W1 | `POST /tokens` behaves per §5 (200 shape, 404 unknown team, 409 token_taken); Idempotency-Key replay per §12; stale_time per §3 — `df-check stage-1 W2` exits 0 |
| W3 | builder-b | `parts/releases.py`, `parts/advisories.py` | AC5, AC6, AC14 | W1 | releases/advisories per §6/§7 + §3 validation — `df-check stage-1 W3` exits 0 |
| W4 | builder-b | `parts/deployments.py`, `parts/exposures.py` | AC7, AC8 | W1 | scans/changes/exposures per §8/§9 — `df-check stage-1 W4` exits 0 |
| W5 | builder-a | `parts/plans.py`, `parts/summary.py` | AC9, AC10 | W2, W3, W4 | plans/summary per §10/§11 (start-of-stage plan policy, §14) — `df-check stage-1 W5` exits 0 |
| W6 | builder-a | `parts/state_transfer.py` | AC12 | W1, W2, W3, W4, W5 | §13 export/import round-trip — `df-check stage-1 W6` exits 0 |
| T1 | test-author | `check.sh`, `TESTS.md`, `tests/` | all | - | `check.sh` has one group per AC; `df-check stage-1` runs |
| P1 | test-author | `tests/`, `check.sh`, `TESTS.md` | AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC11, AC13 | - | example-exact groups for every spec example exist (response body + status exactly as the spec prints them); `df-check stage-1` exits 0 |
| P2 | builder-a | `app.py` | AC2, AC3, AC11, AC13, AC14 | - | mistakes tests pass: missing/wrong-typed fields, malformed JSON, unknown field, bad tokens/paths, unknown ids, validation-error shape, stale_time, idempotency-key-reuse — nothing crashes or hangs; `df-check stage-1 P2` exits 0 |
| P3 | builder-a | `parts/plans.py` | AC9 | - | sample-quarter loss improved vs §14 baseline, before/after numbers on the same inputs from `world_1.py` quoted in HANDOFF.md; `df-check stage-1 P3` exits 0 and every AC still passes |

Notes on Covers:

- AC15 (concurrency/timeout/restart) is split across W1 (infra) and its checks use the `/tokens` endpoint (replay survives restart), checked via `df-check stage-1 W6` too. Keep AC15's restart check in W1.
- AC14 (validation shape) is covered by W3: it exercises version/range/package validation on releases and advisories, plus criticality/windows validation on reset (§4/§3) and severity/likelihood bounds. Criticality/windows changes validation is exercised by W4's own check under AC7.
- AC16 (this build's stage passes the harness `claimed stage: 1`) is not a builder item: the Verifier runs the request's check command per approval round and Integrator before [MERGED] with `--mode isolated` (Part 3, rule 33).
- AC2/AC11/AC13/AC4 are about `POST /tokens`; the middleware they depend on (auth, idempotency, stale-time) lives in W1's `app.py` and is its file.

## Open questions

- None that change the plan. Assumptions used (PI Lead can overrule in SPEC.md):
  - Storage file `state.json` in the deliverable folder, kept across a container restart (as the spec's "Disk kept across a restart" implies); atomic temp+rename writes.
  - The scan history (§8) is kept as a list of (day, criticality, windows) changes per deployment so "criticality on day d" is computable; GET /deployments/{id} returns the current values, not the history.
  - `GET /exposures` serializes current open exposures (computed from record state + advisory list), never closed ones.
  - The start policy of §14 is what W5 must implement; the stage's [POLISH] will improve it.
  - The Stage-1 reset fixture has no `users`/`by_email`/`tokens` concept — replaced by teams/deployments/tokens only.
  - `POST /tokens` body (§5) — CLOSED 2026-12-16: the example block governs the endpoint contract (the request shape `{"team_id","token","day"}` for a team grant, the response `{"token":{"team_id","day"}}`, and the refusal codes). The sentence governs the body's contents under the example-consistent reading: exactly one caller-identifying key per body — `team_id` (team grant), `role` with value `feed`|`scanner` (feed/scanner grant), or the literal keys `feed`/`scanner` — plus `token` and integer `day`, nothing else; anything else (and `role` with any other value) → 422. `role` + `team_id` → 422. (Ruling recorded by Architect after Test Author flagged the example-vs-sentence discrepancy; matches the shipped sample and the simulator's token generator.)

## P items (polish)

P1–P3 come after every Must is APPROVED (stage 1 was MERGED). They are listed with the same table rules: Covers lists the ACs those files affect, so they are checked again; the files may be edited by the P owner (they were APPROVED by a Must item, which is why the Covers column matters). PI Lead's [POLISH] order for a program: (1) the request's own examples exactly as written; (2) what a person gets after the most likely mistakes; (3) the starting-policy loss improvement.

- P1 (examples exactly as written — test-author, `tests/` + `check.sh` + `TESTS.md`): every example in the stage-1 spec (§5 POST /tokens → 200 `{"token": {"team_id", "day"}}`; §6 POST /releases → 201 `{"release": {...}}`; §7 POST /advisories → 201 `{"advisory": {...}}` and POST /advisories/{id}/exploited → 200; §8 POST /deployments/{id}/scans → 200 `{"deployment": {...}}`, POST /deployments/{id}/changes → 200, GET /deployments/{id}; §9 GET /exposures paging; §10 POST /plans → 201 `{"plan": {...}}`; §11 GET /summary; §12 idempotency replay) — response bodies and statuses exactly as the spec prints them, checked against the harness contract, not merely a smoke test.
- P2 (what a person gets after the most likely mistakes — builder-a, `app.py`): missing/wrong-typed fields, malformed JSON, unknown field in an object, bad tokens/paths, unknown ids, validation-error shapes (`{"error": {"code", "message"}}`), stale day → 409 stale_time, and the §12 idempotency-key edge (same key + different body → 409 idempotency_key_reuse) — all validated and returned rather than crashing or hanging.
- P3 (improve the start-policy loss — builder-a, `parts/plans.py`): the held-quarters key is absent (see `evidence/baseline.txt`, NOT MEASURABLE), so the only local tool is `world_1.py`'s `make_quarter` + `World(...).play()` (sample quarters, same shape as the graded ones). One change that improves the sample-quarter loss, verified by before/after numbers on the same inputs with `world_1.py`; Verifier approves P3 only with those numbers and every check still passing; a change that does not improve the number is dropped, not kept. Baseline record stays `evidence/baseline.txt`.

## Change log

- 2026-12-16 (stage 1 plan written) — items W1–W6, T1
- 2026-12-16 (stage 1) — §5 POST /tokens body ruling: the example block governs; team grant = {"team_id","token","day"}; feed/scanner grant = {"role":"feed"|"scanner","token","day"}; literal feed/scanner keys accepted; role:team or role+team_id or extra keys → 422 — W2 corrected and re-handed off (tokens.py fc1fd4a8…); PLAN.md updated.
- 2026-12-16 (stage 1) — §5 open question closed: example governs contract, sentence governs body contents (one caller-identifying key + token + day); AC4 line stands (Test Author confirmed; no [TEST WRONG]).
- 2026-12-16 (stage 1 polish) — P1–P3 added: P1 examples-as-written (test-author), P2 mistakes robustness (builder-a), P3 sample-quarter loss via world_1.py (builder-a); P3 conditional on a measured before/after improvement, else dropped.
