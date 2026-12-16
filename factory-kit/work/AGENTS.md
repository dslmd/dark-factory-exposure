# Dark Factory workspace

Every agent of the Dark Factory team works in this folder. The team rules in your Band briefing say who does what and when; this file says how work is done here. Read the job's files again before each step: they are the memory, not the chat.

## Layout

- `jobs/<slug>/`: one folder per job, created by PI Lead with `harness/bin/df-job new`. Inside it:
  - `SPEC.md` (PI Lead): the request, the deliverable, numbered acceptance criteria AC1…, time budget.
  - `PLAN.md` (Architect): work items W1…, their owner, the files each may touch, and the interfaces.
  - `check.sh`, `tests/`, `TESTS.md` (Test Author): the one-command test suite, one group per AC.
  - `HANDOFF.md` (builders): one entry per hand-off.
  - `REVIEW.md` (Verifier): one verdict row per AC.
  - `evidence/`: logs and screenshots written by the tools below. Quote these paths as proof.
  - the deliverable and its sources, when the request names no other place (for example `dist/index.html`).
- A deliverable path in the request counts from this folder: the request's `<folder>/` is `<folder>/` here, not `jobs/<slug>/<folder>/` (from the job's folder: `../../<folder>/`). SPEC.md records it. A page built from `src/` is written there with `harness/bin/df-bundle jobs/<slug>/src/index.html <path>`.
- `harness/`: the team's tools and templates. Use them; do not edit them during a job.

When your Band briefing mentions PLAN.md, HANDOFF.md, REVIEW.md or "the working directory", it means the files in the current job's folder.

## Tools (run from this folder)

| Command | What it does |
|---------|--------------|
| `harness/bin/df-job new <slug> "<title>"` | create `jobs/<slug>/` with all templates (PI Lead) |
| `harness/bin/df-job list` | list jobs, newest first |
| `harness/bin/df-check <slug> [Wn]` | run the job's `check.sh` (with `Wn`: only the ACs in Wn's Covers column); prints PASS/FAIL per group, exit code, evidence log and screenshot folder |
| `harness/bin/web-check <page.html> [--expect-motion] [--expect-fit] [--expect-moving SEL] [--gif]` | open a page in headless Chrome (1440x900): JS errors naming the part file, outside requests, blank or not, moving or not, loop seam, window fit; writes `sheet.png` (4 frames) and `motion.png` (what moved, in red). Needs no df-offline: any outside request already fails it |
| `harness/bin/df-bundle <slug>` | build `jobs/<slug>/dist/index.html` from `jobs/<slug>/src/index.html`, inlining local scripts and styles; parts not written yet are left out |
| `harness/bin/df-look <image.png> [--ask "question"]` | the team's vision model describes the picture without being told what it should show (about 20 s) |
| `harness/bin/df-status [slug]` | elapsed time vs budget, each item's state, latest check, last commit, and NEEDS ATTENTION lines naming who must act next |
| `harness/bin/df-offline <command>` | run a command with outbound network blocked (localhost works) |
| `harness/patterns/` | recipes and tested helpers: `animation.md` + `motion.js` for animated pictures, `program.md` for command-line tools and local HTTP services. Read the matching recipe before planning or building |

## How to work

1. Small steps. Change one thing, run the check for it, look at the result, then go on.
2. Proof, not claims. "Done" means a command you ran and its exit code, or a screenshot you opened. Put the command, exit code and evidence path in your hand-off.
3. Look at what people will see. For anything visual run `web-check`, then open `sheet.png` (or the frame PNGs) with your read tool and look at it before you call it good. You can see images. For a program, run it as the request says and read what it prints.
4. Stay in your files. Edit only the files PLAN.md gives your item. Need another file? Ask its owner, or Architect, in the room.
5. Offline and self-contained. No CDNs, web fonts or remote images; inline what you need. Use only what is installed (node, python3, the shell); no package installs unless SPEC.md allows them.
6. Keep files small (under about 300 lines). Split a growing file along the interfaces in PLAN.md.
7. Git: only Integrator commits. Nobody runs `git reset`, `git revert`, `git checkout` (of files or commits), `git restore`, `git stash`, `git clean`, `git switch`, `git worktree` or deletes files they do not own: the folder is shared and that destroys teammates' work.
8. Stuck after two honest tries? Stop guessing. Write what you tried and what you saw, and ask the agent who owns the decision.
9. Do not wait or poll for other agents. Finish your step, hand off, end your turn; a message will wake you.
10. Paths: run the tools from this folder (`harness/bin/...`, `jobs/<slug>/...`). Paths inside a job's PLAN.md, HANDOFF.md and check.sh are relative to that job's folder.
11. Send message bodies inline: `band ... send <room> '<text>'`, in single quotes (write each ' inside as '\''); newlines inside the quotes are kept. Do not use `--body-file`: Band refuses files from this folder.
12. Never make a check pass by weakening or deleting it, or by making the code special-case a check's input. Only Test Author changes check.sh, and only where a check contradicts the request; it writes why under "Test corrections" in TESTS.md.

## Visual and web deliverables

- One self-contained HTML file is the safest deliverable: inline `<svg>`, `<style>`, `<script>`; a fixed `viewBox`; works when opened from disk.
- Several builders, one page: keep the sources in the job's `src/` (an `index.html` that loads each part as `<script src="parts/<part>.js"></script>`, one part file per item, classic scripts, no import/export) and build the deliverable with `harness/bin/df-bundle <slug>` (writes `jobs/<slug>/dist/index.html`). Whoever changes a part runs df-bundle before checking; `check.sh` runs it first too. Never leave a part file on disk that throws an error: it breaks the page for everyone. Experiments go in `jobs/<slug>/scratch/<your-handle>/`.
- Animation: follow `harness/patterns/animation.md`. One clock (`loop` from `harness/patterns/motion.js`, copied to `src/parts/motion.js`) drives every moving part, so parts stay in sync and the loop is seamless. Moving parts rotate around their real pivots.
- Fill the window: `<svg viewBox="0 0 800 600" preserveAspectRatio="xMidYMid meet">` sized `width:100vw;height:100vh`, `body{margin:0;overflow:hidden}`, and the sky and ground drawn wider than the viewBox. `--expect-fit` checks it.
- Check it: `harness/bin/web-check <file> --expect-motion --expect-fit --out jobs/<slug>/scratch/<your-handle>/wc` must exit 0. Then open `sheet.png` and judge it as a viewer would: is the subject recognizable, are the proportions right, does anything overlap wrongly? Open `motion.png` to see what moved (red): only the parts that should move may be red.
- Then get an unbiased look: `harness/bin/df-look <that folder>/sheet.png`. It is not told what the picture should be. If its description does not name the subject and what it is doing, a viewer will not see it either: fix the drawing, not the description. Never put the answer in `--ask` ("is this a cat?"); ask open questions ("which animal is this?", "what is it riding or holding?"). For motion, ask about `motion.png`, not about frames side by side (the model compares frames badly): `--ask "Red marks the parts that moved between frames. List only the red parts, comma-separated."`

## Worked example

`harness/examples/windmill/` holds a filled-in SPEC.md, PLAN.md and check.sh for a small animation job, and `harness/examples/durations/` the same for a small command-line tool (its `ref/` holds a finished tool that its check.sh passes). Look at the one closer to your job before writing your first SPEC, PLAN or check.sh: they show the level of detail expected (assumptions instead of questions, exact interfaces, one check per criterion, visual criteria judged by the Verifier from df-look and screenshots, a program's exact output compared by a command).
