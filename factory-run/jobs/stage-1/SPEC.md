# Exposure stage 1

Job: `jobs/stage-1/`   Started: 2026-12-16T01:35Z   Time budget: 60 h (whole build, started 2026-12-16T01:35Z)   Owner of this file: PI Lead
Status: DONE 2026-12-16T05:46Z

## Request (the person's words, verbatim)

> Staged build (team rules, Part 3). Build the exposure track's service one stage at a time, four stages, and finish without asking me anything. ... Stage 1 spec at challenges/exposure/spec/stage-1.md. Deliver stage-1 in the result repository <result>/stage-1/, built and served on its own.

## Deliverable

- Path: `/Users/yuweisun/dark-factory/hack/band-work/result/stage-1/` — the request's stage-1 folder, holding the service's source, a `Dockerfile` and a `RUN.md` that builds and starts it. Counted from the workspace root, not from this job folder.
- How to run it: `docker build -t exposure-stage-1 .` then `docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-1` (plain `RUN.md` command, no manual setup).
- Harness command (from working folder, one at a time):
  `cd /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 1 --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/<new-name>`
  A stage passes when the command prints `claimed stage: 1`. `--mode isolated` is the final offline-container run.
- Interface: every endpoint of the stage-1 spec (§5–§14), with statuses, error codes and the `{"error": {"code", "message"}}` shape. See the stage-1 spec (referenced by path, pasted verbatim to the builders in [KICKOFF]/[PLAN]).
- Must work offline: no outbound network at run time; the Dockerfile builds with network and the run has none. No package installs except what the spec allows.

## Assumptions

- A1: Language/framework/storage unrestricted by the spec; the scaffold's Python `http.server` (stdlib, no deps) is the natural base and stays.
- A2: State survives restart: the service persists its state to a file inside its working folder (kept across `docker run` restarts via the default container filesystem), rewritten atomically on every change.
- A3: The stage-1 spec is the requirement; the shipped scaffold (toy signup/login) is replaced, not kept.
- A4: One AC per spec section, grouped; "Must" means the stage spec states it (it does, always).
- A5: The 60-hour budget is for the whole 4-stage build; per-stage budgets are not separately fixed.

## Acceptance criteria

Must-haves first; one per spec section. The check command for stage 1 is the harness run above; Verifier runs it per approval round, Integrator before [MERGED] with `--mode isolated`.

| AC | Must/Nice | Criterion (spec section) | How it is checked |
|----|-----------|--------------------------|-------------------|
| AC1 | Must | Build/start: `docker build` then start, `/health` returns 200 (§2, §4) | docker build exit 0; `curl /health` → 200 |
| AC2 | Must | Auth: every non-health, non-`/_test/` endpoint requires a Bearer token; missing/unknown → 401, known-but-forbidden → 403 (§5) | harness run + unit checks |
| AC3 | Must | `POST /_test/reset`: replaces all state with the body, returns 204; invalid body → 422 and changes nothing (§4) | harness run |
| AC4 | Must | Tokens: `POST /tokens` (ops) gives feed/scanner/team a new token, `200 {"token": {"team_id", "day"}}`; unknown team → 404; token held/held before → 409 `token_taken`; old token dies, new caller keeps idempotency keys (§5) | harness run |
| AC5 | Must | Releases: `POST /releases` (feed) creates package+version, `201`; re-release → 409 `already_released` (§6) | harness run |
| AC6 | Must | Advisories: `POST /advisories` (feed) validates ranges/severity/likelihood, `201` or 409 `already_exists`; `POST /advisories/{id}/exploited` sets `exploited_day` (409 `already_exploited`); `GET /advisories/{id}` (ops) (§7) | harness run |
| AC7 | Must | Deployments/scans: `POST /deployments/{id}/scans` (scanner) replaces what a deployment runs, `200 {"deployment": ...}`; duplicate package → 422; unknown release → 409 `unknown_release` (§8); `GET /deployments/{id}` (team own/ops) with packages in package order and `last_scan_day`; `POST /deployments/{id}/changes` (ops) with criticality/windows, `200`, takes effect from its day (§8) | harness run |
| AC8 | Must | Exposures: open/close lifecycle, fix-by by severity (90+ → +7, 70–89 → +30, 40–69 → +90, <40 → +180), `exploited`/`overdue` flags, `GET /exposures` with `deployment_id`, `limit`, `after` paging (§9) | harness run |
| AC9 | Must | Plans: `POST /plans` (ops) returns `201 {"plan": ...}`; slots ≤ 1000, ≥ 0; one plan per day (409 `already_planned`); rules 3 & 4 of §1; one-upgrade/deployment+package, newer released version closing an exposure (§10, §1) | harness run |
| AC10 | Must | Risk/summary: `GET /summary` (ops) with fleet-as-of highest accepted day: open_exposures, overdue, exploited_open, risk sum (§11) | harness run |
| AC11 | Must | Idempotency: `Idempotency-Key` 1–200 chars required on the listed POSTs; missing/invalid → 422; same key+same body → first response replay (incl. refusals); different body/path → 409; survives restart (§12) | harness run |
| AC12 | Must | State transfer: `GET /_test/export` / `POST /_test/import` round-trip; import of foreign document → 422 and changes nothing (§13) | harness run |
| AC13 | Must | Days/staleness: `day` lower than highest accepted → 409 `stale_time` (checked before state); day rises only on 200/201 (§3) | harness run |
| AC14 | Must | Validation: version format `MAJOR.MINOR.PATCH`, package name regex, id regex, criticality 1–5, windows 0–6 distinct non-empty, range ordering (§3); malformed body/unknown field/unknown id → 422/404 shape (§4) | harness run |
| AC15 | Must | Concurrency: up to 50 in flight; per-request timeout 1 s (10 s for `/_test/reset` and `/_test/import`); restart persistence (§2) | harness run |
| AC16 | Must | Harness: prints `claimed stage: 1`; a folder that passes the full next stage's suite claims nothing (§2 check command) | `cd working folder && .venv/bin/python -m harness run --track exposure --repo ... --stage 1 --out ...` prints `claimed stage: 1` |

Nice-to-haves: none for stage 1 (no polish until Musts are APPROVED).

## Out of scope

Stages 2–4 (all four stages are built, each on its own spec); the spectator/dashboard, ecosystems, dependent packages, accepted risk, amend/withdraw. The starting scaffold's toy signup/login is not kept — replaced by the stage-1 service.

## Change log

- 2026-12-16T01:35Z created (staged build, result repo stage-1/)
