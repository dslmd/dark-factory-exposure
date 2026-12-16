"""POST /plans — stage 3 (builder-a, W3), §10 + §14 policy with the stage-3 change,
stage-3 §Plans (rule 3 third sentence + rule 4 replacement) / §A starting policy.

Ops asks for a patch plan for a day with maintenance time. Rules 3 and 4 of §1 count
slots: upgrades of one wren, heron or crane package to the same version take one slot
together, on however many deployments; each plain upgrade takes a slot of its own.
At most one upgrade per deployment and package. Only deployments whose windows include
the plan's day, and none frozen on the plan's day (whatever their windows). Only
released versions newer than the one the deployment runs, outside every range of the
exposure's advisory, that are not yanked. A plan upgrades only deployments, packages
the deployment runs, and to a released version newer than the one it runs.

Stage-3 rule 3 gains its third sentence: after a deployment's upgrades in a plan are
carried out together, every requirement of an upgraded package holds, and so does
every requirement on an upgraded package (deps.requires_hold). Rule 4 is replaced: a
plan's upgrades take fewer than slots slots only when no set of upgrades of one
deployment, which rule 3 allows to be added to the plan together, would close an open
exposure.

Starting policy (stage-3 §A starting policy): the walk takes the oldest released,
non-yanked, version newer than the one the deployment runs that closes the exposure
and rule 3 allows; an exposure that no such version closes is passed over. When the
walk adds an upgrade, walk the list again; when a walk adds nothing, take the first
exposure on the list that a set of upgrades of its deployment — rule 3 allowed to be
added to the plan together (the whole plan, existing plus the set, applied together:
rule 3 satisfied and the plan within slots, every set member at most once per
deployment and package) — would close; add such a set with the fewest upgrades (ties:
the set whose upgrade of the exposure's package is the oldest version; order inside
the set: the exposure's package first, then the other packages in package order), then
walk again. Stop when there is none.

§12 idempotency. One plan per day (409 already_planned).
"""
import itertools
from urllib.parse import urlsplit

from app import (route, parse_version, parse_range, is_package_name, is_id,
                 load_state, save_state, LOCK)
from parts import deps

NON_PLAIN = ("wren", "heron", "crane")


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


def _candidate_versions(state, exp, yanked):
    """Released (text, key) pairs for (ecosystem, package) newer than the deployment's
    running version, not yanked, that close the exposure. Ascending by version."""
    eco, pkg = exp["ecosystem"], exp["package"]
    dep = state["deployments"].get(exp["deployment_id"])
    if dep is None:
        return [], None, None
    runs = {(p["ecosystem"], p["package"]): p["version"] for p in dep.get("packages", [])}
    current_text = runs.get((eco, pkg))
    if current_text is None or current_text != exp["version"]:
        return [], None, None
    adv = state["advisories"].get(exp["advisory_id"])
    if adv is None or adv.get("ecosystem") != eco:
        return [], None, None
    rngs = _adv_ranges(adv)
    if rngs is None:
        return [], None, None
    current_key = parse_version(current_text, eco)
    if current_key is None:
        return [], None, None
    out = []
    for text, _rec in state.get("releases", {}).get(eco, {}).get(pkg, {}).items():
        v = parse_version(text, eco)
        if v is None or v <= current_key:
            continue
        if (eco, pkg, v) in yanked:
            continue
        if _outside_every_range(v, rngs):
            out.append((v, text))
    out.sort(key=lambda x: x[0])
    return out, current_text, current_key


def _all_released_versions(state, eco, pkg, current_key, yanked):
    """Released (text, key) pairs of (eco, pkg) newer than `current_key`, not yanked.
    Ascending by version."""
    out = []
    for text, _rec in state.get("releases", {}).get(eco, {}).get(pkg, {}).items():
        v = parse_version(text, eco)
        if v is None or v <= current_key:
            continue
        if (eco, pkg, v) in yanked:
            continue
        out.append((v, text))
    out.sort(key=lambda x: x[0])
    return out


def _plan(state, day, slots):
    """The stage-3 policy. Returns the upgrade list (in addition order)."""
    yanked = _yanked_keys(state, day)

    upgrades = []
    slot_keys = set()   # (ecosystem, package, version_key) of shared upgrades already taken
    slots_used = 0

    # ---- exposure list: open, windows include the plan's day, not frozen, closable ----
    def build_list():
        ranked = []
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
            if adv is None or adv.get("ecosystem") != eco or adv.get("package") != pkg:
                continue
            rngs = _adv_ranges(adv)
            if rngs is None:
                continue
            current_key = parse_version(current_text, eco)
            if current_key is None:
                continue
            # some released, non-yanked version newer than the running one closes it?
            if not any(_outside_every_range(v, rngs) for v, _t in
                       _all_released_versions(state, eco, pkg, current_key, yanked)):
                continue
            ranked.append((_weight(state, exp, day), exp["deployment_id"], exp["advisory_id"], exp, rngs, dep, eco, pkg, current_text, current_key))
        ranked.sort(key=lambda x: (-x[0], x[1], x[2]))
        return ranked

    def plan_upgrades_for(dep_id):
        return [u for u in upgrades if u["deployment_id"] == dep_id]

    def slot_cost_for(eco, pkg, text):
        v = parse_version(text, eco)
        return deps.slot_cost(eco, pkg, v, slot_keys)

    def slots_used_after(candidate):
        return slots_used + slot_cost_for(candidate["ecosystem"], candidate["package"], candidate["version"])

    def fits_slots(candidate):
        return slots_used_after(candidate) <= slots

    def rule3_allows(dep_id, candidate_upgrades):
        """rule 3 third sentence for the whole plan of one deployment (existing + the
        candidate upgrades, carried out together)."""
        dep = state["deployments"][dep_id]
        if dep is None:
            return False
        carried = deps.carried_out(dep.get("packages", []), candidate_upgrades)
        upgraded = {(u["ecosystem"], u["package"]) for u in candidate_upgrades}
        return deps.requires_hold(state["releases"], carried, upgraded)

    def record(candidate):
        nonlocal slots_used
        upgrades.append(candidate)
        cost = slot_cost_for(candidate["ecosystem"], candidate["package"], candidate["version"])
        slots_used += cost
        if candidate["ecosystem"] != "plain":
            slot_keys.add((candidate["ecosystem"], candidate["package"], parse_version(candidate["version"], candidate["ecosystem"])))

    def candidate_upgrade(dep_id, eco, pkg, text):
        return {"deployment_id": dep_id, "ecosystem": eco, "package": pkg, "version": text}

    while True:
        ranked = build_list()
        added = False

        # ---- the walk: for each exposure in rank order, add the oldest allowed
        # version; restart the walk from the top whenever one is added. Exposures whose
        # (deployment, package) already has an upgrade are skipped.
        for weight, dep_id, advisory_id, exp, rngs, dep, eco, pkg, current_text, current_key in ranked:
            if any(u["deployment_id"] == dep_id and u["ecosystem"] == eco and u["package"] == pkg for u in upgrades):
                continue
            cands, _ct, _ck = _candidate_versions(state, exp, yanked)
            for v, text in cands:
                cand = candidate_upgrade(dep_id, eco, pkg, text)
                if not fits_slots(cand):
                    continue
                if not rule3_allows(dep_id, plan_upgrades_for(dep_id) + [cand]):
                    continue
                record(cand)
                added = True
                break
            if added:
                break  # walk the list again

        if added:
            continue

        # ---- fallback: the first exposure on the list that a set of upgrades of its
        # deployment (rule 3 allowed together, within slots, member packages at most
        # once per deployment and package) would close. Minimal size; ties: the set whose
        # version of the exposure's package is the oldest. Order inside the set: the
        # exposure's package first, then the other packages in package order.
        fallback = False
        for weight, dep_id, advisory_id, exp, rngs, dep, eco, pkg, current_text, current_key in ranked:
            if any(u["deployment_id"] == dep_id and u["ecosystem"] == eco and u["package"] == pkg for u in upgrades):
                continue
            set_upgrades = _best_set(state, day, slots, upgrades, slots_used, slot_keys,
                                     yanked, exp, dep, eco, pkg, current_text, current_key)
            if set_upgrades is None:
                continue
            for u in set_upgrades:
                record(u)
            fallback = True
            break
        if fallback:
            continue

        return upgrades


def _best_set(state, day, slots, upgrades, slots_used, slot_keys, yanked,
              exp, dep, eco, pkg, current_text, current_key):
    """The fewest-upgrade set of one deployment whose application together closes the
    exposure (rule 3 satisfied, within slots, at most one upgrade per deployment and
    package), or None. The set's order: the exposure's package first, then the other
    packages in package order. Tie-break: the smallest set; among equal-size sets, the
    one whose upgrade of the exposure's package is the oldest version."""
    dep_id = dep["deployment_id"]
    running = list(dep.get("packages", []))
    other = sorted(
        [p for p in running
         if (p["ecosystem"], p["package"]) != (eco, pkg)
         and not any(u["deployment_id"] == dep_id and u["ecosystem"] == p["ecosystem"] and u["package"] == p["package"]
                     for u in upgrades)],
        key=lambda p: (p["ecosystem"], p["package"]),
    )
    other_cands = {}
    for p in other:
        p_key = parse_version(p["version"], p["ecosystem"])
        if p_key is None:
            continue
        versions = _all_released_versions(state, p["ecosystem"], p["package"], p_key, yanked)
        if versions:
            other_cands[(p["ecosystem"], p["package"])] = versions

    adv = state["advisories"].get(exp["advisory_id"])
    rngs = _adv_ranges(adv) if adv else None
    if rngs is None:
        return None
    cands = []
    for text, _rec in state.get("releases", {}).get(eco, {}).get(pkg, {}).items():
        v = parse_version(text, eco)
        if v is None or v <= current_key:
            continue
        if (eco, pkg, v) in yanked:
            continue
        if not _outside_every_range(v, rngs):
            continue
        cands.append((v, text))
    cands.sort(key=lambda x: x[0])
    if not cands:
        return None

    existing = [u for u in upgrades if u["deployment_id"] == dep_id]

    def slots_ok(set_upgrades):
        total = slots_used
        new_keys = set(slot_keys)
        for u in set_upgrades:
            v = parse_version(u["version"], u["ecosystem"])
            if u["ecosystem"] == "plain":
                total += 1
            elif (u["ecosystem"], u["package"], v) not in new_keys:
                total += 1
                new_keys.add((u["ecosystem"], u["package"], v))
        return total <= slots

    def rule3_ok(set_upgrades):
        full = existing + set_upgrades
        carried = deps.carried_out(running, full)
        upgraded = {(u["ecosystem"], u["package"]) for u in full}
        return deps.requires_hold(state["releases"], carried, upgraded)

    # Smallest set wins; ties: oldest exposure-package version. Ascend k, then
    # ascend V, then combinations in package order, then ascending versions.
    for k in range(0, len(other_cands) + 1):
        if k == 0:
            combos = [()]
        else:
            combos = list(itertools.combinations(list(other_cands.keys()), k))
        for v, text in cands:
            base = {"deployment_id": dep_id, "ecosystem": eco, "package": pkg, "version": text}
            for combo in combos:
                if not combo:
                    sets = [[base]]
                else:
                    sets = []
                    for version_combo in itertools.product(
                            *[other_cands[key] for key in combo]):
                        s = [base]
                        for key, (vv, tt) in zip(combo, version_combo):
                            s.append({"deployment_id": dep_id, "ecosystem": key[0],
                                      "package": key[1], "version": tt})
                        sets.append(s)
                for set_upgrades in sets:
                    if not slots_ok(set_upgrades):
                        continue
                    if not rule3_ok(set_upgrades):
                        continue
                    return set_upgrades
    return None
