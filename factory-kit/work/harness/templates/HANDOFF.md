# Hand-offs: {{TITLE}}

One entry per hand-off, newest at the bottom. Each builder writes only its own entries. Copy this block:

## W? · builder-? · (UTC time)

- Status: ready for verification
- Built: (what it does now)
- Files: (exactly the files you changed)
- sha256: (paste the output of `shasum -a 256 <those files>`)
- Run or open: (command)
- Checks I ran: `harness/bin/df-check {{SLUG}} W?` → exit (n), evidence (path)
- Look at: (anything the Verifier should check closely, known limits)
