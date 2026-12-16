# Hand-offs: Exposure stage 4

One entry per hand-off, newest at the bottom. Each builder writes only its own entries. Copy this block:

## W? · builder-? · (UTC time)

- Status: ready for verification
- Built: (what it does now)
- Files: (exactly the files you changed)
- sha256: (paste the output of `shasum -a 256 <those files>`)
- Run or open: (command)
- Checks I ran: `harness/bin/df-check stage-4 W?` → exit (n), evidence (path)
- Look at: (anything the Verifier should check closely, known limits)

## W1 · builder-a · 2026-12-16T17:15Z

- Status: ready for verification
- Built: stage-4 revisions — POST /advisories/{id}/amendments and POST /advisories/{id}/withdrawal (feed, Idempotency-Key §12, 422 on missing/invalid key); POST /advisories/{id}/exploited gains `since`; 409 withdrawn on amend/withdraw/flag of a withdrawn advisory; the recorded advisory carries amended_day/withdrawn_day always, stored amendment history [{day, seq, ranges, severity}] with null for the uncarried one; publication records published_seq; app.py gains next_seq(), seq and acceptances in default_state() + _fixture_state(). The record no longer opens exposures (exposures are derived on read; W2 owns the derivation) — _open_exposures_for and the old stored-exposures machinery removed.
- Files: stage-4/app.py, stage-4/parts/advisories.py (result-repo paths; relative to stage-4/)
- sha256:
  - `6c390e9ea5de1173b83b10c3f4797173594bba514528afddbaf893005e50be4c  app.py`
  - `6c899145023969a7ff33f5ee7927c4b6030cbe0ce55caa8e726b99b5d806ebe9  parts/advisories.py`
- Run or open: `cd <result>/stage-4 && python3 app.py` (PORT=8080) — scratch copy used for the smoke test at jobs/stage-4/scratch/w1-w3/service
- Checks I ran: `harness/bin/df-check stage-4 W1` → exit 1 (suite not ready — check.sh has no groups yet, expected: Test Author is writing the suite). Live smoke (fresh scratch copy, state.json removed, fresh service): 57/57 checks PASS — full scenario: reset → releases → publish A1/A2/A3/A4 → amend A1 (severity-only and ranges-only) → exploit A2 with since, A3 without since, A3 already flagged 409 already_exploited, since>day 422 and since<0 422 → withdraw A1 (amended_day/withdrawn_day outward shape, stored history with null fields) → amend/withdraw/flag withdrawn A1 409 withdrawn → replay/`idempotency_key_reuse` → A4 before_publication 409 on since<published_day → A4 since==published_day 200 → withdraw A2 → flag withdrawn A2 409 withdrawn (not already_exploited) → GET A2 outward record + current values.
- Look at: the outward record must carry only the stage-3 shape + amended_day + withdrawn_day (no history, no seqs); amendment history is stored but never outward; stored advisory's ranges/severity are current values (last amendment wins); publication and every stored record call app.next_seq() once per record; check `df-check stage-4 W1` once Test Author lands the suite.

## W3 · builder-a · 2026-12-16T17:15Z

- Status: ready for verification
- Built: stage-4 late scans — scan day may be up to 14 lower than the highest accepted day (else 409 stale_time after the replay check, as before); every other request keeps §3's rule; scans store {day, seq, packages} unsorted (stale scans stored too); changes store {day, seq, criticality?, windows?}; the deployment record (scan 200 response, GET /deployments/{id}) derives packages from the last scan in the (day, seq) ordering and last_scan_day from the highest day among the deployment's scans — never the last scan's day; GET with as_of applies the same derivation with as_of the day read (scans with day > as_of invisible; last_scan_day is the highest visible scan day, null when none). No exposures are stored (removed _sync_exposures).
- Files: stage-4/parts/deployments.py
- sha256:
  - `58dedc93066b4c5d5a7e0e8d9bc6d19539ecf45156c7107d801820e0aca77ba7  parts/deployments.py`
- Run or open: `cd <result>/stage-4 && python3 app.py` (PORT=8080)
- Checks I ran: `harness/bin/df-check stage-4 W3` → exit 1 (suite not ready — expected). Live smoke (same scratch service): scan day 14 → record packages [libz 1.0.0], last_scan_day 14; scan day 20 → record packages [1.1.0], last_scan_day 20; late scan day 19 (within 14) → 200, record packages [1.1.0] (last in (day, seq) ordering), last_scan_day 20; stale scan day 5 → 409 stale_time; scan day 6 (exactly highest−14) → 200; GET plain and as_of=6/14/19/21 (derived packages and last_scan_day per the visible scans; as_of=21 criticality 5, windows base); change day 21 criticality 5 then day 22 windows [1]; both carry seq; stored scans unsorted; export carries seq/acceptances/scans-with-seq/changes-with-seq.
- Look at: scans are stored unsorted (day, seq) ordering is the only ordering that matters; stale scans are stored; the record's last_scan_day is the highest day among scans (not the last scan's day); AC31 is a structural check (no plan handler touches state) — nothing to build.

## W2 · builder-b · 2026-12-16T18:27Z (re-hand-off 2026-12-16T19:16Z — re-verified against the current tree)

- Status: ready for verification (re-hand-off — hashes re-confirmed against a fresh suite run on the current tree)
- Built: the moment core + reads — parts/exposures_core.py (NEW): prefix_cutoff (seq of the first stored record with day > known; scans/amendments/withdrawals/acceptances/changes/publication/exploited flag), scan_timeline, advisory_timeline, advisory_at, exposure_intervals, open_exposures, weight; parts/exposures.py and parts/summary.py rewritten to derive everything from the core (known alongside as_of; 422 checked after limit/after/as_of/deployment_id; known without as_of → 422; opened_day/closed_day/version/via/fix_by/exploited/overdue/accepted_until all derived; weight 0 and not overdue on accepted days).
- Files: stage-4/parts/exposures_core.py, stage-4/parts/exposures.py, stage-4/parts/summary.py
- sha256:
  - `27609127cea3541ba8d658239902583f0afbcbfc14fb93ccaa6f40e73d9511fa  parts/exposures_core.py`
  - `80da6f60ef2d43849e77a74f65065af2f3c61ac7584acf99edb39fe0843e02d9  parts/exposures.py`
  - `25d95c7939d6539943be4c1a2d0195ae1665244ef9daea19002193b1f8ba20c4  parts/summary.py`
- Run or open: `cd <result>/stage-4 && python3 app.py` (PORT=8080); live smoke (fresh service, scratch state): reset → release → advisory (sev 85) → amendment day 8 (sev 70) → scan → `GET /exposures?as_of=5` → empty (nothing running then), `GET /exposures?as_of=8` → 1 open exposure opened_day 8, fix_by 38 (sev 70 → +30), `GET /summary?as_of=8` → risk 0/open 1/overdue 0, export → import roundtrip 204; in-memory core check: prefix_cutoff keeps records with day <= known only.
- Checks I ran: `harness/bin/df-check stage-4 W2` → exit 0 (evidence: jobs/stage-4/evidence/20261216T190711Z-W2.log) — 12/12 ACs pass (AC11/AC12/AC13/AC14/AC15/AC16/AC18/AC20/AC21/AC27/AC28/AC29). The flag-day fix (AC21): the prefix cutoff uses the flag's stored `exploited_request_day` (falling back to `exploited_day` for pre-W1 state files), per the committed W1 record.
- Look at: the core is re-derived on read — no exposures are stored; `advisory_at` still falls back to the record's current values when `published_ranges`/`published_severity` are absent (pre-W1 state files); reading with `known` never trusts a derived interval past the prefix cutoff.
- Re-hand-off note: the hashes recorded above are the tree's current shas (verified 2026-12-16T19:16Z) — parts/exposures_core.py 27609127…, parts/exposures.py 80da6f60…, parts/summary.py 25d95c79…. The suite was re-run on this tree at 19:07Z (evidence 20261216T190711Z-W2.log, exit 0).

## W4 · builder-b · 2026-12-16T18:27Z (updated 2026-12-16T18:55Z)

- Status: ready for verification
- Built: POST /acceptances — team (own deployments) or ops; body exactly {deployment_id, advisory_id, until, day}; until an integer >= day (else 422); day follows the non-scan §3 rule; Idempotency-Key required (§12, replay exact, different body 409 idempotency_key_reuse); unknown deployment or another team's to a team → 404 not_found (checked before the advisory); no open exposure (unknown advisory included) → 409 not_exposed (derived exposures at the current end of the timeline); 201 {"acceptance": {deployment_id, advisory_id, from, until}} with from = the request's day; stored in state["acceptances"] with seq (app.next_seq()).
- Files: stage-4/parts/acceptances.py (returned to the deliverable path once W2 landed)
- sha256:
  - `09242ae742ebc3fc190c4ba4972ff796d5e7c7c0129a50f4d9da8d7c9ef29a3f  parts/acceptances.py`
- Run or open: scratch copy at jobs/stage-4/scratch/builder-b/s4 (app.py patched with the one-line registration — W1's file, not the real one) — live smoke: reset → release → advisory → scan → POST /acceptances: team owner 201, ops 201, replay exact, same key different until 409, unknown deployment 404, team-not-owner 404, not_exposed 409 (unknown advisory included), until < day 422, string until 422, accepted_until 40 shows on the derived record, summary risk 0 on the accepted day, acceptance survives export → import roundtrip.
- Checks I ran: `harness/bin/df-check stage-4 W4` → exit 0 (evidence: jobs/stage-4/evidence/20261216T185441Z-W4.log) — 5/5 ACs pass (AC22/AC23/AC24/AC25/AC26). W1's commit registers parts.acceptances in app.py; the file is restored to the deliverable path and the suite passes through the real route.
- Look at: the acceptance record (`from` = the request's day, `until`, `seq`) is the only state W4 writes; 404 checks deployment (then team ownership) before advisory/open-exposure.

## W6 · builder-b · 2026-12-16T18:27Z (re-hand-off 2026-12-16T19:16Z — re-verified against the current tree)

- Status: ready for verification (re-hand-off — hashes re-confirmed against a fresh suite run on the current tree)
- Built: export/import for the new state — export returns the service's own document (exposure-stage-1, version 1) with top-level seq + acceptances, advisory records carrying amendments + amended_day/withdrawn_day (always present) + published_seq/withdrawn_seq/exploited_seq, and the stored exposures are the derived records as of the export ({deployment_id, advisory_id, ecosystem, package, opened_day, fix_by, closed_day}, fix_by the current reading); import accepts stage-1, stage-2, stage-3 and stage-4 documents, distinguished by shape (stage-4: seq + acceptances + amendment fields; stage-3: stage-2 sections + as_of_floor; stage-2: yanks/freezes; stage-1: flat releases, no ecosystems); stage-1/2/3 documents normalize as stage-3 (every package plain or by ecosystem, releases get requires: [], amendments [], all amendment fields null, exposures validated for shape then discarded, as_of_floor = the document's highest_day, fresh seqs starting at 1 in deterministic order: scans in stored order → advisories (publication, amendments in stored order, withdrawal, exploited flag) → changes in stored order → acceptances in stored order); stage-4 documents keep their shape (advisory amendment fields required, acceptances validated for shape and consistency), exposures validated for shape then discarded; responses completed before the export travel with it (unchanged §13 semantics).
- Files: stage-4/parts/state_transfer.py (returned to the deliverable path once W2/W4 landed)
- sha256:
  - `1bcdb139683c8377d6644493dda037ef705df8842b6d4eba5f8089725735ea31  parts/state_transfer.py`
- Run or open: `cd <result>/stage-4 && python3 app.py` (PORT=8080) — live roundtrip (fresh scratch state): reset → releases → advisory → amendment → scan → export → import → 204 → derived exposures unchanged; in-memory validation: all four import paths (stage-1/2/3/4) pass; stage-3 import sets as_of_floor = the document's highest_day; stage-4 import keeps as_of_floor (travels); stage-4 import rejects inconsistent amendment fields (amendment-without-published-seq, withdrawn_day without withdrawn_seq, etc.).
- Checks I ran: `harness/bin/df-check stage-4 W6` → exit 0 (evidence: jobs/stage-4/evidence/20261216T190713Z-W6.log) — all four import paths pass; live smoke (fresh service): publish A1 (sev 95) → amendment day 8 (sev 70) → flag day 8 since=6 → scan → acceptance day 8 → export → import 204 → advisory record carries published_ranges/published_severity/exploited_request_day/exploited_day, acceptances with seq, derived exposures unchanged (accepted_until=12, exploited=true, overdue=false).
- Look at: the exported advisory record whitelists the W1-extended keys (published_ranges/published_severity/exploited_request_day, W1's commit adding them) — a stage-4 document now carries all three; stage-1/2/3 documents normalize to them honestly (never-amended: current == published; flag request day = the flag's recorded day).
- Re-hand-off note: the hash recorded above is the tree's current sha (parts/state_transfer.py 1bcdb139…, verified 2026-12-16T19:16Z). The suite was re-run on this tree at 19:07Z (evidence 20261216T190713Z-W6.log, exit 0); the exported stage-4 record carries all three moment keys and the roundtrip carries the derived exposures byte-identical.

## W1 · builder-a · 2026-12-16T13:50Z (re-open: record gaps for W2)

- Status: ready for verification (re-hand-off; the W1 gaps flagged by builder-b closed)
- Built: (a) the stored advisory record now carries `published_ranges` and `published_severity` (the published values, kept out of the outward record, added at publication) — the moment core's `advisory_timeline` reads the published values at moments before the first amendment instead of falling back to the current values; (b) the exploited flag now stores `exploited_request_day` (the flag request's `day`) alongside `exploited_day` (the since/flag day, outward) — the prefix cutoff must exclude the flag when `known` is below the flag's request day, even when `since <= known`; (c) `parts.acceptances` registered in `app.py`'s `load_parts` list (W4's one-line registration — W4's file is builder-b's and is NOT copied here; the route registers when builder-b moves it into the deliverable). Outward record unchanged (stage-3 shape + amended_day + withdrawn_day; no history, no seqs, no published_* internals).
- Files: stage-4/app.py, stage-4/parts/advisories.py
- sha256:
  - `89af23d1d706a5c8149819624d85c7bc72ea59a9dade57f7733e3aadf79ab274  app.py`
  - `85b2b069665fcc40ceb637f7765a579ce31866cf378803c97106afe1af56e7b4  parts/advisories.py`
- Run or open: `cd <result>/stage-4 && python3 app.py` (PORT=8080) — scratch copy at jobs/stage-4/scratch/w1-fix
- Checks I ran: live smoke on a fresh scratch copy (state.json removed, fresh service, port 18101): reset → release → publish A1 (sev 85) → scan → exploit A1 with since 4 (request day 10) → amend A1 day 11 (sev 70) — stored record carries published_ranges [{introduced 1.0.0, fixed 1.3.0}], published_severity 85, exploited_day 4, exploited_request_day 10, current severity 70, amended_day 11, amendments history [{day 11, seq 4, ranges null, severity 70}], published_seq 1, exploited_seq 3, withdrawn_day/withdrawn_seq null; withdrawal day 12 → 200 withdrawn_day 12 → amend withdrawn 409 withdrawn / flag withdrawn 409 withdrawn / double withdrawal 409 → publish replay (key rk2) byte-identical 201 with severity 85 → GET outward shape only (no history, no seqs, no published_*). `df-check stage-4 W1` → exit 0 (suite ready; evidence jobs/stage-4/evidence/20261216T190344Z-W1.log — AC2/AC3/AC4/AC5/AC6/AC7/AC8/AC9/AC10 pass).
- Look at: `published_ranges`/`published_severity` are stored-internal only (never outward); `exploited_request_day` is the flag's request day, stored alongside `exploited_day` (the since/flag day); the export (W6) must carry the three new keys (PLAN update needed, Architect) or the roundtrip drops them — flagged to builder-b; W2 (exposures_core.py) must read `exploited_request_day` in prefix_cutoff instead of `exploited_day` — flagged to builder-b.

## W5 · builder-a · 2026-12-16T19:30Z

- Status: ready for verification
- Built: stage-3 starting policy + stage-4 acceptance rule — every open exposure accepted on the plan's day is left off the ranked list (build_list iterates the moment core's open_exposures, not the never-stored state["exposures"]; accepted_until not None → skip); rule 4 / the set-closing fallback iterate only that ranked list so accepted exposures are never counted; the plan's weight is 0 for an accepted exposure (_weight guard). Derived-exposure fixes: the running version and rule-3 carried-out set come from the timeline scan derivation (the record's packages derivation), not the always-empty dep["packages"] — the same derivation the record shows, so the spec's "the plan upgrades only deployments, packages the deployment runs" is met.
- Files: stage-4/parts/plans.py
- sha256:
  - `50a13d3c147a685c62412942d64ff2029b445ffe5a2f3b499a7e3bd3ae6522d8  parts/plans.py`
- Run or open: `cd <result>/stage-4 && python3 app.py` (PORT=8080)
- Checks I ran: `harness/bin/df-check stage-4 W5` → exit 0 (evidence jobs/stage-4/evidence/20261216T192833Z-W5.log — AC30, AC33 pass). Full suite `harness/bin/df-check stage-4` → exit 0 (evidence jobs/stage-4/evidence/20261216T192812Z-all.log — every AC passes, including the stage-3 example scenarios in the AC1 group).
- Look at: rule-4 and the fallback iterate only the ranked list (accepted exposures never counted); _weight returns 0 when accepted_until is not None (the "weight-0 path" kept); the ranked list and the carried-out set derive from the core (scan_timeline) exactly as the record does; the current_text == exposure's version by construction (open_exposures drops inconsistent exposures).

## W3 fix · builder-a · 2026-12-16T19:45Z

- Status: ready for verification
- Built: the stage-4 import rule on the scan gate — after a stage-3 (or stage-2/stage-1) document import, a scan dated before the imported document's highest `day` is `409 stale_time` (enforced via the `as_of_floor` floor in the scan handler, which the W6 docstring already names as the enforcer). A scan at the floor day is unaffected; the existing §Late scans 14-day gate is unchanged.
- Files: stage-4/parts/deployments.py
- sha256: `9d88031eae344df7adedfee25dc2c7bcb056f395a7b1911a833399311a297997  parts/deployments.py`
- Checks I ran: `df-check stage-4 W3` → exit 0 (evidence jobs/stage-4/evidence/20261216T193855Z-W3.log); `df-check stage-4` (full suite) → exit 0 (evidence jobs/stage-4/evidence/20261216T194125Z-all.log). Live smoke: stage-1 export (highest_day 10) imported into a scratch deliverable → scan dated 9 → 409 stale_time; scan dated 10 → 200; `known=9` → 422 (unchanged). Scratch copy removed afterwards.
- Look at: the gate lives immediately after the idempotency replay (replayed responses still repeat exactly), before the unknown_release check; the floor defaults to 0 for a freshly seeded service, so the existing 14-day rule is untouched for pre-import services.

## W3 fix · builder-a · 2026-12-16T19:51Z (re-hand-off for Verifier)

- Status: ready for verification (fresh re-hand-off of the current file, `deployments.py` at 9d88031e…, after W2's commit)
- Built: post-import floor gate — after a stage-3/stage-2/stage-1 import, a scan dated before the imported document's highest `day` is `409 stale_time` (`day < state["as_of_floor"]`); the 14-day Late-scans gate is unchanged; the module docstring states the floor rule.
- Files: stage-4/parts/deployments.py
- sha256: `9d88031eae344df7adedfee25dc2c7bcb056f395a7b1911a833399311a297997  parts/deployments.py`
- Checks I ran: `df-check stage-4 W3` → exit 0 (evidence jobs/stage-4/evidence/20261216T195102Z-W3.log — AC17, AC19, AC31); `df-check stage-4` (full suite) → exit 0 (evidence jobs/stage-4/evidence/20261216T195107Z-all.log). Fresh live smoke from earlier (scratch copy, removed): stage-1 export with highest_day 10 → import → scan day 9 → 409 stale_time ("day 9 is before the import floor 10"); scan day 10 → 200; GET /exposures?as_of=10&known=9 → 422 (unchanged).
- Look at: the gate sits immediately after the idempotency replay (replayed responses still repeat exactly), before the unknown_release check; `as_of_floor` defaults to 0 for a freshly seeded service, so the pre-import path is byte-identical to before the fix.
