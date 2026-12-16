#!/usr/bin/python3 -I
"""export-room.py: save every text message of a Band room, oldest first.

    /usr/bin/python3 -I export-room.py <room-id> <out-prefix>

Writes <out-prefix>.json (the raw messages) and <out-prefix>.txt (readable).
Read-only: it only runs `band room messages`, following next_cursor to the start.
"""
import json, os, subprocess, sys

BAND = os.path.expanduser("~/.local/bin/band")


def read(room, cursor=None):
    cmd = [BAND, "room", "messages", room, "--type", "text", "--json"]
    if cursor:
        cmd += ["--cursor", cursor]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise SystemExit("band room messages failed: " + (out.stderr.strip() or out.stdout.strip()))
    return json.loads(out.stdout)


def fmt(m):
    text = m.get("content", "")
    for ident, name in (m.get("mention_names") or {}).items():
        text = text.replace("@[[%s]]" % ident, "@" + str(name))
    when = (m.get("inserted_at") or "")[:19].replace("T", " ")
    who = m.get("sender_name") or m.get("sender_id", "?")
    return "%s UTC  %s\n%s\n" % (when, who, text)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    room, prefix = sys.argv[1], sys.argv[2]
    seen, msgs, cursor = set(), [], None
    for _ in range(10000):
        page = read(room, cursor)
        for m in page.get("messages", []):
            if m.get("id") not in seen:
                seen.add(m.get("id"))
                msgs.append(m)
        cursor = page.get("next_cursor")
        if not cursor or not page.get("messages"):
            break
    msgs.sort(key=lambda m: m.get("inserted_at", ""))
    with open(prefix + ".json", "w") as f:
        json.dump(msgs, f, ensure_ascii=False, indent=1)
    with open(prefix + ".txt", "w") as f:
        f.write("\n".join(fmt(m) for m in msgs))
    print("exported %d messages -> %s.txt / .json" % (len(msgs), prefix))
    return 0


if __name__ == "__main__":
    sys.exit(main())
