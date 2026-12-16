# Plan: Exposure stage 4

Owner: Architect. Source of truth for work items, file ownership and interfaces. Builders edit only the files listed for their own items.

All paths in this file, HANDOFF.md and check.sh are relative to the job folder `jobs/stage-4/`. From the workspace, put `jobs/stage-4/` in front.

The deliverable is `<result>/stage-4/` (`/Users/yuweisun/dark-factory/hack/band-work/result/stage-4/` — in this file, a repo-relative path inside the deliverable). Stage-3 was copied in as commit eb05828 (Integrator, rule 29) and nobody touches `stage-3/` again; stage-4's files are stage-3's files changed in place.

## Approach

Recipe: `harness/patterns/program.md` (local HTTP service). Stage-4 = stage-3's code changed in place, adding the spec's six parts on top of stage-3, with one structural re-architecture: **exposures are derived, never stored** — they are recomputed on read from the raw timeline (scans + advisory publication/amendments/withdrawal/exploited flags), which is the one correct reading of stage-4's restatement of rule 2 / §9 / rule 5 by moment.

- `app.py` (W1, builder-a): `next_seq()` (a global acceptance counter, one increment per stored record) and `default_state()` gains `"seq": 0` and `"acceptances": []`. Nothing else changes.
- `parts/advisories.py` (W1, builder-a): `POST /advisories/{id}/amendments` and `POST /advisories/{id}/withdrawal` (new endpoints), the advisory record gains `amended_day` and `withdrawn_day` (always present) and an amendment history for the moment core, `POST /advisories/{id}/exploited` gains `since`, `409 withdrawn` on amend/withdraw/flag of a withdrawn advisory.
- `parts/exposures_core.py` (NEW, W2, builder-b): the pure moment-timeline computation — requests ordered by `(day, seq)`; the deployment runs at a moment what its last scan up to it reported; an advisory has at a moment the ranges/severity of its last amendment up to it (or the published values), covering nothing before its publication or after its withdrawal; exposures are the hold intervals, with `opened_day` = the day of the first moment; read-time derivations (`version`, `via`, `fix_by` from the severity on the day read, `exploited`, `overdue`, `accepted_until`, weights). No I/O, no LOCK.
- `parts/exposures.py` (W2, builder-b): `GET /exposures` rewritten on top of the core — moment-based `version`/`via`/`fix_by`/`exploited`/`overdue`/`accepted_until`, `as_of` + `known`, every other query parameter as without `as_of`.
- `parts/summary.py` (W2, builder-b): `GET /summary` rewritten — moment-based exposures, `as_of` + `known`, `day` = `as_of`, weights on that day (weight 0 and not overdue on accepted days).
- `parts/deployments.py` (W3, builder-a): late scans (scan `day ≥ highest_day − 14`, else `409 stale_time`); the scan stores its `seq`; the deployment record (and the scan 200 response) derives from the timeline (last scan in the `(day, seq)` ordering) — `last_scan_day` = the highest `day` among the deployment's scans; changes store `seq`.
- `parts/acceptances.py` (NEW, W4, builder-b): `POST /acceptances` — idempotent, symmetried validated, team (own deployments) or ops, 201.
- `parts/plans.py` (W5, builder-a): the stage-3 starting policy with every open exposure accepted on the plan's day left off the list; rule 4 must not count such exposures; the plan's weight is 0 on accepted days.
- `parts/state_transfer.py` (W6, builder-b): export/import for the new state (advisory amendments, `acceptances`, `seq`); import of stage-3 documents (advisories never amended or withdrawn, no acceptances, quarter continues; responses completed before the export are repeated exactly); after such an import, a scan dated before the highest `day` the document records is `409 stale_time`, and `known` must also be at least that day (earlier → `422 validation_failed`).

The dashboard page is unchanged from stage-3 (SPEC A14); stage-4 adds no dashboard elements. The yanked/frozen/release/deps/tokens/versions files are unchanged.

## Interfaces

### Data shapes (storage-internal)

- `state["seq"]`: int ≥ 0 — number of stored records. Every record the moment core reads (scan, advisory publication, each amendment, the withdrawal, the exploited flag, each acceptance, each change) carries its own `seq`; `app.next_seq()` increments `state["seq"]` and returns the new value and is called once per stored record by its handler.
- `state["acceptances"]`: list of `{"deployment_id", "advisory_id", "from", "until", "seq"}` — `from` is the day the request carried (the acceptance's `day`); `until ≥ from`.
- Advisory record (stored in `state["advisories"]`): stage-3's record (`advisory_id`, `ecosystem`, `package`, `ranges`, `severity`, `likelihood`, `published_day`, `exploited_day`) gains `"amendments": [{"day", "seq", "ranges": [...]|null, "severity": int|null}]` (each amendment carries at least one of `ranges` and `severity`; the absent one is `null`), `"published_seq": int`, `"withdrawn_day": int|null`, `"withdrawn_seq": int|null`, `"exploited_seq": int|null`, `"exploited_request_day": int|null` (the day of the exploited request — its own moment, which may be later than `exploited_day` when the flag carried `since`; `null` before the flag), and `"amended_day": int|null` (the day of its last amendment, or `null` before any amendment). The record also stores `"published_ranges": [...]` and `"published_severity": int` — the values the advisory was published with (always present once published), so timeline reads at any moment before the first amendment use them; the record's own `ranges`/`severity` are the current values — the last amendment's values, or the published values. The amendment history and the three internal keys (`published_ranges`, `published_severity`, `exploited_request_day`) are stored internal — never outward. **Outward** (`GET /advisories/{id}` response): the stage-3 record shape plus `amended_day` and `withdrawn_day` (always present), current ranges/severity — no amendment history, no seqs, no `published_*`, no `exploited_request_day` — consistent with the stage-4 spec sentence ("The advisory record shows its current ranges and severity, and always carries `amended_day` ... and `withdrawn_day` ...").
- Exposure records (**derived, never stored**): `{"deployment_id", "advisory_id", "ecosystem", "package", "opened_day", "closed_day"}` — an interval; `closed_day` = the day of the moment the exposure stopped holding (`null` while open). `opened_day` = the day of the first moment rule 2 held. Nothing else is stored or shown — `fix_by`, `version`, `via`, `exploited`, `overdue`, `accepted_until` are derived at read time.

### `parts/exposures_core.py` (W2, pure — no I/O, no LOCK)

Imported as `from parts import exposures_core` (import path `parts.exposures_core`). All functions are pure:

- `prefix_cutoff(state, known)` -> int|None — the `seq` of the first stored record with `day > known` (the smallest `seq` among stored records — scans, advisories, amendments, withdrawals, exploited flags, acceptances and changes — whose `day > known`), or `None` when `known` is absent. The exploited flag’s day is its stored `exploited_request_day` (the request day), never `exploited_day`. Every record with `seq < cutoff` is in the known world.
- `scan_timeline(dep, cutoff=None)` -> sorted list of `{"day", "seq", "packages"}` (sorted by `(day, seq)`), dropping scans with `seq >= cutoff` when `cutoff` is not `None`.
- `advisory_timeline(adv, cutoff=None)` -> `{"published_day", "published_ranges", "published_severity", "amendments": [{"day", "seq", "ranges", "severity"}], "withdrawn_day", "withdrawn_seq", "exploited_day", "exploited_seq", "exploited_request_day", "published_seq"}` — records with `seq >= cutoff` dropped. `exploited_day` and `exploited_request_day` are distinct: the day from which the advisory is exploited (the `since`) is `exploited_day`; the flag request’s own day is `exploited_request_day` (the moment the flag counts for the prefix). `published_ranges`/`published_severity` come from the record (the publication-time values).
- `advisory_at(adv, moment, cutoff=None)` -> `{"ranges": [...], "severity": int, "covers": bool}` — the advisory's ranges/severity at `moment` (the last amendment up to `moment`, else the published values); `covers` is `False` at any moment before its publication or at/after its withdrawal ("covers nothing before its publication or after its withdrawal").
- `exposure_intervals(dep, advisory, state, cutoff=None)` -> list of `{"opened_day": int, "closed_day": int|null}` — one interval per hold stretch (a close-then-reopen is a new exposure), computed over the `(day, seq)`-ordered moment set of the advisory's timeline (publication, amendments, withdrawal) and the deployment's scan timeline.
- `open_exposures(state, day, known=None)` -> `{"deployment_id", "advisory_id", "ecosystem", "package", "opened_day", "closed_day", "version", "via", "fix_by", "exploited", "overdue", "accepted_until"}` — every derived interval that holds at the end of the day read (`opened_day ≤ day` and (`closed_day` is None or `closed_day > day`)), in `(deployment_id, advisory_id)` order:
  - `version` = the running version of the exposure's package at the day read (the last scan ≤ the day read, or `null` → the exposure is not shown — the exposure is not consistent with the state).
  - `via` = `parts/deps.py`'s `via(...)` on those packages.
  - `fix_by` = `opened_day + delta(severity_on_the_day_read)`, where the severity on the day read is the advisory's severity at the moment at the end of the day read (its last amendment up to that moment, or the published severity), `delta` per stage-1 §9.
  - `exploited` = the advisory's `exploited_day` (in the world the prefix describes, when `known` is passed) ≤ the day read.
  - `overdue` = the day read > `fix_by` and the exposure is not accepted on the day read.
  - `accepted_until` = the highest `until` among acceptances of the same `(deployment_id, advisory_id)` with `from ≤ day read ≤ until` (in the world the prefix describes), or `null`.
- `weight(state, exposure, day, known=None)` -> int — stage-1 §11: `criticality × severity × (10 if exploited_day ≤ day else 1) × (5 if day > fix_by and not accepted on day else 1)`; `0` when the exposure is accepted on `day`.

### `app.py` (W1)

- `next_seq()` — increments `state["seq"]` and returns the new value; called once per stored record by the handler storing it.
- `default_state()` gains `"seq": 0` and `"acceptances": []`; every other key unchanged.
- Nothing else changes (no exposures stored, no recompute here — the core is the only place the timeline is read).

### `parts/deployments.py` (W3)

- The scan handler accepts `day ≥ highest_day − 14`; `day < highest_day − 14` → `409 stale_time` (stage-4 §Late scans); every other request keeps §3's rule unchanged, and all the stage-3 validations and responses stay byte-identical except where noted.
- The scan stores the scan with its `seq` (`app.next_seq()`), keeping unsorted order in `dep["scans"]`. The deployment's `packages` and `last_scan_day` in the record (and in the scan's `200` response) are derived from the timeline — the last scan in the `(day, seq)` ordering — and `last_scan_day` is the highest `day` among the deployment's scans, never the last scan's day. The GET record behaves the same, with `as_of` the same as stage-3 (the day read is the `as_of`, or the highest accepted day, and the same derivation is applied).
- Late scans are stored in the same `dep["scans"]` list; the ordering matters only via the core.
- `POST /deployments/{id}/changes` records each change with its `seq` (`app.next_seq()`), in the same list `dep["changes"]`, and the change's stored shape is `{"day", "seq", "criticality"?, "windows"?}`.
- The scan response and `GET /deployments/{id}` use the same `deployment_json_for` as stage-3, fed from the derivation (`packages` = the last scan's packages, `last_scan_day` = the highest scan day).

### `parts/exposures.py` (W2) — `GET /exposures`

- Keeps the stage-3 shape and parameters; gains `known` together with `as_of`: `known` must be `≥ as_of` and `≤ highest accepted day`, else `422 validation_failed` (checked after `limit`, `after`, `as_of` and `deployment_id`); `known` without `as_of` → `422 validation_failed`. `known` has the same floor as `as_of` (after a stage-3 document import: `known ≥ as_of_floor`; stage-3's floor rule unchanged otherwise).
- The response shows **day `as_of` as the service knew it at the end of day `known`** when `known` is present (prefix filter applied in the core); without `known`, the response shows the day `as_of` (or the highest accepted day) as the service knew it **now** — including what a late scan received afterwards says about it (no prefix filter).
- Every other query parameter (`deployment_id`, `ecosystem`, `limit`, `after`) applies as without `as_of`.
- The exposure list, `version`, `via`, `fix_by`, `exploited`, `overdue` and `accepted_until` come from `open_exposures(...)`. Closed intervals do not appear as open exposures (but are dropped entirely at the read; the export is the only place they are shown).

### `parts/summary.py` (W2) — `GET /summary`

- Gains `known` as in `parts/exposures.py`. `day` = `as_of`. `open_exposures` counts the derived exposures open at the end of the day read; `overdue` is the number of those not accepted on the day read with the day read > `fix_by`; `exploited_open` counts those whose exploited_day ≤ the day read (in the world the prefix describes); `risk` sums `weight(...)` on the day read (weight 0 on accepted days).

### `parts/acceptances.py` (W4, NEW)

- `POST /acceptances` — team (own deployments) or ops. Body: exactly `{"deployment_id", "advisory_id", "until", "day"}`. `until` is an integer ≥ `day` (else `422 validation_failed`); `day` follows the normal (non-scan) §3 rule. `Idempotency-Key` required (§12). Unknown deployment, or another team's to a team, is `404 not_found` (the advisory is checked last). An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`. `201 {"acceptance": {"deployment_id", "advisory_id", "from", "until"}}` — `from` is the day the request carried. Stored in `state["acceptances"]` with `seq` (`app.next_seq()`).
- The "open exposure" check is against the core's derived exposures read at the current end of the timeline (the request's day is the acceptance's `from`).
- The idempotency replay (§12) and the response store the same way the other state-changing endpoints do.

### `parts/plans.py` (W5)

- The stage-3 starting policy is unchanged except: **every open exposure accepted on the plan's day is left off the list** — the exposure is excluded from `build_list()` (an acceptance with `from ≤ plan's day ≤ until`, in the *current* timeline). Rule 4 ("fewer than `slots` slots only when no set … would close an open exposure") must not count an accepted exposure. The plan's weight on the plan's day is 0 for an accepted exposure (the exclusion is the only needed change, but the weight-0 path must not be deleted: rule 4 and the fallback both rely on the ranked list being derived from open exposures the plan may close).

### `parts/state_transfer.py` (W6)

- The export format stays `exposure-stage-1` version 1, extended: top-level `"seq": int` and `"acceptances": [...]`; advisory records carry `"amendments"` (list), `"amended_day"` and `"withdrawn_day"` (always present), `"published_seq"`, `"withdrawn_seq"`, `"exploited_seq"`, `"published_ranges"` (list), `"published_severity"` (int) and `"exploited_request_day"` (int or `null`) — the three publication/flag moment keys — without leaking anything else; the stored `"exposures"` are the **derived** records as of the export: `{deployment_id, advisory_id, ecosystem, package, opened_day, fix_by, closed_day}` — the stage-3 flat shape plus nothing else (fix_by is the current reading).
- Import accepts stage-1, stage-2, stage-3 and stage-4 documents, distinguished by shape (as stage-3): a stage-4 document carries `"seq"` (int) and `"acceptances"` (list) and the advisory records carry the amendment fields; a stage-3 document (stage-2 sections + `as_of_floor`) is normalized as stage-3 with `amendments: []`, `amended_day: null`, `withdrawn_day: null`, `published_seq: null`, `withdrawn_seq: null`, `exploited_seq: null` (all null — the import assigns fresh seqs); its advisories also gain `published_ranges` (the record’s `ranges` — the document never amended anything), `published_severity` (the record’s `severity`) and `exploited_request_day` (the recorded `exploited_day` — stage-3 documents record the flag’s day as the exploited day) — null when never flagged; stage-2/stage-1 documents normalize as stage-3 does.
- **After a stage-3 (or stage-2/stage-1) document import, `as_of_floor` = the document's `highest_day`** (as stage-3), and in stage-4 it is additionally the floor for scans: a scan dated before the highest `day` the document records is `409 stale_time`; and `known` must also be at least `as_of_floor` (earlier → `422 validation_failed`).
- Import assigns `seq` values to the imported records (the publication seq of each advisory, each scan's seq, each change's seq, each acceptance's seq — in a deterministic order: scans in stored order, then advisories in stored order, then changes in stored order, then acceptances in stored order), starting at 1, so the moment ordering is total. The imported flat exposures records are validated for shape then discarded (exposures are derived on read).
- Responses completed before the export are repeated exactly as they were (unchanged §13).

### `versions.py`, `parts/dashboard.py`, `parts/releases.py`, `parts/deps.py`, `parts/tokens.py`, `parts/yanks.py`

Unchanged from stage-3.

## Work items

| Item | Owner | Files (only the owner edits them) | Covers | Depends on | Done when |
|------|-------|-----------------------------------|--------|------------|-----------|
| W1 | builder-a | `parts/advisories.py`, `app.py` | AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10 | - | amendments/withdrawals endpoints land exactly as specified; `POST /advisories/{id}/exploited` gains `since`; `409 withdrawn` on amend/withdraw/flag of a withdrawn advisory; the record shape (always `amended_day`/`withdrawn_day`) carries an amendment history; publication records the publication `seq` **and stores `published_ranges`/`published_severity` (the publication-time values, always present once published)**; the exploited flag stores `exploited_request_day` (the request day, never `exploited_day`, which may be earlier via `since`); `app.py` gains `next_seq()`, the two new default-state keys **and the one-line `parts.acceptances` registration in `load_parts`** (the W4 route); `df-check stage-4 W1` exits 0 |
| W2 | builder-b | `parts/exposures_core.py` (new), `parts/exposures.py`, `parts/summary.py` | AC11, AC12, AC13, AC14, AC15, AC16, AC18, AC20, AC21, AC27, AC28, AC29 | W1 | moment core + moment-based reads: `GET /exposures` and `GET /summary` gain `known` (with `as_of`; `422` otherwise, checked after `as_of`), derive `opened_day`/`closed_day`/`version`/`via`/`fix_by`/`exploited`/`overdue`/`accepted_until` from the raw timeline (including late scans — `opened_day` is the day of the first moment it held), `GET /summary` counts and risk on that day, weight 0 and not overdue on accepted days; `df-check stage-4 W2` exits 0 |
| W3 | builder-a | `parts/deployments.py` | AC17, AC19, AC31 | W1 | late scans: scan `day ≥ highest − 14` (else `409 stale_time`); other requests unchanged §3; scans and changes store `seq`; the record (and scan response, and GET) derives packages and `last_scan_day` from the timeline, `last_scan_day` = the highest `day` among the deployment's scans; `df-check stage-4 W3` exits 0 |
| W4 | builder-b | `parts/acceptances.py` (new) | AC22, AC23, AC24, AC25, AC26 | W1, W2 | `POST /acceptances`: exactly `{deployment_id, advisory_id, until, day}`; (gated on the `parts.acceptances` registration in app.py — W1's file); `until ≥ day`; idempotent (§12); `404 not_found` (unknown deployment or another team's to a team); `409 not_exposed` (no open exposure to the advisory, including an unknown advisory); `201 {"acceptance": {"deployment_id", "advisory_id", "from", "until"}}`; stored in `state["acceptances"]` with `seq`; `df-check stage-4 W4` exits 0 |
| W5 | builder-a | `parts/plans.py` | AC30, AC33 | W2 | stage-3 starting policy + every open exposure accepted on the plan's day left off the list; rule 4 must not count such exposures; the plan's weight is 0 on accepted days; `df-check stage-4 W5` exits 0 |
| W6 | builder-b | `parts/state_transfer.py` | AC32 | W1, W2, W4 | export/import for the new state (advisory amendment history, `published_ranges`/`published_severity`/`exploited_request_day` — the three moment keys — `acceptances`, `seq`) + stage-3 document import (normalized at import; `as_of_floor` = document's highest `day`; a scan dated before the highest `day` the document records is `409 stale_time`; `known` must be ≥ that day, else `422`); the imported flat exposures records are validated for shape then discarded; responses completed before the export are repeated exactly; `df-check stage-4 W6` exits 0 |
| T1 | test-author | `check.sh`, `tests/`, `TESTS.md` | all | - | `check.sh` has one group per AC (Must and Nice alike); `df-check stage-4` runs (failures expected until the parts land); `df-check stage-4 Wn` exits 0 per item |

Notes on Covers:

- AC1 is re-checked by the full suite via the harness run (Verifier runs it per approval round; Integrator before [MERGED]); it is not a W item.
- AC29 ("on a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0") is covered by W2 (the exposure record's `overdue` and the summary's weight are the two halves, both in W2's files); the plan-side weight-0 path in `parts/plans.py` is the plan's application of the same rule, recorded in W5's Done-when cell.
- AC18 (the late scan's effect on what the deployment runs) is the moment core's behavior — pinned in W2's exposures; W3 pins the endpoint half (AC17) and `last_scan_day` (AC19).
- AC31 ("nothing in the service changes state from a plan; scans remain the only writer of what a deployment runs") is a structural check with no code path — pinned in W3, exercised in the suite as a "plan writes nothing" assertion.
- AC16 ("reading the past shows each day as it is known now, including what a late scan received afterwards says about it") is pinned by W2's exposures/summary reads (no prefix filter); AC21 (`known`) is pinned by the same item with the core's `prefix_cutoff`.

## P items (polish)

Polish items are added by Architect after [MERGED], per PI Lead's [POLISH]; they re-check the ACs their files affect. Nothing is added yet — the polish set is a PI Lead decision.

## Open questions

- **Known-prefix — the literal reading:** the prefix is "the requests the service accepted before it first accepted a request with a `day` greater than `known`" — requests before the first stored record whose `day > known` (in `seq` order). LITERAL — it can be much smaller than the day-based window (e.g. after a late scan with `day = 24` when the highest accepted day is 30, `known = 25` yields an empty prefix). PI Lead can overrule in SPEC.md. (2026-12-16: amended — the exploited flag’s day is its stored `exploited_request_day` (the request day), not `exploited_day`, which may be earlier via `since`. This is decided, not open.)
- **Late scan outward shape:** the scan response and `GET /deployments/{id}` derive from the timeline (the last scan in the `(day, seq)` ordering) — i.e. `packages`/`last_scan_day` show the state at the current end of the timeline, not the state the late scan implies for the earlier days. PI Lead can overrule in SPEC.md.
- **Import-time re-sequencing:** imported records are re-sequenced at import time (scans, then advisories, then changes, then acceptances — each in stored order), `seq` starting at 1. The imported flat exposures records are validated for shape then discarded. PI Lead can overrule in SPEC.md.
- **`opened_day` semantics:** a late scan that changes what the deployment runs retroactively moves the exposure's `opened_day` earlier (the day of the late scan's moment) — the literal reading of "Its `opened_day` is the day of its first moment". PI Lead can overrule in SPEC.md.
- **`known` floor after a stage-3 import:** `known` must be at least the highest `day` the document records (`as_of_floor`), else `422 validation_failed` — the same floor as `as_of`. PI Lead can overrule in SPEC.md.

## Change log
- 2026-12-16T19:30Z stale line corrected: the 18:45Z entry's "W6's extension … remains PENDING" note was stale — W2/W4 are ready and the whitelist extension is landed and verified (state_transfer.py, builder-b). No plan change otherwise.

- 2026-12-16T19:00Z outward-record note made explicit: the amendment history and the three publication/flag moment keys (`published_ranges`, `published_severity`, `exploited_request_day`) are stored internal — never outward; the outward record remains exactly the stage-3 shape plus `amended_day`/`withdrawn_day` (no `published_*`, no `exploited_request_day`).
- 2026-12-16T16:03Z created (staged build; stage-3 committed state eb05828)
- 2026-12-16T18:45Z key-name fix: the flag's request-day record key is `exploited_request_day` (the name builder-a's fix and builder-b's moment core already use), not the `exploited_flag_day` recorded in the 18:35Z entry — semantics unchanged. The export whitelist and stage-3 normalization name the three moment keys; W6's whitelist extension has landed (builder-b, verified): the export whitelists and stage-4 validation require the three moment keys; stage-1/2/3 imports normalize to them.
- 2026-12-16T18:35Z W1 record shape completed and one-line route registration added — decided after the blocked W2/W4 items surfaced the gap: the advisory record now stores `published_ranges` (the validated ranges as published), `published_severity` (the severity as published, both always present once published) and `exploited_request_day` (the flag request’s day); `app.py`'s `load_parts` must include `parts.acceptances` (the W4 route, W4 blocked on it). Export/import (W6) carry the three new keys in the whitelist and validation; stage-3 normalization sets `published_ranges`/`published_severity` to the record’s current values and `exploited_request_day` to the recorded `exploited_day`. W1 re-hand-off and re-approval expected; W2/W4/W6 unblock.
