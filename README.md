# Dark Factory: exposure track

Team: dslmd (Mingda Li). Track: `exposure`. Stage folders: `stage-1` `stage-2` `stage-3` `stage-4`.

An eight-seat Band factory on OpenCode, with one open-weight model (inkling-2-mini-local)
served on our own NVIDIA DGX Spark (see FACTORY.md). The room "Exposure" (`room.json`)
holds the whole run: 2026-12-16 01:35 → 20:02 UTC, 18 h 27 min, all four stages closed.
Each `stage-N/` is a complete service (Dockerfile, RUN.md, README.md, source), built by the
band from that stage's spec, starting from the previous stage's code.

The only human input was the dispatched task. One other message in `room.json` shows the
person as sender: the `[P3 READY]` message at 10:32:22 UTC. It was written and sent by the
Builder A agent through a Band CLI command that posts as the account owner. FACTORY.md,
"Disclosure", gives the evidence.

Final check: `harness run --track exposure --mode isolated` on commit `dcb8f95` prints
`claimed stage: 4`; stages 1–4 pass (shipped sample checks 8/8, 12/12, 6/6, 6/6).

How to read this repository:
- `FACTORY.md`: seats, rules, how a bad result is caught, costs, and what went wrong.
- `mandates/`: one mandate per seat (named after the seat), plus `mandates/shared/`,
  the standing rules every seat loads.
- `room.json`: the full Band session, downloaded unchanged.
- `usage.json`: the harness's usage report (empty: no seat runs Claude Code or Codex);
  `usage-opencode.json`: the seats' real model use, from OpenCode's own records.
- `factory-kit/`: the tools the factory ran on (seat workspace, check scripts, templates,
  start/watchdog/finish scripts, the job message), with our gateway host and key path
  replaced by placeholders. FACTORY.md, "Stand it up", says how to use them.
- `factory-run/`: the band's working files, copied unchanged after the run (nothing in
  it is used by the services). `jobs/stage-N/` holds each stage's SPEC.md (acceptance
  criteria), PLAN.md, HANDOFF.md (with sha256 of every handed-over file), REVIEW.md
  (Verifier's verdicts), Test Author's suite and the check logs; the agents' scratch
  folders are left out. `checks/run/` holds every harness report the seats ran during the
  run; `checks/all-20261216-2330/` and `checks/all-20261216-2342/` are the fresh-clone
  `--all --mode isolated` runs on the two submission commits.
- Git history: 45 commits: the organizers' scaffold (before the run), 41 commits made
  during the run (up to `dcb8f95`), and three after it. Those three (`Submission: …`, by
  dslmd) only add the files at the root, `factory-kit/` and `factory-run/`; they touch no
  stage folder, so every stage folder is exactly as the band left it at `dcb8f95`.
  The band's Integrator ran every commit under `stage-N/`. Item commits are authored by
  the seat that wrote the item (Builder A 21, Builder B 12), and all 33 carry
  `Reviewed-by: Verifier`. The 9 commits authored "Dark Factory" are Integrator's own
  (stage copies and READMEs) plus the organizers' scaffold, committed unchanged before the
  run started. Committer names vary (Dark Factory, Integrator,
  integrator); for `d526945` Integrator set the committer to Builder A as well.
