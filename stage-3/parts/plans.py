"""POST /plans — W5 (builder-a), §10 + §14 policy, stage-2 §Plans / §Yanked releases /
§Freezes / §A starting policy.

Ops asks for a patch plan for a day with maintenance time. The plan follows rules 3 and 4
of §1, counting slots:
- wren/heron/crane upgrades of one package to the same version take one slot together,
  on however many deployments; each plain upgrade takes a slot of its own;
- at most one upgrade per deployment and package;
- only deployments whose windows include the plan's day, and none frozen on the plan's day
  (whatever its windows);
- only released versions newer than the one the deployment runs, outside every range of
  the exposure's advisory, that are not yanked;
- the version the plan writes is the release as it was released (the released text).

Open exposures are grouped by (deployment, ecosystem, package), since one upgrade covers
all the exposures of a deployment for a package. The group takes the released version
that closes the most weight of its open exposures (ties go to the oldest such version);
groups are taken in saved-weight order (ties: lower deployment_id, then lower ecosystem,
then lower package). A group whose version would take the plan past `slots` slots is
passed over, and the walk goes on to the end of the list — so the plan is never fuller
than `slots` slots, and only takes fewer when nothing allowed by 3 would close an open
exposure.

§12 idempotency. One plan per day (409 already_planned).
"""
from urllib.parse import urlsplit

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

    path = urlsplit(self.path).path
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

        upgrades = _plan(state, day, slots)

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


def _frozen_on(state, deployment_id, day):
    """True when the deployment is frozen on the plan's day (§Freezes)."""
    for f in state.get("freezes", []):
        if f.get("deployment_id") == deployment_id:
            if f.get("from", 0) <= day <= f.get("until", 0):
                return True
    return False


def _yanked_keys(state, day):
    """Set of (ecosystem, package, version_key) yanked on or before the plan's day."""
    keys = set()
    for y in state.get("yanks", []):
        if y.get("day", 0) > day:
            continue  # the yank has not happened yet for this plan
        eco = y.get("ecosystem")
        pkg = y.get("package")
        if not isinstance(eco, str) or not isinstance(pkg, str):
            continue
        key = parse_version(y.get("version"), eco)
        if key is not None:
            keys.add((eco, pkg, key))
    return keys


def _adv_ranges(advisory):
    """Parsed ranges (introduced_key, fixed_key); None when any range is unparseable."""
    rngs = []
    for r in advisory.get("ranges", []):
        parsed = parse_range(r, advisory["ecosystem"])
        if parsed is None:
            return None
        rngs.append(parsed)
    return rngs


def _outside_every_range(v, ranges):
    """True when the version key `v` falls outside EVERY range (an upgrade closes an
    exposure only when the advisory's ranges do not contain it)."""
    for introduced, fixed in ranges:
        if introduced is None or v >= introduced:
            if fixed is None or v < fixed:
                return False  # inside this range
    return True


def _best_target(state, day, group, current_key, yanked_keys):
    """The released version (as text) that closes the most weight of the exposures in
    `group`; ties go to the oldest such version. Returns (saved, text, key); (0, None,
    None) when no released version closes any of them."""
    eco, pkg = group["eco"], group["pkg"]
    best_saved, best_text, best_key = 0, None, None
    for text, _day in state.get("releases", {}).get(eco, {}).get(pkg, {}).items():
        v = parse_version(text, eco)
        if v is None or v <= current_key:
            continue
        if (eco, pkg, v) in yanked_keys:
            continue
        saved = 0
        for exp, rngs in group["exposures"]:
            if _outside_every_range(v, rngs):
                saved += _weight(state, exp, day)
        if saved <= 0:
            continue
        if saved > best_saved or (saved == best_saved and (best_key is None or v < best_key)):
            best_saved, best_text, best_key = saved, text, v
    return best_saved, best_text, best_key


def _plan(state, day, slots):
    """The W5 policy. Returns the upgrade list (in walk order)."""
    yanked_keys = _yanked_keys(state, day)

    # ---- group each open exposure on a deployment whose windows include the plan's day
    # and which some released version newer than the one the deployment runs would close.
    # One upgrade covers all the exposures of a deployment for a package, so the group
    # — not the exposure — is the unit of planning.
    groups = {}  # (deployment_id, ecosystem, package) -> {"exposures": [...], current_key, eco, pkg, dep_id}
    for exp in state.get("exposures", []):
        if exp.get("closed_day") is not None:
            continue
        dep = state["deployments"].get(exp["deployment_id"])
        if dep is None:
            continue
        if _frozen_on(state, dep["deployment_id"], day):
            continue  # whatever its windows
        wins = _windows_on(dep, day)
        if not wins or (day % 7) not in wins:
            continue
        eco, pkg = exp["ecosystem"], exp["package"]
        runs = {(p["ecosystem"], p["package"]): p["version"] for p in dep.get("packages", [])}
        current_text = runs.get((eco, pkg))
        if current_text is None or current_text != exp["version"]:
            continue  # exposure not consistent with the latest scan
        adv = state["advisories"].get(exp["advisory_id"])
        if adv is None or adv.get("ecosystem") != eco:
            continue
        rngs = _adv_ranges(adv)
        if rngs is None:
            continue
        current_key = parse_version(current_text, eco)
        if current_key is None:
            continue
        key = (dep["deployment_id"], eco, pkg)
        group = groups.get(key)
        if group is None:
            group = {"exposures": [], "eco": eco, "pkg": pkg, "dep_id": dep["deployment_id"],
                     "current_key": current_key}
            groups[key] = group
        group["exposures"].append((exp, rngs))

    # ---- rank each group by the weight its upgrade would close, and take them in order:
    # a group's version is the released text that closes the most weight (ties to the
    # oldest such version). A group whose version would take the plan past `slots` slots
    # is passed over, and the walk goes on to the end of the list.
    ranked = []
    for group in groups.values():
        saved, text, _v = _best_target(state, day, group, group["current_key"], yanked_keys)
        if saved <= 0:
            continue
        ranked.append((saved, group["dep_id"], group["eco"], group["pkg"], text))
    ranked.sort(key=lambda x: (-x[0], x[1], x[2], x[3]))

    upgrades = []
    slot_keys = set()  # (ecosystem, package, version_key) already taken
    slots_used = 0
    for saved, dep_id, eco, pkg, text in ranked:
        v = parse_version(text, eco)
        if eco == "plain":
            cost = 1
        else:
            cost = 0 if (eco, pkg, v) in slot_keys else 1
        if slots_used + cost > slots:
            continue  # this version does not leave the plan within slots; next group
        upgrades.append({
            "deployment_id": dep_id,
            "ecosystem": eco,
            "package": pkg,
            "version": text,
        })
        slots_used += cost
        if eco != "plain":
            slot_keys.add((eco, pkg, v))

    return upgrades
