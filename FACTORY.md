# FACTORY.md: how this dark factory works

An eight-seat coding-agent factory in BAND Desktop. A person posts one job message in the room. From then on the agents plan, build, test, verify and integrate on their own, with no human steering, until the lead closes the job.

## Model

Every seat, all eight, runs the same open-weight model, **Inkling-2-Mini** (26.4 B total parameters), served as `inkling-2-mini-local`. It runs locally on an NVIDIA DGX Spark and is driven through the OpenCode runtime. At 26.4 B parameters, the entry qualifies for the small-model pool.

## Seats and generic mandates

Each seat has a generic mandate (`mandates/*.md`). None of them is written for a particular task. The body of each file is the seat's Band instructions as they were during the run. For the submission we added only the `Harness:`, `Model:` and `Provider:` lines at the top and one line saying that the shared rules are part of the mandate.

| Seat | Owns | Hands off to |
|---|---|---|
| PI Lead (`pi-lead`) | Turns the job into numbered, testable acceptance criteria (SPEC.md); gives the final sign-off | Architect |
| Architect (`architect`) | Splits the criteria into work items with file ownership and interfaces (PLAN.md) | Builder A, Builder B, Test Author |
| Builder A / Builder B (`builder-a`, `builder-b`) | Implement their items, inside their own files only | Verifier |
| Test Author (`test-author`) | Writes the test suite from the criteria, before or alongside the builds | Verifier |
| Verifier (`verifier`) | Judges every criterion APPROVED or BLOCKED with evidence (REVIEW.md); bounces failures with a reproduction | Integrator, or the builder |
| Integrator (`integrator`) | Commits approved items and keeps the tree building | PI Lead |
| Steward (`steward`) | Watches for stalls and repeated bounces; escalates re-scoping to Architect | Architect, PI Lead |

A ninth identity, the room host (`factory-setup-gnjh`), only opens the room before the job is dispatched: the person's start script uses it to create the room and add the first members. It runs no model, sends no messages and does no work, but its participant events are in the room log, so it has a mandate of its own (`Model: none`).

## Protocol

The shared rules every seat follows are in `mandates/shared/team-guidelines.md`. The main points:

- **State lives in files, not in memory.** The files are SPEC.md, PLAN.md, HANDOFF.md, REVIEW.md and the commit history. This run's copies are in `factory-run/jobs/`.
- **A hand-off is a work order.** It @mentions the receiving agent and, for a READY message, the owners of the items that depend on it; nobody else. It carries the sha256 of every file it hands over, and the receiver checks those hashes first.
- **Done means hard evidence.** That is test exit codes, files and a service started offline, never just a claim.
- **The verifier is independent.** It reruns the checks itself, and the builders never grade their own work.
- **Fixed flow per stage:** KICKOFF → SPEC → PLAN → SUITE READY → builds → verify → MERGED → one POLISH round if the PI Lead's re-read of the spec finds something to add or a score to improve → STAGE N DONE. After the last stage, DONE.

## Flow of one job

1. The person posts the job.
2. PI Lead writes SPEC.md (the contract): one acceptance criterion per requirement of the stage spec, each quoting the spec sentence it comes from.
3. Architect writes PLAN.md and assigns the items.
4. Test Author writes the suite, and both builders implement in parallel.
5. Verifier approves or bounces each item. Integrator commits approved items, and the build stays green.
6. PI Lead checks the result against SPEC.md and closes the stage; Integrator copies it forward as the start of the next stage.

## Proof that the service runs offline

For this staged build the proof is the organizers' own check command, `harness run --track exposure --stage N`. Rule 33 asks Verifier to run it on each approval round that touches the service; in practice Verifier ran it 13 times (3 in stage 1, 3 in stage 2, 1 in stage 3, 6 in stage 4) and approved the other rounds on the suite, live probes and simulator runs. The consistent proof is Integrator's run: before Integrator may announce a stage as merged, it runs the same command with `--mode isolated`. That mode builds the committed `stage-N/` image and probes it from a Docker network with no outside access, under the spec's resource limits. A stage counts as passed only when that run prints `claimed stage: N` (team rule 33). Every report the seats produced is in `factory-run/checks/run/`. After the run we cloned this repository fresh and ran all four stages again in isolated mode; that report is `factory-run/checks/all-20261216-2330/` (all four stages claimed). We repeated it on the second submission commit, `e4e7ca4` (`factory-run/checks/all-20261216-2342/`), with the same result; the stage folders are the same in every submission commit.

## Bad results the band caught

Verifier sent four BLOCKED verdicts in this run, all in stages 3 and 4. One more problem was caught by Integrator. Times are UTC on 2026-12-16, from `room.json`; commit ids are in this repository.

1. **Stage 3, W2: an empty `as_of=` was accepted.** `GET /exposures?as_of=` answered 200; the spec requires 422 `validation_failed`. Python's `parse_qs` drops empty values, so the empty `as_of` was read as absent. Test Author's suite caught it (`df-check stage-3 W2` exited 1 on AC14), and Verifier reproduced it by hand. Builder B fixed `parts/exposures.py` (commit `285c5f6`). Blocked 13:03:24, approved 13:11:43.
2. **Stage 3, W4: the same defect on `/summary` and `/deployments/{id}`.** Here the suite passed, because it never sent an empty `as_of` to these two routes. Verifier found the gap while reproducing case 1, probed the sibling routes by hand and got 200 instead of 422. Builder B fixed both files (commit `9651eb6`). Blocked 13:03:56, approved 13:13:03.
3. **Stage 3, P1: `POST /plans` was too slow.** All checks were green, but when Integrator recorded the score baseline, the spec's simulator stopped on day 0 with "no response within 1 s". Integrator reported it to Builder A at 13:20:56. Builder A sped up the code around the policy without changing its choices: on the same snapshot of 805 exposures, 2.17 s became 0.01 s, with the same 36 upgrades in the same order. Verifier re-ran the simulator on fresh containers (slowest `POST /plans` 0.227 s) and approved at 14:31:01 (commit `7529fb9`).
4. **Stage 4, W2 and W6: the files on disk were not the files handed off.** Both items passed their checks, but the sha256 of `parts/exposures_core.py` and `parts/state_transfer.py` differed from the hashes in HANDOFF.md. The W6 file had been changed after its approval, to carry a fix from W1. Verifier blocked both at 19:14:31 and 19:15:02 and asked for new hand-offs. Builder B handed both off again with current hashes and fresh logs, and Verifier approved at 19:28:59 and 19:29:17 (commits `1614d2c`, `60d2631`). Builder B disputed the W6 block as a stale read of HANDOFF.md; Verifier approved only on the re-hand-off's hash.

Stage 4 also shows a disagreement settled on evidence. Builder B reported that the scan gate did not enforce the stage-4 import floor; Verifier first answered that the gap was not real; Builder A showed it was, fixed it (`[W3 FIXED]` 19:42:50) and Verifier re-approved at 19:54:33 (commit `686b7a5`). That fix has no dedicated test group; its evidence is the builder's live check and the harness run.

## Running unattended

- **Watchdog.** A local script checks every five minutes that each seat is still connected to Band and reconnects or restarts any seat that dropped. It never posts in the room.
- **Patrol: off in this run.** The factory has an optional scheduled Band routine that wakes Steward every few minutes to look for stalled hand-offs. It was not switched on for this run, so Steward was in the room but never woke and sent no messages. Stalls were handled by the hand-off rules alone (see "What failed and what we changed").
- **Time budget.** The job message states the time budget (60 h here). At 75 percent the lead freezes optional work; at 100 percent it closes the job with what is committed. This run finished at about 31 percent of it.
- **Clean start.** Each run gets a new Band room, so every seat starts new OpenCode sessions with no earlier conversation, and the room takes a fresh snapshot of the rules. Before this run the agents' workspace was archived and reset, so no job files from earlier attempts were present. No script wipes OpenCode's own stored sessions from older rooms; the seats do not read them.
- **Clean close.** The lead commits each stage's final status line itself, and the integrator leaves no untracked files (each deliverable carries a `.gitignore`). After [DONE] a closing script stops the watchdog and records the usage.

## Stand it up

The tools are in `factory-kit/` (its README lists every file). The scripts were written for one machine: they expect the factory home at `~/dark-factory`, with the scripts directly inside it and the seats' workspace at `~/dark-factory/work`, and they carry our Band owner handle (`dslmd2001`) and agent ids. Copy the kit into that layout and replace those values first. The steps:

1. **Software.** A Mac with Band Desktop and the `band` CLI, OpenCode, Docker (we use Colima), git, python3, Node and headless Chrome. One OpenAI-compatible model server with `/v1/models`, `/v1/chat/completions` and `/health`. Ours is a DGX Spark serving `inkling-2-mini-local` (context 262,144 tokens, output 32,768, tools and reasoning on).
2. **Workspace.** Copy `factory-kit/scripts/*` and `factory-kit/jobs/` into `~/dark-factory/`, and `factory-kit/work/` to `~/dark-factory/work/`. Rename `opencode.example.json` to `opencode.json` and fill in the gateway host and the path of the file that holds the key. The config allows only that one provider and turns off web search, sharing and the question tool. In `apply-team-guidelines.sh` change `DIR=` to your own factory home (it is an absolute path). In `hackathon-go.sh`, `new-room.sh`, `hackathon-watchdog.sh`, `set-spawn-cwd.sh` and `create-agents.sh` replace `dslmd2001` with your owner handle.
3. **Seats (person only).** Band accepts agent and team creation only from a person, so run these in a terminal yourself. Copy the eight seat mandates to `~/dark-factory/mandates/` and `mandates/shared/team-guidelines.md` to `~/dark-factory/team-guidelines.md`, then run `create-agents.sh`. It creates each seat with the OpenCode transport (`opencode acp`), model `dgx/inkling-2-mini-local`, start folder `work/` and the mandate as its instructions, then the team "Dark Factory" with the rules as team guidelines. (Inside it, comments and log files keep its old name, `newmac-…`; its first step, deleting old agents, applies only when moving machines.) If Band starts the seats in `/`, run `set-spawn-cwd.sh all`. Create the room host (a ninth agent that runs no model) in the Band app and start it too: `hackathon-go.sh` refuses to start without it, and `new-room.sh` uses it to open the room. Put your PI Lead's, Steward's and your own Band ids into `hackathon-go.sh` (`PI_LEAD_ID`) and `new-room.sh` (`PERSON_ID`, `STEWARD_ID`, and the host's handle in `SETUP`).
4. **Rules.** To change the rules later, run `apply-team-guidelines.sh`. It re-creates the team with the new rules and leaves the agents alone. A room keeps the rules it had when the team joined, so open a new room after every change.
5. **Start the seats** in the Band app and wait until all are connected.
6. **Dispatch (person only).** Run `~/dark-factory/hackathon-go.sh <job.md> "<room name>" <hours>`. It checks that every seat is running, the model server answers and Docker is up, then asks you to type `yes`. It creates the room, adds the team, posts the job file plus a time-budget line to PI Lead, keeps the Mac awake and starts the watchdog. `jobs/exposure-job.md` is the job this run used; its paths are ours and must be changed to yours.
7. **Close.** After [DONE], `hackathon-finish.sh` stops the watchdog, exports the room and writes the model usage (`opencode-usage.py` reads OpenCode's local database for the `~/dark-factory/work` folder; pass `--dir` for another one). `hackathon-package.sh` builds this submission layout and its `--verify` step clones the result fresh and runs every stage in isolated mode. It is only needed to package a hackathon entry, and it expects the organizers' kickoff repository with its `.venv` at `~/dark-factory/hack/starfield-buildathon-2026`, the mandates in `~/dslmd-dark-factory`, a folder `~/.df-ops`, your own git identity in place of ours, and your private strings in `PRIVATE_PATTERNS`.

## What we reused

- Open-source tools: BAND Desktop and CLI, OpenCode (agent runtime), Colima and Docker (container proof), git.
- Model: Inkling-2-Mini (open weights, 26.4 B total parameters), served on our own NVIDIA DGX Spark.
- The organizers' scaffold (first commit, unchanged) and their `harness` check command.
- Our own earlier work: the eight mandates and team rules, and the check scripts in `factory-kit/work/harness/` (job setup, checks, status, offline start, page check), all built before kick-off.

## This run

- **Room:** "Exposure", room id `16d1c791-2a16-4b61-8d77-43d2d8c40784`. Job dispatched 2026-12-16 01:35:00 UTC; PI Lead's final [DONE] at 20:02:21 UTC. Wall clock 18 h 27 min of a 60 h budget. 15,504 messages in `room.json`.
- **Stages closed (PI Lead's [STAGE N DONE] message, UTC):** stage 1 at 05:45, stage 2 at 10:56, stage 3 at 16:01; stage 4 closed with the final [DONE] at 20:02.
- **Acceptance criteria:** the four SPEC.md files hold 105 criteria (16, 32, 24, 33). Verifier approved 102 of them. Of the other three, stage-1 AC16 and stage-2 AC32 are the "harness prints `claimed stage: N`" criteria, met by the isolated runs above; stage-2 AC30 says extra page elements are allowed, so it is not a failure condition and Verifier recorded it as a NOTE. REVIEW.md has 117 APPROVED rows, because stage-2 polish items re-approved 15 criteria.
- **Final check:** `harness run --track exposure --mode isolated` on commit `dcb8f95` claims stage 4; stages 1–4 pass, shipped sample checks 8/8, 12/12, 6/6 and 6/6. The fresh-clone run after packaging gives the same result. The shipped samples are only part of what is judged; every stage was built to its full spec.
- **Scored behaviour.** The held-out quarters used for scoring are not in the public package, so the team measured the loss from stage 1's simulator (`world_1.py`, seeds 1 and 2) as a proxy. Each stage's first build implements that stage's starting policy exactly, as the specs require. In the stage-1 polish (P3), a grouped policy cut the loss from 71,929,400 to 45,985,099 (−36.1 %) on seed 1 and from 71,666,129 to 36,664,172 (−48.8 %) on seed 2, with every check still passing. The stage-2 polish carried the grouped policy over to the stage-2 code, with the same numbers. In stage 3 no change that kept every pinned requirement improved the loss, so that polish item was dropped and recorded as dropped. Stage 4 had no polish round. So stages 3 and 4 ship the spec's starting policy.
- **Model use** (`usage-opencode.json`, OpenCode's records for the work folder, from the first call at 01:35:06 to the last at 20:02:59, about 40 s after [DONE]): 5,011 model calls, 506.3 M input tokens, 1.37 M output tokens, 2.25 M reasoning tokens, 142,913 model-seconds (39.7 h, several seats in parallel), in 104 sessions. One model, `inkling-2-mini-local`.
- **Spend:** local hardware only; no per-token cost and no cloud model.
- **Known gaps.** Some stage README and RUN.md text was copied forward and not updated. `stage-3/README.md` still lists a slow `POST /plans` as a known gap, although commit `7529fb9` fixed it later. The RUN.md files of stages 2–4 still tag the image `exposure-stage-1`, which is only a local name. Several stage READMEs cite `jobs/...` and `harness/...` paths; those files are in `factory-run/jobs/` and `factory-kit/work/harness/`. We left the stage folders as the band committed them.

## What failed and what we changed

This is the third attempt at this track. Each earlier room was stopped by the person, the cause was fixed in the team rules, and the band was restarted from a fresh room and a fresh result repository. The rules in `mandates/shared/` are the ones this run used.

- **Attempt 1** stalled. Builder B's items depended on Builder A's first item, so Builder B waited for it. Builder A's READY messages mentioned only Verifier, so Builder B was never woken again.
- **Attempt 2** passed stage 1 and then deadlocked in stage 2. Item W1's acceptance criteria could pass only once W2 existed, so Verifier could not fully approve W1 (most of its criteria stayed pending). W2 depended on W1, and W1's READY message mentioned only Verifier, so W2's builder was never woken.
- **The fix** (team rules 17, 19 and 20): an item covers only the criteria it can pass with the items it depends on; a dependency counts as landed as soon as it is handed off, not when it is approved; every READY message names the owners of the items that depend on it; and on every READY, Verifier first wakes those owners and marks a criterion that waits only on a later item as PENDING, not BLOCKED. In this run the same W1/W2 dependency in stage 2 went through without a stall.

## Disclosure: one agent message shows the person as sender

`room.json` contains one text message, apart from the job dispatch at 01:35:00 UTC, whose sender is the person (Mingda Li, sender type User): the `[P3 READY]` message for `parts/plans.py` at **2026-12-16T10:32:22.996Z**. The person did not write or send it. It is Builder A's hand-off of the stage-2 polish item P3 to Verifier.

Evidence:
- OpenCode's own record for Builder A's session "Stage-2 polish: P2a and P3" shows the agent running this command at 10:32:08 UTC, from the work folder, with the same text:
  `band --profile default --session df-builder-a room send 16d1c791-… '[P3 READY] — parts/plans.py sample-quarter loss improvement — @dslmd2001/verifier …'`
- The Band CLI's `room send` posts as the account owner and does not use the `--session` identity. Every other agent message in the run used the agent form (`band … send`) and shows the agent as sender. This is the only `room send` of a message in the whole run.
- The message is the normal next step of Builder A's own polish work: the matching entry in `factory-run/jobs/stage-2/HANDOFF.md` is Builder A's, Verifier's review of P3 continues from it, and the resulting commit `d526945` is authored by Builder A.

`room.json` is submitted unchanged, so the sender field still reads Mingda Li. The lesson for the next version of the rules: agents must never use `band room send`; only the agent form posts under the agent's own name. That rule is not in this submission's mandates, because the mandates show the rules this run actually used.
