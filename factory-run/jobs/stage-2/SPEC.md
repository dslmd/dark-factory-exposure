# Exposure stage 2

Job: `jobs/stage-2/`   Started: 2026-12-16T05:46Z   Time budget: 60 h (whole 4-stage build, started 2026-12-16T01:35Z; stage 2 started 2026-12-16T05:46Z)   Owner of this file: PI Lead
Status: DONE 2026-12-16T10:56Z

## Request (the person's words, verbatim)

> Staged build (team rules, Part 3). Build the exposure track's service one stage at a time, four stages, and finish without asking me anything. ... Stage 2 spec at challenges/exposure/spec/stage-2.md. Deliver stage-2 in the result repository <result>/stage-2/, built and served on its own.

## Deliverable

- Path: `/Users/yuweisun/dark-factory/hack/band-work/result/stage-2/` — the request's stage-2 folder, holding the service's source (stage-1 copied in, then changed), a `Dockerfile` and a `RUN.md`. Counted from the workspace root, not from this job folder.
- How to run it: `docker build -t exposure-stage-2 .` then `docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-2` (plain `RUN.md` command, no manual setup).
- Harness command (from the working folder, one at a time):
  `cd /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage 2 --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/<new-name>`
  A stage passes when the command prints `claimed stage: 2`. `--mode isolated` is the final offline-container run (the isolated run is the offline-container proof for a staged build).
- Interface: every endpoint of the stage-2 spec, with statuses, error codes and the `{"error": {"code", "message"}}` shape. The stage-1 ACs continue to apply unchanged; every stage-2 change is an addition on top of stage-1.
- Must work offline: no outbound network at run time; the Dockerfile builds with network and the run has none.

## Assumptions

- A1: Language/framework/storage unrestricted; stage-1's stdlib `http.server` base stays.
- A2: State survives restart: persists to a file inside its working folder, rewritten atomically on every change (stage-1 assumption, unchanged).
- A3: stage-2 is stage-1's code changed, not a new service: Integrator copied `stage-1/` to `stage-2/` (result repo commit e6989fd) before PI Lead opened stage-2's spec, and nobody touches `stage-1/` again.
- A4: stage-1's assumptions in stage-1's SPEC.md carry over unless this file changes them.
- A5: The specs of stage 1 and stage 2 are the only inputs; the shipped scaffold (toy signup/login) is not kept.

## Acceptance criteria

One AC per requirement the spec states (rule 30), grouped under the spec's section headings. Stage-1 requirements continue to apply. Each AC quotes the sentence it comes from. The check command is the harness run above; Verifier runs it per approval round, Integrator before [MERGED] with `--mode isolated`. The dashboard page is judged by Verifier from the served page (data-testid / visual check), not from the check command alone.

### Stage-1 requirements continue to apply

| AC | Must | Criterion (spec sentence, quoted) | How it is checked |
|----|------|-----------------------------------|-------------------|
| AC1 | Must | "The stage-1 requirements continue to apply, with the changes below." (stage-2, Intro) | harness run (claimed stage: 2) + full stage-1 checks re-run; nothing the stage-1 ACs required is weakened |

### Ecosystems

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC2 | Must | "Every package belongs to an ecosystem: `plain`, `wren`, `heron` or `crane`. A package is its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages, each with its own releases and advisories. A deployment may run both." (stage-2 §Ecosystems) | harness run; unit checks |
| AC3 | Must | "A release, an advisory and each entry of a scan's `packages` may carry `ecosystem`. Without it, the package is in `plain`. Any other value is `422 validation_failed`." (stage-2 §Ecosystems) | harness run; unit checks |
| AC4 | Must | "Wherever §1-§14 speak of a package, they mean a package in its ecosystem." (stage-2 §Ecosystems, with stage-1 §§1-14) | harness run |
| AC5 | Must | "Every record that names a package carries its ecosystem beside it" — release `{"release": {"ecosystem", "package", "version", "day"}}`, advisory `{"advisory_id", "ecosystem", "package", ...}`, deployment `{..., "packages": [{"ecosystem", "package", "version"}]}`, exposure `{"deployment_id", "advisory_id", "ecosystem", "package", ...}`, plan upgrades `{"deployment_id", "ecosystem", "package", "version"}` (stage-2 §Ecosystems) | harness run; unit checks |
| AC6 | Must | "A deployment's `packages` are in order of ecosystem name, then package name, each compared as a string (§3)." (stage-2 §Ecosystems) | harness run; unit checks |
| AC7 | Must | "`GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of packages in that ecosystem. Any other value is `422 validation_failed`." (stage-2 §Ecosystems) | harness run; unit checks |

### Versions

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC8 | Must | "Each ecosystem has its own version text and its own order... text that is not a version of the package's ecosystem, or is longer than 64 characters, is `422 validation_failed`. A range's bounds are in its advisory's ecosystem." (stage-2 §Versions) | harness run; unit checks |
| AC9 | Must | "Two versions are **the same version** when neither is older than the other, even when they are written differently. Every rule that compares versions uses this order, and every rule about a released version means the same version, not the same text." (stage-2 §Versions) | harness run; unit checks |
| AC10 | Must | "Records keep a version as the request that gave it wrote it: a release as released, ranges as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote them, and an upgrade as the plan wrote it." (stage-2 §Versions) | harness run; unit checks |
| AC11 | Must | "Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no leading zero (`0` itself is allowed). Strings compare character by character as in §3." (stage-2 §Versions) | harness run; unit checks |
| AC12 | Must | "### plain — As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by component." (stage-2 §Versions) | harness run; unit checks |
| AC13 | Must | "### wren — `MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+` and build metadata: `1.4.0`, `1.4.0-rc.2`, `1.4.0+exp.7`, `1.4.0-rc.2+exp.7`." with MAJOR/MINOR/PATCH as numbers, a pre-release identifiers (one or more of `0-9 A-Z a-z -`, dots between) and build metadata likewise, numeric pre-release identifiers as numbers / other identifiers alphanumeric, and the four-rule comparison (1: MAJOR.MINOR.PATCH; 2: version without pre-release newer; 3: identifier-by-identifier at first pair that differs (numeric-as-number, alphanumeric-as-string, numeric newer); a pre-release all of whose identifiers equal the first identifiers of a longer one is older; 4: build metadata ignored). (stage-2 §Versions) | harness run; unit checks |
| AC14 | Must | "### heron — An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`, `2.0rc1`, `2.0.post3`, `3.1.dev0`." with the epoch (number, default 0), release (one to five numbers separated by dots), suffix (`a`/`b`/`rc` + number, or `.post`/`.dev` + number; nothing else may follow the release), and the four-rule comparison (1: epoch; 2: release component by component as numbers, the shorter taken as followed by zeros; 3: `.dev` older than `a`, older than `b`, then `rc`, then no suffix, then `.post`; 4: two suffixes of the same kind, by their number). (stage-2 §Versions) | harness run; unit checks |
| AC15 | Must | "### crane — An optional epoch and `:`, then an upstream part, then optionally `-` and a revision: `1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`." with the epoch (number, default 0), upstream part (starts with a digit; one or more of `0-9 A-Z a-z . + ~`; digit runs ≤ 9 digits, may have leading zeros), revision (same shape; default 0; one or more), and the comparison (epoch, then upstream parts, then revisions; parts split from the left into alternating non-digit/digit runs (a run of not-digits then a run of digits, perhaps empty, to the end); runs compare in turn at first pair that differs — two digit runs as numbers (empty = 0), two non-digit runs character by character with `~` older than end-of-run, which is older than any letter, letters older than `.`, `.` older than `+`; letters compare as strings). (stage-2 §Versions) | harness run; unit checks |

### Plans

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC16 | Must | "In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take one slot together, on however many deployments. Each upgrade of a `plain` package takes a slot of its own." (stage-2 §Plans) | harness run; unit checks |
| AC17 | Must | "Rules 3 and 4 of §1 count slots, not upgrades: 3. … A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment and package. 4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure." (stage-2 §Plans) | harness run |

### Yanked releases

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC18 | Must | "POST /yanks (feed) `{\"ecosystem\": \"heron\", \"package\": \"libz\", \"version\": \"2.0.0\", \"day\": 9}` → `200 {\"yank\": {\"ecosystem\": \"heron\", \"package\": \"libz\", \"version\": \"2.0\", \"day\": 9}}`." (stage-2 §Yanked releases) | harness run; unit checks |
| AC19 | Must | "The feed yanks a release that should no longer be installed. `ecosystem` is optional, as for a release; `version` names a released version, and the answer names that release as it was released. A version that has not been released is `409 unknown_release`; a release already yanked is `409 already_yanked`." (stage-2 §Yanked releases) | harness run; unit checks |
| AC20 | Must | "A yank takes an `Idempotency-Key` as in §12." (stage-2 §Yanked releases) | harness run |
| AC21 | Must | "From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released versions that are not yanked. A scan may still report a yanked release." (stage-2 §Yanked releases) | harness run |

### Freezes

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC22 | Must | "POST /freezes (team own deployments, ops) `{\"deployment_id\": \"d1\", \"from\": 12, \"until\": 15, \"day\": 10}` → `201 {\"freeze\": {\"deployment_id\": \"d1\", \"from\": 12, \"until\": 15, \"day\": 10}}`." (stage-2 §Freezes) | harness run; unit checks |
| AC23 | Must | "`from` is a day, at least `day`; `until` is a day, at least `from`." (stage-2 §Freezes) | harness run |
| AC24 | Must | "An unknown deployment, or another team's to a team, is `404 not_found`. A freeze takes an `Idempotency-Key` as in §12." (stage-2 §Freezes) | harness run |
| AC25 | Must | "A deployment is frozen on every day from `from` to `until` of each of its freezes. On a day it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1)." (stage-2 §Freezes) | harness run |

### Upgrades (state transfer)

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC26 | Must | "`POST /_test/import` also accepts a document exported by the stage-1 service. Every package in it is in `plain`, and the quarter continues from where the export left it. A response completed before the export is repeated exactly as it was." (stage-2 §Upgrades) | harness run; unit checks |

### Dashboard

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC27 | Must | "`GET /dashboard` serves a page for the operations team and needs no token. It is served by the service itself and loads nothing from any other host. Server-side and client-side rendering are both permitted." (stage-2 §Dashboard) | harness run + page check (no outside requests, page loads) |
| AC28 | Must | "The page must expose the `data-testid` attributes" — `dashboard-token` (text input), `dashboard-open` (button; reads the fleet with the token in `dashboard-token` and shows it), `dashboard-refresh` (button; reads the fleet again, keeping the token and the ecosystem filter), `dashboard-error` (visible, with a message, when the token is not the ops token; no part of the fleet shown with it; absent or hidden otherwise), `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` (the five `GET /summary` fields, each a plain decimal integer), `exposures-ecosystem` (`select` with five options: the empty string (every ecosystem) and the four ecosystems; choosing one shows the matching exposures), `exposures` (container; its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order), `exposure-{deployment_id}/{advisory_id}` (one exposure's row), `exposure-{deployment_id}/{advisory_id}-package` (the ecosystem and the package, as `heron libz`), `-version` (the exposure's `version`), `-due` (the exposure's `fix_by`, as a plain decimal integer), `-state` (`exploited` when the exposure is exploited, else `overdue` when it is overdue, else `open`). (stage-2 §Dashboard) | Verifier: page check on the served page, by data-testid |
| AC29 | Must | "Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible." (stage-2 §Dashboard) | Verifier: page check on the served page |
| AC30 | Must | "Additional elements are permitted and the visual design is the team's choice." (stage-2 §Dashboard) | — (permitted; not a failure condition) |

### A starting policy

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC31 | Must | "The policy of §14 applies, with every package in its ecosystem, every version compared in that ecosystem's order, slots counted as in 'Plans', no deployment frozen on the plan's day and no yanked release. The version an upgrade moves to is the oldest that closes the exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure that no such version closes is passed over, and the walk goes on to the end of the list. The upgrade it adds names the release as it was released." (stage-2 §A starting policy) | harness run; world_1.py before/after (same inputs) |

### Harness / delivery

| AC | Must | Criterion | How it is checked |
|----|------|-----------|-------------------|
| AC32 | Must | "The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>` and a port mapping, and only its HTTP behaviour is exercised." and the harness command must print `claimed stage: 2`. (stage-2 Intro; stage-1 §2) | `cd <working folder> && .venv/bin/python -m harness run --track exposure --repo <result> --stage 2 --out <new-name>` prints `claimed stage: 2` (exit 0); `--mode isolated` is the final offline run before [MERGED] |

## Out of scope

Stages 3–4 (all four stages are built, each on its own spec); any change to stage-1 or to earlier stages; any dashboard beyond what the spec requires.

## Change log

- 2026-12-16T05:46Z created (staged build, result repo stage-2/)
