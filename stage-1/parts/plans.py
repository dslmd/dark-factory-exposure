"""POST /plans — W5 (builder-a), §10 (+ §14 starting policy), §12 idempotency.

Ops asks for a patch plan for a day with maintenance time. The plan makes at most
`slots` upgrades, at most one per deployment and package, only to a released version
newer than the one the deployment runs, only for deployments whose windows include the
plan's day, only for packages the deployment runs, and only to upgrades that close
some open exposure (rules 3 & 4 of §1). One plan per day (409 already_planned).
"""
from app import (route, parse_version, parse_range, is_package_name, is_id,
                 load_state, save_state, LOCK)


@route("POST", "/plans")
def post_plans(self, query=None):
    caller = self.caller()
    if caller is None:
        self.fail(401, "unauthenticated")
        return
    if caller["role"] != "ops":
        self.fail(403, "forbidden")
        return

    path = "/plans"
    data = self.body_json()
    if data is None:
        return

    with LOCK:
        error = _validate_plan(data)
        if error is not None:
            self.fail(422, "validation_failed", error)
            return

        day, slots = data["day"], data["slots"]

        key = self.idempotency_key()
        if key is None:
            return
        replay = self.replay_or_fresh(caller, key, path, data)
        if replay is not None:
            if replay == ("stop",):
                return
            replay_status, replay_payload = replay
            self.send_json(replay_status, replay_payload)
            return

        state = load_state()

        if not self.check_day(day):
            self.store_response(caller, key, path, data, 409,
                               {"error": {"code": "stale_time", "message": f"day {day} is below the highest accepted day {load_state()['highest_day']}"}})
            save_state()
            return

        if str(day) in state["plans"]:
            self.fail(409, "already_planned", f"a plan already exists for day {day}")
            self.store_response(caller, key, path, data, 409,
                               {"error": {"code": "already_planned", "message": f"a plan already exists for day {day}"}})
            save_state()
            return

        # ---- §14 starting policy: list candidate open exposures, rank by weight on this day
        candidates = _candidates(state, day)
        upgrades = []
        for exp in candidates:
            if len(upgrades) >= slots:
                break
            target = _upgrade_target(state, exp)
            if target is None:
                continue
            dep_id, pkg = exp["deployment_id"], exp["package"]
            if any(u["deployment_id"] == dep_id and u["package"] == pkg for u in upgrades):
                continue
            upgrades.append({"deployment_id": dep_id, "package": pkg, "version": target})

        plan = {"day": day, "slots": slots, "upgrades": upgrades}
        state["plans"][str(day)] = plan
        self.set_highest_day(day)
        payload = {"plan": plan}
        self.store_response(caller, key, path, data, 201, payload)
        save_state()
        self.send_json(201, payload)


def _validate_plan(data):
    """Exactly {"day": int >= 0, "slots": int 0..1000} (§10)."""
    if not isinstance(data, dict):
        return "body must be a JSON object"
    if set(data) != {"day", "slots"}:
        return "body must carry exactly day and slots"
    day, slots = data["day"], data["slots"]
    if isinstance(day, bool) or not isinstance(day, int) or day < 0:
        return "day must be an integer >= 0"
    if isinstance(slots, bool) or not isinstance(slots, int) or not (0 <= slots <= 1000):
        return "slots must be an integer from 0 to 1000"
    return None


def _criticality_on(dep, day):
    """The criticality the deployment has on `day` (§11), walking its change history."""
    crit = dep.get("base_criticality", dep.get("criticality", 3))
    for ch in sorted(dep.get("changes", []), key=lambda c: c.get("day", 0)):
        if ch.get("day", 0) > day:
            break
        if "criticality" in ch:
            crit = ch["criticality"]
    return crit


def _windows_on(dep, day):
    wins = list(dep.get("base_windows", dep.get("windows", [])))
    for ch in sorted(dep.get("changes", []), key=lambda c: c.get("day", 0)):
        if ch.get("day", 0) > day:
            break
        if "windows" in ch:
            wins = list(ch["windows"])
    return wins


def _weight(state, exp, day):
    dep = state["deployments"].get(exp["deployment_id"])
    adv = state["advisories"].get(exp["advisory_id"])
    if dep is None or adv is None:
        return 0
    crit = _criticality_on(dep, day)
    severity = adv.get("severity", 0)
    exploited_day = adv.get("exploited_day")
    weight = crit * severity
    if exploited_day is not None and exploited_day <= day:
        weight *= 10
    if day > exp["fix_by"]:
        weight *= 5
    return weight


def _candidates(state, day):
    """Open exposures on deployments whose windows include `day`, whose some released
    version newer than the deployment runs would close; ranked §14 (weight desc, then
    lower deployment_id, then lower advisory_id)."""
    candidates = []
    for exp in state.get("exposures", []):
        if exp.get("closed_day") is not None:
            continue
        dep = state["deployments"].get(exp["deployment_id"])
        if dep is None:
            continue
        if dep.get("packages") is None:
            continue
        wins = _windows_on(dep, day)
        if not wins or (day % 7) not in wins:
            continue
        target = _upgrade_target(state, exp)
        if target is None:
            continue
        candidates.append((_weight(state, exp, day), exp["deployment_id"], exp["advisory_id"], exp))
    candidates.sort(key=lambda w: (-w[0], w[1], w[2]))
    return [c[3] for c in candidates]


def _upgrade_target(state, exp):
    """The oldest (lowest) released version strictly newer than the deployment's current
    version that lies outside every range of the advisory; or None (§10/§14)."""
    dep = state["deployments"].get(exp["deployment_id"])
    adv = state["advisories"].get(exp["advisory_id"])
    if dep is None or adv is None:
        return None
    pkg, current_version = exp["package"], exp["version"]
    cur = parse_version(current_version)
    if cur is None:
        return None
    # confirm this package is one the deployment runs at that version
    runs = {p["package"]: p["version"] for p in dep.get("packages", [])}
    if runs.get(pkg) != current_version:
        return None
    ranges = []
    for r in adv.get("ranges", []):
        parsed = parse_range(r)
        if parsed is None:
            return None
        ranges.append(parsed)
    released = state.get("releases", {}).get(pkg, {})
    best = None
    for version_str in released:
        v = parse_version(version_str)
        if v is None or v <= cur:
            continue
        if any(_in_range(v, rng) for rng in ranges):
            continue
        if best is None or v < best:
            best = v
    if best is None:
        return None
    return _fmt_version(best)


def _in_range(v, rng):
    introduced, fixed = rng
    if introduced is not None and v < introduced:
        return False
    if fixed is not None and v >= fixed:
        return False
    return True


def _fmt_version(v):
    return "%d.%d.%d" % (v[0], v[1], v[2])
