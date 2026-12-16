# Plan: Exposure stage 2

Owner: Architect. Source of truth for work items, file ownership and interfaces. Builders edit only the files listed for their own items.

All paths in this file, HANDOFF.md and check.sh are relative to the job folder `jobs/stage-2/`. The deliverable is `<result>/stage-2/` (`/Users/yuweisun/dark-factory/hack/band-work/result/stage-2/`) — in this file, `<path>` means a deliverable-relative path inside `result/stage-2/`. Stage-1's requirements continue to apply unchanged (its ACs are re-checked by this stage's full suite and the harness run, not re-planned here).

## Approach

Recipe: `harness/patterns/program.md` (local HTTP service). Stage-2 = stage-1's code (the `result/stage-2/` copy of `stage-1/`, committed in the result repo as `e6989fd`) changed in place:

- `versions.py` (new, W1): per-ecosystem version machinery — the four ecosystems (`plain`, `wren`, `heron`, `crane`) with their own version text and total order, and the `ecosystem` field, plus `ecosystem`-aware range containment and the ≤64-char version rule. W1 wires it into app.py; every part calls `parse_version(text, ecosystem)`.
- `app.py` (W1): the route table, `load_parts` (now includes `parts.yanks`, `parts.dashboard`), `default_state` (adds `yanks`, `freezes`), and the helpers every part relies on.
- Ecosystem plumbing through the feed side (releases/advisories, W2), yanks (W3), the deployment side (scans/exposures/ordering/freezes, W4), the plan policy (W5), state transfer (W6) and a dashboard (W7).
- Storage stays one JSON file (`state.json`, atomic temp+rename writes). The state file keeps the stage-1 shape where possible (`highest_day`, `teams`, `deployments`, `tokens`, `held_ever`, `advisories`, `plans`, `idempotency`, `exposures` — all with `ecosystem` added wherever a record names a package), plus new `yanks` and `freezes` sections. Stage-1 exports are importable: every package in them is plain.
- Storage: `releases` is now nested `{ecosystem: {package: {version_text: day}}}`. `advisories` gain `ecosystem`. `exposures` gain `ecosystem`. `deployments` packages are `{ecosystem, package, version}`, sorted by ecosystem name then package name (§3, strings). `plans` upgrades carry `ecosystem`. `yanks` is a list of `{ecosystem, package, version, day}` (version as released). `freezes` is a list of `{deployment_id, from, until, day}`.
- The storage format is the service's own: the §13 export/import format marker stays `exposure-stage-1`/1 so a stage-1 export is accepted and normalized (every package plain), and a stage-2 export is accepted as-is.

The Dockerfile and RUN.md are unchanged (no new dependencies; `parts/` is copied in whole by the Dockerfile, so new part files just work).

## Interfaces

Deliverable: `result/stage-2/` (`<result>/stage-2/` in the request).

Files (deliverable-relative):

- `app.py` (W1, builder-a): unchanged server/route-table/`load_parts` pattern plus:
  - `load_parts(['parts.releases', 'parts.advisories', 'parts.deployments', 'parts.exposures', 'parts.tokens', 'parts.plans', 'parts.summary', 'parts.state_transfer', 'parts.yanks', 'parts.dashboard'])`.
  - `default_state()` adds `"yanks": []` and `"freezes": []` (both lists of the shapes above).
  - `parse_version(text, ecosystem="plain")` — re-exported from `versions.py` (W1); see below.
  - `parse_ecosystem(text)` — re-exported from `versions.py`.
  - `parse_range(obj, ecosystem)` — parses a range `{"introduced": text|null, "fixed": text|null}` (both bounds in the advisory's ecosystem); introduced older than fixed when both are versions; returns the parsed range or None. Keep as a helper or move it to `versions.py` — parts must not re-implement it.
  - `is_package_name`, `is_id` (unchanged), `body_json`, `fail`, `caller`, `check_day`/`replay_or_fresh`/`store_response`, `load_state`/`save_state`, `LOCK` — unchanged stage-1 helpers.
- `versions.py` (W1, builder-a, NEW): per-ecosystem version machinery.
  - `ECOSYSTEMS = ("plain", "wren", "heron", "crane")`.
  - `parse_ecosystem(text)` → `"plain"|"wren"|"heron"|"crane"` or None. Any other value is 422 validation_failed on the request that carries it.
  - `parse_version(text, ecosystem)` → a comparable key (a Python tuple) or None. Rules:
    - A version text longer than 64 characters is invalid (422).
    - `plain`: exactly 3 numbers dot-separated, each 1–9 digits, no leading zero (`0` allowed); key = `(0, maj, min, pat)`.
    - `wren`: `MAJOR.MINOR.PATCH` (numbers), optional `-` pre-release, optional `+` build metadata; identifiers are 1+ of `[0-9A-Za-z-]`, dot-separated, at most one `-` segment and one `+` segment; a pre-release identifier of all digits is numeric, compared as a number; others alphanumeric, compared as strings; key is comparable and equal keys ⇔ same version; rule order: MAJOR.MINOR.PATCH; version without pre-release newer than one with; identifier-by-identifier at the first pair that differs (numeric-as-number, alphanumeric-as-string, numeric newer); a pre-release all of whose identifiers equal the first identifiers of a longer one is older; build metadata ignored.
    - `heron`: optional `epoch!`, then release (1–5 numbers dot-separated), then at most one suffix of `[a|b|rc] + number` (no dot) or `.post`/`.dev` + number; nothing else after the release; key: epoch → release (component-wise, shorter treated as followed by zeros) → suffix (`.dev` older than `a` older than `b` older than `rc`, then no suffix, then `.post`) → number of two suffixes of the same kind.
    - `crane`: optional `epoch:`, then upstream part (starts with a digit; 1+ of `[0-9A-Za-z.+~]`; digit runs ≤ 9 digits, leading zeros allowed), then optionally `-revision` (same shape, default 0; ≥ 1 char); epoch default 0; comparison = epoch, then upstream parts (split from the left into alternating runs, non-digit then digit, to the end — empty run allowed; runs compare in turn at first pair that differs: digit runs as numbers (empty = 0), non-digit runs character by character with the custom order `~` < end-of-run < any letter < `.` < `+`; letters compare as strings), then revision (same split rule).
    - Two versions are the same version when neither is older than the other, even when they are written differently. A key equal ⇔ same version (within that ecosystem).
  - `range_contains(version_text, introduced_text, fixed_text, ecosystem)` → bool: version inside the range (introduced null → lower bound open; fixed null → upper open; introduced older than fixed when both present).
  - Ranges of the advisory's own ecosystem: callers must already guarantee the ecosystem; `parse_version`/range helpers are ecosystem-aware and do not mix ecosystems.
- `parts/releases.py` (W2): `POST /releases` (feed) — body `{"ecosystem"?: one of the four, "package", "version", "day"}` (any other `ecosystem` → 422); storage nested per above; `already_released` keyed on (ecosystem, package, same-version) — a release of the same version written differently is 409 `already_released`; response `201 {"release": {"ecosystem", "package", "version", "day"}}` (version as written).
- `parts/advisories.py` (W2): `POST /advisories` (feed), `POST /advisories/{id}/exploited`, `GET /advisories/{id}` — body gains optional `ecosystem`; `ranges` bounds in the advisory's ecosystem (introduced older than fixed, range texts are versions of the ecosystem, ≤64 chars); 201 body `{"advisory": {"advisory_id", "ecosystem", "package", "ranges", "severity", "likelihood", "published_day", "exploited_day"}}`; `ranges` stored and returned as published (AC10).
- `parts/yanks.py` (W3, builder-b, NEW): `POST /yanks` (feed) — body `{"ecosystem"?: one of the four, "package", "version", "day"}`; stores a yank record with the version as the release was released (the answer names the release as released: a yank naming `2.0.0` for a `2.0` release in the same ecosystem answers with `2.0` (the release as it was released)); validates and returns:
  - version not released → `409 unknown_release` (same-version match against the releases map of the ecosystem);
  - already yanked → `409 already_yanked`;
  - Idempotency-Key required (§12) — missing/invalid → 422.
  - response: `200 {"yank": {"ecosystem", "package", "version", "day"}}`.
- `parts/deployments.py` (W4): scans/changes — scan body `{"day", "packages": [{"ecosystem"?, "package", "version"}]}`; entries kept as written; storage sorted by ecosystem name then package name (string compare); `unknown_release` keyed (ecosystem, package, same-version); GET `/deployments/{id}` serializes packages in that order; `POST /freezes` (also W4, see Deployments/freezes below).
- `parts/freezes.py` — NOT a file; freezes live in `parts/deployments.py` (W4): `POST /freezes` (team own deployments, ops) — body `{"deployment_id", "from", "until", "day"}` with `from >= day` and `until >= from` (either violated → 422); unknown deployment or another team's → 404; idempotency-key §12; response `201 {"freeze": {"deployment_id", "from", "until", "day"}}`. Frozen check on day d: `from <= d <= until` on any freeze of the deployment.
- `parts/exposures.py` (W4): `GET /exposures` — gains optional `ecosystem` query param (one of the four, else 422); the filter keeps the existing deployment_id/limit/after semantics, ordered as before; each exposure serialized with `ecosystem` beside the package (`{"deployment_id", "advisory_id", "ecosystem", "package", "version", "opened_day", "fix_by", "exploited", "overdue"}`, in `{"exposures": [...], "has_more": bool}`, the stage-1 shape with `ecosystem` added). Exposures are stored with `ecosystem` filled at open, as the scan wrote it (the exposure keeps the scan's ecosystem, package, and version as written).
- `parts/plans.py` (W5): `POST /plans` — ecosystems and slots:
  - rules 3/4 count SLOTS not upgrades: upgrades of one `wren`/`heron`/`crane` package to the same version share one slot, on however many deployments; each `plain` upgrade takes a slot of its own;
  - the starting policy of §14 (stage-2 spec), updated: list each open exposure on a deployment whose windows include the plan's day and which some released version newer than the one the deployment runs would close; rank by weight on that day (higher first; ties: lower deployment_id, then lower advisory_id); take them in order: if the plan has no upgrade yet for that deployment and package, add one to the oldest released version that closes the exposure (outside every range of the advisory in the advisory's ecosystem) and that is not yanked, while the plan's upgrades take at most `slots` slots; an exposure no such version closes is passed over and the walk goes on to the end of the list; stop when slots are spent or the list ends;
  - no frozen deployments: a plan makes no upgrade of a deployment frozen on the plan's day, whatever its windows (§Freezes);
  - no yanked versions: rule 3 allows only released versions that are not yanked;
  - rule 4: a plan takes fewer than `slots` slots only when no further upgrade allowed by 3 would close an open exposure;
  - each upgrade record carries `ecosystem` and `version` as the plan wrote it — the plan MUST name the release as it was released (use the released text, not the plan's input text);
  - response `201 {"plan": {"day", "slots", "upgrades": [{"deployment_id", "ecosystem", "package", "version"}]}}`.
- `parts/state_transfer.py` (W6): export/import — accepts both stage-1 and stage-2 documents (format `exposure-stage-1`, version 1): stage-1 documents are normalized in memory (every package → ecosystem `plain`: releases flattened into the nested map, advisories/exposures/deployments/plans gain `ecosystem: "plain"`, begun entitlements kept as-is) and imported as-is; stage-2 documents are validated for the new shape (nested releases with ecosystems, records carrying ecosystems) and imported as-is; a document with unknown format/version or a shape that matches neither is 422 `validation_failed` and changes nothing; a successful import returns `204`; completed §12 responses travel with the export and are repeated exactly (already carried by the state sections).
- `parts/dashboard.py` (W7, builder-a, NEW): `GET /dashboard` — no token; server-side or client-side rendering, nothing loaded from any other host. The page exposes exactly these data-testids (additional elements permitted):
  - `dashboard-token` (text input), `dashboard-open` (button — reads the fleet with the token in `dashboard-token` and shows it), `dashboard-refresh` (button — re-reads keeping token and ecosystem filter), `dashboard-error` (visible with a message when the token is not the ops token; no fleet part shown with it; absent or hidden otherwise);
  - `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` (the five fields of `GET /summary`, plain decimal integers);
  - `exposures-ecosystem` (select with five options: empty string (every ecosystem) and `plain`/`wren`/`heron`/`crane`);
  - `exposures` (container; its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order);
  - `exposure-{deployment_id}/{advisory_id}` (row), `-package` (`<ecosystem> <package>`), `-version`, `-due` (plain decimal integer), `-state` (`exploited` / `overdue` / `open`);
  - Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible.
  - Rendering: a single inline HTML page (no external assets, no CDN). Refresh keeps the token and the ecosystem filter. Error state: ops token not recognized (e.g. 403/401 from the API) → show `dashboard-error` with the API message, hide summary/exposures.
- `parts/tokens.py`, `parts/summary.py` — UNCHANGED (no stage-2 changes to these parts).

Data shapes (storage-internal) — see Approach. The response JSON is fixed by the spec.

Check order (§4): token → what the caller may do → ids in the path → body → repeated key (§12) → stale_time (§3) → state the request needs.

## Work items

| Item | Owner | Files (only the owner edits them) | Covers | Depends on | Done when |
|------|-------|-----------------------------------|--------|------------|-----------|
| W1 | builder-a | `app.py`, `versions.py` (new), `Dockerfile` (one line: `COPY versions.py ./`), `RUN.md` (unchanged) | AC1, AC9, AC11, AC12, AC13, AC14, AC15 | - | `docker build -t exposure-stage-2 .` exits 0; `curl /health` → 200; `/_test/reset` fixture accepted → 204, invalid → 422; concurrency smoke (50 in flight); `df-check stage-2 W1` exits 0 (helpers + reset/health) |
| W2 | builder-b | `parts/releases.py`, `parts/advisories.py` | AC2, AC3, AC8 | W1 | ecosystems on releases/advisories (201 response shape; `already_released` keyed on the same version written differently; advisory ranges in the advisory's ecosystem, both bounds ≤64 chars and valid versions of that ecosystem; `ranges` stored/returned as published); `df-check stage-2 W2` exits 0 |
| W3 | builder-b | `parts/yanks.py` (new) | AC18, AC19, AC20 | W1, W2 | yank per §Yanked releases (200 shape; unknown_release; already_yanked; idempotency-key §12); `df-check stage-2 W3` exits 0 |
| W4 | builder-b | `parts/deployments.py`, `parts/exposures.py` | AC6, AC7, AC22, AC23, AC24 | W1, W2 | scans/exposures/ordering/freezes: deployment packages sorted ecosystem-then-package (string compare) as stored and returned, exposures carry ecosystem, GET /exposures `ecosystem` param (422 on other values), POST /freezes (201 shape; from/until validation; 404 unknown/other team; idempotency-key §12); `df-check stage-2 W4` exits 0 |
| W5 | builder-a | `parts/plans.py` | AC4, AC16, AC17, AC21, AC25, AC31 | W1, W2, W3, W4 | plans per §Plans: shared slots for non-plain package+version across deployments, plain = own slot, rules 3 & 4 counting slots, frozen deployments excluded (any day), yanked releases excluded, starting policy upgrade only to released non-yanked versions newer than the one the deployment runs, names the release as it was released, fewer slots only when nothing allowed by rule 3 would close an open exposure; `df-check stage-2 W5` exits 0 |
| W6 | builder-a | `parts/state_transfer.py` | AC26 | W5 | import of a stage-1 document (every package → plain) yields a service that behaves as the exporting one would have; stage-2 document import accepted as-is; foreign/invalid document → 422 changes nothing; `df-check stage-2 W6` exits 0 |
| W7 | builder-a | `parts/dashboard.py` (new) | AC5, AC10, AC27, AC28, AC29, AC30 | W2, W3, W4, W5 | `GET /dashboard` page with the exact data-testids (summary, exposures, ecosystem select, error state, no fleet before open); `df-check stage-2 W7` exits 0; `curl /dashboard` → 200, no outside requests |
| T1 | test-author | `check.sh`, `tests/`, `TESTS.md` | all | - | `check.sh` has one group per AC; `df-check stage-2` runs (failures expected until parts land) |
| P1 | test-author | `tests/`, `check.sh`, `TESTS.md` | AC5, AC16, AC18, AC22 | - | example-exact groups for every spec example (yank → 200 body as the spec prints; freeze → 201 body as the spec prints; the plan-slots example — heron libz 2.0 on d1,d2,d3 one slot, 2.1 on d4 a second, crane libz 2.0 a third — and the record shapes the spec prints, carrying the ecosystem beside the package); `df-check stage-2 P1` exits 0 |
| P2a | builder-a | `app.py`, `versions.py` | AC3, AC8, AC11 | - | mistakes surface at the helpers/middleware level: unknown ecosystem → 422 validation_failed; version text >64 chars or wrong shape per ecosystem → 422; stale day → 409 stale_time; missing/invalid Idempotency-Key → 422; same key + different body → 409 idempotency_key_reuse — all returned as `{"error": {"code", "message"}}`, no crash/hang; `df-check stage-2 P2a` exits 0 |
| P2b | builder-b | `parts/yanks.py`, `parts/deployments.py` | AC18, AC19, AC22, AC23, AC24 | - | mistakes surface in yanks/freezes: yank of an unreleased version → 409 unknown_release; yank of an already-yanked release → 409 already_yanked; freeze with from < day or until < from → 422; freeze on an unknown or other-team deployment → 404 not_found — all returned as `{"error": {"code", "message"}}`, no crash/hang; `df-check stage-2 P2b` exits 0 |
| P3 | builder-a | `parts/plans.py` | AC16, AC17, AC31 | - | one change that improves the sample-quarter loss vs the baseline (seeds 1 and 2; deployments=200, teams=8, packages=60, advisories=400, days=90, .venv/bin/python with PYTHONPATH=challenges/exposure/test, fresh scratch copies with state.json removed); before/after numbers quoted in HANDOFF.md; `df-check stage-2 P3` exits 0 and every check still passes; a change that does not improve the number is dropped, not kept |

Notes on Covers:

- AC1 (stage-1 requirements continue to apply) — W1 (health, reset, infra); the harness run claims stage 2 and re-checks the stage-1 ACs (rule 1 of spec, plus the full stage-1 suite in this stage's check.sh).
- AC3 (`ecosystem` optional, other value → 422) is asserted on releases and advisories (W2); scans and yanks use the same helpers (W4/W3) and the full W7 group re-asserts it.
- AC5 (every record carries its ecosystem beside it) is assigned to W7 — at W7 time every part exists; the check walks releases, advisories, deployments, exposures, plan upgrades and yanks.
- AC10 (records keep versions as written) is assigned to W7 alongside AC5 (the same walk asserts the as-written text).
- AC12–AC15 (the four ecosystems' version texts) and AC9 (same-version semantics) and AC11 (the `number` definition) are helper-level ACs: W1's check imports `versions.py` and pins the four texts and the same-version rule directly, so they pass without endpoints.
- P1–P3 (polish, after [MERGED]) re-check the ACs their files affect, so they are listed in df-check's Covers column: P1 (example/status/body-exact groups) re-checks the ACs the spec examples pin down — AC5 (record shapes), AC16 (slots example), AC18 (yank example), AC22 (freeze example); P2a/P2b re-check the validation/error ACs on the mistake paths (AC3, AC8, AC11, AC18, AC19, AC22, AC23, AC24); P3 re-checks the plan policy (AC16, AC17, AC31).
- AC32 (harness run) is not a builder item: Verifier runs the request's check command per approval round; Integrator before [MERGED] with `--mode isolated` (rule 33).

## P items (polish)

P1–P3 come after [MERGED] (stage 2 is MERGED). They are listed with the same table rules: Covers lists the ACs those files affect, so they are checked again; the files may be edited by the P owner (they were APPROVED by a Must item, which is why the Covers column matters). PI Lead's [POLISH] order for a program: (1) the request's own examples exactly as written; (2) what a person gets after the most likely mistakes; (3) the starting-policy loss improvement.

- P1 (examples exactly as written — test-author, `tests/` + `check.sh` + `TESTS.md`): every example in the stage-2 spec — the Ecosystems record shapes (release/advisory/deployment/exposure/plan-upgrade carrying the ecosystem beside the package), the §Plans slots example ("Upgrades of heron libz to 2.0 on d1, d2 and d3 take one slot; an upgrade of heron libz to 2.1 on d4 takes a second, and one of crane libz to 2.0 a third"), the yank example (POST /yanks `{"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9}` → `200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}`) and the freeze example (POST /freezes `{"deployment_id": "d1", "from": 12, "until": 15, "day": 10}` → `201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}`) — exact status and exact body, checked against the harness contract, not a smoke test.
- P2a (what a person gets after the most likely mistakes — builder-a, `app.py` + `versions.py`): bad ecosystem value → 422 validation_failed; version text >64 chars or the wrong shape per ecosystem → 422; stale day → 409 stale_time; missing/invalid Idempotency-Key → 422; same key + different body → 409 idempotency_key_reuse — all returned as `{"error": {"code", "message"}}`, no crash/hang. The mistake checks live in the suite (P1's example/mistake groups); P2a fixes app.py/versions.py so they pass.
- P2b (what a person gets after the most likely mistakes — builder-b, `parts/yanks.py` + `parts/deployments.py`): yank of an unreleased version → 409 unknown_release; yank of an already-yanked release → 409 already_yanked; freeze with from < day or until < from → 422; freeze on an unknown or other-team deployment → 404 not_found — all returned as `{"error": {"code", "message"}}`, no crash/hang. The mistake checks live in the suite (W3/W4's AC19/AC22/AC23/AC24 groups); P2b fixes parts/yanks.py and parts/deployments.py so they pass and hardens anything the suite doesn't cover.
- P3 (improve the start-policy loss — builder-a, `parts/plans.py`): the held-quarters key is absent (see `evidence/baseline.txt`, NOT MEASURABLE), so the only local tool is `world_1.py`'s `make_quarter` + `World(...).play()` (sample quarters, same shape as the graded ones). One change that improves the sample-quarter loss, verified by before/after numbers on the same inputs (seeds 1 and 2; deployments=200, teams=8, packages=60, advisories=400, days=90; fresh scratch copies with state.json removed; .venv/bin/python with PYTHONPATH=challenges/exposure/test) quoted in HANDOFF.md; Verifier approves P3 only with those numbers and every check still passing; a change that does not improve the number is dropped, not kept. Baseline record stays `evidence/baseline.txt`.

Note on P2: PI Lead's [POLISH] message names one P2 ("builder, app.py/parts, files per item"). The split of that one P2 into P2a (builder-a: app.py + versions.py) and P2b (builder-b: parts/yanks.py + parts/deployments.py) is the file-ownership-compliant reading: no two parallel items own the same file, and the mistakes split along the builders' split of the deliverable.

## Open questions

None that change the plan. Assumptions used (PI Lead can overrule in SPEC.md):

- The service's own export format marker stays `exposure-stage-1` v1 so stage-1 exports are accepted (§Upgrades); the import validates and normalizes stage-1 documents (every package → plain) and imports stage-2 documents unchanged. A document with the wrong marker, version or shape is 422 and changes nothing.
- The dashboard page embeds its HTML/CSS/JS inline in `parts/dashboard.py` (no external assets, no CDNs). Server-side rendering with client-side fetch of `GET /summary` and `GET /exposures`. The page loads nothing from any other host.
- Yanks are stored as a list of records `{ecosystem, package, version, day}` (unique per released version, written by W3, read by W5); freezes as a list of `{deployment_id, from, until, day}` (written by W4, read by W5).
- `GET /exposures` returns the same open-exposure records (now with `ecosystem`) and the `ecosystem` query param filters on the exposures' ecosystem; the param's value is checked against the four ecosystems before anything else (422 otherwise).
- The start policy ranks by weight on that day and prefers the oldest closing non-yanked version; the tie-break (lower deployment_id, then lower advisory_id) matches §14.
- The stage-1 start-policy (W5, §14) as implemented in stage-1 is replaced by the stage-2 spec's policy (per-ecosystem compare, shared slots, frozen/yanked exclusions). That is exactly what AC31 requires.

## Change log

- 2026-12-16T06:06Z (stage 2 plan written — W1–W7, T1)
- 2026-12-16T09:00Z (stage 2 polish) — P1–P3 added: P1 examples-as-written (test-author), P2a/P2b mistakes robustness (builder-a: app.py + versions.py; builder-b: parts/yanks.py + parts/deployments.py), P3 sample-quarter loss via world_1.py (builder-a); P3 conditional on a measured before/after improvement (seeds 1 and 2, jobs/stage-2/evidence/baseline.txt: 71,929,400 / 71,666,129), else dropped.

- 2026-12-16T10:32Z (polish, P3 handed off) — condition met: loss improved seed 1: 71,929,400 → 45,985,099 (−36.1%), seed 2: 71,666,129 → 36,664,172 (−48.9%), audit passed both runs, same inputs as the recorded baseline — P3 stays (not dropped); [P3 READY] posted to Verifier; awaiting Verifier's verification of AC16/AC17/AC31.
