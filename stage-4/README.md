# Exposure stage 4

Stage-4 backend for Exposure: the feed amends and withdraws advisories (a new severity moves
fix-by days; an amendment or withdrawal after a flagged exploit is still accepted), a late
flag may name the day the exploit really started (`since`), a scan may arrive up to 14 days
late (late scans change what the service knew about earlier days), the team can read what it
knew about a day at an earlier time (`as_of` together with `known`), a team can accept the
risk of an exposure until a day (`POST /acceptances`), and the starting policy leaves every
exposure accepted on the plan's day off the list and gives it weight 0. Exposures are derived
from the raw timeline on read — never stored. Stage-1–3 requirements continue to apply.

## Open or run it

```sh
cd result/stage-4
docker build -t exposure-stage-4 .
docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-4
```

`GET /health` → 200 `{"status": "ok"}`. The service listens on `PORT` (default 8080),
stores state atomically in `state.json` next to `app.py`, and needs no outbound network at
run time (stdlib only, dependencies vendored in the image).

## What you will see

- `POST /advisories/{id}/amendments` with `{"day": 8, "severity": 70}` → 200, the advisory
  carries the new severity, `amended_day` 8, and its current ranges/severity.
- `POST /advisories/{id}/exploited` with `{"day": 10, "since": 4}` → 200, `exploited_day` 4
  (the flag request's day is stored privately, never outward).
- `POST /acceptances` with `{"deployment_id": "d1", "advisory_id": "A1", "until": 20, "day": 8}`
  → 201 `{"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 8, "until": 20}}`.
- `GET /exposures?as_of=8&known=12` → the exposures open at the end of day 8 as the service
  knew it at the end of day 12 (late scans and flags after day 8 count).
- `GET /summary?as_of=8&known=12` → `{"day": 8, ...}` with counts and `risk` on that day
  (weight 0 and not overdue on accepted days).
- `GET /plans?day=<plan day>` → the starting policy with every accepted exposure off the list.

## How it was checked

- `harness/bin/df-check stage-4` → exit 0 (all groups PASS; AC32/AC1 manual) at
  2026-12-16T19:32Z — evidence: `jobs/stage-4/evidence/20261216T193216Z-all.log`
- Request's check command, isolated (offline container): `cd hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 4 --mode isolated --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/s4-integrator-1`
  → `stage 1: pass; stage 2: pass; stage 3: pass; stage 4: pass; highest contiguous stage: 4; claimed stage: 4 on the shipped checks` — evidence: `checks-exposure/s4-integrator-1/report.json`

## Known gaps

- The stage-3 import scan rule — a scan dated before the highest day the imported document
  records → `409 stale_time` — is enforced in the scan gate as of the W3 fix (in-tree,
  handed off 2026-12-16T19:45Z, pending Verifier re-verification). The harness run and the
  full suite were green before that fix; the W3 fix re-runs are pending at [MERGED].
- Held-quarters score NOT MEASURABLE — `harness/keys/exposure-held-quarters.jsonl.gz` absent
  (carried over from stage-2). No score is reported.
