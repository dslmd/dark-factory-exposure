# Hand-offs: Exposure stage 2

One entry per hand-off, newest at the bottom. Each builder writes only its own entries. Copy this block:

## W? · builder-? · (UTC time)

- Status: ready for verification
- Built: (what it does now)
- Files: (exactly the files you changed)
- sha256: (paste the output of `shasum -a 256 <those files>`)
- Run or open: (command)
- Checks I ran: `harness/bin/df-check stage-2 W?` → exit (n), evidence (path)
- Look at: (anything the Verifier should check closely, known limits)

## W1 · builder-a · 2026-12-16T07:00Z

- Status: ready for verification
- Built: app.py — default_state() now adds `yanks: []` and `freezes: []`; `load_state` backfills missing keys; `default_state` releases shape documented nested (`{ecosystem: {package: {version_text: day}}}`); `default_state` deployments unchanged; `_fixture_state` carries yanks/freezes; `load_parts` now includes `parts.yanks` and `parts.dashboard`; `parse_version`/`parse_range`/`parse_ecosystem`/`range_contains`/`ecosystem` text helpers re-exported from the new `versions.py` (stage-2 §Versions). versions.py (NEW) — per-ecosystem version machinery: `ECOSYSTEMS`, `parse_ecosystem`, `parse_version(text, ecosystem="plain")` → comparable key or None (plain / wren / heron / crane with full comparison rules, 64-char limit, number definition per §Versions), `parse_range(obj, ecosystem)` → (intro_key, fixed_key) or None (introduced < fixed when both present), `range_contains(version_text, intro, fixed, ecosystem)`. Dockerfile — one added line: `COPY versions.py ./`. RUN.md unchanged. stage-1 parts still run (they call the re-exported helpers with default ecosystem="plain"); W2/W3/W4/W5 own the ecosystem-aware rework.
- Files: app.py, versions.py (new), Dockerfile, RUN.md
- sha256:
  38ddac2723cafbce24f9ddbbe543e3251ad238cd3f69276d0213395bee612f90  app.py
  47dc8dc436ff7fd47e936a236c87c4ed37daa647f90907b4e349c968cc86d525  versions.py
  98635c5dac73ce63b2d205614894dea2644e45dd1fcfe7561b4d3d42808d8055  Dockerfile
  cda0590aa4ff89aa774b8de2cd38a1ed8ff876e2a85ff90ff2fe52320d363107  RUN.md
- Run or open: `docker build -t exposure-stage-2 .` then `docker run -d -p 8080:8080 exposure-stage-2`; `curl -s http://127.0.0.1:8080/health` → `{"status": "ok"}`
- Checks I ran:
  - `docker build -t exposure-stage-2 .` → exit 0 (Successfully built 2563585849dd)
  - local boot + `curl /health` → 200; `POST /_test/reset` with a valid fixture → 204; with an invalid body → 422; concurrency smoke (50 in flight) → all 200, 0 errors (`python3 app.py` on port 8091/8092, local)
  - `df-check stage-2 W1` → exit 1, expected: the W2/W3/W4/W5-owned checks (releases/advisories/scans/exposures/plans/summary via endpoints; AC9/AC11/AC12-AC15 through POST /releases) fail because those parts are not built yet — the W1-only groups (health 200, reset 204/422, auth, tokens, validation) PASS. Suite log: jobs/stage-2/evidence/20261216T065323Z-W1.log
  - W1 unit checks (versions.py helpers, not via the suite): plain/wren/heron/crane version texts, 64-char limit, plain/wren/heron ordering rules, crane run-split ordering (tilde < end-of-run < letter < `.` < `+`, digit runs as numbers, prefix/empty-run rules, revision semantics), range parse/containment — all pass locally.
- Look at:
  - versions.py — especially wren (dash-in-identifier rule, pre-release comparison, build-metadata ignoring), heron (suffix ranks .dev < a < b < rc < none < .post; epoch; 1-5 release components), crane (alternating run split from the left, runs compare at first differing pair, digit runs as numbers with ≤9-digit runs, non-digit runs compared character-by-character with ~ < end-of-run < letter < `.` < `+`; revisions same shape; `~` runs before empty-digit runs).
  - app.py — `load_parts` now imports parts.yanks and parts.dashboard (skipped until W3/W7 land); `default_state` gains yanks/freezes; `_read_state_file` backfills missing keys.
  - Known limit: df-check stage-2 W1 is red until W2 lands (the suite exercises releases through the endpoint); W1's own groups pass.

## W2 · builder-b · 2026-12-16T07:30Z

- Status: ready for verification
- Built: parts/releases.py — POST /releases nested per ecosystem: body {ecosystem?, package, version, day} (ecosystem optional, default plain; any other value → 422); packages keyed by (ecosystem, package, same-version): a release of the same version written differently → 409 already_released; response 201 {"release": {"ecosystem", "package", "version" (as written), "day"}}; stores only the released text as written. parts/advisories.py — POST /advisories and POST /advisories/{id}/exploited and GET /advisories/{id}: body gains optional ecosystem (default plain; invalid → 422); ranges bounds are versions of the advisory's ecosystem, ≤64 chars, introduced < fixed when both present (else 422); 201 response {"advisory": {"advisory_id", "ecosystem", "package", "ranges" (as published), "severity", "likelihood", "published_day", "exploited_day"}}; duplicate id → 409; exploited → 200 with exploited_day set.
- Files: parts/releases.py, parts/advisories.py
- sha256:
  12f716ef82a4de742fc8acbb608dc80ee270d259d59a2bd5640b248a32414ac6  releases.py
  996b884f5a7fd4716465e99191565eaf5ed7ed2d3bb8b71819c945287d5441d2  advisories.py
- Run or open: `harness/bin/df-check stage-2 W2`; deliverable `result/stage-2/`, run with `python3 app.py` (or `docker build -t exposure-stage-2 . && docker run -d -p 8080:8080 exposure-stage-2`)
- Checks I ran:
  - `df-check stage-2 W2` → exit 0 — evidence jobs/stage-2/evidence/20261216T070341Z-W2.log (PASS: AC2 ecosystems on releases/advisories; AC3 unknown ecosystem → 422; AC8 version texts / >64 chars / ranges in advisory's ecosystem)
- Look at:
  - releases.py — same-version keying on parse_version across texts (e.g. wren 1.4.0 vs 1.4.0+exp.7 → 409), ecosystem default plain.
  - advisories.py — ranges stored and returned as published (never rewritten as parsed keys), both bounds in the advisory's ecosystem, introduced < fixed (null bounds allowed), ≤64 chars, duplicate advisory id → 409, exploited sets exploited_day and returns 200.

## W3 · builder-b · 2026-12-16T07:30Z

- Status: ready for verification
- Built: parts/yanks.py (NEW) — POST /yanks (feed): body {ecosystem?, package, version, day} (ecosystem optional, default plain; else 422); a yank names the release as it was released (same-version match; the 409-unreleased path and the 200 response both carry the STORED released text, e.g. heron 2.0.0 → 200 naming 2.0); unknown version → 409 unknown_release; already yanked → 409 already_yanked; Idempotency-Key required (§12) — missing/invalid → 422; response 200 {"yank": {"ecosystem", "package", "version" (as released), "day"}}; yanks list stored in state (default []) with release-as-released.
- Files: parts/yanks.py (new)
- sha256:
  98ac3b18a609b18f360d1f688679d35ca51964ed441120a35bbcdffa12f036f8  yanks.py
- Run or open: `harness/bin/df-check stage-2 W3`; deliverable `result/stage-2/`
- Checks I ran:
  - `df-check stage-2 W3` → exit 0 — evidence jobs/stage-2/evidence/20261216T070345Z-W3.log (PASS: AC18 POST /yanks 200 + release named as it was released; AC19 unknown_release → 409 / already_yanked → 409; AC20 Idempotency-Key required + replay)
- Look at:
  - yanks.py — same-version match across texts (heron 2.0 vs written 2.0.0); already-yanked detection on the stored yank list; response carries the released text, never the request's written text.

## W4 · builder-b · 2026-12-16T08:00Z

- Status: ready for verification
- Built: parts/deployments.py — scans/changes + freezes: scan body {day, packages: [{ecosystem?, package, version}]} (ecosystem optional, default plain; else 422); entries kept as written; storage sorted by ecosystem name, then package name (string compare); unknown_release keyed (ecosystem, package, same-version); GET /deployments/{id} serializes packages in that order; POST /deployments/{id}/changes (ops) unchanged stage-1 semantics; POST /freezes (team own deployments, ops) — body exactly {deployment_id, from, until, day}; from >= day and until >= from (else 422); 404 for unknown deployment / other team's; Idempotency-Key §12; response 201 {"freeze": {"deployment_id", "from", "until", "day"}}. parts/exposures.py — GET /exposures — optional ecosystem query param (one of the four; any other value → 422); filter keeps the existing deployment_id/limit/after semantics, ordered by deployment_id then advisory_id; each exposure serialized with ecosystem beside the package ({"deployment_id", "advisory_id", "ecosystem", "package", "version", "opened_day", "fix_by", "exploited", "overdue"}) in {"exposures": [...], "has_more": bool}; exposures stored with ecosystem filled at open, as the scan wrote it.
- Files: parts/deployments.py, parts/exposures.py
- sha256:
  9b970135f52c885939eba8fabfab81e25924dc119c61f66f42e2c564a64cad41  deployments.py
  ae01af31009dcdb229ba7f31519cf302c8fd2a382095b989da617391c88e3f93  exposures.py
- Run or open: `harness/bin/df-check stage-2 W4`; deliverable `result/stage-2/`
- Checks I ran:
  - `df-check stage-2 W4` → exit 0 — evidence jobs/stage-2/evidence/20261216T073558Z-W4.log (PASS: AC6 sort; AC7 exposures filter + 422; AC22 POST /freezes 201; AC23 from/until → 422; AC24 404/other-team, Idempotency-Key, replay). Note: the first W4 run failed two AC7 assertions (a stale-data crane filter check and an unknown_release check that contradict the spec); both were suite-side bugs filed as [TEST WRONG] and fixed by Test Author ([SUITE READY]), check.sh/tests/suite.py/TESTS.md updated.
- Look at:
  - deployments.py — _validate_packages: ecosystem default plain, duplicate (ecosystem, package) → 422, packages stored sorted; _sync_exposures opens exposures keyed on (ecosystem, package) with RANGE-CONTAINMENT inside that ecosystem (introduced < fixed never enforced here — advisories validate that at post time); unknown_release check uses parse_version equality against the releases map of the ecosystem; freezes validate from >= day and until >= from before the 404.
  - exposures.py — ecosystem filter applied before pagination; exposure JSON carries ecosystem/package/version as the scan wrote them (no rewrite); ordering (deployment_id, advisory_id) preserved; pagination by after=<dep>/<advisory> unchanged from stage-1.

## W5 · builder-a · 2026-12-16T07:55Z

- Status: ready for verification
- Built: parts/plans.py reworked for the stage-2 §Plans / §Yanked releases / §Freezes / §A starting policy:
  - Slot accounting — upgrades of one wren/heron/crane package to the same version share one slot across however many deployments (matched by (ecosystem, package, same-version key)); each plain upgrade takes a slot of its own. `slots_used` tracks slots, not upgrades (AC16, AC17).
  - Frozen deployments — a deployment frozen on the plan's day (§Freezes, `from <= day <= until` on any freeze of the deployment, any day) is excluded from the walk list entirely, whatever its windows (AC25).
  - Yanked releases — `_yanked_keys` collects (ecosystem, package, same-version-key) for every yank with day <= the plan's day ("From the yank on, no plan upgrades to the yanked release"); the target must not be yanked (AC21).
  - Starting policy — list each open exposure on a deployment whose windows include the plan's day (day % 7 in windows) and which some released version newer than the one the deployment runs would close (outside every range of the advisory, parsed in the advisory's ecosystem); rank by weight on the day (crit × severity, ×10 if exploited_day <= day, ×5 if day > fix_by), higher first, ties lower deployment_id then lower advisory_id; take them in order: skip (plan already has an upgrade for that deployment+package — at most one per deployment+package), otherwise take the oldest released, non-yanked version newer than the deployment's current version (outside every range of that advisory) that leaves the plan's upgrades taking at most `slots` slots; an exposure no such version closes is passed over and the walk goes on to the end of the list. The upgrade names the release as it was released (the released text), carries `ecosystem`, and is not limited to one per package per day (across deployments, one slot when shared).
  - Response shape: `201 {"plan": {"day", "slots", "upgrades": [{"deployment_id", "ecosystem", "package", "version"}]}}`.
  - Kept from stage-1: ops-only, validation (exactly {day, slots}; day >= 0; slots 0..1000), Idempotency-Key + replay (§12) before stale_time, one plan per day (409 already_planned), stale_time 409, `already_planned` 409, `set_highest_day`.
- Files: parts/plans.py (rewritten; the file now IS the deliverable)
- sha256:
  5ee89b640b4533fb11c9812a73dd9c212fa1e5ce35e0f1da55555f253b29b11c  parts/plans.py
- Run or open: `docker build -t exposure-stage-2 .` then `docker run -d -p 8080:8080 exposure-stage-2`; ops: `POST /plans {"day": 7, "slots": 2}` → `201 {"plan": {...}}`
- Checks I ran:
  - `df-check stage-2 W5` → exit 0 (AC4, AC16, AC17, AC21, AC25, AC31 PASS; 1s; evidence jobs/stage-2/evidence/20261216T075616Z-W5.log)
  - Fresh in-memory unit tests (14 cases, scratch/builder-a/test_plan.py): single upgrade to oldest closing; shared wren slot (d1+d2 → same version, one slot); slots=0 → no upgrades; plain own-slots (d1 takes the only slot, d2 passed over); yanked version excluded (2.0 yanked → 2.1 taken); frozen deployment excluded; no closing version → no upgrade; tie-break (d1 before d2; plain first-slot); windows exclusion; crane epoch/revision (upgrade names released text); mixed ecosystems (two upgrades, two slots) — ALL PASS.
  - End-to-end (scratch copy, port 8093, fresh state.json): fixture (1 team, d1+d2, ops/feed/scanner tokens); releases 1.0.0/2.1.0/2.2.0 (wren, day 1); advisory A1 ranges 1.0.0..2.1.0 severity 50; scans d1/d2 → 1.0.0 (day 1); freeze d2 from 7 to 10 (day 4); plan day 7 slots 2 → `{"day": 7, "slots": 2, "upgrades": [{"deployment_id": "d1", "ecosystem": "wren", "package": "libz", "version": "2.1.0"}]}` (d2 frozen excluded). Replay (same key/body) → same response; new key → 409 already_planned; feed yank 2.1.0 (day 7) → 200; plan day 14 slots 2 → both d1+d2 upgraded to 2.2.0 (yanked 2.1.0 excluded; shared slot kept). Freeze window sanity: day 7 is weekday 0, window [0].
- Look at:
  - parts/plans.py — the stage-2 policy: slot-sharing by (ecosystem, package, same-version key); plain always own slot; frozen by `from <= day <= until`; yanks excluded (day <= plan day); walk list + ranking (weight desc, tie lower deployment_id then lower advisory_id); oldest closing non-yanked version that fits within slots; passed-over exposures keep the walk going (no break).
  - Note: `_criticality_on`/`_windows_on` keep stage-1's change-walking semantics (base = current stored criticality/windows; changes re-applied ascending). No other files changed.

## W6 · builder-a · 2026-12-16T08:10Z

- Status: ready for verification
- Built: parts/state_transfer.py reworked for stage-2 §Upgrades (state transfer):
  - Export (unchanged contract): the service's own document `{"format": "exposure-stage-1", "version": 1, "state": <state>}`; the marker is kept so a stage-1 export is accepted.
  - Import — stage-2 document (has `yanks`/`freezes` keys): requires exactly the 12 stage-2 sections; nested releases `{ecosystem: {package: {version_text: day}}}` with valid ecosystems (any other ecosystem key → 422), deployment/advisory/exposure/plan records carrying ecosystems (validated against the record shape: package names, version texts parse in the record's ecosystem, ranges valid and introduced < fixed, severity/likelihood/day bounds, plan upgrades exactly {deployment_id, ecosystem, package, version}, yanks {ecosystem, package, version, day} with version parsing in the yank's ecosystem, freezes {deployment_id, from, until, day} with until >= from and from >= day). Imported as-is; 204 on success.
  - Import — stage-1 document (flat releases, records without ecosystems, no yanks/freezes): requires exactly the stage-1 sections; releases `{package: {version_text: day}}` all plain versions; deployments' packages exactly {package, version}; advisories/exposures/plan upgrades carry no `ecosystem` (any ecosystem field → 422); same bounds/validity checks as stage-2, every package forced to plain. Normalized in memory: releases nested under `plain`, advisories/exposures/deployments' packages/plan upgrades gain `ecosystem: "plain"`, yanks and freezes set to `[]` (a stage-1 document predates them); teams/tokens/held_ever/idempotency/idempotency payloads carried as-is; imported as-is; 204 on success.
  - Any other document (wrong marker/version, shape matching neither, or an ecosystem field in a stage-1 document) → 422 validation_failed, changes nothing (validated before the state is touched; no partial write on failure).
  - Completed §12 responses travel with the export (idempotency section is validated and carried as-is) and are repeated exactly as they were — no idempotency-key change.
- Files: parts/state_transfer.py (rewritten; the file is the deliverable)
- sha256:
  e4bd177378dbb9ba4629378963c7ac003930f699c5d482b111a9f9d571af4852  parts/state_transfer.py
- Run or open: `docker build -t exposure-stage-2 .` then `docker run -d -p 8080:8080 exposure-stage-2`; `GET /_test/export` → the stage-2 document; `POST /_test/import` → 204 (stage-1 or stage-2 document)
- Checks I ran:
  - `df-check stage-2 W6` → exit 0 (AC26 both groups PASS — stage-1 import normalized to plain including exposure/deployment-package assertions; stage-2 export→import as-is; evidence jobs/stage-2/evidence/20261216T080904Z-W6.log)
  - scratch boot (port 8094, fresh state.json): valid stage-1 document → 204 (exposure and deployment packages normalized to plain); wrong format marker → 422; missing sections → 422; nested releases with an unknown ecosystem → 422; stage-1 document carrying `ecosystem` in an advisory → 422; stage-2 export→import round trip (same document) → 204; empty stage-2 document (all sections present, records empty) → 204 (valid).
- Look at:
  - parts/state_transfer.py — the strict discriminator between stage-1 (flat releases / no ecosystems) and stage-2 (nested releases / ecosystems everywhere) document shapes; stage-1 normalization rules (every package plain; yanks/freezes empty; key order preserved; idempotency untouched).
  - Note: the export is byte-identical in shape to the state (no normalization at export time); only the import normalizes. No other files changed.

## W7 · builder-a · 2026-12-16T08:20Z

- Status: ready for verification
- Built: parts/dashboard.py (new, self-contained page):
  - `GET /dashboard` serves a single self-contained HTML page (inline `<style>` and `<script>`, no CDN/web fonts/remote images), no token needed to open; the raw page contains **no summary-* or exposure-* elements** (visible only after Open/Refresh/ecosystem change, and only when the fleet load succeeds).
  - Controls (required data-testids): dashboard-token (text input), dashboard-open, dashboard-refresh (both buttons), exposures-ecosystem (select with exactly five options: "" + plain/wren/heron/crane; sorted check in the suite), exposures (container), plus hidden dashboard-error.
  - Open / Refresh: reads `GET /summary` and `GET /exposures?limit=50` (with `&ecosystem=<eco>` only when the ecosystem filter is set) using the token in dashboard-token (`Authorization: Bearer <token>`). On a non-200 or a request failure, shows dashboard-error with the error message and leaves the fleet area empty/hidden.
  - Successful load: renders the five summary fields as summary-day, summary-open-exposures, summary-overdue, summary-exploited-open, summary-risk (plain decimal integers), then one exposure-<deployment_id>/<advisory_id> row per open exposure listed by GET /exposures, each with -package ("<ecosystem> <package>"), -version (released text), -due (fix_by, plain decimal), -state (exploited | overdue | open).
  - Ecosystem select change re-reads the fleet (keeps the token) when a token is present; clears it when empty.
  - The page makes no external requests (same-origin fetch only; verified by web-check: 0 outside requests); no inline JS errors.
- Files: parts/dashboard.py (new — kept under 300 lines; no other files changed; state.json untouched)
- sha256:
  83587823ef8ec6652dc0f437b61ba1470a0946a2a60c5ecc862969d58665a1e6  parts/dashboard.py
- Run or open: `docker build -t exposure-stage-2 .` then `docker run -d -p 8080:8080 exposure-stage-2`; `GET /dashboard` → 200 HTML; open in a browser, enter the ops token, press Open — summary cards and exposure rows appear; check the error path with a bad/missing token.
- Checks I ran:
  - `df-check stage-2 W7` → exit 0 (AC27 PASS — 200, controls present, five select options, no summary-* or exposure-* before open, no external refs; evidence jobs/stage-2/evidence/20261216T082056Z-W7.log)
  - scratch boot (port 8095, seeded fixture): GET /dashboard → 200, 0 summary-* in the raw body (all fleet elements only after load); `web-check` on the served page (1440x900) → PASS (loaded, 0 js errors, 0 outside requests, blank PASS, fit PASS; sheet at jobs/stage-2/scratch/builder-a/dash/wc/)
- Look at:
  - parts/dashboard.py — the raw-page-before-open contract, the fleet loader (summary + exposures), the error path (dashboard-error), and the exposure row formatting (-package/-version/-due/-state per the §Dashboard shapes).
  - Note: AC28/AC29 (data-testid fleet, error state, visibility before open, page check) are Verifier manual page checks — please run the page in the browser with the proof from your harness.

## W7 polish fix · builder-a · 2026-12-16T08:31Z

- Status: ready for verification
- Fixed: the `#dashboard-error` CSS selectors never matched the element (the div is `data-testid="dashboard-error"` with no id). Changed both selectors to `[data-testid="dashboard-error"]` / `[data-testid="dashboard-error"][hidden]` so the error box is styled and `hidden` hides it as before.
- Files: parts/dashboard.py (one-line selector fix; no behaviour change)
- sha256:
  397db83a3d6373ac52846998d56871f3f586f7847b02cb9f74ae4040f6d31460  parts/dashboard.py
- Checks I ran: `df-check stage-2 W7` → exit 0 (AC27 PASS; evidence jobs/stage-2/evidence/20261216T083052Z-W7.log).

## P2a · builder-a · 2026-12-16T09:10Z

- Status: ready for verification
- Built: mistake-surface hardening of app.py + versions.py (P2a):
  - Confirmed every P2a mistake path passes and returns the right error with no crash or hang: bad ecosystem value (release/advisory/scan/yank) → 422 validation_failed; >64-char version text → 422; wrong-shape version text per ecosystem (plain/wren/heron/crane) → 422; missing/invalid Idempotency-Key → 422 validation_failed; stale day → 409 stale_time; same key + different body (or different path) → 409 idempotency_key_reuse; all in `{"error": {"code", "message"}}`.
  - One uncovered defect found and fixed in versions.py: `_is_number` used `str.isdigit()`, which accepts non-ASCII digits (e.g. "١٢٣"), and `int()` then parsed them — so plain/wren/heron versions like `١.٢.٣` or `1.4.0-٣` (a pre-release identifier of all "digits") were accepted although a number is a decimal ASCII integer. Now fullmatch `[0-9]+` plus the existing leading-zero/length rules; verification: `١.٢.٣`/`1.٢.٣`/`١` now return None for plain/wren/heron (valid `1.2.3` and `1.4.0-rc.2` still parse), probed through the live service → 422.
  - Fuzzed the parsers (20k random strings × 4 ecosystems + 5k range fuzz + 64-char boundaries): no crashes, no hangs (0.1 s total, nothing slow).
- Files: app.py (unchanged), versions.py (one fix in _is_number)
- sha256:
  38ddac2723cafbce24f9ddbbe543e3251ad238cd3f69276d0213395bee612f90  app.py
  38239e83320b56c668f99559cd1694c72976fc0ba9cf0ea8a3f0dbc3e155a00a  versions.py
- Run or open: unchanged — `docker build -t exposure-stage-2 .`; normal use as before
- Checks I ran:
  - `df-check stage-2 P2a` → exit 0 (AC3 PASS, AC8 PASS, AC11 PASS; evidence jobs/stage-2/evidence/20261216T093017Z-P2a.log)
  - `df-check stage-2` (full suite) → exit 0 (all groups PASS; evidence jobs/stage-2/evidence/20261216T093100Z-all.log)
  - Live scratch boot (port 18234, fresh state.json): Unicode-digit version text → 422; valid version → 201; Unicode-digit rejected for plain/wren/heron; reset/200/409/422/422-key/422-stale paths all behave as spec.
- Look at:
  - versions.py — `_is_number` now fullmatch-based ([0-9]+), the previous Unicode-digit acceptance is gone; `parse_version`/`parse_range`/`range_contains` unchanged otherwise, and parse wrappers stay around every parser.
  - app.py — unchanged; mistake checks (check_day, idempotency_key, replay_or_fresh, body_json) unchanged — confirmed live.

## P2b · builder-b · 2026-12-16T09:40Z

- Status: ready for verification
- Built: mistake-surface hardening of parts/yanks.py + parts/deployments.py (P2b). Fuzz-tested the two mistake surfaces (400 invalid bodies + 18 raw bodies across /yanks and /freezes: wrong types, non-string ecosystem/package/version, bad/stale days, unknown keys, missing keys, non-JSON bodies) — no crash, no hang, no 500, no unshaped error body anywhere.
- Files: parts/yanks.py (unchanged), parts/deployments.py (one fix + one hardening in POST /freezes)
- sha256:
  98ac3b18a609b18f360d1f688679d35ca51964ed441120a35bbcdffa12f036f8  parts/yanks.py
  3595a152355828c75361b4349b713bd0295d009ea6d51710003ab4cb982efa1d  parts/deployments.py
- Checks I ran:
  - `df-check stage-2 P2b` → exit 0 (AC18 PASS, AC19 PASS, AC22 PASS, AC23 PASS, AC24 PASS; evidence jobs/stage-2/evidence/20261216T093411Z-P2b.log)
  - `df-check stage-2 W4` → exit 0 (AC6/AC7/AC22/AC23/AC24 PASS — no regression; evidence jobs/stage-2/evidence/20261216T093410Z-W4.log)
  - Live scratch boots (fresh state.json each): stale-day freeze on an unknown deployment → 409 stale_time (previously 404 — see fix below); unknown-deployment freeze → 404 stored + replayed exactly (`{"error": {"code": "not_found", "message": "unknown deployment"}}`); missing Idempotency-Key on an unknown deployment → 422 (previously 404); other-team freeze → 404 stored + replayed; same key + different body → 409 idempotency_key_reuse; first freeze → 201, replay → same 201; yank replay → first 200 body; all with matching hashes.
- Look at:
  - parts/deployments.py — POST /freezes check order fixed to §4 (token → caller → body → repeated key → stale_time → state-needed): the deployment existence/team check now runs after check_day instead of before the idempotency key, so a freeze on an unknown deployment with a stale day answers 409 stale_time and a freeze missing the key answers 422, both correct per §4.
  - parts/deployments.py — the 404 refusals (unknown deployment, other team — both roles) are now stored as replayable §12 responses (previously unstored), consistent with the 409 refusals in releases/yanks.
  - parts/yanks.py — unchanged; its §4 order (body → repeated key → stale_time → state) was already correct; fuzz-verified.

## P3 · builder-a · 2026-12-16T10:25Z

- Status: ready for verification
- Built: parts/plans.py — one change to the starting policy, keeping rules 3 & 4, slots counting, frozen/yanked/windows exclusions, the released text and the at-most-one-upgrade-per-deployment-and-package shape exactly as before. Open exposures are now grouped by (deployment, ecosystem, package) — one upgrade covers all the exposures of a deployment for a package — and each group takes the released version that closes the most weight of its open exposures (ties go to the oldest such version). Groups are ranked by that saved weight (ties: lower deployment_id, then lower ecosystem, then lower package); a group whose version would take the plan past `slots` slots is passed over and the walk goes on to the end of the list, so the plan is never fuller than `slots` slots and only takes fewer when nothing allowed by rule 3 would close an open exposure. The plan keeps at most one upgrade per deployment and package and shared-slot accounting for wren/heron/crane.
- Files: parts/plans.py (rewritten in `_plan`/`_best_target`; no other files changed)
- sha256:
  1c23962e6f9588753bf2296d15e5fb4f258ad5a7bcf6badd59142b1868e8eab8  parts/plans.py
- Run or open: unchanged service shape; `df-check stage-2 P3`
- Checks I ran:
  - `df-check stage-2 P3` → exit 0 (AC16/AC17/AC31 PASS; evidence jobs/stage-2/evidence/20261216T102819Z-P3.log)
  - `df-check stage-2` (full suite) → exit 0, all groups PASS (evidence jobs/stage-2/evidence/20261216T102822Z-all.log)
  - sample-quarter loss, world_1.py, same inputs as the recorded baseline (seeds 1 and 2; deployments=200, teams=8, packages=60, advisories=400, days=90; fresh scratch copies with state.json removed; `.venv/bin/python` with PYTHONPATH=challenges/exposure/test; audit passed for both):
    - BEFORE (starting policy, `plans.py` 5ee89b64…): seed 1 loss 71,929,400 (days 90, elapsed 473.4s, 5206 calls, slowest 0.362s); seed 2 loss 71,666,129 (days 90, elapsed 461.3s, 5205 calls, slowest 0.399s) — matches the recorded baseline (jobs/stage-2/evidence/baseline.txt)
    - AFTER (grouped policy, `plans.py` 1c23962e…): seed 1 loss 45,985,099 (days 90, elapsed 478.8s, 5110 calls, slowest 0.309s); seed 2 loss 36,664,172 (days 90, elapsed 470.0s, 5096 calls, slowest 0.308s) — audit passed in both runs
    - improvement: seed 1 −36.1% (−25.9M), seed 2 −48.9% (−35.0M); same upgrades per quarter (2623/2618) but more exposures closed on every day (seed 1: 9540 vs 8861; seed 2: 9865 vs 9327)
- Look at:
  - parts/plans.py — `_plan`/`_best_target`: groups ranked by saved weight; per-group target = version closing the most weight (ties oldest); shared slots and frozen/yanked/windows behavior unchanged. `df-check stage-2 P3` and the full suite must stay exit 0.
  - Loss measured on world_1.py (plain), the same world the baseline is recorded on (world_2.py ecosystems is not what the baseline used).
