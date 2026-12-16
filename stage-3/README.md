# Exposure stage 3

Stage-3 backend for Exposure: releases can carry `requires` (up to 10 requirements naming
another package of the same ecosystem, with a version range); exposures gain `via` (the
top-level packages from which the exposure's package can be reached) and `GET /exposures`,
`GET /summary` and `GET /deployments/{id}` accept `as_of` (the fleet as it stood at the end
of that day); plans follow stage-3's rules 3 and 4 (rule 3 gains its third sentence; rule 4
is replaced); and `POST /_test/import` also accepts a stage-2 document (releases require
nothing, ecosystems kept, the quarter continues from the export, `as_of_floor` travels with it).
Stage-1 and stage-2 requirements continue to apply unchanged.

## Open or run it

```sh
cd result/stage-3
docker build -t exposure-stage-3 .
docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-3
```

`GET /health` → 200 `{"status": "ok"}`. The service listens on `PORT` (default 8080),
stores state atomically in `state.json` next to `app.py`, and needs no outbound network at
run time (stdlib only, dependencies vendored in the image).

## What you will see

- `POST /releases` with `{"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3,
  "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}`
  → `201 {"release": {..., "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}}`
  (a release without `requires` → record shows `"requires": []`).
- `GET /exposures?as_of=3` → the exposures open at the end of day 3, each with the `via`
  computed from the latest scan ≤ 3 and the advisory's exploited/overdue as of day 3.
- `GET /summary?as_of=3` → `{"day": 3, ...}` with counts and `risk` worked out from the
  exposures open at the end of day 3.

## How it was checked

- `harness/bin/df-check stage-3 integrate` → exit 0 (all groups PASS; manual AC1/AC32: harness run, below)
  at 2026-12-16T13:14Z — evidence: `jobs/stage-3/evidence/20261216T131435Z-integrate.log`.
- Request's check command, isolated (offline container): `cd hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 3 --mode isolated --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s3-integrator-2`
  → `stage 1: pass;  stage 2: pass;  stage 3: pass;  claimed stage: 3 on the shipped checks`
  (stage-4 pass not claimed — stage 4 was not built) — evidence: `checks-exposure/s3-integrator-2/report.json`, stage-1.log, stage-2.log, stage-3.log.

## Known gaps

- The local world_1.py sample quarter (stage-3 starting policy) CANNOT be recorded: the
  world sim fails with `POST /plans: no response within 1 s` on day 0 (spec §2's 1 s
  request limit; scratch services are stopped). The full suite and the isolated harness run
  pass, so this is a performance gap in the committed starting policy, not a correctness
  failure — see `jobs/stage-3/evidence/baseline.txt` for the traceback.
- Held-quarters scoring is NOT MEASURABLE either: `harness/keys/exposure-held-quarters.jsonl.gz`
  is absent (see jobs/stage-2/evidence/baseline.txt). No score is reported.
