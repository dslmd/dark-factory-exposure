# FACTORY.md: how this dark factory works

An eight-seat coding-agent factory in BAND Desktop. A person posts one job message in the room. From then on the agents plan, build, test, verify and integrate on their own, with no human steering, until the lead closes the job.

## Model

Every seat runs the same open-weight model, **inkling mini** (`inkling-2-mini-local`). It is served locally on an NVIDIA DGX Spark and driven through the OpenCode runtime.

## Seats and generic mandates

Each seat has a generic mandate (`mandates/*.md`). None of them is written for a particular task.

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

- **State lives in files, not in memory.** The files are SPEC.md, PLAN.md, HANDOFF.md, REVIEW.md and the commit history.
- **A hand-off is a work order.** It @mentions only the receiving agent, and it carries the sha256 of every file it hands over. The receiver checks those hashes first.
- **Done means hard evidence.** That is test exit codes, files and a service started offline, never just a claim.
- **The verifier is independent.** It reruns the checks itself, and the builders never grade their own work.
- **Fixed flow per stage:** KICKOFF → SPEC → PLAN → SUITE READY → builds → verify → MERGED → one POLISH round if time allows → STAGE N DONE; after the last stage, DONE.

## Flow of one job

1. The person posts the job.
2. PI Lead writes SPEC.md (the contract): one acceptance criterion per requirement of the stage spec, each quoting the spec sentence it comes from.
3. Architect writes PLAN.md and assigns the items.
4. Test Author writes the suite, and both builders implement in parallel.
5. Verifier approves or bounces each item. Integrator commits approved items, and the build stays green.
6. PI Lead checks the result against SPEC.md and closes the stage; Integrator copies it forward as the start of the next stage.

## Proof that the service runs offline

For this staged build the proof is the organizers' own check command. Verifier runs `harness run --track exposure --stage N` on every approval round that touches the service. Before Integrator may announce a stage as merged, it runs the same command with `--mode isolated`, which builds the committed `stage-N/` image and probes it in a container with no network. A stage counts as passed only when that run prints `claimed stage: N` (team rule 33). Each run writes its `report.json` to its own folder, so the evidence for every claim is on disk, not in a message.

## Running unattended

- **Watchdog.** A local script checks every five minutes that each seat is still connected to Band and restarts any seat that dropped. It never posts in the room.
- **Patrol: off in this run.** The factory has an optional scheduled Band routine that wakes Steward every ten minutes to look for stalled hand-offs. It was not switched on for this run, so Steward was in the room but never woke and sent no messages. Stalls were handled by the hand-off rules alone (see "What failed and what we changed").
- **Time budget.** The job message states the time budget (60 h here). At 75 percent the lead freezes optional work; at 100 percent it closes the job with what is committed. This run finished at about 31 percent of it.
- **Clean close.** The lead commits each stage's final status line itself, and the integrator leaves no untracked files (each deliverable carries a `.gitignore`). After [DONE] a closing script stops the watchdog and records the usage.

## What we reused

- Open-source tools: BAND Desktop and CLI, OpenCode (agent runtime), Colima and Docker (container proof), git.
- Model: inkling mini (open weights), served on our own NVIDIA DGX Spark.
- The organizers' scaffold (first commit, unchanged) and their `harness` check command.
- Our own earlier work: the eight mandates and team rules, and a small local harness of check scripts the seats call (status, offline start, page check), all built before kick-off.

## This run

- **Room:** "Exposure", room id `16d1c791-2a16-4b61-8d77-43d2d8c40784`. Job dispatched 2026-12-16 01:35:00 UTC; PI Lead's final [DONE] at 20:02 UTC. Wall clock 18 h 27 min of a 60 h budget. 15,504 messages in `room.json`.
- **Stages closed (UTC):** stage 1 at 05:46, stage 2 at 10:56, stage 3 at 16:00, stage 4 at 19:58.
- **Acceptance criteria approved by Verifier:** 117 (stage 1: 15, stage 2: 45, stage 3: 24, stage 4: 33), plus the polish items.
- **Final check:** `harness run --track exposure --mode isolated` on the final commit `dcb8f95` claims stage 4; stages 1–4 pass, shipped sample checks 8/8, 12/12, 6/6 and 6/6. The shipped samples are only part of what is judged; every stage was built to its full spec.
- **Scored behaviour.** The held-out quarters used for scoring are not in the public package, so the team used the sample-quarter loss from the spec's simulator (`world_1.py`) as a proxy. Each stage first implements the spec's starting policy exactly. The stage-2 polish replaced it with a grouped policy that kept every check passing and cut the loss from 71,929,400 to 45,985,099 (−36.1 %) on seed 1 and from 71,666,129 to 36,664,172 (−48.9 %) on seed 2. In stage 3 no change that kept every pinned requirement improved the loss, so that polish item was dropped and recorded as dropped. Stages 3 and 4 re-implement each stage's own starting policy, as the specs require.
- **Model use** (`usage-opencode.json`, OpenCode's records for the work folder from the dispatch to [DONE]): 5,011 model calls, 506.3 M input tokens, 1.37 M output tokens, 2.25 M reasoning tokens, 142,913 model-seconds (39.7 h, several seats in parallel). One model, `inkling-2-mini-local`.
- **Spend:** local hardware only; no per-token cost and no cloud model.

## What failed and what we changed

This is the third attempt at this track. Each earlier room was stopped by the person, the cause was fixed in the team rules, and the band was restarted from a fresh room and a fresh result repository. The rules in `mandates/shared/` are the ones this run used.

- **Attempt 1** stalled: Builder B was never woken for its first item, because the plan message did not reach it.
- **Attempt 2** passed stage 1 and then deadlocked in stage 2. Item W1's acceptance criteria could pass only once W2 existed, so Verifier never approved W1. W2 depended on W1, and W1's READY message mentioned only Verifier, so W2's builder was never woken.
- **The fix** (team rules 17, 19 and 20): an item covers only the criteria it can pass with the items it depends on; a dependency counts as landed as soon as it is handed off, not when it is approved; every READY message names the owners of the items that depend on it; and on every READY, Verifier first wakes those owners and marks a criterion that waits only on a later item as PENDING, not BLOCKED. In this run the same W1/W2 dependency in stage 2 went through without a stall.

## Disclosure: one agent message shows the person as sender

`room.json` contains one text message, apart from the job dispatch at 01:35:00 UTC, whose sender is the person (Mingda Li, sender type User): the `[P3 READY]` message for `parts/plans.py` at **2026-12-16T10:32:22.996Z**. The person did not write or send it. It is Builder A's hand-off of the stage-2 polish item P3 to Verifier.

Evidence:
- OpenCode's own record for Builder A's session "Stage-2 polish: P2a and P3" shows the agent running this command at 10:32:08 UTC, from the work folder, with the same text:
  `band --profile default --session df-builder-a room send 16d1c791-… '[P3 READY] — parts/plans.py sample-quarter loss improvement — @dslmd2001/verifier …'`
- The Band CLI's `room send` posts as the account owner and does not use the `--session` identity. Every other agent message in the run used the agent form (`band … send`) and shows the agent as sender. This is the only `room send` in the whole run.
- The message is the normal next step of Builder A's own polish work: the matching HANDOFF.md entry and the commits that follow are Builder A's, and Verifier's review of P3 continues from it.

`room.json` is submitted unchanged, so the sender field still reads Mingda Li. The lesson for the next version of the rules: agents must never use `band room send`; only the agent form posts under the agent's own name. That rule is not in this submission's mandates, because the mandates show the rules this run actually used.
