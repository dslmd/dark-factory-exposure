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
from parts import deps, exposures_core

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
    if exp.get("accepted_until") is not None:
        return 0  # accepted on the plan's day (§Accepted risk)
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


def _plan(state, day, slots):
    """The stage-3 policy. Returns the upgrade list (in addition order)."""
    yanked = _yanked_keys(state, day)

    upgrades = []
    slot_keys = set()   # (ecosystem, package, version_key) of shared upgrades already taken
    slots_used = 0

    # ---- per-call caches (parsed versions are the hot path) ----
    key_cache = {}      # (ecosystem, text) -> version key | None
    rel_cache = {}      # (ecosystem, package) -> sorted [(key, text)], yanked filtered
    range_cache = {}    # advisory_id -> rngs | None

    def key_of(eco, text):
        if text is None:
            return None
        k = (eco, text)
        v = key_cache.get(k)
        if v is None:
            v = parse_version(text, eco)
            key_cache[k] = v
        return v

    def released_for(eco, pkg):
        """All released (key, text) pairs of (eco, pkg), yanked excluded, ascending by key."""
        k = (eco, pkg)
        out = rel_cache.get(k)
        if out is None:
            out = []
            for text, _rec in state.get("releases", {}).get(eco, {}).get(pkg, {}).items():
                v = key_of(eco, text)
                if v is None:
                    continue
                if (eco, pkg, v) in yanked:
                    continue
                out.append((v, text))
            out.sort(key=lambda x: x[0])
            rel_cache[k] = out
        return out

    def adv_rngs(advisory_id):
        rngs = range_cache.get(advisory_id)
        if rngs is None:
            adv = state["advisories"].get(advisory_id)
            if adv is None:
                rngs = None
            else:
                rngs = _adv_ranges(adv)
            range_cache[advisory_id] = rngs
        return rngs

    # ---- exposure list: open, windows include the plan's day, not frozen, closable ----
    def build_list():
        ranked = []
        for exp in exposures_core.open_exposures(state, day, None):
            if exp.get("accepted_until") is not None:
                continue  # accepted on the plan's day — left off the list
            if exp.get("closed_day") is not None and exp["closed_day"] <= day:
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
            # the derived exposure already carries the running version (the last scan at
            # the end of the plan's day); open_exposures drops inconsistent exposures.
            current_text = exp.get("version")
            if current_text is None:
                continue  # exposure not consistent with the latest scan
            adv = state["advisories"].get(exp["advisory_id"])
            if adv is None or adv.get("ecosystem") != eco or adv.get("package") != pkg:
                continue
            rngs = adv_rngs(exp["advisory_id"])
            if rngs is None:
                continue
            current_key = key_of(eco, current_text)
            if current_key is None:
                continue
            # some released, non-yanked version newer than the running one closes it?
            if not any(_outside_every_range(v, rngs) for v, _t in released_for(eco, pkg)
                       if v > current_key):
                continue
            ranked.append((_weight(state, exp, day), exp["deployment_id"], exp["advisory_id"], exp, rngs, dep, eco, pkg, current_text, current_key))
        ranked.sort(key=lambda x: (-x[0], x[1], x[2]))
        return ranked

    def plan_upgrades_for(dep_id):
        return [u for u in upgrades if u["deployment_id"] == dep_id]

    def slot_cost_for(eco, pkg, text):
        v = key_of(eco, text)
        return deps.slot_cost(eco, pkg, v, slot_keys)

    def fits_slots(candidate):
        return slots_used + slot_cost_for(candidate["ecosystem"], candidate["package"], candidate["version"]) <= slots

    def running_packages(dep, day):
        """The running packages as of the end of the plan's day — the last scan in the
        (day, seq) ordering, exactly what the deployment record derives."""
        last = None
        for scan in exposures_core.scan_timeline(dep, None):
            if scan["day"] > day:
                continue
            last = scan
        return [dict(p) for p in (last["packages"] if last is not None else [])]

    def rule3_allows(dep_id, candidate_upgrades):
        """rule 3 third sentence for the whole plan of one deployment (existing + the
        candidate upgrades, carried out together)."""
        dep = state["deployments"].get(dep_id)
        if dep is None:
            return False
        carried = deps.carried_out(running_packages(dep, day), candidate_upgrades)
        upgraded = {(u["ecosystem"], u["package"]) for u in candidate_upgrades}
        return deps.requires_hold(state["releases"], carried, upgraded)

    def record(candidate):
        nonlocal slots_used
        upgrades.append(candidate)
        cost = slot_cost_for(candidate["ecosystem"], candidate["package"], candidate["version"])
        slots_used += cost
        if candidate["ecosystem"] != "plain":
            slot_keys.add((candidate["ecosystem"], candidate["package"], key_of(candidate["ecosystem"], candidate["version"])))

    def candidate_upgrade(dep_id, eco, pkg, text):
        return {"deployment_id": dep_id, "ecosystem": eco, "package": pkg, "version": text}

    def base_cost(v, eco, pkg):
        if eco == "plain":
            return 1
        return 0 if (eco, pkg, v) in slot_keys else 1

    def _best_set(exp, dep, eco, pkg, rngs, current_text, current_key):
        """The fewest-upgrade set of one deployment whose application together closes the
        exposure (rule 3 satisfied, within slots, at most one upgrade per deployment and
        package), or None. The set's order: the exposure's package first, then the other
        packages in package order. Tie-break: the smallest set; among equal-size sets, the
        one whose upgrade of the exposure's package is the oldest version; then other members
        in package order with ascending versions."""
        dep_id = dep["deployment_id"]
        running = running_packages(dep, day)

        existing = [u for u in upgrades if u["deployment_id"] == dep_id]
        upgraded_pkgs = {(u["ecosystem"], u["package"]) for u in existing}

        # exposure candidates: released, non-yanked, newer than current, outside every range
        cands = [(v, text) for v, text in released_for(eco, pkg)
                 if v > current_key and _outside_every_range(v, rngs)]
        if not cands:
            return None

        other = sorted(
            [p for p in running
             if (p["ecosystem"], p["package"]) != (eco, pkg)
             and (p["ecosystem"], p["package"]) not in upgraded_pkgs],
            key=lambda p: (p["ecosystem"], p["package"]),
        )
        other_cands = {}
        for p in other:
            p_key = key_of(p["ecosystem"], p["version"])
            if p_key is None:
                continue
            versions = [(v, text) for v, text in released_for(p["ecosystem"], p["package"])
                        if v > p_key]
            if versions:
                other_cands[(p["ecosystem"], p["package"])] = versions

        # cheap bounds: every set contains the exposure's upgrade, so its cost is at
        # least the minimum base cost; if that alone cannot fit, no set can.
        base_costs = [base_cost(v, eco, pkg) for v, _t in cands]
        if slots_used + min(base_costs) > slots:
            return None

        def rule3_ok(set_upgrades):
            full = existing + set_upgrades
            carried = deps.carried_out(running, full)
            upgraded = {(u["ecosystem"], u["package"]) for u in full}
            return deps.requires_hold(state["releases"], carried, upgraded)

        # k = 0: just the exposure's package
        for i, (v, text) in enumerate(cands):
            if slots_used + base_costs[i] > slots:
                continue
            base = candidate_upgrade(dep_id, eco, pkg, text)
            if rule3_ok([base]):
                return [base]

        # k >= 1
        if not other_cands:
            return None
        combo_keys = list(other_cands.keys())
        for k in range(1, len(combo_keys) + 1):
            for i, (v, text) in enumerate(cands):
                bcost = base_costs[i]
                if slots_used + bcost > slots:
                    continue
                base = candidate_upgrade(dep_id, eco, pkg, text)
                for combo in itertools.combinations(combo_keys, k):
                    # incremental slot accounting, then rule 3
                    product_iter = itertools.product(*(other_cands[key] for key in combo))
                    for version_combo in product_iter:
                        total = slots_used + bcost
                        texts = []
                        for key, (vv, tt) in zip(combo, version_combo):
                            if key[0] == "plain":
                                total += 1
                            elif (key[0], key[1], vv) not in slot_keys:
                                total += 1
                            texts.append((key, tt))
                        if total > slots:
                            continue
                        set_upgrades = [base] + [candidate_upgrade(dep_id, key[0], key[1], tt)
                                                 for key, tt in texts]
                        if rule3_ok(set_upgrades):
                            return set_upgrades
        return None

    # the ranked exposure list is build-independent of the plan (the walk and the
    # fallback both skip already-upgraded exposures per exposure), so build it once.
    ranked = build_list()

    while True:
        added = False

        # ---- the walk: for each exposure in rank order, add the oldest allowed
        # version; restart the walk from the top whenever one is added. Exposures whose
        # (deployment, package) already has an upgrade are skipped.
        for weight, dep_id, advisory_id, exp, rngs, dep, eco, pkg, current_text, current_key in ranked:
            if any(u["deployment_id"] == dep_id and u["ecosystem"] == eco and u["package"] == pkg for u in upgrades):
                continue
            for v, text in released_for(eco, pkg):
                if v <= current_key:
                    continue
                if not _outside_every_range(v, rngs):
                    continue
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
        # version of the exposure's package is the oldest version. Order inside the set:
        # the exposure's package first, then the other packages in package order.
        fallback = False
        for weight, dep_id, advisory_id, exp, rngs, dep, eco, pkg, current_text, current_key in ranked:
            if any(u["deployment_id"] == dep_id and u["ecosystem"] == eco and u["package"] == pkg for u in upgrades):
                continue
            set_upgrades = _best_set(exp, dep, eco, pkg, rngs, current_text, current_key)
            if set_upgrades is None:
                continue
            for u in set_upgrades:
                record(u)
            fallback = True
            break
        if fallback:
            continue

        return upgrades
