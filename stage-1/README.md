# Exposure stage 1

The stage-1 backend for Exposure: which software a fleet's deployments run, which published advisories they are exposed to, and which upgrades to make each day with the maintenance time available.

## Open or run it

```
cd result/stage-1
docker build -t exposure-stage-1 .
docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-1
```

## What you will see

The service is live on port 8080. `GET /health` → `200 {"status": "ok"}` (checked at 2026-12-16T04:05Z, log in `jobs/stage-1/evidence/final/quickstart.log`).
The API: `POST /tokens` (ops), `POST /releases` + `POST /advisories` + `POST /advisories/{id}/exploited` + `GET /advisories/{id}` (feed/ops), `POST /deployments/{id}/scans` + `POST /deployments/{id}/changes` + `GET /deployments/{id}` (scanner/team/ops), `GET /exposures` (team/ops), `POST /plans` + `GET /summary` (ops), `GET /_test/export` + `POST /_test/import` (test), with `Idempotency-Key` replay and stale-time refusal.

## How it was checked

- `harness/bin/df-check stage-1` (integrate): PASS — 16 groups PASS (evidence: `jobs/stage-1/evidence/20261216T040200Z-integrate.log`)
- `harness run --mode isolated` (request's check command): prints `claimed stage: 1` (evidence: `jobs/stage-1/evidence/final/harness.log`)
- Known gaps: none
