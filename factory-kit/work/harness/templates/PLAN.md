# Plan: {{TITLE}}

Owner: Architect. Source of truth for work items, file ownership and interfaces. Builders edit only the files listed for their own items.

All paths in this file, HANDOFF.md and check.sh are relative to the job folder `jobs/{{SLUG}}/`. From the workspace, put `jobs/{{SLUG}}/` in front.

## Approach

(3 to 6 lines: how the deliverable is put together)

## Interfaces

Exact names every item relies on, so parallel work fits together without asking: file names, element ids, function names and signatures, data shapes, sizes, colours.

- (e.g. `src/parts/beam.js` defines the global `function drawBeam(phase)` (classic script, no import/export) and draws only inside `<g id="beam">`; `src/index.html` loads it as `<script src="parts/beam.js"></script>` from W1 on, before the file exists; the file ends with `addPart('drawBeam', drawBeam);`; viewBox `0 0 800 600`)
- (a program, e.g. `store.py` defines `load() -> dict` and `save(data: dict) -> None` and is the only code that touches the data file the request names; every command or endpoint reports errors in the one shape SPEC.md gives; see `harness/patterns/program.md`)

## Work items

| Item | Owner | Files (only the owner edits them) | Covers | Depends on | Done when |
|------|-------|-----------------------------------|--------|------------|-----------|
| W1 | builder-a | | AC1 | - | `harness/bin/df-check {{SLUG}}` shows AC1 PASS |
| W2 | builder-b | | | W1 | |
| T1 | test-author | `check.sh`, `tests/`, `TESTS.md` | all | - | `check.sh` has one group per AC |

Rules for this table:
- W1 is the walking skeleton: the smallest end-to-end version of the deliverable that already opens or runs. Everything else improves it.
- At most 6 W items. Each item touches at most 2 files and about 200 lines. No two W items share a file.
- Every AC is in the Covers column of exactly one W item: `df-check <slug> Wn` runs only the ACs of Wn's row.
- An item that needs another item's output names it in "Depends on" and uses only what "Interfaces" promises.
- P items (polish) come only after every Must is APPROVED. A P item may edit an APPROVED item's files; its Covers lists the ACs those files affect, so they are checked again. A P item that adds a new part also gets `src/index.html` (for its layer and `<script>` line).
- At [FREEZE], Architect writes `dropped` in the Done-when cell of every dropped row; nobody works on a dropped row.

## Open questions

(Each open question with the answer used until PI Lead overrules it in SPEC.md. Never hold the plan for an answer.)

## Change log

- (time) (what changed, e.g. "W3 re-split into W3a/W3b after second bounce", or "[FREEZE] dropped W5, W6")
