# Exposure stage 3

Job: `jobs/stage-3/`   Started: 2026-12-16T10:57Z   Time budget: 60 h (whole 4-stage build, started 2026-12-16T01:35Z; stage 3 started 2026-12-16T10:57Z)   Owner of this file: PI Lead
Status: DONE 2026-12-16T16:00Z

## Request (the person's words, verbatim)

> Staged build (team rules, Part 3). Build the exposure track's service one stage at a time, four stages, and finish without asking me anything. ... Stage 3 spec at challenges/exposure/spec/stage-3.md. Deliver stage-3 in the result repository <result>/stage-3/, built and served on its own.

## Deliverable

- Path: `/Users/yuweisun/dark-factory/hack/band-work/result/stage-3/` — the request's stage-3 folder, holding the service's source (stage-2 copied in, then changed), a `Dockerfile` and a `RUN.md`. Counted from the workspace root, not from this job folder.
- How to run it: `docker build -t exposure-stage-3 .` then `docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-3` (plain `RUN.md` command, no manual setup).
- Harness command (from the working folder, one at a time):
  `cd /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 3 --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/<new-name>`
  A stage passes when the command prints `claimed stage: 3`. `--mode isolated` is the final offline-container run (the isolated run is the offline-container proof for a staged build).
- Interface: every endpoint of the stage-3 spec, with statuses, error codes and the `{"error": {"code", "message"}}` shape. The stage-1 and stage-2 requirements continue to apply unchanged; every stage-3 change is an addition on top of stage-2.
- Must work offline: no outbound network at run time; the Dockerfile builds with network and the run has none.

## Assumptions

- A1: Language/framework/storage unrestricted; stage-2's stdlib `http.server` base stays.
- A2: State survives restart: persists to a file inside its working folder, rewritten atomically on every change (stage-1 assumption, unchanged).
- A3: stage-3 is stage-2's code changed, not a new service: Integrator copied `stage-2/` to `stage-3/` (result repo commit a804e34) before PI Lead opened stage-3's spec, and nobody touches `stage-2/` again.
- A4: stage-2's assumptions in stage-2's SPEC.md carry over unless this file changes them.
- A5: The specs of stage 1, 2 and 3 are the only inputs; the shipped scaffold (toy signup/login) is not kept.
- A6: The stage-3 starting policy replaces the stage-2 policy ("A starting policy" section): rule 3's third sentence gates the upgrades, the walk-again / set-of-upgrades loop applies, and the walk re-enters the list after each added upgrade.
- A7: The release's `requires` is stored per-release (as published); the record always shows it, `[]` when there is none. A requirement names a package other than the release's own, at most once per release; the named package need not have a release yet.

## Acceptance criteria

One AC per requirement the spec states (rule 30), grouped under the spec's section headings. Stage-1 and stage-2 requirements continue to apply. Each AC quotes the sentence it comes from, with its section number. The check command is the harness run above; Verifier runs it per approval round, Integrator before [MERGED] with `--mode isolated`.

### Baseline

| AC | Must | Criterion (spec sentence, quoted) | How it is checked |
|----|------|-----------------------------------|-------------------|
| AC1 | Must | "The stage-1 and stage-2 requirements continue to apply, with the changes below." (stage-3, Intro) | harness run (claimed stage: 3) + full stage-2 checks re-run; nothing the stage-1/2 ACs required is weakened |

### Requirements

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC2 | Must | "A release may carry `\"requires\"`: a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions" (stage-3 §Requirements) | harness run; unit checks |
| AC3 | Must | "Ranges are as in §3, in the ecosystem's order (\"Versions\")" (stage-3 §Requirements) | harness run; unit checks |
| AC4 | Must | "A requirement names a package other than the release's own, at most once per release. The package it names need not have a release yet." (stage-3 §Requirements) | harness run; unit checks |
| AC5 | Must | "The release record always shows `requires`, `[]` when there is none." (stage-3 §Requirements) | harness run; unit checks |
| AC6 | Must | "A package **requires** another on a deployment when the release of the version the deployment runs lists it. The requirement **holds** when the deployment runs the required package at a version inside the requirement's range." (stage-3 §Requirements) | harness run; unit checks |

### Top-level packages

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC7 | Must | "A package a deployment runs is **top-level** when no other package the deployment runs requires it." (stage-3 §Top-level packages) | harness run; unit checks |
| AC8 | Must | "Every exposure gains `via`: the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs, including the package itself when it is top-level." (stage-3 §Top-level packages) | harness run; unit checks |
| AC9 | Must | "Each is named by its package name, in package order, without repeats; the list is empty when no top-level package reaches it." (stage-3 §Top-level packages) | harness run; unit checks |

### Plans

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC10 | Must | "After a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds, and so does every requirement on an upgraded package." (stage-3 §Plans, rule 3 of §1) | harness run; unit checks |
| AC11 | Must | "A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure." (stage-3 §Plans, rule 4 of §1) | harness run |
| AC12 | Must | "A deployment's upgrades on one day are carried out at the same time." (stage-3 §Plans) | harness run; unit checks |

### Reading the past

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC13 | Must | "`GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from 0 to the highest accepted `day`." (stage-3 §Reading the past) | harness run; unit checks |
| AC14 | Must | "Anything else is `422 validation_failed`, checked after `limit` and `after`." (stage-3 §Reading the past) | harness run; unit checks |
| AC15 | Must | "With `as_of`, the response shows the fleet as it stood at the end of that day, after every request whose `day` was at most `as_of`, and nothing later: the exposures are those open at the end of that day, with the `version` and `via` they had then." (stage-3 §Reading the past) | harness run; unit checks |
| AC16 | Must | "`exploited` is whether the advisory's `exploited_day` is at most `as_of`, and `overdue` whether `as_of` is greater than `fix_by`." (stage-3 §Reading the past) | harness run; unit checks |
| AC17 | Must | "The summary's `day` is `as_of`, and its counts and `risk` are worked out from those exposures with weights on that day (§11)." (stage-3 §Reading the past) | harness run; unit checks |
| AC18 | Must | "Every other query parameter of `GET /exposures` applies as without `as_of`." (stage-3 §Reading the past) | harness run; unit checks |
| AC19 | Must | "`GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the deployment as it stood at the end of that day: the criticality and windows it had then, what its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null` when there was none)." (stage-3 §Reading the past) | harness run; unit checks |

### Upgrades

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC20 | Must | "`POST /_test/import` also accepts a document exported by the stage-2 service. Its releases require nothing, every package keeps its ecosystem, and the quarter continues from where the export left it." (stage-3 §Upgrades) | harness run; unit checks |
| AC21 | Must | "A response completed before the export is repeated exactly as it was." (stage-3 §Upgrades) | harness run; unit checks |
| AC22 | Must | "After such an import, `as_of` must also be at least the highest `day` the document records; earlier is `422 validation_failed`." (stage-3 §Upgrades) | harness run; unit checks |

### A starting policy

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC23 | Must | "The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it to be added to the plan; the version it moves to is the oldest that closes the exposure and that rule 3 allows. An exposure that no such version closes is passed over." (stage-3 §A starting policy) | harness run; unit checks |
| AC24 | Must | "When a walk adds an upgrade, walk the list again. When a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment, which rule 3 allows to be added to the plan together, would close; add such a set with the fewest upgrades and walk again. Stop when there is none." (stage-3 §A starting policy) | harness run; unit checks |

## Out of scope

- Stage-4 material (nothing in this spec may leak into this stage; nobody opens `stage-4.md` before [STAGE 3 DONE]).
- The dashboard page: stage-2's page is unchanged; stage-3 does not add dashboard elements.
- Held-quarters scoring: the held-quarters key is absent (`harness/keys/exposure-held-quarters.jsonl.gz` missing — see jobs/stage-2/evidence/baseline.txt); the local world_1.py sample quarter is the only measurable number.

## Change log

- 2026-12-16T10:57Z created
