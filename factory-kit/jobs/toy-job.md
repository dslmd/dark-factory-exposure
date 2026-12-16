Staged build (team rules, Part 3). Build a shared-counter service one stage at a time, four stages, and finish without asking me anything.

Result repository: /Users/yuweisun/dark-factory/hack/band-work/toy-result
  It already holds a starting service in stage-1/ (it answers health and reset only). Stage N goes in stage-N/; stage-2/ to stage-4/ are each a copy of the closed stage before, widened to the next spec.
Stage specs, one per stage, open each only when its stage starts:
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/toy/spec/stage-1.md
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/toy/spec/stage-2.md
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/toy/spec/stage-3.md
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/toy/spec/stage-4.md
Check command for stage N (run from the folder below, one at a time, each with a new --out name):
  cd /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track toy --repo /Users/yuweisun/dark-factory/hack/band-work/toy-result --stage N --out /Users/yuweisun/dark-factory/hack/band-work/checks/<new-name>
  Add --mode isolated for the final run of a stage. A stage passes when the command prints "claimed stage: N". The next stage's suite failing in that run is expected.
Each stage folder holds the service's source, a Dockerfile and a RUN.md, and builds and serves on its own. Commit only inside the result repository's stage folders. Build to the spec, not to the shipped checks.
