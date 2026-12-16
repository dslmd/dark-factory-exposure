#!/usr/bin/env python3
"""Test suite for Exposure stage 1 (job jobs/stage-1).

Run from jobs/stage-1/check.sh with the service folder copied into a temp dir.
Starts the service in that folder (offline, own process group, never in the
deliverable folder), runs one group per acceptance criterion, and prints
PASS/FAIL lines. Every line names its AC.

Written from SPEC.md and PLAN.md, never from the implementation. AC16 (the
stage gate, the harness check command) is left to Verifier and Integrator.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.client import HTTPConnection

APP_DIR = None
PORT = 0
ONLY = set()
PASS = 0
FAIL = 0
FAILURES = []
proc_holder = {"proc": None}


# ---------- HTTP helpers ----------

def req(method, path, body=None, token=None, key=None, timeout=8):
    """-> (status, parsed-json-or-None, raw-text)."""
    conn = HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    headers = {}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    if key is not None:
        headers["Idempotency-Key"] = key
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    conn.request(method, path, body=data, headers=headers)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    text = raw.decode("utf-8", "replace")
    try:
        data = json.loads(text) if text.strip() else None
    except Exception:
        data = None
    return resp.status, data, text


def service_cmd():
    """Start the service the way program.md starts a local service: offline if df-offline exists."""
    harness = os.path.join(os.path.dirname(__file__), "..", "..", "..", "harness", "bin", "df-offline")
    harness = os.path.normpath(harness)
    if os.path.exists(harness):
        return ["/bin/bash", harness, "python3", "app.py"]
    return ["python3", "app.py"]


def start():
    env = dict(os.environ)
    env["PORT"] = str(PORT)
    log = open(os.path.join(os.path.dirname(APP_DIR), "server.log"), "wb")
    proc = subprocess.Popen(service_cmd(), cwd=APP_DIR, env=env,
                            stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    for _ in range(200):
        try:
            st, _, _ = req("GET", "/health", timeout=2)
            if st == 200:
                proc_holder["proc"] = proc
                return proc
        except Exception:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    print("no answer on port", PORT)
    try:
        tail = open(os.path.join(os.path.dirname(APP_DIR), "server.log")).read()
        print("\n".join(tail.splitlines()[-20:]))
    except Exception:
        pass
    proc_holder["proc"] = proc
    return proc


def stop(proc=None):
    proc = proc or proc_holder.get("proc")
    if proc is None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        pass
    for _ in range(40):
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def kill_hard():
    proc = proc_holder.get("proc")
    if proc is None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def fail(ac, desc, why):
    global FAIL
    FAIL += 1
    FAILURES.append((ac, desc, why))
    print("FAIL %s %s: %s" % (ac, desc, (why or "")[:400]))


def pass_(ac, desc):
    global PASS
    PASS += 1
    print("PASS %s %s" % (ac, desc))


def group(ac, desc, fn):
    if ONLY and ac not in ONLY:
        print("SKIP %s %s (not this item)" % (ac, desc))
        return
    try:
        fn()
        pass_(ac, desc)
    except AssertionError as e:
        fail(ac, desc, str(e) or "assertion failed")
    except Exception as e:
        fail(ac, desc, "%s: %s" % (type(e).__name__, e))


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


# ---------- fixtures ----------

FIXTURE = {
    "teams": [
        {"team_id": "t1", "token": "team1-token"},
        {"team_id": "t2", "token": "team2-token"},
    ],
    "deployments": [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [0]},
    ],
    "feed_token": "feed-token",
    "scanner_token": "scanner-token",
    "ops_token": "ops-token",
}

TEAM1, TEAM2 = "team1-token", "team2-token"
FEED, SCANNER, OPS = "feed-token", "scanner-token", "ops-token"


def reset_ok():
    st, _, _ = req("POST", "/_test/reset", FIXTURE)
    check(st == 204, "reset: want 204, got %d" % st)


def post_release(pkg, ver, day, key, token=FEED):
    return req("POST", "/releases",
               {"package": pkg, "version": ver, "day": day}, token=token, key=key)


def post_advisory(adv_id="A1", pkg="libz", ranges=None, sev=95, lik=120, day=0, key="k-adv-1"):
    body = {"advisory_id": adv_id, "package": pkg,
            "ranges": ranges if ranges is not None else [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": sev, "likelihood": lik, "day": day}
    return req("POST", "/advisories", body, token=FEED, key=key)


# ---------- tests ----------

def test_ac1():
    st, data, _ = req("GET", "/health")
    check(st == 200, "health: want 200, got %d" % st)
    check(isinstance(data, dict) and data.get("status") == "ok",
          "health body: %r" % (data,))


def test_ac3():
    reset_ok()
    st, _, _ = req("POST", "/_test/reset",
                   {**FIXTURE, "deployments": [
                       {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 0]},
                       *FIXTURE["deployments"][1:]]})
    check(st == 422, "duplicate windows: want 422, got %d" % st)
    st, _, _ = req("POST", "/_test/reset",
                   {**FIXTURE, "deployments": [
                       {"deployment_id": "d1", "team_id": "t1", "criticality": 6, "windows": [0]},
                       *FIXTURE["deployments"][1:]]})
    check(st == 422, "criticality 6: want 422, got %d" % st)
    st, _, _ = req("POST", "/_test/reset",
                   {**FIXTURE, "deployments": [
                       {"deployment_id": "d1", "team_id": "no-team", "criticality": 3, "windows": [0]}]})
    check(st == 422, "unknown team: want 422, got %d" % st)
    st, _, _ = req("POST", "/_test/reset", {**FIXTURE, "extra": True})
    check(st == 422, "extra field: want 422, got %d" % st)
    st, data, _ = req("GET", "/deployments/d1", token=TEAM1)
    check(st == 200 and data["deployment"]["criticality"] == 3,
          "fixture still in effect: %d %r" % (st, data))


def test_ac2():
    reset_ok()
    st, _, _ = req("GET", "/exposures")
    check(st == 401, "missing token: want 401, got %d" % st)
    st, _, _ = post_release("libz", "1.0.0", 0, "k-2", token="no-such-token")
    check(st == 401, "unknown token: want 401, got %d" % st)
    st, _, _ = post_release("libz", "1.0.0", 0, "k-3", token=SCANNER)
    check(st == 403, "scanner on /releases: want 403, got %d" % st)
    st, _, _ = req("POST", "/plans", {"day": 0, "slots": 1}, token=TEAM1, key="k-4")
    check(st == 403, "team on /plans: want 403, got %d" % st)
    st, _, _ = req("GET", "/deployments/d2", token=TEAM1)
    check(st == 404, "other team's deployment: want 404, got %d" % st)


def test_ac4():
    reset_ok()
    st, data, _ = req("POST", "/tokens", {"team_id": "t1", "token": "team1-token-2", "day": 0},
                      token=OPS, key="k-tokens-1")
    check(st == 200, "token grant: want 200, got %d %r" % (st, data))
    check(isinstance(data, dict) and set(data.get("token", {})) == {"team_id", "day"},
          "token grant shape: %r" % (data,))
    check(data["token"]["team_id"] == "t1" and data["token"]["day"] == 0,
          "token grant fields: %r" % (data,))
    check("team1-token-2" not in json.dumps(data), "response repeats the token: %r" % (data,))
    st, _, _ = req("POST", "/tokens", {"team_id": "no-team", "token": "team0-token", "day": 0},
                  token=OPS, key="k-tokens-2")
    check(st == 404, "unknown team: want 404, got %d" % st)
    st, _, _ = req("POST", "/tokens", {"team_id": "t1", "token": "team1-token-2", "day": 0},
                  token=OPS, key="k-tokens-3")
    check(st == 409, "token_taken: want 409, got %d" % st)
    st, _, _ = req("GET", "/deployments/d1", token=TEAM1)
    check(st == 401, "old token: want 401, got %d" % st)
    st, data, _ = req("GET", "/deployments/d1", token="team1-token-2")
    check(st == 200 and data["deployment"]["deployment_id"] == "d1",
          "new token: %d %r" % (st, data))


def test_ac5():
    reset_ok()
    st, data, _ = post_release("libz", "1.0.0", 0, "k-rel-1")
    check(st == 201, "release: want 201, got %d %r" % (st, data))
    check(data["release"] == {"package": "libz", "version": "1.0.0", "day": 0},
          "release body: %r" % (data,))
    st, _, _ = post_release("libz", "1.0.0", 0, "k-rel-2")
    check(st == 409, "re-release: want 409, got %d" % st)
    st, data, _ = post_release("libz", "1.0.0", 0, "k-rel-1")
    check(st == 201 and data["release"]["version"] == "1.0.0", "replay: %d %r" % (st, data))


def test_ac6():
    reset_ok()
    st, data, _ = post_advisory()
    check(st == 201, "advisory: want 201, got %d %r" % (st, data))
    check(data["advisory"]["exploited_day"] is None, "exploited_day: %r" % (data,))
    check(data["advisory"]["published_day"] == 0, "published_day: %r" % (data,))
    st, _, _ = post_advisory(ranges=[{"introduced": "1.2.0", "fixed": "1.0.0"}], key="k-adv-2")
    check(st == 422, "bad range order: want 422, got %d" % st)
    st, _, _ = post_advisory(ranges=[{"introduced": None, "fixed": "1.0.0"}] * 11, key="k-adv-3")
    check(st == 422, "11 ranges: want 422, got %d" % st)
    st, _, _ = post_advisory(sev=101, key="k-adv-4")
    check(st == 422, "severity 101: want 422, got %d" % st)
    st, _, _ = post_advisory(lik=1001, key="k-adv-5")
    check(st == 422, "likelihood 1001: want 422, got %d" % st)
    st, _, _ = post_advisory(adv_id="A1", key="k-adv-6")
    check(st == 409, "already_exists: want 409, got %d" % st)
    st, data, _ = req("GET", "/advisories/A1", token=OPS)
    check(st == 200 and data["advisory"]["advisory_id"] == "A1", "get advisory: %d %r" % (st, data))
    st, data, _ = req("POST", "/advisories/A1/exploited", {"day": 0}, token=FEED, key="k-adv-7")
    check(st == 200, "exploited: want 200, got %d %r" % (st, data))
    check(data["advisory"]["exploited_day"] == 0, "exploited_day: %r" % (data,))
    st, _, _ = req("POST", "/advisories/A1/exploited", {"day": 0}, token=FEED, key="k-adv-8")
    check(st == 409, "already_exploited: want 409, got %d" % st)


def test_ac7():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-7-rel-1")
    st, data, _ = req("POST", "/deployments/d1/scans",
                      {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]},
                      token=SCANNER, key="k-7-scan-1")
    check(st == 200, "scan: want 200, got %d %r" % (st, data))
    d = data["deployment"]
    check(d["last_scan_day"] == 0, "last_scan_day: %r" % (d,))
    check(d["packages"] == [{"package": "libz", "version": "1.0.0"}], "packages: %r" % (d,))
    st, _, _ = req("POST", "/deployments/d1/scans",
                  {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"},
                                          {"package": "libz", "version": "1.0.0"}]},
                  token=SCANNER, key="k-7-scan-2")
    check(st == 422, "duplicate package: want 422, got %d" % st)
    st, _, _ = req("POST", "/deployments/d1/scans",
                  {"day": 0, "packages": [{"package": "libz", "version": "9.9.9"}]},
                  token=SCANNER, key="k-7-scan-3")
    check(st == 409, "unknown_release: want 409, got %d" % st)
    st, data, _ = req("GET", "/deployments/d1", token=TEAM1)
    check(st == 200 and data["deployment"]["team_id"] == "t1", "team get: %d %r" % (st, data))
    st, data, _ = req("GET", "/deployments/d1", token=OPS)
    check(st == 200 and data["deployment"]["deployment_id"] == "d1", "ops get: %d %r" % (st, data))
    st, data, _ = req("POST", "/deployments/d1/changes",
                      {"day": 0, "criticality": 5, "windows": [1, 2]}, token=OPS, key="k-7-chg-1")
    check(st == 200, "change: want 200, got %d %r" % (st, data))
    d = data["deployment"]
    check(d["criticality"] == 5 and d["windows"] == [1, 2], "change fields: %r" % (d,))
    st, _, _ = req("POST", "/deployments/d1/changes", {"day": 0}, token=OPS, key="k-7-chg-2")
    check(st == 422, "empty change: want 422, got %d" % st)
    st, data, _ = req("POST", "/deployments/d1/changes", {"day": 0, "windows": [0]},
                      token=OPS, key="k-7-chg-3")
    check(st == 200 and data["deployment"]["criticality"] == 5 and data["deployment"]["windows"] == [0],
          "windows-only change: %d %r" % (st, data))


def exposure_flow():
    """reset; release libz 1.0.0 (SEV 95 A1) and zlib 2.0.0 (SEV 50 A2); scan d1/d2."""
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-8-rel-1")
    post_release("zlib", "2.0.0", 0, "k-8-rel-2")
    req("POST", "/advisories", {"advisory_id": "A1", "package": "libz",
                               "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                               "severity": 95, "likelihood": 120, "day": 0},
         token=FEED, key="k-8-adv-1")
    req("POST", "/advisories", {"advisory_id": "A2", "package": "zlib",
                               "ranges": [{"introduced": "2.0.0", "fixed": "2.1.0"}],
                               "severity": 50, "likelihood": 30, "day": 0},
         token=FEED, key="k-8-adv-2")
    req("POST", "/deployments/d1/scans",
        {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]},
        token=SCANNER, key="k-8-scan-1")
    req("POST", "/deployments/d2/scans",
        {"day": 0, "packages": [{"package": "zlib", "version": "2.0.0"}]},
        token=SCANNER, key="k-8-scan-2")


def test_ac8():
    exposure_flow()
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "get exposures: %d %r" % (st, data))
    expo = data["exposures"]
    check(len(expo) == 2, "want 2 exposures, got %d: %r" % (len(expo), expo))
    by_id = {e["advisory_id"]: e for e in expo}
    check(by_id["A1"]["opened_day"] == 0 and by_id["A1"]["fix_by"] == 7,
          "A1 exposure: %r" % (by_id["A1"],))
    check(by_id["A1"]["exploited"] is False and by_id["A1"]["overdue"] is False,
          "A1 flags: %r" % (by_id["A1"],))
    check(by_id["A2"]["opened_day"] == 0 and by_id["A2"]["fix_by"] == 90,
          "A2 exposure: %r" % (by_id["A2"],))
    check([e["deployment_id"] for e in expo] == ["d1", "d2"],
          "order: %s" % [e["deployment_id"] for e in expo])
    st, data, _ = req("GET", "/exposures", token=TEAM1)
    check(st == 200 and [e["deployment_id"] for e in data["exposures"]] == ["d1"],
          "team1 sees own: %r" % (data,))
    st, data, _ = req("GET", "/exposures", token=TEAM2)
    check(st == 200 and [e["deployment_id"] for e in data["exposures"]] == ["d2"],
          "team2 sees own: %r" % (data,))
    st, data, _ = req("GET", "/exposures?deployment_id=d1", token=OPS)
    check(st == 200 and [e["deployment_id"] for e in data["exposures"]] == ["d1"],
          "filter: %r" % (data,))
    st, _, _ = req("GET", "/exposures?deployment_id=no-such-deployment", token=OPS)
    check(st == 404, "unknown deployment filter: want 404, got %d" % st)
    st, data, _ = req("GET", "/exposures?limit=1", token=OPS)
    check(st == 200 and len(data["exposures"]) == 1 and data["has_more"] is True,
          "limit=1: %r" % (data,))
    st, data, _ = req("GET", "/exposures?limit=1&after=d1/A1", token=OPS)
    check(st == 200 and len(data["exposures"]) == 1
          and data["exposures"][0]["advisory_id"] == "A2" and data["has_more"] is False,
          "after=d1/A1: %r" % (data,))
    st, _, _ = req("GET", "/exposures?limit=0", token=OPS)
    check(st == 422, "limit=0: want 422, got %d" % st)
    st, _, _ = req("GET", "/exposures?limit=501", token=OPS)
    check(st == 422, "limit=501: want 422, got %d" % st)
    st, _, _ = req("GET", "/exposures?after=nope", token=OPS)
    check(st == 422, "bad after: want 422, got %d" % st)


def test_ac8_flags():
    exposure_flow()
    req("POST", "/advisories/A1/exploited", {"day": 0}, token=FEED, key="k-8f-ex")
    st, data, _ = req("GET", "/exposures", token=OPS)
    expo = {e["advisory_id"]: e for e in data["exposures"]}
    check(expo["A1"]["exploited"] is True, "exploited flag: %r" % (expo["A1"],))
    check(expo["A2"]["exploited"] is False, "not exploited: %r" % (expo["A2"],))


def test_ac9():
    exposure_flow()
    post_release("libz", "1.2.0", 0, "k-9-rel-1")
    post_release("zlib", "2.1.0", 0, "k-9-rel-2")
    st, data, _ = req("POST", "/plans", {"day": 0, "slots": 5}, token=OPS, key="k-9-plan-1")
    check(st == 201, "plan: want 201, got %d %r" % (st, data))
    plan = data["plan"]
    check(plan["day"] == 0 and plan["slots"] == 5, "plan fields: %r" % (plan,))
    upgrades = {(u["deployment_id"], u["package"]): u["version"] for u in plan["upgrades"]}
    check(upgrades.get(("d1", "libz")) == "1.2.0", "d1 upgrade: %r" % (plan,))
    check(upgrades.get(("d2", "zlib")) == "2.1.0", "d2 upgrade: %r" % (plan,))
    st, data, _ = req("GET", "/deployments/d1", token=OPS)
    check(st == 200 and data["deployment"]["packages"] == [{"package": "libz", "version": "1.0.0"}],
          "packages unchanged: %r" % (data,))
    st, _, _ = req("POST", "/plans", {"day": 0, "slots": 5}, token=OPS, key="k-9-plan-2")
    check(st == 409, "already_planned: want 409, got %d" % st)
    st, data, _ = req("POST", "/plans", {"day": 1, "slots": 0}, token=OPS, key="k-9-plan-3")
    check(st == 201 and data["plan"]["slots"] == 0 and data["plan"]["upgrades"] == [],
          "slots 0: %d %r" % (st, data))
    st, _, _ = req("POST", "/plans", {"day": 2, "slots": 1001}, token=OPS, key="k-9-plan-4")
    check(st == 422, "slots 1001: want 422, got %d" % st)


def test_ac10():
    exposure_flow()
    req("POST", "/advisories/A1/exploited", {"day": 0}, token=FEED, key="k-10-ex")
    st, data, _ = req("GET", "/summary", token=OPS)
    check(st == 200, "summary: %d %r" % (st, data))
    check(data["day"] == 0, "summary day: %r" % (data,))
    check(data["open_exposures"] == 2, "open_exposures: %r" % (data,))
    check(data["exploited_open"] == 1, "exploited_open: %r" % (data,))
    check(data["overdue"] == 0, "overdue: %r" % (data,))
    check(data["risk"] == 2950, "risk: %r" % (data,))


def test_ac11():
    reset_ok()
    st, _, _ = req("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                  token=FEED, key=None)
    check(st == 422, "missing idempotency key: want 422, got %d" % st)
    st, _, _ = req("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                  token=FEED, key="x" * 201)
    check(st == 422, "201-char key: want 422, got %d" % st)
    st, _, _ = req("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0},
                  token=FEED, key="k-11-1")
    check(st == 201, "first: %d" % st)
    st, _, _ = req("POST", "/releases", {"package": "libz", "version": "1.1.0", "day": 0},
                  token=FEED, key="k-11-1")
    check(st == 409, "key reuse on different body: want 409, got %d" % st)
    st, _, _ = req("POST", "/advisories", {"advisory_id": "A9", "package": "libz",
                                           "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                                           "severity": 10, "likelihood": 10, "day": 0},
                  token=FEED, key="k-11-1")
    check(st == 409, "key reuse on different path: want 409, got %d" % st)
    body = {"advisory_id": "Bad", "package": "libz",
            "ranges": [{"introduced": "1.2.0", "fixed": "1.0.0"}],
            "severity": 10, "likelihood": 10, "day": 0}
    st, _, _ = req("POST", "/advisories", body, token=FEED, key="k-11-replay")
    check(st == 422, "refused release: %d" % st)
    st, _, _ = req("POST", "/advisories", body, token=FEED, key="k-11-replay")
    check(st == 422, "refusal replay: want 422, got %d" % st)


def test_ac12():
    exposure_flow()
    req("POST", "/advisories/A1/exploited", {"day": 0}, token=FEED, key="k-12-ex")
    st, export, _ = req("GET", "/_test/export")
    check(st == 200, "export: %d" % st)
    check(isinstance(export, dict), "export: not a JSON object")
    st, _, _ = req("POST", "/_test/import", {"not": "a document"})
    check(st == 422, "foreign import: want 422, got %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200 and len(data["exposures"]) == 2, "state after foreign import: %r" % (data,))
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "import: want 204, got %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures after import: %d %r" % (st, data))
    check(len(data["exposures"]) == 2, "after import exposures: %r" % (data,))
    ids = sorted(e["advisory_id"] for e in data["exposures"])
    check(ids == ["A1", "A2"], "imported exposures: %r" % (ids,))
    st, data, _ = req("GET", "/deployments/d1", token=TEAM1)
    check(st == 200 and data["deployment"]["team_id"] == "t1",
          "deployments after import: %r" % (data,))


def test_ac13():
    reset_ok()
    st, _, _ = post_release("libz", "1.0.0", 5, "k-13-1")
    check(st == 201, "release day 5: %d" % st)
    st, _, _ = post_release("libz", "1.1.0", 4, "k-13-2")
    check(st == 409, "stale day: want 409, got %d" % st)
    st, _, body = req("POST", "/releases", {"package": "libz", "version": "1.2.0", "day": 4},
                     token=FEED, key="k-13-3")
    check(st == 409 and "stale_time" in body, "stale_time code in body: %s" % body)
    # the stale refusal changed nothing: the released version is still free
    st, _, _ = post_release("libz", "1.1.0", 5, "k-13-6")
    check(st == 201, "nothing released by the stale refusal: %d" % st)
    # raise the highest accepted day past the retry's day...
    st, _, _ = post_release("libz", "1.2.0", 9, "k-13-9")
    check(st == 201, "release day 9: %d" % st)
    # ...and the retry of the day-5 release still returns its first response
    st, data, _ = post_release("libz", "1.0.0", 5, "k-13-1")
    check(st == 201, "replayed release: %d" % st)


def test_ac14():
    reset_ok()
    for ver in ["1.2.3", "0.0.0"]:
        st, _, _ = post_release("libz", ver, 0, "k-14-" + ver)
        check(st == 201, "valid version %s: want 201, got %d" % (ver, st))
    for ver in ["1.2", "1.2.3.4", "v1.2.3", "1.02.3", "1.2.0-rc1", "01.2.3", "001.2.3",
                "", "1.2.x", "-1.2.3"]:
        st, _, _ = post_release("libz", ver, 0, "k-14-bad-" + ver)
        check(st == 422, "invalid version %r: want 422, got %d" % (ver, st))
    st, _, _ = post_release("LibZ", "1.0.0", 0, "k-14-pn")
    check(st == 422, "uppercase package: want 422, got %d" % st)
    st, _, _ = post_release("-bad", "1.0.0", 0, "k-14-pn2")
    check(st == 422, "leading-dash package: want 422, got %d" % st)
    st, _, _ = req("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 0, "st": 1},
                  token=FEED, key="k-14-extra")
    check(st == 422, "extra field: want 422, got %d" % st)
    st, _, _ = req("GET", "/deployments/no-such-deployment", token=OPS)
    check(st == 404, "unknown deployment: want 404, got %d" % st)
    st, _, _ = req("GET", "/advisories/no-such-advisory", token=OPS)
    check(st == 404, "unknown advisory: want 404, got %d" % st)
    st, _, _ = req("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": "0"},
                  token=FEED, key="k-14-type")
    check(st == 422, "string day: want 422, got %d" % st)


def test_ac15():
    # concurrency: 50 requests, all answered correctly
    reset_ok()
    outcomes = []

    def worker(i):
        if i % 2 == 0:
            st, _, _ = req("GET", "/health", timeout=10)
            outcomes.append((i, "health", st))
        else:
            st, _, _ = post_release("conc-%d" % i, "1.0.0", 0, "k-conc-%d" % i)
            outcomes.append((i, "release", st))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    check(len(outcomes) == 50, "all 50 processed: %d" % len(outcomes))
    bad = [(kind, st) for _, kind, st in outcomes
           if (kind == "health" and st != 200) or (kind == "release" and st != 201)]
    check(not bad, "concurrent answers: %r" % (bad,))

    # restart persistence, including a kill with no chance to shut down
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-15-pre")
    req("POST", "/advisories", {"advisory_id": "AR", "package": "zzz",
                               "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                               "severity": 10, "likelihood": 10, "day": 0},
         token=FEED, key="k-15-restart-key")
    st, data, _ = req("POST", "/advisories", {"advisory_id": "AR", "package": "zzz",
                                              "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                                              "severity": 10, "likelihood": 10, "day": 0},
                       token=FEED, key="k-15-restart-key")
    check(st == 201, "replay before restart: %d" % st)
    st, export, _ = req("GET", "/_test/export")
    check(st == 200, "export before restart: %d" % st)
    kill_hard()
    start()
    st, _, _ = req("GET", "/health")
    check(st == 200, "health after restart: %d" % st)
    st, data, _ = req("POST", "/advisories", {"advisory_id": "AR", "package": "zzz",
                                            "ranges": [{"introduced": None, "fixed": "1.0.0"}],
                                            "severity": 10, "likelihood": 10, "day": 0},
                      token=FEED, key="k-15-restart-key")
    check(st == 201, "replay after restart: %d" % st)
    st, export2, _ = req("GET", "/_test/export")
    check(st == 200, "export after restart: %d" % st)
    check(json.dumps(export, sort_keys=True) == json.dumps(export2, sort_keys=True),
          "export differs after restart")


# ---------- P1: the spec's examples, exactly as the spec prints them ----------

def test_p1_tokens_example():
    # §5: POST /tokens {"team_id": "t1", "token": "...", "day": 12}
    #   → 200 {"token": {"team_id": "t1", "day": 12}}
    reset_ok()
    st, data, raw = req("POST", "/tokens",
                        {"team_id": "t1", "token": "t1-new-token-example", "day": 12},
                        token=OPS, key="k-ex-tokens-1")
    check(st == 200, "status: want 200, got %d %r" % (st, data))
    check(data == {"token": {"team_id": "t1", "day": 12}},
          "body: want {\"token\": {\"team_id\": \"t1\", \"day\": 12}}, got %r" % (data,))
    check("t1-new-token-example" not in raw, "response repeats the token: %r" % raw)


def test_p1_release_example():
    # §6: POST /releases {"package": "libz", "version": "1.2.0", "day": 0}
    #   → 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
    reset_ok()
    st, data, _ = post_release("libz", "1.2.0", 0, "k-ex-rel-1")
    check(st == 201, "status: want 201, got %d %r" % (st, data))
    check(data == {"release": {"package": "libz", "version": "1.2.0", "day": 0}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_advisory_example():
    # §7: POST /advisories {"advisory_id": "A1", "package": "libz",
    #     "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
    #     "severity": 75, "likelihood": 120, "day": 3}
    #   → 201 {"advisory": {"advisory_id": "A1", "package": "libz",
    #                       "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
    #                       "severity": 75, "likelihood": 120,
    #                       "published_day": 3, "exploited_day": null}}
    reset_ok()
    st, data, _ = req("POST", "/advisories",
                      {"advisory_id": "A1", "package": "libz",
                       "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                       "severity": 75, "likelihood": 120, "day": 3},
                      token=FEED, key="k-ex-adv-1")
    check(st == 201, "status: want 201, got %d %r" % (st, data))
    check(data == {"advisory": {"advisory_id": "A1", "package": "libz",
                               "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                               "severity": 75, "likelihood": 120,
                               "published_day": 3, "exploited_day": None}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_exploited_example():
    # §7: POST /advisories/{advisory_id}/exploited {"day": 9}
    #   → 200 {"advisory": {..., "exploited_day": 9}}
    reset_ok()
    req("POST", "/advisories",
        {"advisory_id": "A1", "package": "libz",
         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
         "severity": 75, "likelihood": 120, "day": 3},
        token=FEED, key="k-ex-adv-2")
    st, data, _ = req("POST", "/advisories/A1/exploited", {"day": 9},
                      token=FEED, key="k-ex-adv-3")
    check(st == 200, "status: want 200, got %d %r" % (st, data))
    check(data == {"advisory": {"advisory_id": "A1", "package": "libz",
                               "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                               "severity": 75, "likelihood": 120,
                               "published_day": 3, "exploited_day": 9}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_advisory_get_example():
    # §7: GET /advisories/{advisory_id} (ops) returns {"advisory": {...}}
    reset_ok()
    req("POST", "/advisories",
        {"advisory_id": "A1", "package": "libz",
         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
         "severity": 75, "likelihood": 120, "day": 3},
        token=FEED, key="k-ex-adv-4")
    st, data, _ = req("GET", "/advisories/A1", token=OPS)
    check(st == 200, "status: want 200, got %d %r" % (st, data))
    check(data == {"advisory": {"advisory_id": "A1", "package": "libz",
                               "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                               "severity": 75, "likelihood": 120,
                               "published_day": 3, "exploited_day": None}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_scan_example():
    # §8: POST /deployments/{deployment_id}/scans
    #     {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]}
    #   → 200 {"deployment": {...}}  — the spec's GET example body, before any change
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-ex-rel-2")
    st, data, _ = req("POST", "/deployments/d1/scans",
                      {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]},
                      token=SCANNER, key="k-ex-scan-1")
    check(st == 200, "status: want 200, got %d %r" % (st, data))
    check(data == {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                                  "windows": [0, 3],
                                  "packages": [{"package": "libz", "version": "1.0.0"}],
                                  "last_scan_day": 4}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_deployment_get_example():
    # §8: GET /deployments/{deployment_id} (team own, ops) — the spec's example body
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-ex-rel-3")
    req("POST", "/deployments/d1/scans",
        {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]},
        token=SCANNER, key="k-ex-scan-2")
    for token in (TEAM1, OPS):
        st, data, _ = req("GET", "/deployments/d1", token=token)
        check(st == 200, "status: want 200, got %d %r" % (st, data))
        check(data == {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                                      "windows": [0, 3],
                                      "packages": [{"package": "libz", "version": "1.0.0"}],
                                      "last_scan_day": 4}},
              "body: want the spec example exactly, got %r" % (data,))


def test_p1_change_example():
    # §8: POST /deployments/{deployment_id}/changes
    #     {"day": 20, "criticality": 5, "windows": [1, 4]}
    #   → 200 {"deployment": {...}} — the change takes effect from its day
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-ex-rel-4")
    req("POST", "/deployments/d1/scans",
        {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]},
        token=SCANNER, key="k-ex-scan-3")
    st, data, _ = req("POST", "/deployments/d1/changes",
                      {"day": 20, "criticality": 5, "windows": [1, 4]},
                      token=OPS, key="k-ex-chg-1")
    check(st == 200, "status: want 200, got %d %r" % (st, data))
    check(data == {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 5,
                                  "windows": [1, 4],
                                  "packages": [{"package": "libz", "version": "1.0.0"}],
                                  "last_scan_day": 4}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_exposures_example():
    # §9: the spec's example exposure object — {"deployment_id": "d1", "advisory_id": "A1",
    #     "package": "libz", "version": "1.0.0", "opened_day": 4, "fix_by": 34,
    #     "exploited": false, "overdue": false} — via GET /exposures (ops + team own)
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-ex-rel-5")
    req("POST", "/advisories",
        {"advisory_id": "A1", "package": "libz",
         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
         "severity": 75, "likelihood": 120, "day": 0},
        token=FEED, key="k-ex-adv-5")
    req("POST", "/deployments/d1/scans",
        {"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]},
        token=SCANNER, key="k-ex-scan-4")
    for token in (OPS, TEAM1):
        st, data, _ = req("GET", "/exposures", token=token)
        check(st == 200, "status: want 200, got %d %r" % (st, data))
        check(data == {"exposures": [{"deployment_id": "d1", "advisory_id": "A1",
                                      "package": "libz", "version": "1.0.0",
                                      "opened_day": 4, "fix_by": 34,
                                      "exploited": False, "overdue": False}],
                             "has_more": False},
              "body: want the spec example exactly, got %r" % (data,))


def test_p1_plan_example():
    # §10: POST /plans {"day": 7, "slots": 12}
    #   → 201 {"plan": {"day": 7, "slots": 12,
    #                   "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-ex-rel-6")
    post_release("libz", "1.2.0", 0, "k-ex-rel-7")
    req("POST", "/advisories",
        {"advisory_id": "A1", "package": "libz",
         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
         "severity": 95, "likelihood": 120, "day": 0},
        token=FEED, key="k-ex-adv-6")
    req("POST", "/deployments/d1/scans",
        {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]},
        token=SCANNER, key="k-ex-scan-5")
    st, data, _ = req("POST", "/plans", {"day": 7, "slots": 12},
                      token=OPS, key="k-ex-plan-1")
    check(st == 201, "status: want 201, got %d %r" % (st, data))
    check(data == {"plan": {"day": 7, "slots": 12,
                            "upgrades": [{"deployment_id": "d1", "package": "libz",
                                           "version": "1.2.0"}]}},
          "body: want the spec example exactly, got %r" % (data,))


def test_p1_summary_example():
    # §11: GET /summary (ops) returns the fleet as of the highest accepted day — the spec's
    #   example shape {"day", "open_exposures", "overdue", "exploited_open", "risk"}
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-ex-rel-8")
    req("POST", "/advisories",
        {"advisory_id": "A1", "package": "libz",
         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
         "severity": 95, "likelihood": 120, "day": 0},
        token=FEED, key="k-ex-adv-7")
    req("POST", "/deployments/d1/scans",
        {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]},
        token=SCANNER, key="k-ex-scan-6")
    st, data, _ = req("GET", "/summary", token=OPS)
    check(st == 200, "status: want 200, got %d %r" % (st, data))
    check(set(data) == {"day", "open_exposures", "overdue", "exploited_open", "risk"},
          "keys: want the spec's five, got %r" % (data,))
    check(all(isinstance(v, int) for v in data.values()),
          "values: all ints, got %r" % (data,))
    check(data == {"day": 0, "open_exposures": 1, "overdue": 0,
                   "exploited_open": 0, "risk": 3 * 95},
          "body: want the computed values exactly, got %r" % (data,))


def test_p1_replay_exact_example():
    # §12: the same key and the same body returns the first response again — status and body
    reset_ok()
    st, data, raw1 = post_release("libz", "1.2.0", 0, "k-ex-rel-9")
    check(st == 201, "first: %d" % st)
    st2, data2, raw2 = post_release("libz", "1.2.0", 0, "k-ex-rel-9")
    check(st2 == st, "status: want %d, got %d" % (st, st2))
    check(data2 == data and raw2 == raw1, "body: want the first response exactly, got %r (raw %r vs %r)" % (data2, raw2, raw1))
    body = {"advisory_id": "C1", "package": "libz",
            "ranges": [{"introduced": "1.2.0", "fixed": "1.0.0"}],
            "severity": 10, "likelihood": 10, "day": 0}
    st3, data3, raw3 = req("POST", "/advisories", body, token=FEED, key="k-ex-adv-8")
    check(st3 == 422, "first refusal: %d" % st3)
    st4, data4, raw4 = req("POST", "/advisories", body, token=FEED, key="k-ex-adv-8")
    check(st4 == st3 and data4 == data3 and raw4 == raw3,
          "refusal replay: want the first response exactly, got %d (%r)" % (st4, data4))


def test_p1_stale_replay_example():
    # §12 + §3: a repeat is recognised before the stale_time check — a retry whose day is
    # now below the highest accepted day still returns the first response, not a 409
    reset_ok()
    st, data, raw1 = post_release("libz", "1.0.0", 5, "k-ex-rel-10")
    check(st == 201, "first: %d" % st)
    st, data_rel, _ = post_release("libz", "1.2.0", 9, "k-ex-rel-11")
    check(st == 201, "day 9 release: %d" % st)
    st2, data2, raw2 = post_release("libz", "1.0.0", 5, "k-ex-rel-10")
    check(st2 == 201, "replay: want the first 201, got %d %r" % (st2, data2))
    check(data2 == data and raw2 == raw1, "body: want the first response exactly, got %r (raw %r vs %r)" % (data2, raw2, raw1))


def main():
    global APP_DIR, PORT, ONLY
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--port", required=True)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    APP_DIR = os.path.abspath(args.app)
    PORT = int(args.port)
    ONLY = set(args.only.split())

    stale = os.path.join(APP_DIR, "state.json")
    if os.path.exists(stale):
        os.remove(stale)

    if not os.path.exists(os.path.join(APP_DIR, "app.py")):
        print("FAIL AC1 deliverable missing app.py: " + APP_DIR)
        print("SOME FAILED")
        sys.exit(1)

    start()
    try:
        group("AC1", "GET /health -> 200", test_ac1)
        group("AC3", "reset: 204; invalid body -> 422, changes nothing", test_ac3)
        group("AC2", "auth: 401/403, team 404 for other team's deployment", test_ac2)
        group("AC4", "POST /tokens: 200 shape, 404, 409 token_taken, old token dies", test_ac4)
        group("AC5", "POST /releases: 201; re-release -> 409 already_released", test_ac5)
        group("AC6", "releases/advisories validation and exploited flag", test_ac6)
        group("AC7", "scans/changes: 200, 422 dup, 409 unknown_release, changes", test_ac7)
        group("AC8", "exposures: lifecycle, order, paging, team view", test_ac8)
        group("AC8", "exposure flags: exploited", test_ac8_flags)
        group("AC9", "plans: 201, slots bounds, one-per-day, empty plan", test_ac9)
        group("AC10", "summary: counts, risk math", test_ac10)
        group("AC11", "Idempotency-Key: missing/invalid -> 422, replay, reuse -> 409", test_ac11)
        group("AC12", "export/import round trip, foreign doc -> 422", test_ac12)
        group("AC13", "stale_time: 409, retry replay", test_ac13)
        group("AC14", "validation: version, package name, body shape, 404s", test_ac14)
        group("AC15", "concurrency + restart persistence", test_ac15)
        group("AC4", "§5 example: POST /tokens → 200, exact body", test_p1_tokens_example)
        group("AC5", "§6 example: POST /releases → 201, exact body", test_p1_release_example)
        group("AC6", "§7 example: POST /advisories → 201, exact body", test_p1_advisory_example)
        group("AC6", "§7 example: exploited → 200, exact body", test_p1_exploited_example)
        group("AC6", "§7 example: GET /advisories/{id} → 200, exact body", test_p1_advisory_get_example)
        group("AC7", "§8 example: scans → 200, exact body", test_p1_scan_example)
        group("AC7", "§8 example: GET /deployments/{id} → 200, exact body (team own + ops)", test_p1_deployment_get_example)
        group("AC7", "§8 example: changes → 200, exact body", test_p1_change_example)
        group("AC8", "§9 example: GET /exposures → 200, exact body", test_p1_exposures_example)
        group("AC9", "§10 example: POST /plans → 201, exact body", test_p1_plan_example)
        group("AC10", "§11 example: GET /summary → 200, exact body + keys", test_p1_summary_example)
        group("AC11", "§12 example: replay returns the first response exactly", test_p1_replay_exact_example)
        group("AC13", "§12 example: a stale retry is replayed, not refused (§3/§12)", test_p1_stale_replay_example)
        print("MANUAL AC16 stage gate: Verifier/Integrator run the harness command")

        stop()
        print("ALL PASS" if not FAILURES else "SOME FAILED")
        sys.exit(0 if not FAILURES else 1)
    finally:
        stop()


if __name__ == "__main__":
    main()
