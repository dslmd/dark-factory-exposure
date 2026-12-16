#!/usr/bin/python3 -I
"""opencode-usage.py: tokens and model time the OpenCode seats used in a time window.

    /usr/bin/python3 -I opencode-usage.py --since "2026-12-14 17:00" [--until "..."] [--dir PATH] [--json OUT]

Times are UTC. Reads only the session and message tables of OpenCode's local database,
read-only; never message text and never the account or credential tables. `harness usage`
does not read OpenCode, so this is what FACTORY.md reports for the OpenCode seats.
"""
import argparse, datetime as dt, json, os, sqlite3, sys

DB = os.path.expanduser("~/.local/share/opencode/opencode.db")


def ms(text):
    t = dt.datetime.fromisoformat(text.replace("T", " ")).replace(tzinfo=dt.timezone.utc)
    return int(t.timestamp() * 1000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until")
    ap.add_argument("--dir", default=os.path.expanduser("~/dark-factory/work"))
    ap.add_argument("--json")
    a = ap.parse_args()
    lo, hi = ms(a.since), ms(a.until) if a.until else 1 << 62
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    sessions = {sid: title for sid, title in con.execute(
        "select id, title from session_v2 where directory = ?", (a.dir,))}
    rows = {}
    total = {"calls": 0, "input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "model_seconds": 0.0}
    models = set()
    first, last = None, None
    for sid, created, data in con.execute(
            "select session_id, time_created, data from session_message "
            "where type = 'assistant' and time_created between ? and ?", (lo, hi)):
        if sid not in sessions:
            continue
        d = json.loads(data)
        tok = d.get("tokens") or {}
        tm = d.get("time") or {}
        secs = max(0, (tm.get("completed") or created) - (tm.get("created") or created)) / 1000
        models.add((d.get("model") or {}).get("id", "?"))
        r = rows.setdefault(sid, {"session": sid, "title": sessions[sid], "calls": 0, "input": 0,
                                  "output": 0, "reasoning": 0, "cache_read": 0, "model_seconds": 0.0})
        add = {"calls": 1, "input": tok.get("input", 0), "output": tok.get("output", 0),
               "reasoning": tok.get("reasoning", 0),
               "cache_read": (tok.get("cache") or {}).get("read", 0), "model_seconds": secs}
        for k, v in add.items():
            r[k] += v
            total[k] += v
        first = created if first is None else min(first, created)
        last = created if last is None else max(last, created)
    out = {"since": a.since, "until": a.until, "directory": a.dir, "models": sorted(models),
           "first_call_utc": first and dt.datetime.fromtimestamp(first / 1000, dt.timezone.utc).isoformat(),
           "last_call_utc": last and dt.datetime.fromtimestamp(last / 1000, dt.timezone.utc).isoformat(),
           "total": total, "sessions": sorted(rows.values(), key=lambda r: -r["output"])}
    print("models:", ", ".join(out["models"]) or "-")
    print("%-40s %6s %11s %10s %10s %9s" % ("session", "calls", "input", "output", "reasoning", "model_s"))
    for r in out["sessions"]:
        print("%-40s %6d %11d %10d %10d %9.0f" % (str(r["title"])[:40], r["calls"], r["input"],
                                                 r["output"], r["reasoning"], r["model_seconds"]))
    t = total
    print("%-40s %6d %11d %10d %10d %9.0f" % ("TOTAL", t["calls"], t["input"], t["output"],
                                             t["reasoning"], t["model_seconds"]))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)
        print("written:", a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
