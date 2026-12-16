Staged build (team rules, Part 3). Build the exposure track's service one stage at a time, four stages, and finish without asking me anything.

Workspace root: /Users/yuweisun/dark-factory/hack
Working folder (the kickoff checkout): /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026
Track: exposure
Result repository: /Users/yuweisun/dark-factory/hack/band-work/result
  It already holds the organizers' starting scaffold in stage-1/ (it answers health, test reset, signup and login; everything else is 501). Stage N goes in stage-N/; stage-2/ to stage-4/ are each a copy of the closed stage before, widened to the next spec.
Stage specs, one per stage, open each only when its stage starts:
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/exposure/spec/stage-1.md
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/exposure/spec/stage-2.md
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/exposure/spec/stage-3.md
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/exposure/spec/stage-4.md
Simulator for stage N, stage N's material (open it only when stage N starts):
  /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/challenges/exposure/test/world_N.py
  and the scoring helper held.py in the same folder. The participant guide's section "The Exposure score" (docs/participant-guide.md in the working folder) shows how to play one quarter against a running service and turn its loss into a score: world_N.World(world_N.make_quarter(seed), world_N.Http(url), N).play() returns the quarter's loss, world_N.audit(...) checks the service's reports, held.quarter_score(loss, start_loss) gives the score against a build of the spec's starting policy. Run it with /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026/.venv/bin/python from that test folder, against containers you build from the stage folder and start with a published port (docker run -d -p 8080:8080 ...; the starting-policy build on another port), and remove those containers afterwards. Lower loss is better; a quarter in which the service breaks a rule, answers after the 1-second limit or reports something the simulator did not tell it scores nothing.
Check command for stage N (run from the working folder, one at a time, each with a new --out name):
  cd /Users/yuweisun/dark-factory/hack/starfield-buildathon-2026 && .venv/bin/python -m harness run --track exposure --repo /Users/yuweisun/dark-factory/hack/band-work/result --stage N --out /Users/yuweisun/dark-factory/hack/band-work/checks-exposure/<new-name>
  Add --mode isolated for the final run of a stage. A stage passes when the command prints "claimed stage: N". The next stage's suite failing in that run is expected; a folder that passes the next stage's whole suite claims nothing.
Each stage folder holds the service's source, a Dockerfile and a RUN.md, and builds and serves on its own. Commit only inside the result repository's stage folders. Build to the spec, not to the shipped checks: the judges run a fuller suite and held quarters.
Save wall-clock time: run independent work in parallel, such as reviewing while a check runs, and do not repeat a check another seat has already run on the same commit. Run one check or simulator play at a time, since parallel runs overload the machine and time out.
