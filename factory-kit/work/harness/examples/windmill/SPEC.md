# Windmill animation (worked example: shows the expected level of detail; not a real job)

Job: `jobs/windmill/`   Started: 2026-01-01T10:00Z   Time budget: 45 min   Owner of this file: PI Lead
Status: OPEN

## Request (the person's words, verbatim)

> Make an animation of a windmill in a field with its sails turning, and a bird flying past. One HTML file that works offline. 45 minutes.

## Deliverable

- Path: `jobs/windmill/dist/index.html`, built from `src/` with `harness/bin/df-bundle windmill`
- How to open it: open the file in a browser; it fills the window, plays by itself and loops.
- Must work offline: no CDNs, no web fonts, no outside requests at runtime. No package installs.

## Assumptions (decided here so nobody waits; the person can override)

- A1: side view, flat cartoon style, viewBox `0 0 800 600`, sky above a green field, scaled to fill the window.
- A2: one loop lasts 4 s; the sails turn a quarter turn per loop (4 identical sails, so the loop is seamless).
- A3: the bird crosses from left to right once per loop and flaps 4 times while crossing.

## Acceptance criteria

| AC | Must/Nice | Criterion | How it is checked |
|----|-----------|-----------|-------------------|
| AC1 | Must | `dist/index.html` exists and is one self-contained file | `test -f dist/index.html`; no `<script src>` / `<link href>` in it |
| AC2 | Must | opens offline with no JS errors, is not blank and fills a 1440x900 window | `harness/bin/web-check dist/index.html --expect-fit` exits 0 |
| AC3 | Must | it animates and the loop has no jump | `harness/bin/web-check dist/index.html --expect-motion` exits 0 (its `loop seam:` line says ok) |
| AC4 | Must | the sails turn about the hub, never off-centre | `web-check --expect-moving '#sails'` exits 0; in `motion.png` the hub is grey and the sails red |
| AC5 | Must | a viewer recognizes a windmill (tower, four sails on a hub) whose sails turn | `harness/bin/df-look <ac3 folder>/sheet.png` names a windmill unprompted |
| AC6 | Must | a bird flies across the sky | `web-check --expect-moving '#bird'` exits 0; df-look names a bird or a flying shape |
| AC7 | Nice | drifting clouds | `web-check --expect-moving '#clouds'` exits 0 |

Nice-to-have criteria are built only after every Must is APPROVED, and only within the time budget.

## Out of scope

- Sound, interaction.

## Change log

- 2026-01-01T10:00Z created
