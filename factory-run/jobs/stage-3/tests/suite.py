#!/usr/bin/env python3
"""Test suite for Exposure stage 3 (job jobs/stage-3).

Run from jobs/stage-3/check.sh with the service folder copied into a temp dir.
Starts the service in that folder (offline, own process group, never in the
deliverable folder), runs one group per acceptance criterion, and prints
PASS/FAIL lines. Every line names its AC.

Written from SPEC.md and PLAN.md, never from the implementation. AC1 is the
stage-1/stage-2 continuation: every stage-1 and stage-2 group is re-run here
(grouped as AC1), nothing the stage-1/2 ACs required is weakened. AC32 (the
stage gate, the harness check command) is left to Verifier and Integrator.

Stage-3 adds: releases with `requires` (AC2-AC6), exposures with `via`
(AC7-AC9), the `as_of` query parameter (AC13-AC19), imports from a stage-2
document (AC20-AC22), and the stage-3 starting policy (AC23, AC24).
"""
import argparse
import json
import os
import re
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
    print("FAIL %s %s: %s" % (ac, desc, (why or "")[:500]))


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

PLAIN, WREN, HERON, CRANE = "plain", "wren", "heron", "crane"


def reset_ok():
    st, _, _ = req("POST", "/_test/reset", FIXTURE)
    check(st == 204, "reset: want 204, got %d" % st)


def reset_with(deployments):
    """Reset with an explicit deployment list (teams/tokens unchanged)."""
    body = {"teams": FIXTURE["teams"], "deployments": deployments,
            "feed_token": FIXTURE["feed_token"], "scanner_token": FIXTURE["scanner_token"],
            "ops_token": FIXTURE["ops_token"]}
    st, _, _ = req("POST", "/_test/reset", body)
    check(st == 204, "reset with %d deployments: want 204, got %d" % (len(deployments), st))


def deployments_n(n):
    return [{"deployment_id": "d%d" % i, "team_id": "t1", "criticality": 3, "windows": [0]}
            for i in range(1, n + 1)]


def post_release(pkg, ver, day, key, ecosystem=PLAIN, token=FEED):
    body = {"package": pkg, "version": ver, "day": day}
    if ecosystem is not None:
        body["ecosystem"] = ecosystem
    return req("POST", "/releases", body, token=token, key=key)


def post_advisory(adv_id="A1", pkg="libz", ranges=None, sev=95, lik=120, day=0,
                   ecosystem=PLAIN, key="k-adv-1"):
    body = {"advisory_id": adv_id, "package": pkg,
            "ranges": ranges if ranges is not None else [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": sev, "likelihood": lik, "day": day}
    if ecosystem is not None:
        body["ecosystem"] = ecosystem
    return req("POST", "/advisories", body, token=FEED, key=key)


def scan(d_id, day, packages, token=SCANNER, key="k-scan-1"):
    return req("POST", "/deployments/%s/scans" % d_id,
               {"day": day, "packages": packages}, token=token, key=key)


def post_yank(ecosystem, pkg, version, day, key, token=FEED):
    body = {"package": pkg, "version": version, "day": day}
    if ecosystem is not None:
        body["ecosystem"] = ecosystem
    return req("POST", "/yanks", body, token=token, key=key)


def post_freeze(d_id, frm, until, day, key, token=OPS):
    return req("POST", "/freezes",
               {"deployment_id": d_id, "from": frm, "until": until, "day": day},
               token=token, key=key)


def post_plan(day, slots, key, token=OPS):
    return req("POST", "/plans", {"day": day, "slots": slots}, token=token, key=key)


# ---------- tests: stage-1 ACs continue to apply (AC1) ----------

def test_ac1_health():
    st, data, _ = req("GET", "/health")
    check(st == 200, "health: want 200, got %d" % st)
    check(isinstance(data, dict) and data.get("status") == "ok",
          "health body: %r" % (data,))


def test_ac1_reset():
    reset_ok()
    st, _, _ = req("POST", "/_test/reset",
                   {**FIXTURE, "deployments": [
                       {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 0]},
                       *FIXTURE["deployments"][1:]]})
    check(st == 422, "duplicate windows: want 422, got %d" % st)
    st, _, _ = req("POST", "/_test/reset", {**FIXTURE, "extra": True})
    check(st == 422, "extra field: want 422, got %d" % st)


def test_ac1_auth():
    reset_ok()
    st, _, _ = req("GET", "/exposures")
    check(st == 401, "missing token: want 401, got %d" % st)
    st, _, _ = post_release("libz", "1.0.0", 0, "k-1-auth-1", token="no-such-token")
    check(st == 401, "unknown token: want 401, got %d" % st)
    st, _, _ = post_release("libz", "1.0.0", 0, "k-1-auth-2", token=SCANNER)
    check(st == 403, "scanner on /releases: want 403, got %d" % st)
    st, _, _ = post_plan(0, 1, "k-1-auth-3", token=TEAM1)
    check(st == 403, "team on /plans: want 403, got %d" % st)
    st, _, _ = req("GET", "/deployments/d2", token=TEAM1)
    check(st == 404, "other team's deployment: want 404, got %d" % st)


def test_ac1_tokens():
    reset_ok()
    st, data, _ = req("POST", "/tokens", {"team_id": "t1", "token": "team1-token-2", "day": 0},
                      token=OPS, key="k-1-tok-1")
    check(st == 200, "token grant: want 200, got %d %r" % (st, data))
    check(isinstance(data, dict) and set(data.get("token", {})) == {"team_id", "day"},
          "token grant shape: %r" % (data,))
    st, _, _ = req("POST", "/tokens", {"team_id": "no-team", "token": "team0-token", "day": 0},
                  token=OPS, key="k-1-tok-2")
    check(st == 404, "unknown team: want 404, got %d" % st)


def test_ac1_releases():
    reset_ok()
    st, data, _ = post_release("libz", "1.0.0", 0, "k-1-rel-1")
    check(st == 201, "release: want 201, got %d %r" % (st, data))
    check(isinstance(data, dict) and data.get("release", {}).get("package") == "libz",
          "release body: %r" % (data,))
    check(data["release"].get("version") == "1.0.0", "release version: %r" % (data,))
    check(data["release"].get("ecosystem") == PLAIN, "release ecosystem: %r" % (data,))
    st, _, _ = post_release("libz", "1.0.0", 0, "k-1-rel-2")
    check(st == 409, "re-release: want 409, got %d" % st)
    st, _, _ = post_release("libz", "1.0.0", 0, "k-1-rel-1")
    check(st == 201, "replay: %d" % st)


def test_ac1_advisories():
    reset_ok()
    st, data, _ = post_advisory()
    check(st == 201, "advisory: want 201, got %d %r" % (st, data))
    d = data["advisory"]
    check(d["exploited_day"] is None and d["published_day"] == 0, "advisory head: %r" % (d,))
    check(d.get("ecosystem") == PLAIN, "advisory ecosystem: %r" % (d,))
    st, _, _ = post_advisory(ranges=[{"introduced": "1.2.0", "fixed": "1.0.0"}], key="k-1-adv-2")
    check(st == 422, "bad range order: want 422, got %d" % st)
    st, _, _ = post_advisory(adv_id="A1", key="k-1-adv-3")
    check(st == 409, "already_exists: want 409, got %d" % st)
    st, data, _ = req("GET", "/advisories/A1", token=OPS)
    check(st == 200 and data["advisory"]["advisory_id"] == "A1", "get advisory: %d %r" % (st, data))
    st, data, _ = req("POST", "/advisories/A1/exploited", {"day": 0}, token=FEED, key="k-1-adv-4")
    check(st == 200 and data["advisory"]["exploited_day"] == 0, "exploited: %d %r" % (st, data))


def test_ac1_scans():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-1-s-rel-1")
    st, data, _ = scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-1-scan-1")
    check(st == 200, "scan: want 200, got %d %r" % (st, data))
    d = data["deployment"]
    check(d["last_scan_day"] == 0, "last_scan_day: %r" % (d,))
    check(len(d["packages"]) == 1 and d["packages"][0]["package"] == "libz",
          "packages: %r" % (d,))
    st, _, _ = scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                              {"package": "libz", "version": "1.0.0"}], key="k-1-scan-2")
    check(st == 422, "duplicate package: want 422, got %d" % st)
    st, _, _ = scan("d1", 0, [{"package": "libz", "version": "9.9.9"}], key="k-1-scan-3")
    check(st == 409, "unknown_release: want 409, got %d" % st)


def test_ac1_exposures():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-1-e-rel-1")
    post_advisory()
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-1-e-scan-1")
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "get exposures: %d %r" % (st, data))
    check(len(data["exposures"]) == 1, "want 1 exposure, got %d: %r" % (len(data["exposures"]), data))
    e = data["exposures"][0]
    check(e["deployment_id"] == "d1" and e["advisory_id"] == "A1", "exposure ids: %r" % (e,))
    check(e["opened_day"] == 0 and e["fix_by"] == 7, "exposure window: %r" % (e,))
    check(e.get("ecosystem") == PLAIN, "exposure ecosystem: %r" % (e,))
    check(e.get("package") == "libz" and e.get("version") == "1.0.0", "exposure fields: %r" % (e,))


def test_ac1_plans():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-1-p-rel-1")
    post_release("libz", "1.2.0", 0, "k-1-p-rel-2")
    post_advisory()
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-1-p-scan-1")
    st, data, _ = post_plan(0, 5, "k-1-p-plan-1")
    check(st == 201, "plan: want 201, got %d %r" % (st, data))
    plan = data["plan"]
    upg = plan["upgrades"]
    check(any(u["deployment_id"] == "d1" and u["version"] == "1.2.0" for u in upg),
          "d1 upgraded to 1.2.0: %r" % (plan,))
    for u in upg:
        check(u.get("ecosystem") == PLAIN, "upgrade ecosystem: %r" % (u,))
    st, _, _ = post_plan(0, 5, "k-1-p-plan-2")
    check(st == 409, "already_planned: want 409, got %d" % st)


def test_ac1_summary():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-1-su-rel-1")
    post_advisory()
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-1-su-scan-1")
    st, data, _ = req("GET", "/summary", token=OPS)
    check(st == 200, "summary: %d %r" % (st, data))
    check(set(data) == {"day", "open_exposures", "overdue", "exploited_open", "risk"},
          "summary keys: %r" % (data,))
    check(data["open_exposures"] == 1, "open_exposures: %r" % (data,))


def test_ac1_idempotency():
    reset_ok()
    st, data, raw1 = post_release("libz", "1.2.0", 0, "k-1-i-1")
    check(st == 201, "first: %d" % st)
    st2, data2, raw2 = post_release("libz", "1.2.0", 0, "k-1-i-1")
    check(st2 == st and data2 == data and raw2 == raw1,
          "replay: want the first response exactly, got %d (%r) raw %r vs %r" % (st2, data2, raw2, raw1))
    st, _, _ = post_release("libz", "1.0.0", 0, "k-1-i-1")
    check(st == 409, "reuse on different body: want 409, got %d" % st)


def test_ac1_stale():
    reset_ok()
    post_release("libz", "1.0.0", 5, "k-1-s-1")
    st, data, _ = post_release("libz", "1.1.0", 4, "k-1-s-2")
    check(st == 409 and "stale_time" in json.dumps(data), "stale_time: %d %r" % (st, data))


def test_ac1_validation():
    reset_ok()
    for ver in ["1.2", "1.2.3.4", "v1.2.3", "1.02.3", "1.2.0-rc1", "01.2.3", "001.2.3",
                "", "1.2.x", "-1.2.3"]:
        st, _, _ = post_release("libz", ver, 0, "k-1-v-" + str(ver)[:8])
        check(st == 422, "invalid plain version %r: want 422, got %d" % (ver, st))
    st, _, _ = post_release("LibZ", "1.0.0", 0, "k-1-v-pn")
    check(st == 422, "uppercase package: want 422, got %d" % st)
    st, _, _ = post_release("libz", "1.0.0", 0, "k-1-v-1", ecosystem="bogus")
    check(st == 422, "unknown ecosystem: want 422, got %d" % st)


def test_ac1_export_import():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-1-x-1")
    st, export, _ = req("GET", "/_test/export")
    check(st == 200, "export: %d" % st)
    st, _, _ = req("POST", "/_test/import", {"not": "a document"})
    check(st == 422, "foreign import: want 422, got %d" % st)
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "import: want 204, got %d" % st)
    st, data, _ = scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-1-x-2")
    check(st == 200, "scan after import: %d" % st)




def test_ac1_concurrency():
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


def test_ac1_persistence():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-persist-rel-1")
    st, data, _ = post_advisory(adv_id="AR", pkg="zzz",
                                  ranges=[{"introduced": None, "fixed": "1.0.0"}],
                                  sev=10, lik=10, key="k-persist-adv-1")
    check(st == 201, "advisory before restart: %d" % st)
    st, data2, _ = post_advisory(adv_id="AR", pkg="zzz",
                                   ranges=[{"introduced": None, "fixed": "1.0.0"}],
                                   sev=10, lik=10, key="k-persist-adv-1")
    check(st == 201, "replay before restart: %d" % st)
    kill_hard()
    start()
    st, data3, _ = req("GET", "/health")
    check(st == 200, "health after restart: %d" % st)
    st, data4, _ = post_advisory(adv_id="AR", pkg="zzz",
                                   ranges=[{"introduced": None, "fixed": "1.0.0"}],
                                   sev=10, lik=10, key="k-persist-adv-1")
    check(st == 201, "replay after restart: %d" % st)
    st, data5, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures after restart: %d" % st)


# ---------- tests: stage-2 ecosystems (AC2, AC3, AC4, AC5, AC6, AC7) ----------

def test_ac2_ecosystems_on_releases():
    reset_ok()
    st, data, _ = post_release("libz", "1.0.0", 0, "k-2-1", ecosystem=WREN)
    check(st == 201 and data["release"]["ecosystem"] == WREN,
          "wren release: %d %r" % (st, data))
    check(data["release"]["package"] == "libz" and data["release"]["version"] == "1.0.0",
          "wren release fields: %r" % (data,))
    # plain and wren libz are two packages: both can be released
    st, data, _ = post_release("libz", "1.0.0", 0, "k-2-2", ecosystem=PLAIN)
    check(st == 201, "plain libz alongside wren: %d %r" % (st, data))
    st, data, _ = post_release("libz", "1.0.0", 0, "k-2-3", ecosystem=HERON)
    check(st == 201, "heron libz alongside: %d %r" % (st, data))
    # same ecosystem + same version re-released → 409
    st, _, _ = post_release("libz", "1.0.0", 0, "k-2-4", ecosystem=WREN)
    check(st == 409, "re-release same ecosystem: want 409, got %d" % st)


def test_ac2_ecosystems_on_advisories():
    reset_ok()
    st, data, _ = post_advisory(ecosystem=WREN,
                                 ranges=[{"introduced": "1.0.0-rc.2", "fixed": "1.2.0"}],
                                 key="k-2-a-1")
    check(st == 201 and data["advisory"]["ecosystem"] == WREN,
          "wren advisory: %d %r" % (st, data))
    check(data["advisory"]["package"] == "libz", "advisory package: %r" % (data,))
    # default ecosystem is plain
    st, data, _ = post_advisory(adv_id="A2", pkg="zlib",
                                  ranges=[{"introduced": "2.0.0", "fixed": "2.1.0"}],
                                  key="k-2-a-2")
    check(st == 201 and data["advisory"]["ecosystem"] == PLAIN,
          "default plain advisory: %d %r" % (st, data))


def test_ac3_unknown_ecosystem():
    reset_ok()
    st, _, _ = post_release("libz", "1.0.0", 0, "k-3-1", ecosystem="bogus")
    check(st == 422, "release: bad ecosystem -> want 422, got %d" % st)
    st, _, _ = post_advisory(ecosystem="bogus", key="k-3-2")
    check(st == 422, "advisory: bad ecosystem -> want 422, got %d" % st)
    st, _, _ = scan("d1", 0, [{"package": "libz", "version": "1.0.0", "ecosystem": "bogus"}],
                    key="k-3-3")
    check(st == 422, "scan: bad ecosystem -> want 422, got %d" % st)
    st, _, _ = post_yank("bogus", "libz", "1.0.0", 0, "k-3-4")
    check(st == 422, "yank: bad ecosystem -> want 422, got %d" % st)


def test_ac4_packages_in_ecosystem():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-4-1", ecosystem=PLAIN)
    post_advisory(ecosystem=PLAIN, ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                  key="k-4-2")
    post_release("libz", "1.0.0", 0, "k-4-3", ecosystem=WREN)
    # a wren libz deployment is NOT exposed by the plain advisory
    st, _, _ = scan("d1", 0, [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"}],
                    key="k-4-4")
    check(st == 200, "wren scan: want 200, got %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures 200: %d" % st)
    check(not data["exposures"], "plain advisory must not touch wren libz: %r" % (data,))


def test_ac5_records_carry_ecosystem():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-5-1", ecosystem=WREN)
    post_release("libz", "2.0", 0, "k-5-2", ecosystem=HERON)
    post_advisory(ecosystem=HERON, ranges=[{"introduced": "1.9", "fixed": "2.1"}],
                   key="k-5-3")
    scan("d1", 0, [{"ecosystem": "wren", "package": "libz", "version": "1.0.0"},
                   {"ecosystem": "heron", "package": "libz", "version": "2.0"}],
         key="k-5-4")
    st, data, _ = req("GET", "/deployments/d1", token=OPS)
    check(st == 200, "deployment: %d" % st)
    for p in data["deployment"]["packages"]:
        check(p.get("ecosystem") in (PLAIN, WREN, HERON, CRANE),
              "package entry ecosystem: %r" % (p,))
    st, data, _ = req("GET", "/summary", token=OPS)
    check(st == 200, "summary: %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures: %d" % st)
    check(data["exposures"], "want exposures, got %r" % (data,))
    for e in data["exposures"]:
        check(e.get("ecosystem") in (PLAIN, WREN, HERON, CRANE),
              "exposure ecosystem: %r" % (e,))


def test_ac5_example_record_shapes():
    """The spec's §Ecosystems record shapes, exactly as printed, carrying the ecosystem
    beside the package: release, advisory, deployment packages, exposure, plan upgrade."""
    reset_ok()
    # release shape — request and response printed in the spec
    st, data, _ = req("POST", "/releases",
                      {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0},
                      token=FEED, key="k-p1-r1")
    check(st == 201, "release: want 201, got %d %r" % (st, data))
    check(data == {"release": {"ecosystem": "heron", "package": "libz",
                               "version": "2.0", "day": 0, "requires": []}},
          "release body: want the spec's shape exactly (stage-3: requires always shown), got %r" % (data,))
    # advisory shape
    post_release("libz", "1.9", 0, "k-p1-r2", ecosystem=HERON)
    st, data, _ = req("POST", "/advisories",
                      {"advisory_id": "A1", "ecosystem": "heron", "package": "libz",
                       "ranges": [{"introduced": "1.9", "fixed": "2.0"}],
                       "severity": 95, "likelihood": 120, "day": 0},
                      token=FEED, key="k-p1-adv")
    check(st == 201, "advisory: want 201, got %d %r" % (st, data))
    a = data["advisory"]
    check(a.get("advisory_id") == "A1" and a.get("ecosystem") == "heron"
          and a.get("package") == "libz",
          "advisory body: want advisory_id/ecosystem/package beside the package, got %r" % (a,))
    # deployment shape — the spec prints the packages entry exactly
    st, data, _ = scan("d1", 0, [{"ecosystem": "heron", "package": "libz", "version": "1.9"}],
                       key="k-p1-scan-1")
    check(st == 200, "scan: want 200, got %d %r" % (st, data))
    check(data["deployment"]["packages"] == [{"ecosystem": "heron", "package": "libz",
                                              "version": "1.9"}],
          "deployment packages: want the spec's entry exactly, got %r" % (data,))
    # exposure shape — deployment_id, advisory_id, ecosystem, package
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures: %d" % st)
    check(len(data["exposures"]) == 1, "want 1 exposure: %r" % (data,))
    e = data["exposures"][0]
    check(e.get("deployment_id") == "d1" and e.get("advisory_id") == "A1"
          and e.get("ecosystem") == "heron" and e.get("package") == "libz",
          "exposure body: want deployment_id/advisory_id/ecosystem/package, got %r" % (e,))
    # plan upgrade shape — the spec prints the upgrade record exactly
    st, data, _ = post_plan(0, 3, "k-p1-plan")
    check(st == 201, "plan: want 201, got %d %r" % (st, data))
    check({"deployment_id": "d1", "ecosystem": "heron", "package": "libz",
           "version": "2.0"} in data["plan"]["upgrades"],
          "plan upgrade: want the spec's record exactly, got %r" % (data,))


def test_ac7b_unknown_release_ecosystem_scoped():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-7b-1", ecosystem=PLAIN)
    # a plain libz release does not count as a wren libz release
    st, _, _ = scan("d1", 0, [{"ecosystem": WREN, "package": "libz", "version": "1.0.0"}],
                    key="k-7b-2")
    check(st == 409, "wren libz 1.0.0 not released (plain): want 409, got %d" % st)
    # and a wren release is not valid for the plain package: only wren exists
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-7b-3", ecosystem=WREN)
    st, _, _ = scan("d1", 0, [{"ecosystem": PLAIN, "package": "libz", "version": "1.0.0"}],
                    key="k-7b-4")
    check(st == 409, "plain libz 1.0.0 not released (wren): want 409, got %d" % st)


def test_ac6_packages_sorted_by_ecosystem_then_package():
    reset_ok()
    for eco in (PLAIN, WREN, HERON, CRANE):
        post_release("b", "1.0.0" if eco == PLAIN else ("1.0.0" if eco == CRANE else "1.0.0"),
                     0, "k-6-%s-b" % eco, ecosystem=eco)
    post_release("a", "1.0.0", 0, "k-6-a", ecosystem=PLAIN)
    st, data, _ = scan("d1", 0, [
        {"ecosystem": CRANE, "package": "b", "version": "1.0.0"},
        {"ecosystem": PLAIN, "package": "a", "version": "1.0.0"},
        {"ecosystem": WREN, "package": "b", "version": "1.0.0"},
    ], key="k-6-scan")
    check(st == 200, "scan: %d %r" % (st, data))
    st, data, _ = req("GET", "/deployments/d1", token=OPS)
    check(st == 200, "get deployment: %d" % st)
    got = [(p["ecosystem"], p["package"]) for p in data["deployment"]["packages"]]
    check(got == [(CRANE, "b"), (PLAIN, "a"), (WREN, "b")],
          "want crane/b, plain/a, wren/b: %r" % (got,))


def test_ac7_exposures_ecosystem_filter():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-7-1", ecosystem=PLAIN)
    post_advisory(ecosystem=PLAIN, ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                  key="k-7-2")
    post_release("libz", "1.0.0", 0, "k-7-3", ecosystem=WREN)
    post_advisory(adv_id="A2", pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], key="k-7-4")
    scan("d1", 0, [{"ecosystem": PLAIN, "package": "libz", "version": "1.0.0"}], key="k-7-5")
    scan("d2", 0, [{"ecosystem": WREN, "package": "libz", "version": "1.0.0"}], key="k-7-6")
    st, data, _ = req("GET", "/exposures?ecosystem=wren", token=OPS)
    check(st == 200, "wren filter: %d %r" % (st, data))
    check([e["advisory_id"] for e in data["exposures"]] == ["A2"],
          "wren filter contents: %r" % (data,))
    st, data, _ = req("GET", "/exposures?ecosystem=plain", token=OPS)
    check(st == 200 and [e["advisory_id"] for e in data["exposures"]] == ["A1"],
          "plain filter: %r" % (data,))
    st, _, _ = req("GET", "/exposures?ecosystem=bogus", token=OPS)
    check(st == 422, "bogus filter: want 422, got %d" % st)
    st, data, _ = req("GET", "/exposures?ecosystem=crane", token=OPS)
    check(st == 200 and data["exposures"] == [], "crane: empty: %r" % (data,))


# ---------- tests: version texts (AC8, AC9..AC15) ----------

def test_ac8_version_texts():
    reset_ok()
    # per-ecosystem text acceptance
    for eco, ver in [(PLAIN, "1.2.3"), (WREN, "1.4.0-rc.2"), (HERON, "2.0rc1"),
                     (CRANE, "2:0.9~rc1-1")]:
        st, _, _ = post_release("libz", ver, 0, "k-8-ok-" + eco, ecosystem=eco)
        check(st == 201, "valid %s version %s: want 201, got %d" % (eco, ver, st))
    # version text too long (> 64 chars)
    st, _, _ = post_release("libz", "1.0.0" + "0" * 62, 0, "k-8-long", ecosystem=PLAIN)
    check(st == 422, "long version: want 422, got %d" % st)
    # version text of the wrong shape → 422 per ecosystem
    for eco, ver in [(WREN, "1.4.0-"), (WREN, "1.4.0+"), (HERON, "2.0.post"),
                     (CRANE, "1.2-"), (CRANE, "x1.2"), (PLAIN, "1.2.3.4")]:
        st, _, _ = post_release("libz", ver, 0, "k-8-bad-" + eco + ver, ecosystem=eco)
        check(st == 422, "invalid %s version %r: want 422, got %d" % (eco, ver, st))
    # wrong-ecosystem version text: wren text on a plain package (default plain) -> 422
    st, _, _ = post_release("libz", "1.4.0-rc.2", 0, "k-8-wren-on-plain", ecosystem=PLAIN)
    check(st == 422, "wren text on a plain package: want 422, got %d" % st)
    # ranges are in the advisory's ecosystem: wren range on a heron advisory → 422
    st, _, _ = post_advisory(adv_id="A-w", ecosystem=HERON,
                              ranges=[{"introduced": "1.4.0-rc.2", "fixed": "1.4.0"}],
                              key="k-8-range-1")
    check(st == 422, "wren range on heron advisory: want 422, got %d" % st)


def test_ac9_same_version_semantics():
    reset_ok()
    # wren: build metadata ignored — same version written differently
    st, _, _ = post_release("libz", "1.4.0", 0, "k-9-1", ecosystem=WREN)
    check(st == 201, "first: %d" % st)
    st, _, _ = post_release("libz", "1.4.0+exp.7", 0, "k-9-2", ecosystem=WREN)
    check(st == 409, "wren 1.4.0+exp.7 == 1.4.0: want 409, got %d" % st)
    # wren: pre-release ordering is irrelevant to the same-version rule
    st, _, _ = post_release("libz", "1.4.0-rc.2", 0, "k-9-3", ecosystem=WREN)
    check(st == 201, "rc first: %d" % st)
    # heron: "2.0" vs "2.0.0" — same version
    st, _, _ = post_release("libz", "2.0", 0, "k-9-h-1", ecosystem=HERON)
    check(st == 201, "heron 2.0: %d" % st)
    st, _, _ = post_release("libz", "2.0.0", 0, "k-9-h-2", ecosystem=HERON)
    check(st == 409, "heron 2.0.0 == 2.0: want 409, got %d" % st)
    # crane: "1.2-3" vs "1.2-03" — same version (revision runs as numbers)
    st, _, _ = post_release("libz", "1.2-3", 0, "k-9-c-1", ecosystem=CRANE)
    check(st == 201, "crane 1.2-3: %d" % st)
    st, _, _ = post_release("libz", "1.2-03", 0, "k-9-c-2", ecosystem=CRANE)
    check(st == 409, "crane 1.2-03 == 1.2-3: want 409, got %d" % st)


def test_ac10_records_keep_versions_as_written():
    reset_ok()
    # release as released
    st, data, _ = post_release("libz", "2.0.0", 0, "k-10-1", ecosystem=HERON)
    check(st == 201 and data["release"]["version"] == "2.0.0",
          "release keeps as written: %d %r" % (st, data))
    # ranges as published
    st, data, _ = post_advisory(ecosystem=HERON,
                                 ranges=[{"introduced": "2.0", "fixed": "2.1.0"}],
                                 key="k-10-2")
    check(st == 201, "advisory: %d" % st)
    check(data["advisory"]["ranges"] == [{"introduced": "2.0", "fixed": "2.1.0"}],
          "ranges as published: %r" % (data,))
    # deployment packages as the scan wrote them
    st, data, _ = scan("d1", 0, [{"ecosystem": HERON, "package": "libz", "version": "2.0.0"}],
                       key="k-10-3")
    check(st == 200, "scan: %d" % st)
    check(data["deployment"]["packages"] == [{"ecosystem": HERON, "package": "libz",
                                              "version": "2.0.0"}],
          "packages as written: %r" % (data,))
    # exposure version as the scan wrote it
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures: %d" % st)
    check(data["exposures"] and data["exposures"][0]["version"] == "2.0.0",
          "exposure version as written: %r" % (data,))


def test_ac11_number_definition():
    reset_ok()
    # leading zero in a plain component: 422
    st, _, _ = post_release("libz", "1.02.3", 0, "k-11-1", ecosystem=PLAIN)
    check(st == 422, "plain leading zero: want 422, got %d" % st)
    # heron: epoch leading zero is an invalid number
    st, _, _ = post_release("libz", "01!0.3", 0, "k-11-2", ecosystem=HERON)
    check(st == 422, "heron leading-zero epoch: want 422, got %d" % st)
    # plain: 10-digit component is not at most 9 digits
    st, _, _ = post_release("libz", "1234567890.0.0", 0, "k-11-3", ecosystem=PLAIN)
    check(st == 422, "plain 10-digit component: want 422, got %d" % st)
    # wren: MAJOR must be a number, not 0-padded or too long
    st, _, _ = post_release("libz", "1.4.0-rc.1", 0, "k-11-4", ecosystem=WREN)
    check(st == 201, "wren rc: %d" % st)


def test_ac12_plain_versions():
    for ver, ok in [("1.0.0", True), ("1.10.0", True), ("0.0.0", True),
                    ("1.2", False), ("1.2.3.4", False), ("v1.2.3", False),
                    ("1.02.3", False), ("01.2.3", False), ("001.2.3", False),
                    ("1.2.0-rc1", False), ("-1.2.3", False), ("", False),
                    ("1.2.x", False)]:
        reset_ok()
        st, _, _ = post_release("libz", ver, 0, "k-12-" + str(ver)[:9] or "k-12-empty", ecosystem=PLAIN)
        if ok:
            check(st == 201, "plain version %s: want 201, got %d" % (ver, st))
        else:
            check(st == 422, "invalid plain version %r: want 422, got %d" % (ver, st))
    # "1.10.0" is newer than "1.9.0": releasing both, then a plan upgrades d1 to 1.10.0
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-12-r1")
    post_release("libz", "1.9.0", 0, "k-12-r2")
    post_release("libz", "1.10.0", 0, "k-12-r3")
    post_advisory(ranges=[{"introduced": "1.0.0", "fixed": "1.10.0"}], key="k-12-adv")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-12-scan")
    st, data, _ = post_plan(0, 5, "k-12-plan")
    check(st == 201, "plan: %d" % st)
    upg = {u["version"] for u in data["plan"]["upgrades"]}
    check("1.10.0" in upg, "upgraded to 1.10.0 (newer than 1.9.0): %r" % (upg,))


def test_ac13_wren_versions():
    for ver, ok in [("1.4.0", True), ("1.4.0-rc.2", True), ("1.4.0+exp.7", True),
                    ("1.4.0-rc.2+exp.7", True), ("0.0.0", True), ("1.4.0-rc", True),
                    ("1.4.0--rc", True),  # identifier with dash is valid
                    ("1.4.0-", False), ("1.4.0+", False), ("1.4.0-rc.2+", False),
                    ("1.4.0-rc..2", False), ("1.4.0-rc.2-", True)]:
        reset_ok()
        st, _, _ = post_release("libz", ver, 0, "k-13-" + str(ver)[:12] or "k-13-empty", ecosystem=WREN)
        if ok:
            check(st == 201, "wren version %r: want 201, got %d" % (ver, st))
        else:
            check(st == 422, "invalid wren version %r: want 422, got %d" % (ver, st))
    # pre-release ordering: "1.4.0" sorts after "1.4.0-rc.2" (no pre-release newer)
    reset_ok()
    post_release("libz", "1.4.0-rc.2", 0, "k-13-r2", ecosystem=WREN)
    post_release("libz", "1.4.0", 0, "k-13-r3", ecosystem=WREN)
    post_advisory(pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.4.0-rc.1", "fixed": "1.4.0"}], key="k-13-adv")
    scan("d1", 0, [{"ecosystem": WREN, "package": "libz", "version": "1.4.0-rc.2"}],
         key="k-13-scan")
    st, data, _ = post_plan(0, 5, "k-13-plan")
    check(st == 201, "plan: %d" % st)
    upg = {u["version"] for u in data["plan"]["upgrades"]}
    check("1.4.0" in upg, "upgraded to 1.4.0 (newer than 1.4.0-rc.2): %r" % (upg,))


def test_ac14_heron_versions():
    for ver, ok in [("2.0", True), ("1.4.2", True), ("1!0.3", True), ("2.0rc1", True),
                    ("2.0.post3", True), ("3.1.dev0", True),
                    ("2.0.a1", False), ("2.0.post", False), ("2.0.rc1", False),
                    ("1!", False), ("2.0ab", False), ("2.0.post1.post2", False)]:
        reset_ok()
        st, _, _ = post_release("libz", ver, 0, "k-14-" + str(ver)[:12] or "k-14-empty", ecosystem=HERON)
        if ok:
            check(st == 201, "heron version %r: want 201, got %d" % (ver, st))
        else:
            check(st == 422, "heron version %r: want 422, got %d" % (ver, st))
    # epoch ordering: the plan upgrades past an epoch boundary
    reset_ok()
    post_release("libz", "1.4.2", 0, "k-14-r1", ecosystem=HERON)
    post_release("libz", "2.0.post1", 0, "k-14-r2", ecosystem=HERON)
    post_advisory(pkg="libz", ecosystem=HERON,
                    ranges=[{"introduced": "1.4.2", "fixed": "2.0.post1"}], key="k-14-adv")
    scan("d1", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.4.2"}],
         key="k-14-scan")
    st, data, _ = post_plan(0, 5, "k-14-plan")
    check(st == 201, "plan: %d" % st)
    upg = {u["version"] for u in data["plan"]["upgrades"]}
    check("2.0.post1" in upg, "upgraded to 2.0.post1 (closes range): %r" % (upg,))


def test_ac15_crane_versions():
    for ver, ok in [("1.2", True), ("1.2-3", True), ("2:0.9~rc1-1", True),
                    ("1.10+dfsg.1", True), ("2:1.2", True),
                    ("1.2-", False), ("x1.2", False), ("1.2-3-1", False),
                    ("2:1.2-", False), ("2:1.2-rev-1", False)]:
        reset_ok()
        st, _, _ = post_release("libz", ver, 0, "k-15-" + str(ver)[:12] or "k-15-empty", ecosystem=CRANE)
        if ok:
            check(st == 201, "crane version %r: want 201, got %d" % (ver, st))
        else:
            check(st == 422, "invalid crane version %r: want 422, got %d" % (ver, st))


# ---------- tests: plans slots (AC16, AC17) ----------

def slot_fixture_heron(day=0, slots=5):
    """d1, d2 both run heron libz 1.9; advisory fixed at 2.0; releases to 2.0 and 2.1."""
    reset_ok()
    post_release("libz", "1.9", 0, "k-16-r1", ecosystem=HERON)
    post_release("libz", "2.0", 0, "k-16-r2", ecosystem=HERON)
    post_release("libz", "2.1", 0, "k-16-r3", ecosystem=HERON)
    post_advisory(pkg="libz", ecosystem=HERON,
                    ranges=[{"introduced": "1.9", "fixed": "2.0"}],
                    key="k-16-adv")
    scan("d1", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.9"}],
         key="k-16-scan-1")
    scan("d2", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.9"}],
         key="k-16-scan-2")


def test_ac16_shared_slots():
    slot_fixture_heron()
    # slots=1: one shared slot covers both deployments' upgrade to 2.0
    st, data, _ = post_plan(0, 1, "k-16-plan-1")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    versions = {(u["deployment_id"], u["version"]) for u in upg}
    check(("d1", "2.0") in versions and ("d2", "2.0") in versions,
          "shared slot: both deployments upgraded to 2.0: %r" % (versions,))
    # slots=2: same story with d4 in between — d1+d2 share, d2 to 2.1 would be second


def test_ac16_plain_own_slots():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-16-p-r1")
    post_release("libz", "1.2.0", 0, "k-16-p-r2")
    post_advisory(ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], key="k-16-p-adv")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-16-p-scan-1")
    scan("d2", 0, [{"package": "libz", "version": "1.0.0"}], key="k-16-p-scan-2")
    st, data, _ = post_plan(0, 1, "k-16-p-plan-1")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    check(len(upg) == 1, "plain upgrades take own slots: %r" % (upg,))
    check(upg[0]["deployment_id"] == "d1", "first exposure's deployment: %r" % (upg,))
    # slots=2: d1 and d2 both upgraded (plain → own slot each)
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-16-p-r3")
    post_release("libz", "1.2.0", 0, "k-16-p-r4")
    post_advisory(ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], key="k-16-p-adv-2")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-16-p-scan-3")
    scan("d2", 0, [{"package": "libz", "version": "1.0.0"}], key="k-16-p-scan-4")
    st, data, _ = post_plan(0, 2, "k-16-p-plan-2")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    check(len(upg) == 2, "slots=2: both upgraded: %r" % (upg,))


def test_ac16_plan_slots_example():
    """The spec's §Plans example, exactly: heron libz 2.0 on d1, d2, d3 one slot;
    heron libz 2.1 on d4 a second; crane libz 2.0 a third."""

    def build(suffix):
        reset_with(deployments_n(4))
        for pkg, ver, eco in [("libz", "1.9", HERON), ("libz", "2.0", HERON),
                              ("libz", "2.1", HERON), ("libz", "1.0", CRANE),
                              ("libz", "2.0", CRANE)]:
            st, _, _ = req("POST", "/releases",
                           {"ecosystem": eco, "package": pkg, "version": ver, "day": 0},
                           token=FEED, key="k-p1-s-%s-%s-%s" % (suffix, eco, ver))
            check(st == 201, "release %s %s %s: %d" % (eco, pkg, ver, st))
        # A1 covers heron 1.9 → 2.0 (heavy); A2 covers heron 2.0 → 2.1; A3 covers crane 1.0 → 2.0
        for adv, rng, sev in [("A1", {"introduced": "1.9", "fixed": "2.0"}, 95),
                              ("A2", {"introduced": "2.0", "fixed": "2.1"}, 90)]:
            st, _, _ = req("POST", "/advisories",
                           {"advisory_id": adv, "ecosystem": "heron", "package": "libz",
                            "ranges": [rng], "severity": sev, "likelihood": 120, "day": 0},
                           token=FEED, key="k-p1-s-%s-%s" % (suffix, adv))
            check(st == 201, "advisory %s: %d" % (adv, st))
        st, _, _ = req("POST", "/advisories",
                       {"advisory_id": "A3", "ecosystem": "crane", "package": "libz",
                        "ranges": [{"introduced": "1.0", "fixed": "2.0"}],
                        "severity": 50, "likelihood": 120, "day": 0},
                       token=FEED, key="k-p1-s-%s-A3" % suffix)
        check(st == 201, "advisory A3: %d" % st)
        st, _, _ = scan("d1", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.9"},
                                  {"ecosystem": CRANE, "package": "libz", "version": "1.0"}],
                        key="k-p1-s-%s-scan-1" % suffix)
        check(st == 200, "scan d1: %d" % st)
        st, _, _ = scan("d2", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.9"}],
                        key="k-p1-s-%s-scan-2" % suffix)
        check(st == 200, "scan d2: %d" % st)
        st, _, _ = scan("d3", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.9"}],
                        key="k-p1-s-%s-scan-3" % suffix)
        check(st == 200, "scan d3: %d" % st)
        st, _, _ = scan("d4", 0, [{"ecosystem": HERON, "package": "libz", "version": "2.0"}],
                        key="k-p1-s-%s-scan-4" % suffix)
        check(st == 200, "scan d4: %d" % st)

    one = {("d1", "heron", "libz", "2.0"), ("d2", "heron", "libz", "2.0"),
            ("d3", "heron", "libz", "2.0")}
    two = one | {("d4", "heron", "libz", "2.1")}
    three = two | {("d1", "crane", "libz", "2.0")}
    for slots, expected in ((1, one), (2, two), (3, three)):
        build("s%d" % slots)
        st, data, _ = post_plan(0, slots, "k-p1-s-%d-plan" % slots)
        check(st == 201, "plan slots=%d: %d %r" % (slots, st, data))
        check(data["plan"].get("day") == 0 and data["plan"].get("slots") == slots,
              "plan day/slots: %r" % (data,))
        upg = {(u["deployment_id"], u["ecosystem"], u["package"], u["version"])
               for u in data["plan"]["upgrades"]}
        check(upg == expected,
              "slots=%d: want %s, got %r" % (slots, expected, upg))
        for u in data["plan"]["upgrades"]:
            check(set(u) == {"deployment_id", "ecosystem", "package", "version"},
                  "upgrade record: want the spec's shape exactly, got %r" % (u,))


def test_ac17_slots_not_upgrades():
    slot_fixture_heron()
    # slots=0: no slots → no upgrades at all
    st, data, _ = post_plan(0, 0, "k-17-plan-1")
    check(st == 201, "plan: %d %r" % (st, data))
    check(data["plan"]["upgrades"] == [], "no slots: %r" % (data,))


# ---------- tests: yanks (AC18, AC19, AC20, AC21) ----------

def test_ac18_yank_example():
    reset_ok()
    post_release("libz", "2.0", 0, "k-18-1", ecosystem=HERON)
    st, data, raw = post_yank(HERON, "libz", "2.0.0", 9, "k-18-k")
    check(st == 200, "yank: want 200, got %d %r" % (st, data))
    check(data == {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}},
          "yank body: want the release as it was released, got %r" % (data,))


def test_ac19_yank_errors():
    reset_ok()
    st, _, _ = post_yank(HERON, "libz", "9.9.9", 0, "k-19-1")
    check(st == 409, "unreleased: want 409, got %d" % st)
    post_release("libz", "2.0", 0, "k-19-2", ecosystem=HERON)
    st, data, _ = post_yank(HERON, "libz", "2.0", 9, "k-19-3")
    check(st == 200, "yank: %d" % st)
    st, _, _ = post_yank(HERON, "libz", "2.0", 9, "k-19-4")
    check(st == 409, "already yanked: want 409, got %d" % st)


def test_ac20_yank_idempotency():
    reset_ok()
    post_release("libz", "2.0", 0, "k-20-1", ecosystem=HERON)
    st, _, _ = req("POST", "/yanks",
                  {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9},
                  token=FEED)
    check(st == 422, "missing idempotency key: want 422, got %d" % st)
    st, _, _ = post_yank(HERON, "libz", "2.0", 9, "k-20-2")
    check(st == 200, "yank: %d" % st)
    st, _, _ = post_yank(HERON, "libz", "2.0", 9, "k-20-2")
    check(st == 200, "replay: %d" % st)


def test_ac21_yanked_excluded_from_plans():
    reset_ok()
    post_release("libz", "1.9", 0, "k-21-r1", ecosystem=HERON)
    post_release("libz", "2.0", 0, "k-21-r2", ecosystem=HERON)
    post_release("libz", "2.1", 0, "k-21-r3", ecosystem=HERON)
    post_advisory(pkg="libz", ecosystem=HERON,
                    ranges=[{"introduced": "1.9", "fixed": "2.0"}], key="k-21-adv")
    scan("d1", 0, [{"ecosystem": HERON, "package": "libz", "version": "1.9"}],
         key="k-21-scan-1")
    st, _, _ = post_yank(HERON, "libz", "2.0", 0, "k-21-yank")
    check(st == 200, "yank: %d" % st)
    st, data, _ = post_plan(0, 5, "k-21-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    check(len(upg) == 1 and upg[0]["version"] == "2.1",
          "yanked 2.0 excluded: %r" % (upg,))
    # a scan may still report a yanked release
    st, data, _ = scan("d1", 0, [{"ecosystem": HERON, "package": "libz", "version": "2.0"}],
                       key="k-21-scan-2")
    check(st == 200, "scan of yanked release: %d" % st)
    check(data["deployment"]["packages"][0]["version"] == "2.0",
          "scan keeps yanked release: %r" % (data,))


# ---------- tests: freezes (AC22, AC23, AC24, AC25) ----------

def test_ac22_freeze_example():
    reset_ok()
    st, data, _ = post_freeze("d1", 12, 15, 10, "k-22-1")
    check(st == 201, "freeze: want 201, got %d %r" % (st, data))
    check(data == {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}},
          "freeze body: %r" % (data,))


def test_ac23_freeze_validation():
    reset_ok()
    st, _, _ = post_freeze("d1", 5, 15, 10, "k-23-1")
    check(st == 422, "from < day: want 422, got %d" % st)
    st, _, _ = post_freeze("d1", 12, 11, 10, "k-23-2")
    check(st == 422, "until < from: want 422, got %d" % st)


def test_ac24_freeze_auth():
    reset_ok()
    st, _, _ = post_freeze("no-such-deployment", 2, 3, 1, "k-24-1")
    check(st == 404, "unknown deployment: want 404, got %d" % st)
    st, _, _ = post_freeze("d2", 2, 3, 1, "k-24-2", token=TEAM1)
    check(st == 404, "other team's deployment: want 404, got %d" % st)
    # missing Idempotency-Key → 422 (as in §12)
    st, _, _ = req("POST", "/freezes",
                  {"deployment_id": "d1", "from": 2, "until": 3, "day": 1},
                  token=OPS)
    check(st == 422, "missing idempotency key: want 422, got %d" % st)
    st, _, _ = post_freeze("d1", 2, 3, 1, "k-24-3")
    check(st == 201, "first freeze: %d" % st)
    st, _, _ = post_freeze("d1", 2, 3, 1, "k-24-3")
    check(st == 201, "replay: want the first response again, got %d" % st)


def test_ac25_frozen_excluded_from_plans():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-25-r1")
    post_release("libz", "1.2.0", 0, "k-25-r2")
    post_advisory(ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], key="k-25-adv")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-25-scan-1")
    scan("d2", 0, [{"package": "libz", "version": "1.0.0"}], key="k-25-scan-2")
    st, _, _ = post_freeze("d1", 0, 0, 0, "k-25-freeze")
    check(st == 201, "freeze d1 on day 0: %d" % st)
    st, data, _ = post_plan(0, 5, "k-25-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    check(all(u["deployment_id"] != "d1" for u in upg),
          "frozen deployment excluded: %r" % (upg,))
    check(any(u["deployment_id"] == "d2" for u in upg), "d2 still upgraded: %r" % (upg,))


# ---------- tests: state transfer (AC26) ----------

def test_ac26_stage1_import():
    """Export a document from the stage-1 service (run from a temp copy) and import it."""
    import shutil
    import tempfile
    import socket
    result_repo = "/Users/yuweisun/dark-factory/hack/band-work/result"
    stage1 = os.path.join(result_repo, "stage-1")
    if not os.path.exists(os.path.join(stage1, "app.py")):
        raise AssertionError("stage-1 service not found at " + stage1)
    # port the stage-1 service into a temp dir, run it, export
    tmp = tempfile.mkdtemp(prefix="stage1-export.")
    shutil.copytree(stage1, os.path.join(tmp, "app"), dirs_exist_ok=True)
    for junk in ("state.json",):
        p = os.path.join(tmp, "app", junk)
        if os.path.exists(p):
            os.remove(p)
    find = os.path.join(tmp, "app", "__pycache__")
    if os.path.isdir(find):
        shutil.rmtree(find)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = dict(os.environ)
    env["PORT"] = str(port)
    log = open(os.path.join(tmp, "stage1.log"), "wb")
    proc = subprocess.Popen(["python3", "app.py"], cwd=os.path.join(tmp, "app"),
                            env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    try:
        def s1_req(method, path, body=None, token=None, key=None):
            conn = HTTPConnection("127.0.0.1", port, timeout=8)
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
            try:
                parsed = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else None
            except Exception:
                parsed = None
            return resp.status, parsed
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                st, _ = s1_req("GET", "/health")
                if st == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)
        else:
            raise AssertionError("stage-1 service did not come up")
        # a small stage-1 document: a release, an advisory, a scan
        STAGE1_FIXTURE = {
            "teams": [{"team_id": "t1", "token": "team1-token"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                             "windows": [0, 3]}],
            "feed_token": "feed-token", "scanner_token": "scanner-token",
            "ops_token": "ops-token",
        }
        st, _ = s1_req("POST", "/_test/reset", STAGE1_FIXTURE)
        check(st == 204, "stage-1 reset: %d" % st)
        st, _ = s1_req("POST", "/releases",
                        {"package": "libz", "version": "1.0.0", "day": 0},
                        token="feed-token", key="k-26-1")
        check(st == 201, "stage-1 release: %d" % st)
        st, _ = s1_req("POST", "/advisories",
                        {"advisory_id": "A1", "package": "libz",
                         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                         "severity": 95, "likelihood": 120, "day": 0},
                        token="feed-token", key="k-26-2")
        check(st == 201, "stage-1 advisory: %d" % st)
        st, _ = s1_req("POST", "/deployments/d1/scans",
                        {"day": 0, "packages": [{"package": "libz", "version": "1.0.0"}]},
                        token="scanner-token", key="k-26-3")
        check(st == 200, "stage-1 scan: %d" % st)
        st, export = s1_req("GET", "/_test/export")
        check(st == 200, "stage-1 export: %d" % st)
        check(isinstance(export, dict), "stage-1 export is not an object")
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "stage-1 document import: want 204, got %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures after import: %d" % st)
    check(len(data["exposures"]) == 1,
          "after import: 1 exposure, got %r" % (data,))
    e = data["exposures"][0]
    check(e["ecosystem"] == PLAIN and e["package"] == "libz" and e["version"] == "1.0.0",
          "imported exposure normalized to plain: %r" % (e,))
    st, data, _ = req("GET", "/deployments/d1", token=OPS)
    check(st == 200, "deployment after import: %d" % st)
    check(data["deployment"]["packages"] == [{"ecosystem": PLAIN, "package": "libz",
                                              "version": "1.0.0"}],
          "imported deployment packages normalized: %r" % (data,))


def test_ac26_stage2_export_import():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-26-2a", ecosystem=WREN)
    post_advisory(pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}], key="k-26-2b")
    scan("d1", 0, [{"ecosystem": WREN, "package": "libz", "version": "1.0.0"}], key="k-26-2c")
    st, export, _ = req("GET", "/_test/export")
    check(st == 200, "export: %d" % st)
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "stage-2 import: want 204, got %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures after import: %d" % st)
    check(len(data["exposures"]) == 1
          and data["exposures"][0]["ecosystem"] == WREN,
          "imported exposure keeps its ecosystem: %r" % (data,))


# ---------- tests: dashboard (AC27..AC30) ----------

def test_ac27_dashboard_loads():
    reset_ok()
    st, data, text = req("GET", "/dashboard")
    check(st == 200, "GET /dashboard: want 200, got %d" % st)
    check(isinstance(text, str) and len(text) > 0, "dashboard body empty: %r" % (text,))
    for testid in ("dashboard-token", "dashboard-open", "dashboard-refresh",
                   "exposures-ecosystem", "exposures"):
        check(testid in text, "missing data-testid %s: %r..." % (testid, text[:200]))
    # select with five options: empty string + the four ecosystems
    m = re.search(r"<select[^>]*data-testid=[\"']exposures-ecosystem[\"'][^>]*>(.*?)</select>", text, re.S)
    check(m is not None, "exposures-ecosystem select not found")
    opts = re.findall(r"<option[^>]*value=[\"']([^\"']*)[\"']", m.group(1))
    check(sorted(opts) == sorted(["", PLAIN, WREN, HERON, CRANE]),
          "five options with empty string and four ecosystems: %r" % (opts,))
    # no fleet part before dashboard-open
    check("data-testid=\"summary-" not in text, "summary-* visible before open: %r..." % (text,))
    check("data-testid=\"exposure-" not in text, "exposure-* visible before open: %r..." % (text,))
    # loads nothing from any other host
    for pat in ('src="http', "src='http", 'href="http', "href='http", "url(http",
                "@import", "@font-face"):
        check(pat not in text, "page loads from another host (%s): %r" % (pat, text[:300]))


# ---------- tests: starting policy (AC31) ----------

def test_ac31_starting_policy():
    reset_ok()
    post_release("libz", "1.4.0-rc.1", 0, "k-31-r1", ecosystem=WREN)
    post_release("libz", "1.4.0", 0, "k-31-r2", ecosystem=WREN)
    post_release("libz", "1.5.0", 0, "k-31-r3", ecosystem=WREN)
    post_advisory(pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.4.0-rc.1", "fixed": "1.4.0"}],
                    key="k-31-adv")
    scan("d1", 0, [{"ecosystem": WREN, "package": "libz", "version": "1.4.0-rc.1"}],
         key="k-31-scan")
    st, data, _ = post_plan(0, 5, "k-31-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    check(len(upg) == 1, "one upgrade: %r" % (upg,))
    # oldest closing version that is not yanked, named as it was released
    check(upg[0]["version"] == "1.4.0", "oldest closing: %r" % (upg,))
    check(upg[0]["ecosystem"] == WREN and upg[0]["package"] == "libz",
          "upgrade names the release: %r" % (upg,))
    check(upg[0]["deployment_id"] == "d1", "d1 upgraded: %r" % (upg,))



# ---------- helpers: stage 3 ----------

def post_release_requires(pkg, ver, day, requires, key, ecosystem=PLAIN, token=FEED):
    body = {"package": pkg, "version": ver, "day": day}
    if ecosystem is not None:
        body["ecosystem"] = ecosystem
    if requires is not None:
        body["requires"] = requires
    return req("POST", "/releases", body, token=token, key=key)


def post_change(d_id, day, criticality=None, windows=None, key="k-change-1", token=OPS):
    body = {"day": day}
    if criticality is not None:
        body["criticality"] = criticality
    if windows is not None:
        body["windows"] = windows
    return req("POST", "/deployments/%s/changes" % d_id, body, token=token, key=key)


def import_deps():
    sys.path.insert(0, APP_DIR)
    from parts import deps
    return deps


def test_ac6_deps_helpers():
    """Unit check of the shared requires machinery (PLAN.md deps.py interface)."""
    deps = import_deps()
    # validate_requires: valid lists, 0..10 items, each with exactly package and range
    norm, err = deps.validate_requires(
        [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
        PLAIN, "app")
    check(err is None, "valid requires: %s" % (err,))
    check(norm == [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
          "valid requires kept as published: %r" % (norm,))
    norm, err = deps.validate_requires([], PLAIN, "app")
    check(err is None and norm == [], "empty requires: %r %s" % (norm, err))
    ten = [{"package": "p%d" % i, "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}
            for i in range(10)]
    norm, err = deps.validate_requires(ten, PLAIN, "app")
    check(err is None and len(norm) == 10, "10 requirements accepted: %r %s" % (norm, err))
    eleven = ten + [{"package": "q", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]
    norm, err = deps.validate_requires(eleven, PLAIN, "app")
    check(err is not None, "11 requirements rejected")
    # own package / duplicate / bad package name rejected
    for bad in [{"package": "app", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}},
                {"package": "LibZ", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}},
                {"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"},
                 "extra": True},
                {"package": "libz"},
                {"range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]:
        norm, err = deps.validate_requires([bad], PLAIN, "app")
        check(err is not None, "bad shape %r rejected" % (bad,))
    norm, err = deps.validate_requires(
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}},
          {"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}], PLAIN, "app")
    check(err is not None, "duplicate name rejected")
    # range: introduced older than fixed; bounds in the release's ecosystem
    norm, err = deps.validate_requires(
        [{"package": "libz", "range": {"introduced": "2.0.0", "fixed": "1.0.0"}}], PLAIN, "app")
    check(err is not None, "introduced newer than fixed rejected")
    norm, err = deps.validate_requires(
        [{"package": "libz", "range": {"introduced": "1.4.0-rc.2", "fixed": "1.4.0"}}], PLAIN, "app")
    check(err is not None, "wren range in a plain release rejected")
    # non-list raw
    norm, err = deps.validate_requires({"package": "libz"}, PLAIN, "app")
    check(err is not None, "non-list raw rejected")


def test_ac2_requires_up_to_ten():
    reset_ok()
    st, data, _ = post_release_requires(
        "app", "2.1.0", 0,
        [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
        "k-2-1", ecosystem=WREN)
    check(st == 201, "wren release with requires: %d %r" % (st, data))
    check(data["release"]["requires"] == [{"package": "libz",
                                           "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
          "requires shown as published: %r" % (data,))
    # exactly 10 accepted
    ten = [{"package": "p%d" % i, "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}
            for i in range(10)]
    st, data, _ = post_release_requires("app", "3.0.0", 0, ten, "k-2-2", ecosystem=PLAIN)
    check(st == 201, "10 requirements accepted: %d %r" % (st, data))
    check(len(data["release"]["requires"]) == 10, "all 10 stored: %r" % (data,))
    # 11 rejected
    eleven = ten + [{"package": "zz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]
    st, _, _ = post_release_requires("app", "4.0.0", 0, eleven, "k-2-3", ecosystem=PLAIN)
    check(st == 422, "11 requirements rejected: %d" % st)
    # a requirement with the release's own package is not accepted
    st, _, _ = post_release_requires(
        "app", "2.0.0", 0,
        [{"package": "app", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-2-4", ecosystem=PLAIN)
    check(st == 422, "own package requirement rejected: %d" % st)


def test_ac3_ranges_in_ecosystem_order():
    reset_ok()
    # wren range bounds accepted on a wren release (ranges are in the ecosystem's order)
    st, data, _ = post_release_requires(
        "app", "2.1.0", 0,
        [{"package": "libz", "range": {"introduced": "1.4.0-rc.2", "fixed": "1.4.0"}}],
        "k-3-1", ecosystem=WREN)
    check(st == 201, "wren range: %d %r" % (st, data))
    # wren range inverted in the ecosystem's order: 1.4.0 is NOT older than 1.4.0-rc.2
    st, _, _ = post_release_requires(
        "app", "2.2.0", 0,
        [{"package": "libz", "range": {"introduced": "1.4.0", "fixed": "1.4.0-rc.2"}}],
        "k-3-2", ecosystem=WREN)
    check(st == 422, "inverted wren range: %d" % st)
    # plain range on a wren release → 422 (bounds must be versions of the release's ecosystem)
    st, _, _ = post_release_requires(
        "app", "2.3.0", 0,
        [{"package": "libz", "range": {"introduced": "1.2", "fixed": "2.0"}}],
        "k-3-3", ecosystem=WREN)
    check(st == 422, "heron-shaped range on wren release: %d" % st)
    # wren range on a plain release → 422
    st, _, _ = post_release_requires(
        "app", "2.4.0", 0,
        [{"package": "libz", "range": {"introduced": "1.4.0-rc.2", "fixed": "1.4.0"}}],
        "k-3-4", ecosystem=PLAIN)
    check(st == 422, "wren range on plain release: %d" % st)
    # nulls allowed (§3): a range with null introduced, fixed 2.0.0
    st, data, _ = post_release_requires(
        "app", "2.5.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "2.0.0"}}],
        "k-3-5", ecosystem=PLAIN)
    check(st == 201, "null introduced: %d %r" % (st, data))
    check(data["release"]["requires"][0]["range"] == {"introduced": None, "fixed": "2.0.0"},
          "null introduced stored: %r" % (data,))


def test_ac4_own_and_duplicate_names():
    reset_ok()
    # named package need not have a release yet
    st, data, _ = post_release_requires(
        "app", "1.0.0", 0,
        [{"package": "no-release-yet", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-4-1", ecosystem=PLAIN)
    check(st == 201, "unreleased named package: %d %r" % (st, data))
    # own package rejected, at most once per release
    st, _, _ = post_release_requires(
        "app", "1.1.0", 0,
        [{"package": "app", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-4-2", ecosystem=PLAIN)
    check(st == 422, "own package rejected: %d" % st)
    st, _, _ = post_release_requires(
        "app", "1.2.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}},
          {"package": "libz", "range": {"introduced": "1.1.0", "fixed": "2.0.0"}}],
        "k-4-3", ecosystem=PLAIN)
    check(st == 422, "duplicate name rejected: %d" % st)
    # invalid package name rejected
    st, _, _ = post_release_requires(
        "app", "1.3.0", 0,
        [{"package": "LibZ", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-4-4", ecosystem=PLAIN)
    check(st == 422, "invalid package name rejected: %d" % st)


def test_ac5_release_record_always_shows_requires():
    reset_ok()
    st, data, _ = post_release("libz", "1.0.0", 0, "k-5-1")
    check(st == 201, "release without requires: %d %r" % (st, data))
    check(data["release"]["requires"] == [],
          "record shows requires [] when none: %r" % (data,))
    st, data2, _ = post_release_requires(
        "app", "2.1.0", 0,
        [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
        "k-5-2", ecosystem=WREN)
    check(st == 201, "release with requires: %d %r" % (st, data2))
    check(data2["release"]["requires"] == [{"package": "libz",
                                              "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
          "record shows requires: %r" % (data2,))
    # the record is shown again on replay, identically
    st, data3, _ = post_release_requires(
        "app", "2.1.0", 0,
        [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}],
        "k-5-2", ecosystem=WREN)
    check(st == 201 and data3 == data2, "replay identical: %d %r" % (st, data3))


def test_ac7_top_level_definition():
    reset_ok()
    post_release_requires("app", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-7-1", ecosystem=WREN)
    post_release_requires("worker", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-7-2", ecosystem=WREN)
    post_release("libz", "1.4.0", 0, "k-7-3", ecosystem=WREN)
    post_advisory(adv_id="A1", pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.4.0", "fixed": "1.5.0"}],
                    key="k-7-4")
    scan("d1", 0, [{"ecosystem": WREN, "package": "app", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "worker", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "libz", "version": "1.4.0"}],
         key="k-7-5")
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures: %d %r" % (st, data))
    check(len(data["exposures"]) == 1, "one exposure: %r" % (data,))
    e = data["exposures"][0]
    check(e["via"] == ["app", "worker"],
          "via: top-level packages reaching libz=['app','worker']: %r" % (e,))
    # libz alone is top-level: the exposure's via is the package itself
    scan("d1", 0, [{"ecosystem": WREN, "package": "libz", "version": "1.4.0"}],
         key="k-7-6")
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(e["via"] is not None, "exposure present: %r" % (e,))
    e2 = data["exposures"][0]
    check(e2["via"] == ["libz"], "libz top-level: via == ['libz']: %r" % (e2,))


def test_ac8_via_on_every_exposure():
    reset_ok()
    post_release_requires("app", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-8-1", ecosystem=PLAIN)
    post_release("app2", "1.0.0", 0, "k-8-2", ecosystem=PLAIN)
    post_release("libz", "1.4.0", 0, "k-8-3", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": "1.4.0", "fixed": "1.5.0"}],
                    key="k-8-4")
    scan("d1", 0, [{"package": "app", "version": "1.0.0"},
                   {"package": "app2", "version": "1.0.0"},
                   {"package": "libz", "version": "1.4.0"}], key="k-8-5")
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures: %d %r" % (st, data))
    check(len(data["exposures"]) == 1, "one exposure: %r" % (data,))
    e = data["exposures"][0]
    check(e.get("via") == ["app"], "via == ['app'] (app2 does not reach libz): %r" % (e,))
    check(set(e) >= {"deployment_id", "advisory_id", "ecosystem", "package", "version",
                     "via", "opened_day", "fix_by", "exploited", "overdue"},
          "exposure carries via: %r" % (e,))


def test_ac9_via_order_no_repeats_and_empty():
    reset_ok()
    post_release_requires("api", "1.0.0", 0,
        [{"package": "app", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-9-1", ecosystem=WREN)
    post_release_requires("app", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-9-2", ecosystem=WREN)
    post_release_requires("worker", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-9-3", ecosystem=WREN)
    post_release("libz", "1.4.0", 0, "k-9-4", ecosystem=WREN)
    post_advisory(adv_id="A1", pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.4.0", "fixed": "1.5.0"}],
                    key="k-9-5")
    scan("d1", 0, [{"ecosystem": WREN, "package": "api", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "app", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "worker", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "libz", "version": "1.4.0"}],
         key="k-9-6")
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(len(data["exposures"]) == 1, "one exposure: %r" % (data,))
    e = data["exposures"][0]
    check(e["via"] == ["api", "worker"],
          "via: sorted, no repeats — app/libz are not top-level, api reaches libz transitively: %r" % (e,))
    # a cycle among top-level candidates → no top-level package reaches the package → via == []
    reset_ok()
    post_release_requires("api", "1.0.0", 0,
        [{"package": "worker", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-9-7", ecosystem=WREN)
    post_release_requires("worker", "1.0.0", 0,
        [{"package": "api", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-9-8", ecosystem=WREN)
    post_advisory(adv_id="A1", pkg="api", ecosystem=WREN,
                    ranges=[{"introduced": "1.0.0", "fixed": "2.0.0"}], sev=95,
                    key="k-9-9")
    scan("d1", 0, [{"ecosystem": WREN, "package": "api", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "worker", "version": "1.0.0"}],
         key="k-9-10")
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(len(data["exposures"]) == 1, "one exposure: %r" % (data,))
    e = data["exposures"][0]
    check(e["via"] == [], "cyclic requires: via == [] and nothing is top-level: %r" % (e,))


def test_ac13_as_of_accepted():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-13-1")
    post_advisory()
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-13-2")
    st, data, _ = req("GET", "/exposures?as_of=0", token=OPS)
    check(st == 200, "as_of=0 on exposures: %d %r" % (st, data))
    st, data, _ = req("GET", "/summary?as_of=0", token=OPS)
    check(st == 200, "as_of=0 on summary: %d %r" % (st, data))
    st, data, _ = req("GET", "/deployments/d1?as_of=0", token=OPS)
    check(st == 200, "as_of=0 on deployment: %d %r" % (st, data))


def test_ac14_as_of_rejections():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-14-1")
    post_advisory()
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-14-2")
    post_change("d1", 8, criticality=5, key="k-14-3")
    for bad in ["abc", "1.5", "-1", ""]:
        st, _, _ = req("GET", "/exposures?as_of=" + bad, token=OPS)
        check(st == 422, "as_of=%r rejected: %d" % (bad, st))
    st, _, _ = req("GET", "/exposures?as_of=9", token=OPS)
    check(st == 422, "as_of beyond the highest accepted day rejected: %d" % st)
    st, _, _ = req("GET", "/exposures?as_of=8", token=OPS)
    check(st == 200, "as_of=8 (highest accepted): %d" % st)
    # limit is checked before as_of (an invalid limit is the error)
    st, _, _ = req("GET", "/exposures?limit=0&as_of=8", token=OPS)
    check(st == 422, "invalid limit -> 422: %d" % st)
    # same for after: an invalid after is the error here (limit ok)
    st, _, _ = req("GET", "/exposures?after=bogus&as_of=8", token=OPS)
    check(st == 422, "invalid after -> 422: %d" % st)
    st, _, _ = req("GET", "/summary?as_of=9", token=OPS)
    check(st == 422, "summary as_of out of range -> 422: %d" % st)
    st, _, _ = req("GET", "/deployments/d1?as_of=9", token=OPS)
    check(st == 422, "deployment as_of out of range -> 422: %d" % st)


def test_ac15_as_of_exposures_then():
    reset_ok()
    post_release_requires("app", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}],
        "k-15-1", ecosystem=WREN)
    post_release("worker", "1.0.0", 0, "k-15-2", ecosystem=WREN)
    post_release("libz", "1.4.0", 0, "k-15-3", ecosystem=WREN)
    post_release("libz", "1.5.0", 0, "k-15-4", ecosystem=WREN)
    post_advisory(adv_id="A1", pkg="libz", ecosystem=WREN,
                    ranges=[{"introduced": "1.4.0", "fixed": "1.5.0"}],
                    key="k-15-5")
    scan("d1", 0, [{"ecosystem": WREN, "package": "app", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "worker", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "libz", "version": "1.4.0"}],
         key="k-15-6")
    scan("d1", 2, [{"ecosystem": WREN, "package": "app", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "worker", "version": "1.0.0"},
                   {"ecosystem": WREN, "package": "libz", "version": "1.5.0"}],
         key="k-15-7")
    st, data, _ = req("GET", "/exposures?as_of=1", token=OPS)
    check(st == 200, "exposures as_of=1: %d %r" % (st, data))
    check(len(data["exposures"]) == 1, "exposure open at end of day 1: %r" % (data,))
    e = data["exposures"][0]
    check(e["version"] == "1.4.0", "version as of day 1: %r" % (e,))
    check(e["via"] == ["app"], "via as of day 1: %r" % (e,))
    st, data, _ = req("GET", "/exposures?as_of=0", token=OPS)
    check(len(data["exposures"]) == 1 and data["exposures"][0]["version"] == "1.4.0",
          "exposures as_of=0: %r" % (data,))
    st, data, _ = req("GET", "/exposures?as_of=2", token=OPS)
    check(len(data["exposures"]) == 0, "exposure closed at end of day 2: %r" % (data,))
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(len(data["exposures"]) == 0, "no as_of: exposure closed: %r" % (data,))


def test_ac16_as_of_exploited_overdue():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-16-1")
    st, _, _ = req("POST", "/advisories",
                    {"advisory_id": "A1", "package": "libz",
                     "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                     "severity": 95, "likelihood": 120, "day": 0},
                    token=FEED, key="k-16-2")
    check(st == 201, "advisory: %d" % st)
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-16-4")
    st, _, _ = req("POST", "/advisories/A1/exploited", {"day": 5}, token=FEED, key="k-16-6")
    check(st == 200, "exploited day 5: %d" % st)
    post_change("d1", 8, criticality=5, key="k-16-5")
    st, data, _ = req("GET", "/exposures?as_of=3", token=OPS)
    check(len(data["exposures"]) == 1, "exposure open at day 3: %r" % (data,))
    e = data["exposures"][0]
    check(e["exploited"] is False, "not exploited before day 5: %r" % (e,))
    check(e["overdue"] is False, "not overdue (3 <= fix_by 7): %r" % (e,))
    st, data, _ = req("GET", "/exposures?as_of=5", token=OPS)
    e = data["exposures"][0]
    check(e["exploited"] is True, "exploited at day 5: %r" % (e,))
    check(e["overdue"] is False, "not overdue (5 <= fix_by 7): %r" % (e,))
    st, data, _ = req("GET", "/exposures?as_of=8", token=OPS)
    e = data["exposures"][0]
    check(e["exploited"] is True and e["overdue"] is True,
          "overdue at day 8: %r" % (e,))


def test_ac17_summary_as_of():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-17-1")
    st, _, _ = req("POST", "/advisories",
                    {"advisory_id": "A1", "package": "libz",
                     "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                     "severity": 95, "likelihood": 120, "day": 0},
                    token=FEED, key="k-17-2")
    check(st == 201, "advisory: %d" % st)
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-17-4")
    st, _, _ = req("POST", "/advisories/A1/exploited", {"day": 5}, token=FEED, key="k-17-3")
    check(st == 200, "exploited day 5: %d" % st)
    post_change("d1", 8, criticality=5, key="k-17-5")
    st, data, _ = req("GET", "/summary?as_of=0", token=OPS)
    check(st == 200, "summary as_of=0: %d %r" % (st, data))
    check(data["day"] == 0, "day == as_of: %r" % (data,))
    check(data["open_exposures"] == 1, "open at day 0: %r" % (data,))
    # criticality 3 on day 0; severity 95 → fix_by 7; not exploited yet; day 0 not overdue
    check(data["overdue"] == 0, "overdue at day 0: %r" % (data,))
    check(data["exploited_open"] == 0, "exploited_open at day 0: %r" % (data,))
    check(data["risk"] == 3 * 95, "risk at day 0: %r" % (data,))
    st, data, _ = req("GET", "/summary?as_of=4", token=OPS)
    check(data["day"] == 4, "day == as_of: %r" % (data,))
    check(data["exploited_open"] == 0, "not exploited yet at day 4: %r" % (data,))
    # criticality 5 on day 4? no: changed on day 8 — criticality on day 4 is 3
    check(data["risk"] == 3 * 95, "risk at day 4: %r" % (data,))
    st, data, _ = req("GET", "/summary?as_of=5", token=OPS)
    check(data["exploited_open"] == 1, "exploited_open at day 5: %r" % (data,))
    check(data["risk"] == 3 * 95 * 10, "risk at day 5: %r" % (data,))
    st, data, _ = req("GET", "/summary?as_of=8", token=OPS)
    check(data["day"] == 8, "day == as_of: %r" % (data,))
    check(data["open_exposures"] == 1, "open at day 8: %r" % (data,))
    check(data["overdue"] == 1, "overdue at day 8: %r" % (data,))
    # criticality 5 on day 8; exploited; overdue → 5 * 95 * 10 * 5
    check(data["risk"] == 5 * 95 * 10 * 5, "risk at day 8: %r" % (data,))


def test_ac18_exposures_other_params_with_as_of():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-18-1")
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                    key="k-18-2")
    post_advisory(adv_id="A2", pkg="libz",
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                    key="k-18-3")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-18-4")
    scan("d2", 0, [{"package": "libz", "version": "1.0.0"}], key="k-18-5")
    st, data, _ = req("GET", "/exposures?as_of=0", token=OPS)
    check(st == 200 and len(data["exposures"]) == 4, "4 exposures (2 deployments x 2 advisories): %r" % (data,))
    st, data, _ = req("GET", "/exposures?as_of=0&deployment_id=d2", token=OPS)
    check(len(data["exposures"]) == 2, "deployment filter with as_of: %r" % (data,))
    check(all(e["deployment_id"] == "d2" for e in data["exposures"]), "filtered by d2: %r" % (data,))
    st, data, _ = req("GET", "/exposures?as_of=0&limit=2", token=OPS)
    check(len(data["exposures"]) == 2, "limit with as_of: %r" % (data,))
    check(data.get("has_more") is True, "has_more with limit: %r" % (data,))
    st, data, _ = req("GET", "/exposures?as_of=0&limit=2&after=d1/A1", token=OPS)
    check(all(e["deployment_id"] != "d1" or e["advisory_id"] != "A1"
              for e in data["exposures"]), "after with as_of: %r" % (data,))
    st, data, _ = req("GET", "/exposures?as_of=0&ecosystem=plain", token=OPS)
    check(len(data["exposures"]) == 4, "ecosystem filter with as_of: %r" % (data,))
    st, data, _ = req("GET", "/exposures?as_of=0&ecosystem=wren", token=OPS)
    check(len(data["exposures"]) == 0, "wren filter with as_of: %r" % (data,))


def test_ac19_deployment_as_of():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-19-1")
    post_release("libz", "1.1.0", 0, "k-19-2")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"}], key="k-19-3")
    post_change("d1", 1, criticality=5, key="k-19-4")
    scan("d1", 2, [{"package": "libz", "version": "1.1.0"}], key="k-19-5")
    st, data, _ = req("GET", "/deployments/d1?as_of=0", token=OPS)
    check(st == 200, "as_of=0: %d %r" % (st, data))
    d = data["deployment"]
    check(d["criticality"] == 3, "criticality at day 0: %r" % (d,))
    check(d["windows"] == [0, 3], "windows at day 0: %r" % (d,))
    check(d["packages"] == [{"ecosystem": PLAIN, "package": "libz", "version": "1.0.0"}],
          "packages at day 0: %r" % (d,))
    check(d["last_scan_day"] == 0, "last_scan_day at day 0: %r" % (d,))
    st, data, _ = req("GET", "/deployments/d1?as_of=1", token=OPS)
    d = data["deployment"]
    check(d["criticality"] == 5, "criticality at day 1 (post-change): %r" % (d,))
    check(d["packages"][0]["version"] == "1.0.0", "packages at day 1 (latest scan <= 1): %r" % (d,))
    check(d["last_scan_day"] == 0, "last_scan_day at day 1: %r" % (d,))
    st, data, _ = req("GET", "/deployments/d1?as_of=2", token=OPS)
    d = data["deployment"]
    check(d["packages"][0]["version"] == "1.1.0", "packages at day 2: %r" % (d,))
    check(d["last_scan_day"] == 2, "last_scan_day at day 2: %r" % (d,))


def test_ac20_stage2_import():
    result_repo = "/Users/yuweisun/dark-factory/hack/band-work/result"
    stage2 = os.path.join(result_repo, "stage-2")
    if not os.path.exists(os.path.join(stage2, "app.py")):
        raise AssertionError("stage-2 service not found at " + stage2)
    import shutil, tempfile, socket
    tmp = tempfile.mkdtemp(prefix="stage2-export.")
    shutil.copytree(stage2, os.path.join(tmp, "app"), dirs_exist_ok=True)
    for junk in ("state.json",):
        p = os.path.join(tmp, "app", junk)
        if os.path.exists(p):
            os.remove(p)
    junk_dir = os.path.join(tmp, "app", "__pycache__")
    if os.path.isdir(junk_dir):
        shutil.rmtree(junk_dir)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = dict(os.environ)
    env["PORT"] = str(port)
    log = open(os.path.join(tmp, "stage2.log"), "wb")
    proc = subprocess.Popen(["python3", "app.py"], cwd=os.path.join(tmp, "app"),
                            env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    try:
        def s2_req(method, path, body=None, token=None, key=None):
            conn = HTTPConnection("127.0.0.1", port, timeout=8)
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
            try:
                parsed = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else None
            except Exception:
                parsed = None
            return resp.status, parsed
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                st, _ = s2_req("GET", "/health")
                if st == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)
        else:
            raise AssertionError("stage-2 service did not come up")
        STAGE2_FIXTURE = {
            "teams": [{"team_id": "t1", "token": "team1-token"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                             "windows": [0, 3]}],
            "feed_token": "feed-token", "scanner_token": "scanner-token",
            "ops_token": "ops-token",
        }
        st, _ = s2_req("POST", "/_test/reset", STAGE2_FIXTURE)
        check(st == 204, "stage-2 reset: %d" % st)
        st, release_resp = s2_req("POST", "/releases",
                                  {"ecosystem": "wren", "package": "libz",
                                   "version": "1.0.0", "day": 0},
                                  token="feed-token", key="k-20-1")
        check(st == 201, "stage-2 release: %d" % st)
        st, _ = s2_req("POST", "/advisories",
                        {"advisory_id": "A1", "ecosystem": "wren", "package": "libz",
                         "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                         "severity": 95, "likelihood": 120, "day": 0},
                        token="feed-token", key="k-20-2")
        check(st == 201, "stage-2 advisory: %d" % st)
        st, _ = s2_req("POST", "/deployments/d1/scans",
                        {"day": 0, "packages": [{"ecosystem": "wren", "package": "libz",
                                                  "version": "1.0.0"}]},
                        token="scanner-token", key="k-20-3")
        check(st == 200, "stage-2 scan: %d" % st)
        st, _ = s2_req("POST", "/deployments/d1/changes",
                        {"day": 3, "criticality": 4}, token="ops-token", key="k-20-4")
        check(st == 200, "stage-2 change: %d" % st)
        st, export = s2_req("GET", "/_test/export")
        check(st == 200, "stage-2 export: %d" % st)
        check(isinstance(export, dict), "export is not an object")
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "stage-2 document import: want 204, got %d" % st)
    st, data, _ = req("GET", "/exposures", token=OPS)
    check(st == 200, "exposures after import: %d %r" % (st, data))
    check(len(data["exposures"]) == 1 and data["exposures"][0]["ecosystem"] == WREN,
          "imported exposure keeps its ecosystem: %r" % (data,))
    st, data, _ = req("GET", "/deployments/d1", token=OPS)
    check(st == 200, "deployment after import: %d %r" % (st, data))
    check(data["deployment"]["packages"] == [{"ecosystem": WREN, "package": "libz",
                                              "version": "1.0.0"}],
          "imported deployment keeps its ecosystems: %r" % (data,))
    check(data["deployment"]["criticality"] == 4, "imported criticality as of day 3: %r" % (data,))


def test_ac21_import_repeats_completed_responses():
    result_repo = "/Users/yuweisun/dark-factory/hack/band-work/result"
    stage2 = os.path.join(result_repo, "stage-2")
    if not os.path.exists(os.path.join(stage2, "app.py")):
        raise AssertionError("stage-2 service not found at " + stage2)
    import shutil, tempfile, socket
    tmp = tempfile.mkdtemp(prefix="stage2-export.")
    shutil.copytree(stage2, os.path.join(tmp, "app"), dirs_exist_ok=True)
    for junk in ("state.json",):
        p = os.path.join(tmp, "app", junk)
        if os.path.exists(p):
            os.remove(p)
    junk_dir = os.path.join(tmp, "app", "__pycache__")
    if os.path.isdir(junk_dir):
        shutil.rmtree(junk_dir)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = dict(os.environ)
    env["PORT"] = str(port)
    log = open(os.path.join(tmp, "stage2.log"), "wb")
    proc = subprocess.Popen(["python3", "app.py"], cwd=os.path.join(tmp, "app"),
                            env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    try:
        def s2_req(method, path, body=None, token=None, key=None):
            conn = HTTPConnection("127.0.0.1", port, timeout=8)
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
            try:
                parsed = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else None
            except Exception:
                parsed = None
            return resp.status, parsed, raw.decode("utf-8", "replace")
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                st, _, _ = s2_req("GET", "/health")
                if st == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)
        else:
            raise AssertionError("stage-2 service did not come up")
        STAGE2_FIXTURE = {
            "teams": [{"team_id": "t1", "token": "team1-token"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                             "windows": [0, 3]}],
            "feed_token": "feed-token", "scanner_token": "scanner-token",
            "ops_token": "ops-token",
        }
        st, _, _ = s2_req("POST", "/_test/reset", STAGE2_FIXTURE)
        check(st == 204, "stage-2 reset: %d" % st)
        body = {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}
        st, resp, raw = s2_req("POST", "/releases", body, token="feed-token", key="k-21-1")
        check(st == 201, "stage-2 release: %d" % st)
        st, _, _ = s2_req("POST", "/_test/reset", STAGE2_FIXTURE)
        check(st == 204, "stage-2 reset 2: %d" % st)
        st, _, _ = s2_req("POST", "/releases", body, token="feed-token", key="k-21-1")
        check(st == 201, "stage-2 replay: %d" % st)
        st, export, _ = s2_req("GET", "/_test/export")
        check(st == 200, "stage-2 export: %d" % st)
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "stage-2 document import: want 204, got %d" % st)
    # the response completed before the export is repeated exactly as it was
    body = {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0}
    st2, data2, raw2 = req("POST", "/releases", body, token=FEED, key="k-21-1")
    check(st2 == 201, "replay after import: %d" % st2)
    check(data2 == resp and raw2 == raw,
          "replay identical to the pre-export response: %r vs %r" % (data2, resp))


def test_ac22_as_of_floor_after_import():
    result_repo = "/Users/yuweisun/dark-factory/hack/band-work/result"
    stage2 = os.path.join(result_repo, "stage-2")
    if not os.path.exists(os.path.join(stage2, "app.py")):
        raise AssertionError("stage-2 service not found at " + stage2)
    import shutil, tempfile, socket
    tmp = tempfile.mkdtemp(prefix="stage2-export.")
    shutil.copytree(stage2, os.path.join(tmp, "app"), dirs_exist_ok=True)
    for junk in ("state.json",):
        p = os.path.join(tmp, "app", junk)
        if os.path.exists(p):
            os.remove(p)
    junk_dir = os.path.join(tmp, "app", "__pycache__")
    if os.path.isdir(junk_dir):
        shutil.rmtree(junk_dir)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = dict(os.environ)
    env["PORT"] = str(port)
    log = open(os.path.join(tmp, "stage2.log"), "wb")
    proc = subprocess.Popen(["python3", "app.py"], cwd=os.path.join(tmp, "app"),
                            env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    try:
        def s2_req(method, path, body=None, token=None, key=None):
            conn = HTTPConnection("127.0.0.1", port, timeout=8)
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
            try:
                parsed = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else None
            except Exception:
                parsed = None
            return resp.status, parsed
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                st, _ = s2_req("GET", "/health")
                if st == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)
        else:
            raise AssertionError("stage-2 service did not come up")
        STAGE2_FIXTURE = {
            "teams": [{"team_id": "t1", "token": "team1-token"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                             "windows": [0, 3]}],
            "feed_token": "feed-token", "scanner_token": "scanner-token",
            "ops_token": "ops-token",
        }
        st, _ = s2_req("POST", "/_test/reset", STAGE2_FIXTURE)
        check(st == 204, "stage-2 reset: %d" % st)
        st, _ = s2_req("POST", "/releases",
                        {"ecosystem": "wren", "package": "libz", "version": "1.0.0", "day": 0},
                        token="feed-token", key="k-22-1")
        check(st == 201, "stage-2 release: %d" % st)
        st, _ = s2_req("POST", "/deployments/d1/changes",
                        {"day": 3, "criticality": 4}, token="ops-token", key="k-22-2")
        check(st == 200, "stage-2 change: %d" % st)
        st, export = s2_req("GET", "/_test/export")
        check(st == 200, "stage-2 export: %d" % st)
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    reset_ok()
    st, _, _ = req("POST", "/_test/import", export)
    check(st == 204, "stage-2 document import: want 204, got %d" % st)
    st, _, _ = req("GET", "/exposures?as_of=2", token=OPS)
    check(st == 422, "as_of earlier than the import floor rejected: %d" % st)
    st, _, _ = req("GET", "/exposures?as_of=3", token=OPS)
    check(st == 200, "as_of at the floor accepted: %d" % st)
    st, _, _ = req("GET", "/summary?as_of=2", token=OPS)
    check(st == 422, "summary as_of below the floor rejected: %d" % st)
    st, _, _ = req("GET", "/deployments/d1?as_of=2", token=OPS)
    check(st == 422, "deployment as_of below the floor rejected: %d" % st)


def test_ac23_starting_policy():
    reset_ok()
    # oldest closing version that rule 3 allows (positive case: single upgrade)
    post_release("libz", "1.0.0", 0, "k-23-1")
    post_release("libz", "1.2.0", 0, "k-23-2")
    post_release("libz", "1.3.0", 0, "k-23-3")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "1.5.0"}}],
        "k-23-4", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                    key="k-23-5")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"}], key="k-23-6")
    st, data, _ = post_plan(0, 5, "k-23-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = data["plan"]["upgrades"]
    check(len(upg) == 1, "single upgrade: %r" % (upg,))
    check(upg[0]["package"] == "libz" and upg[0]["version"] == "1.2.0",
          "oldest closing version, rule 3 allows: %r" % (upg,))


def test_ac24_walk_and_fallback():
    """The spec's §Plans example, rule 3 gate + rule 4 + fewest-upgrade fallback set."""
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-24-1")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
        "k-24-2", ecosystem=PLAIN)
    post_release_requires("worker", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
        "k-24-3", ecosystem=PLAIN)
    post_release("libz", "1.1.0", 0, "k-24-4")
    post_release("libz", "2.0.0", 0, "k-24-5")
    post_release_requires("api", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}],
        "k-24-6", ecosystem=PLAIN)
    post_release_requires("worker", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": "2.0.0"}}],
        "k-24-7", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": None, "fixed": "1.1.0"}],
                    key="k-24-8")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"},
                   {"package": "worker", "version": "1.0.0"}], key="k-24-9")

    # no single version of libz is allowed by rule 3 (api 1.0.0 requires libz < 1.1.0),
    # so the plan must add the fallback set {libz 1.1.0, api 2.0.0, worker 2.0.0}
    st, data, _ = post_plan(0, 3, "k-24-plan-3")
    check(st == 201, "plan slots=3: %d %r" % (st, data))
    upg = {(u["deployment_id"], u["package"], u["version"]) for u in data["plan"]["upgrades"]}
    check(upg == {("d1", "libz", "1.1.0"), ("d1", "api", "2.0.0"), ("d1", "worker", "2.0.0")},
          "fallback set, fewest upgrades: %r" % (upg,))
    plan_upgrades = data["plan"]["upgrades"]
    check([(u["package"], u["version"]) for u in plan_upgrades]
          == [("libz", "1.1.0"), ("api", "2.0.0"), ("worker", "2.0.0")],
          "set order: exposure's package first, then package order: %r" % (plan_upgrades,))

    # with 2 slots no set of d1 closes the exposure; the exposure may stay open
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-24b-1")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
        "k-24b-2", ecosystem=PLAIN)
    post_release_requires("worker", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
        "k-24b-3", ecosystem=PLAIN)
    post_release("libz", "1.1.0", 0, "k-24b-4")
    post_release("libz", "2.0.0", 0, "k-24b-5")
    post_release_requires("api", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}],
        "k-24b-6", ecosystem=PLAIN)
    post_release_requires("worker", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": "2.0.0"}}],
        "k-24b-7", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": None, "fixed": "1.1.0"}],
                    key="k-24b-8")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"},
                   {"package": "worker", "version": "1.0.0"}], key="k-24b-9")
    st, data, _ = post_plan(0, 2, "k-24b-plan")
    check(st == 201, "plan slots=2: %d %r" % (st, data))
    check(data["plan"]["upgrades"] == [], "no set fits in 2 slots: %r" % (data,))


def test_ac10_rule3_carried_out_together():
    """Rule 3 with the carried-out plan: installing only libz breaks the clients."""
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-10-1")
    post_release("libz", "1.1.0", 0, "k-10-2")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
        "k-10-3", ecosystem=PLAIN)
    post_release_requires("api", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}],
        "k-10-4", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": None, "fixed": "1.1.0"}],
                    key="k-10-5")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"}], key="k-10-6")
    st, data, _ = post_plan(0, 2, "k-10-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = {(u["package"], u["version"]) for u in data["plan"]["upgrades"]}
    check(upg == {("libz", "1.1.0"), ("api", "2.0.0")},
          "rule 3: the set carried out together, not libz alone: %r" % (upg,))


def test_ac11_rule4_fewer_slots_only_when_no_set_closes():
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-11-1")
    post_release("libz", "1.1.0", 0, "k-11-2")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
        "k-11-3", ecosystem=PLAIN)
    post_release_requires("api", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}],
        "k-11-4", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": None, "fixed": "1.1.0"}],
                    key="k-11-5")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"}], key="k-11-6")
    # 1 slot: the only closing set needs 2 upgrades; rule 4 forbids fewer than
    # slots unless no set of one deployment could close an open exposure
    st, data, _ = post_plan(0, 1, "k-11-plan")
    check(st == 201, "plan slots=1: %d %r" % (st, data))
    check(data["plan"]["upgrades"] == [], "1 slot: nothing fits: %r" % (data,))


def test_ac12_same_time():
    """A deployment's upgrades on one day are carried out at the same time."""
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-12-1")
    post_release("libz", "1.1.0", 0, "k-12-2")
    post_release("libz", "1.2.0", 0, "k-12-3")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "1.2.0"}}],
        "k-12-4", ecosystem=PLAIN)
    post_release_requires("api", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": None}}],
        "k-12-5", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                    key="k-12-6")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"}], key="k-12-7")
    st, data, _ = post_plan(0, 2, "k-12-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = {(u["package"], u["version"]) for u in data["plan"]["upgrades"]}
    # carried out together: api 2.0.0 and libz 1.2.0 in one plan, not one upgrade
    # at a time (libz alone would break api's requirement; api alone would leave
    # the exposure open)
    check(upg == {("libz", "1.2.0"), ("api", "2.0.0")},
          "carried out together: %r" % (upg,))


def test_ac23b_walk_again():
    """When a walk adds an upgrade, the walk runs again (the second upgrade comes
    from a re-walk, not from the first)."""
    reset_ok()
    post_release("libz", "1.0.0", 0, "k-23b-1")
    post_release("libz", "1.2.0", 0, "k-23b-2")
    post_release_requires("api", "1.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.0.0", "fixed": "1.5.0"}}],
        "k-23b-3", ecosystem=PLAIN)
    post_release_requires("api", "2.0.0", 0,
        [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}],
        "k-23b-4", ecosystem=PLAIN)
    post_advisory(adv_id="A1", pkg="libz",
                    ranges=[{"introduced": "1.0.0", "fixed": "1.2.0"}],
                    key="k-23b-5")
    post_advisory(adv_id="A2", pkg="api",
                    ranges=[{"introduced": "1.0.0", "fixed": "2.0.0"}],
                    sev=60, key="k-23b-6")
    scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                   {"package": "api", "version": "1.0.0"}], key="k-23b-7")
    st, data, _ = post_plan(0, 2, "k-23b-plan")
    check(st == 201, "plan: %d %r" % (st, data))
    upg = {(u["package"], u["version"]) for u in data["plan"]["upgrades"]}
    check(upg == {("libz", "1.2.0"), ("api", "2.0.0")},
          "walk added libz, walked again, added api: %r" % (upg,))
    plan_upgrades = data["plan"]["upgrades"]
    check([u["package"] for u in plan_upgrades] == ["libz", "api"],
          "addition order, not re-sorted: %r" % (plan_upgrades,))


def test_ac24_spec_example_scenario():
    """P2 — the stage-3 spec's §Plans example, exactly as written:

    "For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. Both clients
    require `libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. The released
    `api 2.0.0` requires `libz` at `1.1.0` or newer. The released `worker 2.0.0` requires
    `libz` from `1.1.0` up to, but excluding, `2.0.0`. When the deployment has a window and
    three slots are available, moving both clients to `2.0.0` and `libz` to `1.1.0` together
    closes the exposure, so rule 4 requires a plan that takes fewer than three slots to close
    it. Moving to the also released `libz 2.0.0` would break the worker's requirement. With
    two slots no set fits, and the exposure may stay open."

    (a) with a window and 3 slots the plan takes both clients and libz together (exact
        upgrades, exact slot use, exposure closed by the set);
    (b) the also-released libz 2.0.0 is rejected — it would break the worker's requirement
        (libz from 1.1.0 up to, excluding, 2.0.0);
    (c) with 2 slots no set fits and the exposure stays open (empty plan, exposure unchanged).

    The fixture is the spec example verbatim: the fixture deployment d1 has windows [0, 3],
    so day 0 is within its window. The spec's wording is preserved in the docstring so a
    reviewer can diff against the spec; the assertions below are the ones PLAN.md's P2 row
    pins.
    """
    def build(prefix):
        reset_ok()
        post_release("libz", "1.0.0", 0, "%s-r-1" % prefix)
        post_release_requires("api", "1.0.0", 0,
            [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
            "%s-r-2" % prefix, ecosystem=PLAIN)
        post_release_requires("worker", "1.0.0", 0,
            [{"package": "libz", "range": {"introduced": None, "fixed": "1.1.0"}}],
            "%s-r-3" % prefix, ecosystem=PLAIN)
        post_release("libz", "1.1.0", 0, "%s-r-4" % prefix)
        post_release("libz", "2.0.0", 0, "%s-r-5" % prefix)
        post_release_requires("api", "2.0.0", 0,
            [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": None}}],
            "%s-r-6" % prefix, ecosystem=PLAIN)
        post_release_requires("worker", "2.0.0", 0,
            [{"package": "libz", "range": {"introduced": "1.1.0", "fixed": "2.0.0"}}],
            "%s-r-7" % prefix, ecosystem=PLAIN)
        post_advisory(adv_id="A1", pkg="libz",
            ranges=[{"introduced": None, "fixed": "1.1.0"}],
            key="%s-a-1" % prefix)
        scan("d1", 0, [{"package": "libz", "version": "1.0.0"},
                       {"package": "api", "version": "1.0.0"},
                       {"package": "worker", "version": "1.0.0"}],
            key="%s-s-1" % prefix)

    build("k-p2a")
    st, data, _ = post_plan(0, 3, "k-p2a-plan")
    check(st == 201, "plan slots=3: %d %r" % (st, data))
    upgrades = data["plan"]["upgrades"]
    got = [(u["deployment_id"], u["package"], u["version"]) for u in upgrades]
    want = [("d1", "libz", "1.1.0"), ("d1", "api", "2.0.0"), ("d1", "worker", "2.0.0")]
    check(got == want,
          "window + 3 slots: exact set (libz, then api and worker, package order): %r" % (got,))
    check(data["plan"]["slots"] == 3 and len(upgrades) == 3,
          "window + 3 slots: 3 plain upgrades = 3 slots exactly: %r" % (data,))
    for u in upgrades:
        check(set(u) == {"deployment_id", "ecosystem", "package", "version"},
              "upgrade record shape: %r" % (u,))
        check(u["ecosystem"] == "plain", "plain upgrade: %r" % (u,))

    # (b) the also-released libz 2.0.0 is rejected: the set above excludes it,
    # and the spec says why (worker 2.0.0 requires libz from 1.1.0 up to, excluding 2.0.0)
    check(all(not (u["package"] == "libz" and u["version"] == "2.0.0") for u in upgrades),
          "no libz 2.0.0 upgrade — it would break the worker's requirement: %r" % (got,))

    # (c) with 2 slots no set fits and the exposure stays open
    build("k-p2c")
    st, data2, _ = post_plan(0, 2, "k-p2c-plan")
    check(st == 201, "plan slots=2: %d %r" % (st, data2))
    check(data2["plan"]["upgrades"] == [],
          "2 slots: no set fits, empty plan: %r" % (data2,))
    st, data3, _ = req("GET", "/exposures?deployment_id=d1", token=OPS)
    check(st == 200, "exposures after the 2-slot plan: %d" % st)
    open_exps = [e for e in data3["exposures"] if e["deployment_id"] == "d1"]
    check(len(open_exps) == 1 and open_exps[0]["advisory_id"] == "A1"
          and open_exps[0]["package"] == "libz"
          and open_exps[0]["version"] == "1.0.0",
          "exposure unchanged (still open on libz 1.0.0): %r" % (open_exps,))


# ---------- main ----------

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
        # stage-1 ACs continue to apply (AC1)
        group("AC1", "health: 200", test_ac1_health)
        group("AC1", "reset: 204; invalid body -> 422", test_ac1_reset)
        group("AC1", "auth: 401/403/404", test_ac1_auth)
        group("AC1", "tokens: 200 shape, 404", test_ac1_tokens)
        group("AC1", "releases: 201, 409 re-release, replay", test_ac1_releases)
        group("AC1", "advisories: 201, range validation, 409, exploited", test_ac1_advisories)
        group("AC1", "scans: 200, dup -> 422, unknown_release -> 409", test_ac1_scans)
        group("AC1", "exposures: open, ecosystems, fields", test_ac1_exposures)
        group("AC1", "plans: 201, upgrade, already_planned 409", test_ac1_plans)
        group("AC1", "summary: 200, counts", test_ac1_summary)
        group("AC1", "Idempotency-Key: replay exact, reuse -> 409", test_ac1_idempotency)
        group("AC1", "stale_time: 409 with the code", test_ac1_stale)
        group("AC1", "validation: invalid plain versions, ecosystem", test_ac1_validation)
        group("AC1", "export/import: foreign doc -> 422", test_ac1_export_import)
        group("AC1", "concurrency: 50 requests, all answered", test_ac1_concurrency)
        group("AC1", "restart persistence: state survives a hard kill", test_ac1_persistence)

        # stage-2: ecosystems
        group("AC1", "ecosystem on releases (nested; plain+wren+heron libz distinct)", test_ac2_ecosystems_on_releases)
        group("AC1", "ecosystem on advisories (explicit + default plain)", test_ac2_ecosystems_on_advisories)
        group("AC1", "unknown ecosystem -> 422 (release, advisory, scan, yank)", test_ac3_unknown_ecosystem)
        group("AC1", "package = ecosystem and name (plain advisory blind to wren libz)", test_ac4_packages_in_ecosystem)
        group("AC1", "every package-naming record carries ecosystem", test_ac5_records_carry_ecosystem)
        group("AC1", "example: spec record shapes — release/advisory/deployment/exposure/plan upgrade", test_ac5_example_record_shapes)
        group("AC1", "packages sorted by ecosystem then package (strings)", test_ac6_packages_sorted_by_ecosystem_then_package)
        group("AC1", "GET /exposures?ecosystem= — filter, 422 on other values", test_ac7_exposures_ecosystem_filter)
        group("AC1", "unknown (ecosystem, package, version) scan -> 409", test_ac7b_unknown_release_ecosystem_scoped)

        # stage-2: versions
        group("AC1", "version texts: per-ecosystem, >64 rejected, ranges in advisory's ecosystem", test_ac8_version_texts)
        group("AC1", "same version, different text: wren build-meta, heron padding, crane revisions", test_ac9_same_version_semantics)
        group("AC1", "records keep versions as written (release, ranges, packages, exposure)", test_ac10_records_keep_versions_as_written)
        group("AC1", "number definition: leading zero, 10 digits", test_ac11_number_definition)
        group("AC1", "plain: MAJOR.MINOR.PATCH, component-wise order", test_ac12_plain_versions)
        group("AC1", "wren: text + comparison (no-prerelease newer)", test_ac13_wren_versions)
        group("AC1", "heron: text + comparison (epoch, suffix order)", test_ac14_heron_versions)
        group("AC1", "crane: text + order (epoch, upstream runs)", test_ac15_crane_versions)

        # stage-2: plans
        group("AC1", "shared slots for wren/heron/crane package+version", test_ac16_shared_slots)
        group("AC1", "example: heron 2.0 on d1,d2,d3 one slot; heron 2.1 on d4 second; crane 2.0 third", test_ac16_plan_slots_example)
        group("AC1", "plain upgrades take own slots", test_ac16_plain_own_slots)
        group("AC1", "slots counted not upgrades (slots=0 -> empty plan)", test_ac17_slots_not_upgrades)

        # stage-2: yanks
        group("AC1", "POST /yanks: 200, release named as it was released", test_ac18_yank_example)
        group("AC1", "yank: unknown_release -> 409, already_yanked -> 409", test_ac19_yank_errors)
        group("AC1", "yank: Idempotency-Key required, replay", test_ac20_yank_idempotency)
        group("AC1", "yanked release excluded from plans; scan may still report", test_ac21_yanked_excluded_from_plans)

        # stage-2: freezes
        group("AC1", "POST /freezes: 201, exact body", test_ac22_freeze_example)
        group("AC1", "freeze: from >= day, until >= from -> 422", test_ac23_freeze_validation)
        group("AC1", "freeze: 404 unknown/other team, Idempotency-Key, replay", test_ac24_freeze_auth)
        group("AC1", "frozen deployment excluded from plans", test_ac25_frozen_excluded_from_plans)

        # stage-2: state transfer
        group("AC1", "stage-1 document import (normalized to plain)", test_ac26_stage1_import)
        group("AC1", "stage-2 document import as-is", test_ac26_stage2_export_import)

        # stage-2: dashboard
        group("AC1", "GET /dashboard: 200, controls, no fleet before open, no external refs", test_ac27_dashboard_loads)

        # stage-2: starting policy
        group("AC1", "starting policy: per-ecosystem, oldest closing, released text", test_ac31_starting_policy)

        # stage-3: requires on releases
        group("AC6", "shared requires machinery: validate_requires (deps.py)", test_ac6_deps_helpers)
        group("AC2", "releases carry requires: up to 10, shape rules", test_ac2_requires_up_to_ten)
        group("AC3", "ranges in the ecosystem's order (wren pre-release order)", test_ac3_ranges_in_ecosystem_order)
        group("AC4", "own package and duplicate rejected; unreleased named package ok", test_ac4_own_and_duplicate_names)
        group("AC5", "release record always shows requires, [] when none", test_ac5_release_record_always_shows_requires)

        # stage-3: via / top-level packages
        group("AC7", "top-level: nothing requires the package; libz top-level alone", test_ac7_top_level_definition)
        group("AC8", "every exposure gains via; plain + wren", test_ac8_via_on_every_exposure)
        group("AC9", "via sorted, no repeats; empty when no top-level reaches it", test_ac9_via_order_no_repeats_and_empty)

        # stage-3: as_of on exposures and summary
        group("AC13", "GET /exposures, /summary, /deployments accept as_of (200)", test_ac13_as_of_accepted)
        group("AC14", "as_of: non-numeric, negative, out of range -> 422 (checked after limit/after)", test_ac14_as_of_rejections)
        group("AC15", "exposures open at the end of the day, version and via as then", test_ac15_as_of_exposures_then)
        group("AC16", "exploited and overdue as of that day", test_ac16_as_of_exploited_overdue)
        group("AC17", "summary: day = as_of; counts and risk from exposures open then", test_ac17_summary_as_of)
        group("AC18", "every other GET /exposures query parameter applies with as_of", test_ac18_exposures_other_params_with_as_of)
        group("AC19", "deployment as_of: criticality/windows as then, latest scan <= as_of", test_ac19_deployment_as_of)

        # stage-3: imports from a stage-2 document
        group("AC20", "stage-2 document import: ecosystems kept, quarter continues", test_ac20_stage2_import)
        group("AC21", "completed responses repeated exactly after import", test_ac21_import_repeats_completed_responses)
        group("AC22", "as_of floor = the imported document's highest day", test_ac22_as_of_floor_after_import)

        # stage-3: the starting policy / rules 3 and 4
        group("AC23", "starting policy: oldest closing version rule 3 allows (positive)", test_ac23_starting_policy)
        group("AC24", "starting policy: fallback set, fewest upgrades, walk again, stop", test_ac24_walk_and_fallback)
        group("AC10", "rule 3: carried out together (libz alone forbidden)", test_ac10_rule3_carried_out_together)
        group("AC11", "rule 4: fewer slots only when no set closes the exposure", test_ac11_rule4_fewer_slots_only_when_no_set_closes)
        group("AC12", "upgrades on one day carried out at the same time", test_ac12_same_time)
        group("AC24", "spec §Plans example: 3 slots (exact set), libz 2.0.0 rejected, 2 slots -> empty", test_ac24_spec_example_scenario)
        group("AC24", "walk again after each added upgrade", test_ac23b_walk_again)

        # Manual / not command-checkable
        print("MANUAL AC1 stage-1/stage-2 requirements: harness run (Verifier/Integrator)")
        print("MANUAL AC32 stage gate: the request's check command (Verifier/Integrator)")

        stop()
        print("ALL PASS" if not FAILURES else "SOME FAILED")
        sys.exit(0 if not FAILURES else 1)
    finally:
        stop()


if __name__ == "__main__":
    main()
