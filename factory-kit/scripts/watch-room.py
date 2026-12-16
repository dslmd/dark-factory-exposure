#!/usr/bin/python3 -I
"""watch-room.py: follow a Band room from the terminal and keep a plain-text log of it.

    /usr/bin/python3 -I watch-room.py <room-id> [--log FILE] [--every SECONDS] [--once]

Prints each new text message once (time, sender, mentions, text), and every
--every seconds re-reads the newest page. Read-only: it only runs
`band room messages`. Stop it with Ctrl-C (or kill its PID).
"""
import json, os, subprocess, sys, time

BAND = os.path.expanduser("~/.local/bin/band")


def page(room):
    out = subprocess.run([BAND, "room", "messages", room, "--type", "text", "--json"],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or out.stdout.strip())
    return json.loads(out.stdout).get("messages", [])


def fmt(m):
    names = m.get("mention_names") or {}
    text = m.get("content", "")
    for ident, name in names.items():
        text = text.replace("@[[%s]]" % ident, "@" + str(name))
    t = (m.get("inserted_at") or "")[11:19]
    who = m.get("sender_name") or m.get("sender_id", "?")
    return "%s  %-12s %s" % (t, who, text.replace("\n", "\n" + " " * 23))


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    room = args[0]
    log = None
    every = 20.0
    once = "--once" in args
    if "--log" in args:
        log = args[args.index("--log") + 1]
    if "--every" in args:
        every = float(args[args.index("--every") + 1])
    seen = set()
    while True:
        try:
            msgs = page(room)
        except Exception as e:  # keep following through a transient error
            msgs = []
            print("watch-room: read failed: %s" % e, file=sys.stderr, flush=True)
        for m in sorted(msgs, key=lambda m: m.get("inserted_at", "")):
            if m.get("id") in seen:
                continue
            seen.add(m.get("id"))
            line = fmt(m)
            print(line, flush=True)
            if log:
                with open(log, "a") as f:
                    f.write(line + "\n")
        if once:
            return 0
        time.sleep(every)


if __name__ == "__main__":
    sys.exit(main())
