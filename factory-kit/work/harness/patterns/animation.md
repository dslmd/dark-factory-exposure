# Pattern: an animated illustration in one HTML file

Use this when the deliverable is something people watch: a character doing something, a machine,
a scene. It is the shortest path to a result that looks right, fills the window and loops cleanly.
(A command-line tool or a local service: `program.md`.)

## Build order

After every step: `harness/bin/df-bundle <slug>`, then
`harness/bin/web-check jobs/<slug>/dist/index.html --expect-motion --expect-fit --out jobs/<slug>/scratch/<handle>/wc`
and open `sheet.png` and `motion.png` in that folder.

1. Static pose first. Draw the whole scene at phase 0 as plain SVG shapes inside a fixed
   `viewBox` (for example `0 0 800 600`), every moving part in its own `<g id="...">`.
   Look at the screenshot: is every part recognizable at a glance? Fix the drawing before animating.
2. One clock. Copy `harness/patterns/motion.js` to `src/parts/motion.js`, load it first, and drive
   everything from one `loop(P, draw)`: every moving part's transform is computed from `phase`
   inside `draw`. No CSS animations with their own durations: they drift apart and the loop seam shows.
3. Mechanisms, one at a time, checking after each:
   - something spinning (windmill sails, a propeller, a gear, a lighthouse beam, clock hands):
     `rotate(node, 360 * n * phase, cx, cy)` about its real centre, n whole turns per loop;
   - something rolling on the ground: turn angle = distance / radius (`rollDeg`), and scroll the
     ground the same distance (`scroll`) so it does not skid;
   - a point going round (a crank handle, the tip of a clock hand): `onCircle(cx, cy, r, angle)`;
   - a limb that follows a moving point (an arm whose hand turns a crank): `limb(root, tip, L1, L2, bend)`
     gives the elbow or knee; draw the upper segment root->joint and the lower one joint->end. Lengths
     stay constant, so the limb never stretches;
   - an up-and-down bob (a sailboat on the waves, a body carried along): small `bob`, one bob per
     passing wave or per push (two per cycle when two limbs take turns).
4. Polish only after it all moves correctly: a ground line or shadow, a simple background, a few
   motion cues (speed lines, dust), consistent outline width, a limited palette.

## Fill the window

Judges open the file on a laptop (web-check uses 1440x900). Make the picture fill it:

```html
<style>html,body{margin:0;height:100%;overflow:hidden;background:#cfe8ff}
svg{display:block;width:100vw;height:100vh}</style>
<svg viewBox="0 0 800 600" preserveAspectRatio="xMidYMid meet"> ... </svg>
```

`meet` keeps the whole viewBox visible and centred; on a wider window the strips left and right of
it are still inside the `<svg>`, so draw the sky and the ground wider than the viewBox (for example
from x = -400 to 1200) and they are never blank. `--expect-fit` fails if the page scrolls or the
drawing covers under half the window.

## Splitting the work (Architect)

- W1 (one builder) writes `src/index.html`: the `<svg viewBox>`, one empty `<g id>` layer per part
  in back-to-front order, and one `<script src="parts/NAME.js"></script>` for EVERY planned part,
  in order: `motion.js`, `main.js`, then the parts. Parts that do not exist yet are fine:
  `harness/bin/df-bundle <slug>` leaves them out of `dist/index.html` and says "not written yet,
  left out". No stub files are needed. W1 also writes `src/parts/main.js`: the shared geometry and
  the one clock. Parts register themselves, so adding a part later never needs an edit to main.js,
  and one broken part never stops the others:

  ```js
  const G = { P: 3 /* period in seconds; centres, radii, anchor points in viewBox units */ };
  const PARTS = [];
  function addPart(name, draw) { PARTS.push([name, draw]); }   // each part file ends with addPart('drawX', drawX);
  loop(G.P, (phase) => {
    for (const [name, draw] of PARTS) {
      try { draw(phase); }
      catch (e) { if (!draw.reported) { draw.reported = 1; console.error(name + ' threw: ' + e.message + ' ' + String(e.stack).split('\n')[1]); } }
    }
  });
  ```

  Drawing order comes from the order of the `<g>` layers in index.html, not from PARTS.

  After W1 the bundle opens, shows the background and passes web-check (motion can come from a
  placeholder that a later part replaces).
- Later items: one part each, in its own `src/parts/<part>.js`, defining the global
  `function draw<Part>(phase)` (classic script: no import/export), drawing only inside its own layer,
  and ending with `addPart('draw<Part>', draw<Part>);`. A part added later (a P item) needs only its
  own file plus its `<g>` layer and `<script>` line in index.html.
  A part reads `G` and never redefines it. Never leave a part file that throws: web-check names the
  file in its error line (`parts/x.js line 3`). Experiments go in `scratch/<your-handle>/` inside the
  job folder. The interfaces in PLAN.md fix, for every part, its layer id, its anchor points in
  viewBox units (where it touches other parts) and its colours, so parts drawn by different builders
  meet exactly.

## Recognizability checklist (what a viewer must see in a single frame)

- The subject's 2 to 4 defining features, exaggerated (for an animal: the silhouette, the one
  feature everyone knows it by, its colours). Draw those bigger than life, not realistic. A blind
  `harness/bin/df-look` names an exaggerated subject far more often than a realistic one.
- Parts attach where they should: what holds, sits on or pushes something touches it in every frame
  (a hand on the crank handle it turns, feet on the ground, a sailboat's hull in the water and not
  above it, a metronome arm on its pivot). Check all four frames of `sheet.png`.
- A subject that travels (rides, walks, runs, flies, drives) needs the world to move past it:
  scroll ground marks (grass tufts, stones, wave crests) or the background at the speed its own
  motion implies. Something that turns or steps in place over a still ground reads as "standing still".
- Ask the vision model which subject it sees: `harness/bin/df-look <sheet.png> --ask "Which animal or object is the main subject?"`.
  When it answers with the subject's own name (not just its kind, like "a bird"), the defining
  features are strong enough; otherwise make them bigger.
- Front/back layering: parts on the far side are drawn first (behind), near side last.
- Nothing important is cut off; the subject fills about half to two-thirds of the viewBox.

## Seamless loop

Pick one period P (2 to 4 s). Every motion uses whole multiples of 2*PI*phase. Something of radius R
that rolls along the ground and turns n times per loop travels n*2*PI*R per loop; make the ground
pattern's tile size divide that distance. `loop()` publishes P, and `web-check --expect-motion` then compares the frame
at the end of the loop with the frame at its start: its `loop seam:` line must say ok.

## Judge it like a viewer

- `sheet.png`: four moments in a 2x2 grid. Say what you see before you look at the code:
  "a lighthouse on a rock, its beam sweeping over the sea" or "a hand turning a crank". If you have
  to explain what a shape is, it is not recognizable yet.
- `motion.png`: the first frame in grey with every pixel that moved in red. The parts that should
  move (the sails, the beam, a metronome arm) must be red and the rest grey. This is far more reliable than comparing
  frames by eye, for you and for `df-look`:
  `harness/bin/df-look <dir>/motion.png --ask "Red marks the parts that moved between frames. List only the red parts, comma-separated."`
- `web-check --expect-moving '#layer-id'` checks one part's motion in a test without any looking.
