# Tests: Exposure stage 4

Owner: Test Author. Tests come from SPEC.md and PLAN.md interfaces, never from reading the builders' code.

Run everything: `harness/bin/df-check stage-4` (runs `jobs/stage-4/check.sh`; exit 0 only if every group passes)
Run one item: `harness/bin/df-check stage-4 W1` (only the groups of the ACs in W1's Covers column — `T1` covers every AC)

`check.sh` copies the deliverable into a temp dir (off the deliverable folder), starts the
service there with its own process group and `df-offline` when present, then
`tests/suite.py --app <tempdir> --port <port> --only <ACs>` runs each group once and prints
one PASS/FAIL/SKIP/MANUAL line per group. A missing deliverable, an unreachable service, or
a failing Must group makes the suite exit non-zero.

Every stage-4 group deliberately reuses the stage-3 fixture and helpers deliberately (fresh
reset with the same d1/d2 fixtures, the same helper functions, the same tokens and key
style) — only the endpoints and semantics this stage adds are new.

## Continuation (stage-1/2/3 requirements, re-checked — AC1)

Every stage-3 group (which itself re-runs the stage-1/2 groups) is re-run here, grouped
under `AC1`: health, reset, auth, tokens, releases, advisories (incl. exploited flag), scans,
exposures, plans, summary, idempotency, stale_time, validation, export/import (foreign doc →
422), concurrency, restart persistence, ecosystem-on-releases/advisories, unknown ecosystem →
422, ecosystem-scoped package identity, record shapes, ecosystem-then-package ordering,
exposures ecosystem filter, unknown (ecosystem, package, version) scan → 409, the four
ecosystems' version texts and order, same-version semantics, records-as-written, number
definition, shared/plain slots, slots counted not upgrades, yanks (example, errors,
idempotency, exclusion), freezes (example, validation, auth, frozen exclusion), stage-1/stage-2
document import, dashboard, starting policy, releases with `requires` (up to 10, shape rules,
ranges in the ecosystem's order, own/duplicate names, record shape), top-level / `via`, the
`as_of` reads (exposures/summary/deployment), stage-2 document import (with the stage-2
service, real export), completed-response replay after import, `as_of` floor after a stage-2
import, and the stage-3 starting policy (rule 3 gate, rule 4, fewest-upgrade fallback, walk
again, AC12 same-time, the P2 spec example). Nothing those ACs required is weakened; a change
to any of those is a stage-1/2/3 requirement being violated in this stage.

## Amendments and withdrawals (AC2–AC6)

Spec passage (verbatim, stage-4 §Amendments and withdrawals):

> POST /advisories/{advisory_id}/amendments ... An amendment carries `day` and at least one
> of `ranges` and `severity`, each as in §7. From then on, the advisory has the new values.
> POST /advisories/{advisory_id}/withdrawal ... A withdrawal carries `day` only. From then
> on, the advisory exposes nothing. Both take an `Idempotency-Key` as in §12. Amending,
> withdrawing or flagging (§7) a withdrawn advisory is `409 withdrawn`. The advisory record
> shows its current `ranges` and `severity`, and always carries `amended_day` (the day of
> its last amendment, or `null`) and `withdrawn_day` (or `null`).

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC2` | AC2 | amendment carries day + at least one of ranges/severity; current values from then on; severity-only leaves ranges unchanged; ranges-only leaves severity unchanged; 422 on neither / out-of-range severity / bad range order / missing day | 201 / 422, exact record shape |
| `AC3` | AC3 | withdrawal carries day only; the advisory exposes nothing from then on (exposures gone at the withdrawal day, still visible before it); extra fields refused | 200, exact record shape, 422 |
| `AC4` | AC4 | both endpoints require Idempotency-Key (422); same key + same body replays the first response exactly (status, body, raw); same key + different body → 409 | 200 / 422 / 409, exact replay |
| `AC5` | AC5 | amend / withdraw / flag of a withdrawn advisory → 409 `withdrawn` | 409 + code |
| `AC6` | AC6 | record always carries `amended_day` (or null) and `withdrawn_day` (or null), the current ranges/severity after amend and after withdrawal | 200 + record shape |

## Exploits found late (AC7–AC10)

Spec passage (verbatim, stage-4 §Exploits found late):

> POST /advisories/{advisory_id}/exploited ... A flag may carry `since`: the day from which
> the advisory has been exploited, an integer from 0 to the flag's `day`. Anything else is
> `422 validation_failed`. A `since` earlier than the advisory's `published_day` is `409
> before_publication`. The advisory's `exploited_day` becomes `since`; without it, the flag's
> `day`, as in §7.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC7` | AC7 | a flag may carry `since`; the advisory record's `exploited_day` becomes `since` | 200 + record |
| `AC8` | AC8 | anything else for `since` → 422: negative, above the flag's day, as a string, as a float | 422 |
| `AC9` | AC9 | `since` earlier than `published_day` → 409 `before_publication`; `since == published_day` is accepted | 409 + code / 200 |
| `AC10` | AC10 | `exploited_day` becomes `since`; without `since`, the flag's day (both the flag response and the exposure's `exploited` field at the read day) | 200 + exposures |

## Exposures over time (AC11–AC16)

Spec passage (verbatim, stage-4 §Exposures over time):

> Requests are ordered by `day`, and requests with the same `day` by the order the service
> accepted them. A deployment runs, at a moment, what its last scan up to that moment
> reported. An advisory has, at a moment, the `ranges` and `severity` of its last amendment
> up to that moment, or those it was published with. It covers nothing before its
> publication or after its withdrawal. An exposure of a deployment to an advisory runs from
> the moment rule 2 starts to hold until the moment it stops. Its `opened_day` is the day of
> its first moment. Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days
> §9 gives for the advisory's `severity` on the day read. An open exposure is one that holds
> now. "Reading the past" shows each day as it is known now, including what a late scan
> received afterwards says about it.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC11` | AC11 | requests ordered by day, same day by acceptance order — the same-day scan accepted later wins; a scan dated later is later in the ordering | scans + deployment record |
| `AC12` | AC12 | a deployment runs at a moment what its last scan up to that moment reported (late scan visible at an earlier day, later scan wins after it) | deployment as_of |
| `AC13` | AC13 | the advisory has at a moment the ranges/severity of its last amendment up to it; nothing before publication, nothing after withdrawal | exposures as_of, exact fix_by |
| `AC14` | AC14 | the exposure runs from the first moment rule 2 holds to the moment it stops; `opened_day` = the day of the first moment (a late scan opens the exposure earlier) | exposures as_of |
| `AC15` | AC15 | `fix_by` = `opened_day` + days §9 gives for the severity on the day read (published vs amended) | exposures as_of, exact fix_by |
| `AC16` | AC16 | an open exposure is one that holds now; the past read shows the day as it is known now, including a late scan received afterwards (empty past, open now) | exposures/summary as_of |

## Late scans (AC17–AC19)

Spec passage (verbatim, stage-4 §Late scans):

> A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is `409
> stale_time`. Every other request keeps §3's rule. A scan with a lower `day` than another
> scan of the same deployment changes what that deployment runs only until the later scan.
> `last_scan_day` is the highest `day` among the deployment's scans.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC17` | AC17 | a scan exactly 14 days lower is accepted; 15 days lower → 409 `stale_time`; every other request keeps §3's rule (an amendment with a lower day → 409 `stale_time`) | 200 / 409 + code |
| `AC18` | AC18 | a lower-day scan changes what the deployment runs only until the later scan (empty exposure at the late scan's day, reopened from the later scan's day on) | exposures as_of |
| `AC19` | AC19 | `last_scan_day` = the highest `day` among the deployment's scans (not the last scan's day) | deployment record |

## Reading what was known (AC20–AC21)

Spec passage (verbatim, stage-4 §Reading what was known):

> `GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from
> `as_of` up to the highest accepted `day`. Anything else, or `known` without `as_of`, is
> `422 validation_failed`, checked after `as_of`. With `known`, the response shows day
> `as_of` as the service knew it at the end of day `known`: as if the only requests made
> were those it accepted before it first accepted a request with a `day` greater than
> `known`.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC20` | AC20 | `known` accepted with `as_of`; `known` < `as_of`, `known` > highest accepted day, or `known` without `as_of` → 422; `as_of` checked first | 200 / 422 |
| `AC21` | AC21 | the prefix: with `known`, the response shows day `as_of` as the service knew it at the end of day `known` (a flag beyond `known` invisible, inside the prefix visible) | exposures/summary as_of + known |

## Accepted risk (AC22–AC30)

Spec passage (verbatim, stage-4 §Accepted risk):

> POST /acceptances ... team (own deployments), ops. `until` is a day, at least `day`. An
> unknown deployment, or another team's to a team, is `404 not_found`. An advisory to which
> the deployment has no open exposure, including an unknown one, is `409 not_exposed`. An
> acceptance is idempotent as in §12. An exposure is **accepted** on a day when an acceptance
> of its deployment and advisory has `from` at most that day and `until` at least that day.
> Every exposure record carries `accepted_until`: the highest `until` among the acceptances
> covering the day read, or `null`. On a day it is accepted, an exposure is not `overdue`
> and its weight (§11) is 0. Rule 4 does not count an exposure accepted on the plan's day.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC22` | AC22 | `POST /acceptances`: team (own deployments) or ops; body `{deployment_id, advisory_id, until, day}`; `201 {"acceptance": {deployment_id, advisory_id, from, until}}`; `from` is the day the request carried | 201 + exact shape |
| `AC23` | AC23 | `until` is a day, at least `day` → else 422 (`until < day` → 422; `until == day` → 201; `until` as a string → 422) | 201 / 422 |
| `AC24` | AC24 | unknown deployment → 404 `not_found`; another team's deployment to a team → 404 `not_found`; the 404 wins over the advisory check | 404 + code |
| `AC25` | AC25 | no open exposure (deployment past the range) → 409 `not_exposed`; an unknown advisory → 409 `not_exposed` | 409 + code |
| `AC26` | AC26 | idempotent as in §12: same key + same body replays the first response exactly (status, body, raw); same key + different body → 409 | 201 / 409, exact replay |
| `AC27` | AC27 | an exposure is accepted on a day when `from` ≤ day ≤ `until` (`accepted_until` on the exposure; days before the acceptance → `accepted_until` null) | exposures as_of + known |
| `AC28` | AC28 | every exposure record carries `accepted_until` (highest `until` covering the day read, or null) | exposures body |
| `AC29` | AC29 | on an accepted day an exposure is not `overdue` and its weight (§11) is 0 (summary: `overdue` 0, `risk` 0) | summary as_of |
| `AC30` | AC30 | rule 4 does not count an exposure accepted on the plan's day (the plan is empty; the exposure is left off the list) | plan 201, exact upgrades |

## Upgrades that fail (AC31)

Spec passage (verbatim, stage-4 §Upgrades that fail):

> A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran
> before, and the scanner reports a change only when there is one (§8).

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC31` | AC31 | a plan changes nothing but the plan itself: the deployment record and the exposures list are identical before and after `POST /plans` (a structural check — there is no code path) | 201 + before/after equality |

## Upgrades (AC32)

Spec passage (verbatim, stage-4 §Upgrades):

> `POST /_test/import` also accepts a document exported by the stage-3 service. Its
> advisories were never amended or withdrawn, there are no acceptances, and the quarter
> continues from where the export left it. A response completed before the export is repeated
> exactly as it was. After such an import, a scan dated before the highest `day` the document
> records is `409 stale_time`, and `known` must also be at least that day; earlier is `422
> validation_failed`.

**AC32 is not a check.sh group** — the stage-4 harness run is the gate (Verifier, Integrator,
PI Lead). There is no unit check; the harness run is the only executable form of the
requirement and is printed as `MANUAL AC32`.

## A starting policy (AC33)

Spec passage (verbatim, stage-4 §A starting policy):

> The policy of stage 3 applies, with every open exposure accepted on the plan's day left
> off the list.

| Group | AC | What it checks | How |
|-------|----|----------------|-----|
| `AC33` | AC33 | the accepted exposure (plan's day covered) is left off the list — empty plan; an exposure not accepted on the plan's day is still in the plan | plan 201, exact upgrades |

## Current failures / known state

- The deliverable is stage-3's service copied in; stage-4 parts are not built yet (W1–W6
  pending), so every stage-4 group fails loudly until the parts land. The suite is
  expected to fail with non-zero exit until then.

## Test corrections

(When a test was wrong rather than the code: what changed and why.)

- 2026-12-16 (Test Author): initial suite written from SPEC.md and PLAN.md; no corrections yet.
