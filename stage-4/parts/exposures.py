"""GET /exposures — stage 3 (builder-b, W2): via + as_of. Spec §9 + stage-3.

Every exposure gains `via`: the top-level packages from which the exposure's
package can be reached by following requirements between packages the deployment
runs, including the package itself when it is top-level. Names in package order
(sorted), no repeats, [] when unreachable — recomputed at read time from the
deployment's running packages and the releases' requires.

GET /exposures gains `as_of`: the exposures open at the end of that day
(opened_day <= as_of and closed_day is None or closed_day > as_of), with the
`version` and `via` they had then (recomputed from the deployment's latest scan
<= as_of); exploited = the advisory's exploited_day <= as_of; overdue = as_of >
fix_by; every other query parameter applies as without as_of. as_of is an
integer from 0 to the highest accepted day, at least as_of_floor (imported
floor; default 0); anything else is 422 validation_failed, checked after limit
and after.
"""
import re
from urllib.parse import urlsplit, parse_qs

from app import route, load_state, LOCK, is_id, parse_ecosystem
from parts import deps


def _advisory_by_id(state, advisory_id):
    return state["advisories"].get(advisory_id)


def _deployment_packages_on(dep, day):
    """The packages the deployment ran at the end of `day` (latest scan <= day),
    sorted by ecosystem then package (string compare)."""
    best = None
    for s in dep.get("scans", []):
        if s.get("day", 0) <= day and (best is None or s.get("day", 0) >= best["day"]):
            best = s
    if best is None:
        return []
    return sorted(best["packages"], key=lambda p: (p["ecosystem"], p["package"]))


def _exposure_json(e, state, dep, packages, day, as_of):
    advisory = _advisory_by_id(state, e["advisory_id"])
    eco = e["ecosystem"]
    exp_pkg = e["package"]
    # version as it stood then: the running version of the exposure's package
    version = None
    for p in packages:
        if p["ecosystem"] == eco and p["package"] == exp_pkg:
            version = p["version"]
            break
    if version is None:
        # the exposure's package is not running on the deployment then —
        # keep the exposure's own version (it is what the record shows)
        version = e["version"]
    via = deps.via(packages, state["releases"], eco, exp_pkg)
    exploited_day = advisory.get("exploited_day") if advisory is not None else None
    exploited = exploited_day is not None and exploited_day <= day
    return {
        "deployment_id": e["deployment_id"],
        "advisory_id": e["advisory_id"],
        "ecosystem": eco,
        "package": exp_pkg,
        "version": version,
        "via": via,
        "opened_day": e["opened_day"],
        "fix_by": e["fix_by"],
        "exploited": exploited,
        "overdue": day > e["fix_by"],
    }


def _raw_as_of(self):
    """The raw as_of value from the query string, or None when as_of is absent.
    parse_qs drops present-but-empty values, so presence is read from the raw
    query (keep_blank_values=True): "" is returned for a present-but-empty as_of."""
    try:
        raw = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get("as_of")
    except Exception:
        return None
    if raw is None:
        return None
    return raw[0] if raw else ""


def _parse_as_of(self, query, state):
    raw = _raw_as_of(self)
    if raw is None:
        return None
    if not isinstance(raw, str) or re.fullmatch(r"[0-9]+", raw) is None:
        self.fail(422, "validation_failed", "as_of must be a day (an integer >= 0)")
        return False
    day = int(raw)
    floor = max(state.get("as_of_floor", 0), 0)
    if day < floor or day > state["highest_day"]:
        self.fail(422, "validation_failed", "as_of must be a day between %d and %d" % (floor, state["highest_day"]))
        return False
    return day


@route("GET", "/exposures")
def exposures_get(self, query=None):
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] not in ("team", "ops"):
            return self.fail(403, "forbidden")

        raw_eco = query.get("ecosystem", [None])[0]
        if raw_eco is not None:
            if parse_ecosystem(raw_eco) is None:
                return self.fail(422, "validation_failed", "ecosystem must be one of: plain, wren, heron, crane")

        state = load_state()
        state.setdefault("exposures", [])

        raw_limit = query.get("limit", [None])[0]
        if raw_limit is None:
            limit = 100
        elif not isinstance(raw_limit, str) or not raw_limit.isdigit():
            return self.fail(422, "validation_failed", "limit must be an integer 1-500")
        else:
            limit = int(raw_limit)
            if not (1 <= limit <= 500):
                return self.fail(422, "validation_failed", "limit must be an integer 1-500")

        raw_after = query.get("after", [None])[0]
        after = None
        if raw_after is not None:
            parts_list = raw_after.split("/")
            if len(parts_list) != 2 or not is_id(parts_list[0]) or not is_id(parts_list[1]):
                return self.fail(422, "validation_failed", "after must be <deployment_id>/<advisory_id>")
            after = (parts_list[0], parts_list[1])

        as_of = _parse_as_of(self, query, state)
        if as_of is False:
            return

        raw_dep = query.get("deployment_id", [None])[0]
        if raw_dep is not None:
            dep = state["deployments"].get(raw_dep)
            if dep is None:
                return self.fail(404, "not_found", "unknown deployment")
            if caller["role"] == "team" and dep["team_id"] != caller["team_id"]:
                return self.fail(404, "not_found", "unknown deployment")

        day = as_of if as_of is not None else state["highest_day"]
        open_list = []
        for e in state["exposures"]:
            opened = e.get("opened_day")
            if opened is None or opened > day:
                continue
            closed = e.get("closed_day")
            if closed is not None and closed <= day:
                continue
            open_list.append(e)
        if raw_dep is not None:
            open_list = [e for e in open_list if e["deployment_id"] == raw_dep]
        if raw_eco is not None:
            open_list = [e for e in open_list if e["ecosystem"] == raw_eco]
        if caller["role"] == "team":
            open_list = [e for e in open_list
                         if state["deployments"].get(e["deployment_id"], {}).get("team_id") == caller["team_id"]]

        open_list.sort(key=lambda e: (e["deployment_id"], e["advisory_id"]))

        if after is not None:
            index = None
            for i, e in enumerate(open_list):
                if e["deployment_id"] == after[0] and e["advisory_id"] == after[1]:
                    index = i
                    break
            if index is None:
                page = []
                rest = []
            else:
                page = open_list[index + 1: index + 1 + limit]
                rest = open_list[index + 1 + limit:]
        else:
            page = open_list[:limit]
            rest = open_list[limit:]

        items = []
        for e in page:
            dep = state["deployments"].get(e["deployment_id"])
            if dep is None:
                continue
            if as_of is None:
                packages = sorted(dep.get("packages", []), key=lambda p: (p["ecosystem"], p["package"]))
            else:
                packages = _deployment_packages_on(dep, day)
            items.append(_exposure_json(e, state, dep, packages, day, as_of))

        return self.send_json(200, {"exposures": items, "has_more": bool(rest)})
