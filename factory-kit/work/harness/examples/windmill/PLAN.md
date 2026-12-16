# Plan: Windmill animation (worked example)

Owner: Architect. Source of truth for work items, file ownership and interfaces. Builders edit only the files listed for their own items.

All paths in this file are relative to the job folder `jobs/windmill/`.

## Approach

Recipe: `harness/patterns/animation.md`. One SVG in `src/index.html`, one layer `<g>` per part, one clock in
`src/parts/main.js` that calls each part's draw function. Each part is its own file so two builders work in
parallel; `harness/bin/df-bundle windmill` makes the single-file deliverable `dist/index.html`.

## Interfaces

- viewBox `0 0 800 600`, `preserveAspectRatio="xMidYMid meet"`, the `<svg>` sized 100vw x 100vh; sky and field
  drawn from x = -400 to 1200 so a wide window shows no blank strips.
- Layers, back to front: `#sky`, `#clouds`, `#field`, `#tower`, `#sails`, `#bird`.
- `src/index.html` (W1) loads, in this order, from the start: `parts/motion.js`, `parts/main.js`, `parts/sails.js`,
  `parts/bird.js`, `parts/clouds.js`. Files not written yet are left out by df-bundle; no stubs.
- `src/parts/motion.js` (W1): a copy of `harness/patterns/motion.js` (gives `loop`, `rotate`, `onCircle`, ...).
- `src/parts/main.js` (W1) defines:
  - `const G = { hub: [470, 230], sailLength: 150, towerBase: [[420, 480], [520, 480]], horizon: 420, P: 4 };`
  - `PARTS`, `addPart` and the one `loop(G.P, ...)` exactly as in animation.md.
- Every part is a classic script defining a global `function draw<Part>(phase)` and ending with
  `addPart('draw<Part>', draw<Part>);`; no import/export.
- `drawSails(phase)` (W2): 4 sails inside `#sails`, rotated by `90 * phase` degrees about `G.hub`.
- `drawBird(phase)` (W3): bird inside `#bird`, x from -60 to 860 over one loop, y about 140, wings flap 4 times per loop.
- `drawClouds(phase)` (W4): 3 clouds inside `#clouds`, drifting one tile of 1600 per loop, drawn twice for wrap-around.
- Colours: sky `#bfe3ff`, field `#7cc36b`, tower `#c9a27a`, sails `#f5f0e6` with `#555` outline, bird `#333`.

## Work items

| Item | Owner | Files (only the owner edits them) | Covers | Depends on | Done when |
|------|-------|-----------------------------------|--------|------------|-----------|
| W1 | builder-a | `src/index.html`, `src/parts/main.js`, `src/parts/motion.js` (a copy) | AC1, AC2 | - | `df-check windmill W1` shows AC1, AC2 PASS; sky, field and tower visible |
| W2 | builder-a | `src/parts/sails.js` | AC3, AC4, AC5 | W1 | sails turn about the hub; df-look names a windmill |
| W3 | builder-b | `src/parts/bird.js` | AC6 | W1 | the bird moves; df-look names a bird |
| W4 | builder-b | `src/parts/clouds.js` | AC7 | W1 | clouds drift (Nice: only after AC1 to AC6 are APPROVED) |
| T1 | test-author | `check.sh`, `TESTS.md` | all | - | `check.sh` has one group per AC |

## Open questions

(none)

## Change log

- 2026-01-01T10:06Z plan written
