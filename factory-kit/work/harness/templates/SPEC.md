# {{TITLE}}

Job: `jobs/{{SLUG}}/`   Started: {{STARTED}}   Time budget: 90 min   Owner of this file: PI Lead
Status: OPEN
(PI Lead changes this line to `Status: DONE <UTC time>` when sending [DONE]; df-status then stops patrolling the job.)

## Request (the person's words, verbatim)

> (paste the request here, unchanged)

## Deliverable

- Path: (fill in) exactly the path the request gives, counted from the workspace folder (a request's `<folder>/` is `<folder>/`, not `jobs/{{SLUG}}/<folder>/`); if it gives none, `jobs/{{SLUG}}/dist/...` (e.g. `jobs/{{SLUG}}/dist/index.html`)
- How to run or open it: (one command, or "open the file in a browser")
- Interface (for a program): (every command or endpoint, its input and output, exit or status codes and the error shape, word for word from the request; see `harness/patterns/program.md`)
- Must work offline: no CDNs, no web fonts, no outside requests at runtime. No package installs unless this file says so.

## Assumptions (decided here so nobody waits; the person can override)

- A1: (each guess you made about an unclear point, and why)

## Acceptance criteria

Each criterion is a fact that a command or a screenshot can confirm. Five to ten of them. Must-haves first.

| AC | Must/Nice | Criterion | How it is checked |
|----|-----------|-----------|-------------------|
| AC1 | Must | (the deliverable exists and opens) | `test -f ...` / `harness/bin/web-check ... --expect-fit` exits 0 |
| AC2 | Must | | |
| AC? | Must | (for a command-line tool or a service, at least one per command or endpoint) (exact input) gives (exact output) and (exit or status code), in the request's words | run it and compare stdout, stderr and the code, or the HTTP status and body (`harness/patterns/program.md`) |
| AC? | Must | (for anything that moves) (the parts that should move) move, and the loop has no jump | `harness/bin/web-check ... --expect-motion --expect-moving '#part'` exits 0 |
| AC? | Must | (for anything people look at) a viewer recognizes (the subject: its 2 to 4 defining features) doing (the action) | `harness/bin/df-look <web-check folder>/sheet.png` names the subject or its features, and the action, unprompted |

Nice-to-have criteria are built only after every Must is APPROVED, and only within the time budget.

## Out of scope

- (things the request does not ask for)

## Change log

- {{STARTED}} created
