# Exposure stage 4

Job: `jobs/stage-4/`   Started: 2026-12-16T16:03Z   Time budget: 60 h (whole 4-stage build, started 2026-12-16T01:35Z; stage 4 started 2026-12-16T16:03Z)   Owner of this file: PI Lead
Status: DONE 2026-12-16T19:58Z

## Request (the person's words, verbatim)

> Staged build (team rules, Part 3). Build the exposure track's service one stage at a time, four stages, and finish without asking me anything. ... Stage 4 spec at challenges/exposure/spec/stage-4.md. Deliver stage-4 in the result repository <result>/stage-4/, built and served on its own.

## Deliverable

- Path: `/Users/yuweisun/dark-factory/hack/band-work/result/stage-4/` — the request's stage-4 folder, holding the service's source (stage-3 copied in, then changed), a `Dockerfile` and a `RUN.md`. Counted from the workspace root, not from this job folder.
- How to run it: `docker build -t exposure-stage-4 .` then `docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-4` (plain `RUN.md` command, no manual setup).
- Harness command (from the working folder, one at a time):
  `cd /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 4 --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/<new-name>`
  A stage passes when the command prints `claimed stage: 4`. `--mode isolated` is the final offline-container run (the isolated run is the offline-container proof for a staged build).
- Interface: every endpoint of the stage-4 spec, with statuses, error codes and the `{"error": {"code", "message"}}` shape. Stages 1–3 requirements continue to apply; every stage-4 change is an addition on top of stage-3.
- Must work offline: no outbound network at run time; the Dockerfile builds with network and the run has none.

## Assumptions

- A1: Language/framework/storage unrestricted; stage-3's stdlib `http.server` base stays.
- A2: State survives restart: persists to a file inside its working folder, rewritten atomically on every change (stage-1 assumption, unchanged).
- A3: stage-4 is stage-3's code changed, not a new service: Integrator copied `stage-3/` to `stage-4/` (result repo commit eb05828) before PI Lead opened stage-4's spec, and nobody touches `stage-3/` again.
- A4: Stage-1/2/3 assumptions in stage-1/2/3's SPEC.md carry over unless this file changes them.
- A5: Stage-4 spec is the only input from the person; nobody opens the shipped checks.
- A6: The stage-4 starting policy replaces stage-3's: the policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list (§14).
- A7: All requests except scans keep §3's rule unchanged (day ≥ the highest accepted day; `409 stale_time` otherwise; the highest accepted day rises only with a `200`/`201` response). The only requests whose day may be lower than the highest accepted day are scans, up to 14 lower (`409 stale_time` beyond that).
- A8: An acceptance's `from` is the day the request carried; `until` is a day at least `day`.
- A9: `known` is the prefix of requests the service accepted before it first accepted a request whose `day` is greater than `known`; the response shows day `as_of` as the service knew it at the end of day `known` — re-evaluated as if only that prefix existed (late scans accepted after the first greater-day request are invisible to that world).
- A10: `exploited` amounts to the advisory's `exploited_day` at the day read: at most `as_of`; a late exploit (`since`) sets `exploited_day` to `since` and affects every exposure computed at moments ≥ `since`.
- A11: Late scans are re-read by moment: the deployment runs at moment `m` what its scan with the highest `day` ≤ `m` reported, so a scan dated earlier than another may be invisible from the later scan's day on. `opened_day` is the day of the first moment rule 2 held (a late scan can move it earlier).
- A12: `last_scan_day` is the highest `day` among the deployment's scans, before any `as_of`/`known` filter (stage-3's stage says the deployment record shows `last_scan_day` as the highest scan day — the stage-4 change is only about what it does to the moment semantics). Stage-3 stage-3's as_of rule for the deployment record (latest scan up to that day) keeps applying, but with late scans the "latest scan up to that day" is by the moment semantics.
- A13: The `known` parameter is validated after `as_of` (and after `limit` and `after`): `as_of ≤ known ≤ highest accepted day`, else `422 validation_failed`; `known` without `as_of` is `422 validation_failed`. After a stage-3 import, `known` must also be at least the highest `day` the document records (earlier → 422), exactly as `as_of` does (stage-3 §Upgrades), while a scan dated before that day is `409 stale_time` (stage-4 §Upgrades).
- A14: The dashboard page is unchanged from stage-3 (stage-2's page continues); stage-4 adds no dashboard elements.

## Acceptance criteria

One AC per requirement the spec states (rule 30), grouped under the spec's section headings. Stage-1–3 requirements continue to apply. Each AC quotes the sentence it comes from, with its section number. The check command is the harness run above; Verifier runs it per approval round, Integrator before [MERGED] with `--mode isolated`.

### Baseline

| AC | Must | Criterion (spec sentence, quoted) | How it is checked |
|----|------|-----------------------------------|-------------------|
| AC1 | Must | "The requirements of stages 1 to 3 continue to apply, with the changes below." (stage-4, Intro) | harness run (claimed stage: 4) + full stage-3 checks re-run; nothing the stage-1/2/3 ACs required is weakened |

### Amendments and withdrawals

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC2 | Must | "An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7. From then on, the advisory has the new values." (stage-4 §Amendments and withdrawals); `POST /advisories/{advisory_id}/amendments` → `200 {"advisory": {...}}` | harness run; unit checks |
| AC3 | Must | "A withdrawal carries `day` only. From then on, the advisory exposes nothing." (stage-4 §Amendments and withdrawals); `POST /advisories/{advisory_id}/withdrawal` → `200 {"advisory": {...}}` | harness run; unit checks |
| AC4 | Must | "Both take an `Idempotency-Key` as in §12." (stage-4 §Amendments and withdrawals) | harness run; unit checks |
| AC5 | Must | "Amending, withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`." (stage-4 §Amendments and withdrawals) | harness run; unit checks |
| AC6 | Must | "The advisory record shows its current `ranges` and `severity`, and always carries `amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`)." (stage-4 §Amendments and withdrawals) | harness run; unit checks |

### Exploits found late

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC7 | Must | "A flag may carry `since`: the day from which the advisory has been exploited, an integer from 0 to the flag's `day`." (stage-4 §Exploits found late); `POST /advisories/{advisory_id}/exploited` → `200 {"advisory": {..., "exploited_day": <since>}}` | harness run; unit checks |
| AC8 | Must | "Anything else is `422 validation_failed`." (stage-4 §Exploits found late) | harness run; unit checks |
| AC9 | Must | "A `since` earlier than the advisory's `published_day` is `409 before_publication`." (stage-4 §Exploits found late) | harness run; unit checks |
| AC10 | Must | "The advisory's `exploited_day` becomes `since`; without it, the flag's `day`, as in §7." (stage-4 §Exploits found late) | harness run; unit checks |

### Exposures over time

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC11 | Must | "Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them." (stage-4 §Exposures over time) | harness run; unit checks |
| AC12 | Must | "A deployment runs, at a moment, what its last scan up to that moment reported." (stage-4 §Exposures over time) | harness run; unit checks |
| AC13 | Must | "An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that moment, or those it was published with. It covers nothing before its publication or after its withdrawal." (stage-4 §Exposures over time) | harness run; unit checks |
| AC14 | Must | "An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of its first moment." (stage-4 §Exposures over time) | harness run; unit checks |
| AC15 | Must | "Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read: the highest accepted `day`, or `as_of`." (stage-4 §Exposures over time) | harness run; unit checks |
| AC16 | Must | "An open exposure is one that holds now. \"Reading the past\" shows each day as it is known now, including what a late scan received afterwards says about it." (stage-4 §Exposures over time) | harness run; unit checks |

### Late scans

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC17 | Must | "A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is `409 stale_time`. Every other request keeps §3's rule." (stage-4 §Late scans) | harness run; unit checks |
| AC18 | Must | "A scan with a lower `day` than another scan of the same deployment changes what that deployment runs only until the later scan." (stage-4 §Late scans) | harness run; unit checks |
| AC19 | Must | "`last_scan_day` is the highest `day` among the deployment's scans." (stage-4 §Late scans) | harness run; unit checks |

### Reading what was known

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC20 | Must | "`GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from `as_of` up to the highest accepted `day`. Anything else, or `known` without `as_of`, is `422 validation_failed`, checked after `as_of`." (stage-4 §Reading what was known) | harness run; unit checks |
| AC21 | Must | "With `known`, the response shows day `as_of` as the service knew it at the end of day `known`: as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`." (stage-4 §Reading what was known) | harness run; unit checks |

### Accepted risk

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC22 | Must | "`POST /acceptances` — team (own deployments), ops; `{\"deployment_id\": \"d1\", \"advisory_id\": \"A1\", \"until\": 40, \"day\": 12}` → `201 {\"acceptance\": {\"deployment_id\": \"d1\", \"advisory_id\": \"A1\", \"from\": 12, \"until\": 40}}`" (stage-4 §Accepted risk) | harness run; unit checks |
| AC23 | Must | "`until` is a day, at least `day`." (stage-4 §Accepted risk) | harness run; unit checks |
| AC24 | Must | "An unknown deployment, or another team's to a team, is `404 not_found`." (stage-4 §Accepted risk) | harness run; unit checks |
| AC25 | Must | "An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`." (stage-4 §Accepted risk) | harness run; unit checks |
| AC26 | Must | "An acceptance is idempotent as in §12." (stage-4 §Accepted risk) | harness run; unit checks |
| AC27 | Must | "An exposure is **accepted** on a day when an acceptance of its deployment and advisory has `from` at most that day and `until` at least that day." (stage-4 §Accepted risk) | harness run; unit checks |
| AC28 | Must | "Every exposure record carries `accepted_until`: the highest `until` among the acceptances covering the day read, or `null`." (stage-4 §Accepted risk) | harness run; unit checks |
| AC29 | Must | "On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0." (stage-4 §Accepted risk) | harness run; unit checks |
| AC30 | Must | "Rule 4 does not count an exposure accepted on the plan's day." (stage-4 §Accepted risk) | harness run; unit checks |

### Upgrades that fail

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC31 | Must | "A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran before, and the scanner reports a change only when there is one (§8)." (stage-4 §Upgrades that fail) | harness run; unit checks (nothing in the service changes state from a plan; scans remain the only writer of what a deployment runs) |

### Upgrades

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC32 | Must | "`POST /_test/import` also accepts a document exported by the stage-3 service. Its advisories were never amended or withdrawn, there are no acceptances, and the quarter continues from where the export left it. A response completed before the export is repeated exactly as it was. After such an import, a scan dated before the highest `day` the document records is `409 stale_time`, and `known` must also be at least that day; earlier is `422 validation_failed`." (stage-4 §Upgrades) | harness run; unit checks |

### A starting policy

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC33 | Must | "The policy of stage 3 applies, with every open exposure accepted on the plan's day left off the list." (stage-4 §A starting policy) | harness run; unit checks |

## Out of scope

- Stage-5 material (nothing in this spec may leak into this stage; nobody opens a stage-5 spec — there is none).
- The dashboard page: stage-3's page is unchanged; stage-4 does not add dashboard elements.
- Held-quarters scoring: the held-quarters key is absent (`harness/keys/exposure-held-quarters.jsonl.gz` missing — see jobs/stage-2/evidence/baseline.txt); no score is reported. The world_1.py / world_4.py sample quarter is the only measurable number.
- The shipped sample checks (test/stage_4/test_sample.py) are read only for shape, never copied or special-cased.

## Change log

- 2026-12-16T16:03Z created
