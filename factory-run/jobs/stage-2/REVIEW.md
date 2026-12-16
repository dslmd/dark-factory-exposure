# Review: Exposure stage 2

Owner: Verifier, the only quality gate. One row per acceptance criterion; update the row on every verdict.

| AC | Verdict | Item | Evidence (command → exit code, screenshot or log path) | Time |
|----|---------|------|---------------------------------------------------------|------|





| AC1 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` → exit 0 (evidence: jobs/stage-2/evidence/20261216T080640Z-W1.log). Health/reset/auth/tokens/releases/advisories/scans/exposures/summary/idempotency/stale/validation/concurrency/restart-persistence all PASS; export/import PASS (import 204 after W6 parts on disk). Harness run per the request command: `python -m harness run --track exposure --repo <result> --stage 2 --out checks-exposure/s2-verifier-2` → "stage 1: pass; stage 2: fail (dashboard only — W7 unbuilt); stage 3: fail (not built); claimed stage: 2 on the shipped checks; highest contiguous: 1" (evidence: checks-exposure/s2-verifier-2). [MANUAL] stage-1 requirements via the harness run — Verifier (this verdict). | 2026-12-16T08:10Z |
| AC2 | APPROVED | W2 | `harness/bin/df-check stage-2 W2` → exit 0 (evidence: jobs/stage-2/evidence/20261216T073310Z-W2.log). Nested store by ecosystem; plain/wren/heron libz released as three packages; re-release of the same version written differently → 409 already_released; advisory explicit + default plain. sha256: releases.py 12f716ef82a4de742fc8acbb608dc80ee270d259d59a2bd5640b248a32414ac6, advisories.py 996b884f5a7fd4716465e99191565eaf5ed7ed2d3bb8b71819c945287d5441d2. | 2026-12-16T07:40Z |
| AC3 | APPROVED | W2 | `harness/bin/df-check stage-2 W2` → exit 0 (same log). Unknown ecosystem → 422: release, advisory, scan (via W3/W4 parts on disk), yank. hashes as above. | 2026-12-16T07:40Z |
| AC4 | APPROVED | W5 | `harness/bin/df-check stage-2 W5` → exit 0 (evidence: jobs/stage-2/evidence/20261216T075856Z-W5.log). Package = ecosystem and name — plain advisory not blind to wren libz. sha256: parts/plans.py 5ee89b640b4533fb11c9812a73dd9c212fa1e5ce35e0f1da55555f253b29b11c. | 2026-12-16T07:58Z |
| AC5 | APPROVED | W7 | df-check stage-2 W7 → exit 0 (evidence: jobs/stage-2/evidence/20261216T082243Z-W7.log) — every package-naming record carries its ecosystem. | 2026-12-16T08:30Z |
| AC6 | APPROVED | W4 | `harness/bin/df-check stage-2 W4` → exit 0 (evidence: jobs/stage-2/evidence/20261216T074553Z-W4.log). Packages sorted by ecosystem name then package name (string compare), as stored and returned (crane/b, plain/a, wren/b). sha256: deployments.py 9b970135f52c885939eba8fabfab81e25924dc119c61f66f42e2c564a64cad41, exposures.py ae01af31009dcdb229ba7f31519cf302c8fd2a382095b989da617391c88e3f93. | 2026-12-16T07:50Z |
| AC7 | APPROVED | W4 | `harness/bin/df-check stage-2 W4` → exit 0 (same log). GET /exposures optional ecosystem param: wren→A2, plain→A1, crane→empty, bogus→422; unknown (ecosystem, package, version) scan → 409. | 2026-12-16T07:50Z |
| AC8 | APPROVED | W2 | `harness/bin/df-check stage-2 W2` → exit 0 (same log). Per-ecosystem texts (plain/wren/heron/crane all accepted) >64 chars → 422; wrong-shape → 422; wren text on plain → 422; wren range on a heron advisory → 422. | 2026-12-16T07:40Z |
| AC9 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` group "AC9 same version, different text: wren build-meta, heron padding, crane revisions" → PASS (evidence: jobs/stage-2/evidence/20261216T070858Z-W1.log). Same-version semantics across all four ecosystems via the release endpoint. | 2026-12-16T07:10Z |
| AC10 | APPROVED | W7 | df-check stage-2 W7 → exit 0 (same log) — records keep versions as written (release, ranges, packages, exposure). | 2026-12-16T08:30Z |
| AC11 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` group "AC11 number definition: leading zero, 10 digits" → PASS (evidence: jobs/stage-2/evidence/20261216T070858Z-W1.log). Leading-zero plain components, 10-digit components, heron leading-zero epoch → 422; wren rc accepted. | 2026-12-16T07:10Z |
| AC12 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` → exit 0 (evidence: jobs/stage-2/evidence/20261216T080640Z-W1.log). Plain: MAJOR.MINOR.PATCH, component-wise order — PASS. | 2026-12-16T07:58Z |
| AC13 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` → exit 0 (evidence: jobs/stage-2/evidence/20261216T080640Z-W1.log). Wren text validation: PASS; plan-upgrade assertion (wren 1.4.0 newer than 1.4.0-rc.2) — PASS after [SUITE READY] (fixture now releases 1.4.0). | 2026-12-16T08:10Z |
| AC14 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` → exit 0 (same log). Heron text validation: PASS; plan-upgrade assertion (2.0.post1 closes range) — PASS after [SUITE READY] (fixture now releases 2.0.post1). | 2026-12-16T08:10Z |
| AC15 | APPROVED | W1 | `harness/bin/df-check stage-2 W1` group "AC15 crane: text + order (epoch, upstream runs)" → PASS (evidence: jobs/stage-2/evidence/20261216T070858Z-W1.log). All plain/wren/heron/crane texts, 64-char limit, and crane ordering (epoch, alternating runs, revision) via the release endpoint. | 2026-12-16T07:10Z |
| AC16 | APPROVED | W5 | `harness/bin/df-check stage-2 W5` → exit 0 (same log). Shared slots for wren/heron/crane package+version (same version across deployments → one slot); each plain upgrade takes its own slot. | 2026-12-16T07:58Z |
| AC17 | APPROVED | W5 | `harness/bin/df-check stage-2 W5` → exit 0 (same log). Slots counted not upgrades — 0 slots → empty plan. | 2026-12-16T07:58Z |
| AC18 | APPROVED | W3 | `harness/bin/df-check stage-2 W3` → exit 0 (evidence: jobs/stage-2/evidence/20261216T074142Z-W3.log). 200 with the yank record, version named as the released text (heron 2.0.0 → 200 naming 2.0); Idempotency-Key §12. sha256: parts/yanks.py 98ac3b18a609b18f360d1f688679d35ca51964ed441120a35bbcdffa12f036f8. | 2026-12-16T07:45Z |
| AC19 | APPROVED | W3 | `harness/bin/df-check stage-2 W3` → exit 0 (same log). Unknown version → 409 unknown_release; re-yank → 409 already_yanked (same-version match against the ecosystem's releases map). | 2026-12-16T07:45Z |
| AC20 | APPROVED | W3 | `harness/bin/df-check stage-2 W3` → exit 0 (same log). Missing/invalid Idempotency-Key → 422; replay → first response exact. | 2026-12-16T07:45Z |
| AC21 | APPROVED | W5 | `harness/bin/df-check stage-2 W5` → exit 0 (same log). Yanked release excluded from plans (rule 3); scan may still report it. | 2026-12-16T07:58Z |
| AC22 | APPROVED | W4 | `harness/bin/df-check stage-2 W4` → exit 0 (same log). POST /freezes 201 with exact body (deployment_id, from, until, day). | 2026-12-16T07:50Z |
| AC23 | APPROVED | W4 | `harness/bin/df-check stage-2 W4` → exit 0 (same log). from < day → 422; until < from → 422. | 2026-12-16T07:50Z |
| AC24 | APPROVED | W4 | `harness/bin/df-check stage-2 W4` → exit 0 (same log). 404 unknown deployment and other-team deployment (team caller); missing Idempotency-Key → 422; replay of first response → exact. | 2026-12-16T07:50Z |
| AC25 | APPROVED | W5 | `harness/bin/df-check stage-2 W5` → exit 0 (same log). Deployment frozen on the plan day excluded from plans. | 2026-12-16T07:58Z |
| AC26 | APPROVED | W6 | `harness/bin/df-check stage-2 W6` → exit 0 (evidence: jobs/stage-2/evidence/20261216T081608Z-W6.log). Stage-1 document import (every package → plain; 204; exposure/deployment packages normalized); stage-2 document import as-is (204). sha256: parts/state_transfer.py e4bd177378dbb9ba4629378963c7ac003930f699c5d482b111a9f9d571af4852. | 2026-12-16T08:15Z |
| AC27 | APPROVED | W7 | df-check stage-2 W7 → exit 0 (same log). GET /dashboard 200, controls (dashboard-token/open/refresh/ecosystem select with 5 options, exposures container), no summary-*/exposure-* before open, no external refs, no JS errors (web-check: loaded, 0 js errors, 0 outside requests). sha256: parts/dashboard.py 397db83a3d6373ac52846998d56871f3f586f7847b02cb9f74ae4040f6d31460 (polished — [W7 RE-APPROVED] with this hash; pre-fix 83587823… committed separately). | 2026-12-16T08:40Z |
| AC28 | APPROVED | W7 | Manual page check (Verifier, own browser run): raw page shows controls only; after Open (ops-token), summary-day/open-exposures/overdue/exploited-open/risk (decimal integers: 2, 2, 0, 0, 525) render, one exposure-<did>/<aid> row per exposure with -package/-version/-due/-state (plain libz 1.0.0 due 9 open; wren libz 2.0.0 due 32 open); ecosystem filter (wren → 1 row; crane → 0 rows + empty note). Evidence: scratch/verifier/w7/fleet-open.png, fleet-wren.png, fleet-raw.png | 2026-12-16T08:35Z |
| AC29 | APPROVED | W7 | Manual page check (Verifier): bad token → error shown ("Cannot read the fleet: unauthenticated — unauthenticated"), fleet hidden, empty-note hidden; empty token → local error "Enter the ops token and press Open.". Evidence: scratch/verifier/w7/error-bad-token.png | 2026-12-16T08:35Z |
| AC30 | NOTE | W7 | Manual page check (Verifier, not a failure condition): additional elements permitted (h1, controls, empty-note). Screenshots in scratch/verifier/w7/. | 2026-12-16T08:35Z |
| AC31 | APPROVED | W5 | `harness/bin/df-check stage-2 W5` → exit 0 (same log). Starting policy: per-ecosystem compare, oldest closing, released text. | 2026-12-16T07:58Z |









## Harness run (request's check command, W7 approval round)

`cd hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo hack/band-work/result --stage 2 --out hack/band-work/checks-exposure/s2-verifier-3` → stage 1: **pass**; stage 2: **pass**; stage 3: fail (not built — expected); **highest contiguous: 2**; "claimed stage: 2 on the shipped checks". Evidence: hack/band-work/checks-exposure/s2-verifier-3/ (report.json, stage-1.log, stage-2.log, stage-3.log).

Prior runs: s2-verifier-2 (W1 approval round): stage 1 pass, stage 2 fail (dashboard), highest contiguous 1. s2-verifier-1 (W2 approval round): stage 1 fail (plans), stage 2 fail (plans/dashboard), highest contiguous 0.

The request's gate prints `claimed stage: 2` — stage-2 requirements are green on the shipped checks. The Integrator re-runs this with `--mode isolated` at [MERGED] (harnessed at the Integrator level).


## P1 — example-exact groups (test-author, test suite polish)

| AC | Verdict | Item | Evidence | Time |
|----|---------|------|----------|------|
| AC5 | APPROVED | P1 | `harness/bin/df-check stage-2 P1` → exit 0 (evidence: jobs/stage-2/evidence/20261216T092845Z-P1.log). Example: spec §Ecosystems record shapes exactly as printed — release body `{"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}}` (exact equality), advisory `advisory_id`/`ecosystem`/`package`, deployment packages entry `{"ecosystem": "heron", "package": "libz", "version": "1.9"}` (exact), exposure `deployment_id`/`advisory_id`/`ecosystem`/`package`, plan upgrade record `{"deployment_id": "d1", "ecosystem": "heron", "package": "libz", "version": "2.0"}` (exact). sha256: tests/suite.py edc0c39321cceac9cfed7f7f25c94fdd26058377723a76e609348c1346461ce7; check.sh e7fe55c2ff16e07dab180d7ee9a4cd4caf756764d100b3ad02d487b3583c4bfd; TESTS.md 676322cb7e313ec83b91460b58ef6c358d60c3395c27962a84d25e7fd46172c6 | 2026-12-16T09:28Z |
| AC16 | APPROVED | P1 | `harness/bin/df-check stage-2 P1` → exit 0 (same log). Example: heron libz 2.0 on d1,d2,d3 one slot; heron libz 2.1 on d4 second; crane libz 2.0 third — asserted at slots=1/2/3 (reset per slots), upgrade records shape-exact. | 2026-12-16T09:28Z |
| AC18 | APPROVED | P1 | `harness/bin/df-check stage-2 P1` → exit 0 (same log). Example: heron 2.0.0 yanked → `200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}` (exact). | 2026-12-16T09:28Z |
| AC22 | APPROVED | P1 | `harness/bin/df-check stage-2 P1` → exit 0 (same log). Example: freeze → `201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}` (exact). | 2026-12-16T09:28Z |

## P2a — mistake surface (builder-a, polish)

| AC | Verdict | Item | Evidence | Time |
|----|---------|------|----------|------|
| AC3 | APPROVED | P2a | `harness/bin/df-check stage-2 P2a` → exit 0 (evidence: jobs/stage-2/evidence/20261216T093417Z-P2a.log). Unknown ecosystem → 422 on release/advisory/scan/yank; full suite exit 0 (evidence: jobs/stage-2/evidence/20261216T093443Z-all.log). sha256: versions.py 38239e83320b56c668f99559cd1694c72976fc0ba9cf0ea8a3f0dbc3e155a00a; app.py 38ddac2723cafbce24f9ddbbe543e3251ad238cd3f69276d0213395bee612f90 (unchanged). | 2026-12-16T09:33Z |
| AC8 | APPROVED | P2a | same log — >64-char / wrong-shape version per ecosystem → 422; wren text on a plain package → 422; wren range on a heron advisory → 422. | 2026-12-16T09:33Z |
| AC11 | APPROVED | P2a | same log — number definition: leading zero / 10 digits → 422; versions.py now `re.fullmatch(r"[0-9]+", text)` (Unicode digits rejected). | 2026-12-16T09:33Z |

## P2b — mistakes in yanks/freezes (builder-b, polish)

| AC | Verdict | Item | Evidence | Time |
|----|---------|------|----------|------|
| AC18 | APPROVED | P2b | `harness/bin/df-check stage-2 P2b` → exit 0 (evidence: jobs/stage-2/evidence/20261216T093914Z-P2b.log). 200 naming the released version. sha256: parts/yanks.py 98ac3b18a609b18f360d1f688679d35ca51964ed441120a35bbcdffa12f036f8; parts/deployments.py 3595a152355828c75361b4349b713bd0295d009ea6d51710003ab4cb982efa1d. | 2026-12-16T09:39Z |
| AC19 | APPROVED | P2b | same log — unreleased → 409 unknown_release; already-yanked → 409 already_yanked. | 2026-12-16T09:39Z |
| AC22 | APPROVED | P2b | same log — POST /freezes 201 exact body. | 2026-12-16T09:39Z |
| AC23 | APPROVED | P2b | same log — from < day → 422; until < from → 422. | 2026-12-16T09:39Z |
| AC24 | APPROVED | P2b | same log — unknown/other-team deployment → 404 not_found (stored, replayable §12); missing Idempotency-Key → 422; replay → 201 exact. W4 regression check: `df-check stage-2 W4` → exit 0 (evidence: jobs/stage-2/evidence/20261216T093918Z-W4.log). | 2026-12-16T09:39Z |

## P3 — sample-quarter loss improvement (builder-a, polish)

| AC | Verdict | Item | Evidence | Time |
|----|---------|------|----------|------|
| AC16 | APPROVED | P3 | `harness/bin/df-check stage-2 P3` → exit 0 (evidence: jobs/stage-2/evidence/20261216T103315Z-P3.log); full suite exit 0 (evidence: jobs/stage-2/evidence/20261216T105014Z-all.log). sha256: parts/plans.py 1c23962e6f9588753bf2296d15e5fb4f258ad5a7bcf6badd59142b1868e8eab8. | 2026-12-16T10:40Z |
| AC17 | APPROVED | P3 | same log — slots counted not upgrades (slots=0 → empty plan). | 2026-12-16T10:40Z |
| AC31 | APPROVED | P3 | same log — starting policy: per-ecosystem compare, oldest closing, released text. Fresh scratch copies from the deliverable (state.json removed), audit clean both runs; world_1.py with seeds 1 and 2 (deployments=200, teams=8, packages=60, advisories=400, days=90, .venv/bin/python, PYTHONPATH=challenges/exposure/test): BEFORE (starting policy 5ee89b64…, matches baseline.txt): seed 1 71,929,400; seed 2 71,666,129. AFTER (grouped policy 1c23962e…) — re-measured by Verifier on the same inputs: seed 1 45,985,099 (−36.1%, −25.9M; 90d, 5110 calls, audit passed); seed 2 36,664,172 (−48.9%, −35.0M; 90d, 5096 calls, audit passed). Scratch copies used for the AFTER runs were fresh from `result/stage-2/` (plans.py sha256 1c23962e…) with state.json removed. Numbers quoted in HANDOFF.md and reproduced independently, equal. | 2026-12-16T10:40Z |
