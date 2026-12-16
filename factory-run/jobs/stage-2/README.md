# Exposure stage 2

The stage-2 backend for Exposure: which software a fleet's deployments run (across four ecosystems — `plain`, `wren`, `heron` and `crane`), which published advisories they are exposed to, and which upgrades to make each day with the maintenance time available. Stage-1 requirements continue to apply unchanged (health, reset, tokens, releases/advisories, scans/exposures/summary, idempotency, stale-time refusal, concurrency and restart persistence); stage-2 adds the ecosystem-aware version machinery, yanks, freezes, shared-slot plans, stage-1/stage-2 state transfer and a self-contained dashboard.

## Open or run it

```sh
cd result/stage-2
docker build -t exposure-stage-2 .
docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-2
```

`GET /health` → `200 {"status": "ok"}`. The service listens on `PORT` (default 8080), stores state atomically in `state.json` next to `app.py`, and needs no outbound network at run time (stdlib only, dependencies vendored in the image).

## What you will see

The service answers the fleet's questions, per ecosystem: `GET /health` → `{"status": "ok"}`; `POST /releases` with `{"ecosystem": "wren", "package": "libz", "version": "1.4.0", "day": 0}` (or plain) → `201 {"release": {...}}` and a second release of the same version written differently → `409 already_released`; `POST /yanks` naming a released version → `200 {"yank": {...}}` (an unknown version → `409 unknown_release`); `POST /freezes` → `201 {"freeze": {...}}`; `GET /exposures?ecosystem=wren` → the exposures in that ecosystem (`ecosystem` values other than the four → `422`); `POST /plans` (ops) → `201 {"plan": {"day", "slots", "upgrades": [...]}}` with shared slots for non-plain package+version; `GET /dashboard` → 200, a self-contained page with `data-testid="dashboard-token"`/`dashboard-open`/`dashboard-refresh`/`exposures-ecosystem` and no fleet content before Open.

## How it was checked

- `harness/bin/df-check stage-2 integrate` → exit 0 (evidence: `jobs/stage-2/evidence/final/integrate.log`) — every AC group passes.
- Request's check command, isolated (offline container): `cd hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 2 --mode isolated --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s2-integrator-2` → stage 1: pass; stage 2: pass (highest contiguous: 2); `claimed stage: 2 on the shipped checks` (evidence: `jobs/stage-2/evidence/final/report.json`, `stage-1.log`, `stage-2.log`).
- Known gaps: none. Stage 3 (not built) is expected to fail.
