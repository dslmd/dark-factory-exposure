# factory-kit: the tools behind this factory

These are the files the factory ran on, copied after the run. They are not part of any
stage's service. FACTORY.md, "Stand it up", says how to use them.

Changes from the running copies: the model gateway's host name is replaced by
`<GATEWAY_HOST>`, the key file by `<KEY_FILE>`, and the private strings that
`hackathon-package.sh` scans for by `PRIVATE_PATTERNS`. `opencode.example.json` keeps only
the model this run used. Two scripts are renamed: `newmac-create-agents.sh` →
`create-agents.sh`, and `newmac-spawn-cwd.sh` → `set-spawn-cwd.sh`. Nothing else is edited.
The scripts expect to sit directly in `~/dark-factory` (they call each other there), with
the workspace at `~/dark-factory/work`. Owner handles, agent ids and absolute paths in them
(`dslmd2001`, UUIDs, `/Users/yuweisun/...`) are ours; replace them with yours. FACTORY.md,
"Stand it up", lists where they are. The two renamed scripts still use their old names in
comments and log file names.

| Path | What it is |
|---|---|
| `work/` | The seats' shared workspace (cwd of every seat). Copy it to `~/dark-factory/work`. |
| `work/AGENTS.md` | Workspace guide every seat reads (same file as `mandates/shared/AGENTS.md`). |
| `work/harness/bin/` | Tools the seats call: `df-job`, `df-check`, `df-status`, `df-offline`, `df-look`, `df-bundle`, `web-check`. |
| `work/harness/templates/` | SPEC, PLAN, TESTS, HANDOFF, REVIEW, README and check.sh templates that `df-job` copies. |
| `work/harness/patterns/`, `examples/` | Reference material the rules point to. |
| `work/opencode.example.json` | OpenCode model wiring; rename to `opencode.json`. |
| `scripts/create-agents.sh` | Person-only: creates the eight seats and the team. It reads `~/dark-factory/mandates/<seat>.md` and `~/dark-factory/team-guidelines.md`, so copy `../mandates/*.md` and `../mandates/shared/team-guidelines.md` there first. |
| `scripts/set-spawn-cwd.sh` | Person-only: points each seat's start folder at `work/`. |
| `scripts/apply-team-guidelines.sh` | Person-only: re-creates the team with a new version of the rules. |
| `scripts/hackathon-go.sh`, `new-room.sh` | Person-only: pre-flight checks, new room, dispatch, watchdog. |
| `scripts/hackathon-watchdog.sh`, `hackathon-status.sh`, `watch-room.py` | Keep seats connected; read-only status. |
| `scripts/hackathon-finish.sh`, `export-room.py`, `opencode-usage.py`, `hackathon-package.sh` | Close a run and package the submission. |
| `jobs/exposure-job.md` | The job message this run was dispatched with (the time-budget line is added by `hackathon-go.sh`). `toy-job.md` is the rehearsal job. |

Known stale text: the header of `work/harness/bin/df-offline` still says the machine has no
Docker. That was true when the tool was written; the runs here use Docker through Colima,
and staged builds use the organizers' isolated harness run as the offline proof.
