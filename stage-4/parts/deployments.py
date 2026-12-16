"""POST /deployments/{id}/scans, GET /deployments/{id}, POST /deployments/{id}/changes,
POST /freezes — stage 4 (builder-a, W3): late scans + last_scan_day.
Spec §8 / §Ecosystems / §Freezes + stage-4 §Late scans.

Scans store packages sorted by ecosystem name, then package name (string compare),
entries as written (ecosystem default plain). unknown_release is keyed on
(ecosystem, package, same-version). A scan's `day` may be up to 14 lower than the
highest accepted day (§Late scans); anything lower is 409 stale_time. After a
document import (stage-3 or earlier), the scan's `day` must also be at least the
import floor — the imported document's highest `day` — else 409 stale_time. Scans are
stored unsorted, each with its own seq; the record (scan 200 response, GET) derives
packages from the last scan in the (day, seq) ordering and last_scan_day from the
highest day among the deployment's scans. POST /freezes records a freeze of a
deployment.

GET /deployments/{id} accepts `as_of` (an integer from 0 to the highest accepted
day, at least the import floor; anything else is 422 validation_failed) and shows
the deployment as it stood at the end of that day: the criticality and windows it
had then, and what the last scan in the (day, seq) ordering (day <= as_of) reported;
`last_scan_day` is the highest day among those scans (`null` when there was none).
"""
from urllib.parse import urlsplit, parse_qs

from app import (
    route, load_state, save_state, LOCK, next_seq,
    is_package_name, is_id, parse_version, parse_ecosystem,
)
import re

def _find_deployment(state, deployment_id):
    return state["deployments"].get(deployment_id)


def _pkg_sort_key(p):
    return (p["ecosystem"], p["package"])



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

def deployment_json_for(dep, criticality, windows, packages, last_scan_day):
    packages = sorted(packages, key=_pkg_sort_key)
    return {
        "deployment_id": dep["deployment_id"],
        "team_id": dep["team_id"],
        "criticality": criticality,
        "windows": list(windows),
        "packages": [{"ecosystem": p["ecosystem"], "package": p["package"], "version": p["version"]} for p in packages],
        "last_scan_day": last_scan_day,
    }


def _criticality_windows_on(dep, day):
    """criticality and windows as they stood at the end of `day` (the base, then every
    change with day <= as_of in day order)."""
    crit = dep.get("base_criticality", dep.get("criticality", 3))
    windows = dep.get("base_windows", dep.get("windows", []))
    for ch in sorted(dep.get("changes", []), key=lambda c: c.get("day", 0)):
        if ch.get("day", 0) > day:
            break
        if "criticality" in ch:
            crit = ch["criticality"]
        if "windows" in ch:
            windows = ch["windows"]
    return crit, list(windows)


def _scan_key(s):
    """The moment order: (day, seq) — same-day scans by their acceptance order."""
    return (s.get("day", 0), s.get("seq", 0))


def _last_scan_on(dep, day=None):
    """The last scan in the (day, seq) ordering with day <= `day`, or None
    (day=None: every scan). Returns {"day", "seq", "packages"} or None."""
    best = None
    for s in dep.get("scans", []):
        if day is not None and s.get("day", 0) > day:
            continue
        if best is None or _scan_key(s) > _scan_key(best):
            best = s
    return best


def _last_scan_day(dep, day=None):
    """The highest day among the deployment's scans (day=None: every scan), or None."""
    best = None
    for s in dep.get("scans", []):
        if day is not None and s.get("day", 0) > day:
            continue
        if best is None or s.get("day", 0) > best:
            best = s.get("day", 0)
    return best


def _derived_record_packages(dep, day=None):
    """packages = the last scan in the (day, seq) ordering (day=None: every scan)."""
    scan = _last_scan_on(dep, day)
    return list(scan["packages"]) if scan is not None else []


def _deployments_record(dep, criticality=None, windows=None, day=None):
    """The deployment record (and the scan 200 response): criticality/windows as the
    caller passed (default: the stored current values), packages and last_scan_day
    derived from the timeline at `day` (day=None: the current end of the timeline)."""
    crit = dep["criticality"] if criticality is None else criticality
    win = dep["windows"] if windows is None else windows
    packages = _derived_record_packages(dep, day)
    return deployment_json_for(dep, crit, win, packages, _last_scan_day(dep, day))


def _validate_packages(raw):
    if not isinstance(raw, list):
        return None
    seen = set()
    out = []
    for p in raw:
        if not isinstance(p, dict):
            return None
        if set(p) - {"ecosystem", "package", "version"}:
            return None
        if "package" not in p or "version" not in p:
            return None
        ecosystem = p.get("ecosystem", "plain")
        if not isinstance(ecosystem, str) or parse_ecosystem(ecosystem) is None:
            return None
        if not is_package_name(p["package"]):
            return None
        if parse_version(p["version"], ecosystem) is None:
            return None
        key = (ecosystem, p["package"])
        if key in seen:
            return None
        seen.add(key)
        out.append({"ecosystem": ecosystem, "package": p["package"], "version": p["version"]})
    out.sort(key=_pkg_sort_key)
    return out


@route("POST", "/deployments/([A-Za-z0-9_.:-]{1,64})/scans")
def scans_post(self, deployment_id, query=None):
    path = urlsplit(self.path).path
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] != "scanner":
            return self.fail(403, "forbidden")

        state = load_state()
        dep = _find_deployment(state, deployment_id)
        if dep is None:
            return self.fail(404, "not_found", "unknown deployment")

        body = self.body_json()
        if body is None:
            return
        if set(body) != {"day", "packages"}:
            return self.fail(422, "validation_failed", "body must carry exactly: day, packages")

        day = body["day"]
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return self.fail(422, "validation_failed", "day must be an integer >= 0")
        packages = _validate_packages(body["packages"])
        if packages is None:
            return self.fail(422, "validation_failed", "bad packages list (duplicate or malformed entry)")

        key = self.idempotency_key()
        if key is None:
            return
        replay = self.replay_or_fresh(caller, key, path, body)
        if replay is not None:
            if replay == ("stop",):
                return
            return self.send_json(replay[0], replay[1])
        # Stage-4 §Late scans: the scan's day may be up to 14 lower than the
        # highest accepted day; anything lower is 409 stale_time. After a
        # stage-3 (or stage-2/stage-1) import the floor is the document's
        # highest day: a scan dated before it is 409 stale_time too.
        floor = state.get("as_of_floor", 0)
        if day < floor:
            return self.fail(409, "stale_time", "day %d is before the import floor %d" % (day, floor))
        if day < state["highest_day"] - 14:
            return self.fail(409, "stale_time", "day %d is more than 14 days below the highest accepted day %d" % (day, state["highest_day"]))

        for p in packages:
            released = state["releases"].get(p["ecosystem"], {}).get(p["package"], {})
            same = [t for t in released
                    if parse_version(t, p["ecosystem"]) == parse_version(p["version"], p["ecosystem"])]
            if not same:
                payload = {"error": {"code": "unknown_release", "message": "package and version not released"}}
                self.store_response(caller, key, path, body, 409, payload)
                save_state()
                return self.send_json(409, payload)

        dep.setdefault("scans", []).append({"day": day, "seq": next_seq(), "packages": [dict(p) for p in packages]})
        payload = {"deployment": _deployments_record(dep)}
        self.store_response(caller, key, path, body, 200, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(200, payload)


@route("GET", "/deployments/([A-Za-z0-9_.:-]{1,64})")
def deployment_get(self, deployment_id, query=None):
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] not in ("team", "ops"):
            return self.fail(403, "forbidden")

        state = load_state()
        dep = _find_deployment(state, deployment_id)
        if dep is None:
            return self.fail(404, "not_found", "unknown deployment")
        if caller["role"] == "team" and dep["team_id"] != caller["team_id"]:
            return self.fail(404, "not_found", "unknown deployment")

        raw_as_of = _raw_as_of(self)
        if raw_as_of is None:
            return self.send_json(200, {"deployment": _deployments_record(dep)})
        if not isinstance(raw_as_of, str) or re.fullmatch(r"[0-9]+", raw_as_of) is None:
            return self.fail(422, "validation_failed", "as_of must be a day (an integer >= 0)")
        as_of = int(raw_as_of)
        floor = max(state.get("as_of_floor", 0), 0)
        if as_of < floor or as_of > state["highest_day"]:
            return self.fail(422, "validation_failed", "as_of must be a day between %d and %d" % (floor, state["highest_day"]))

        crit, windows = _criticality_windows_on(dep, as_of)
        return self.send_json(200, {"deployment": _deployments_record(dep, crit, windows, as_of)})


@route("POST", "/deployments/([A-Za-z0-9_.:-]{1,64})/changes")
def changes_post(self, deployment_id, query=None):
    path = urlsplit(self.path).path
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] != "ops":
            return self.fail(403, "forbidden")

        state = load_state()
        dep = _find_deployment(state, deployment_id)
        if dep is None:
            return self.fail(404, "not_found", "unknown deployment")

        body = self.body_json()
        if body is None:
            return
        if set(body) - {"day", "criticality", "windows"}:
            return self.fail(422, "validation_failed", "unknown field")
        if "day" not in body:
            return self.fail(422, "validation_failed", "day is required")

        day = body["day"]
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return self.fail(422, "validation_failed", "day must be an integer >= 0")
        if "criticality" not in body and "windows" not in body:
            return self.fail(422, "validation_failed", "at least one of criticality or windows is required")
        if "criticality" in body:
            c = body["criticality"]
            if isinstance(c, bool) or not isinstance(c, int) or not (1 <= c <= 5):
                return self.fail(422, "validation_failed", "criticality must be an integer 1-5")
        if "windows" in body:
            w = body["windows"]
            if not isinstance(w, list) or not w or len(set(w)) != len(w) or any(isinstance(x, bool) or not isinstance(x, int) or not (0 <= x <= 6) for x in w):
                return self.fail(422, "validation_failed", "windows must be a non-empty, distinct list of integers 0-6")

        key = self.idempotency_key()
        if key is None:
            return
        replay = self.replay_or_fresh(caller, key, path, body)
        if replay is not None:
            if replay == ("stop",):
                return
            return self.send_json(replay[0], replay[1])
        if not self.check_day(day):
            return

        change = {"day": day, "seq": next_seq()}
        if "criticality" in body:
            dep["criticality"] = body["criticality"]
            change["criticality"] = body["criticality"]
        if "windows" in body:
            dep["windows"] = list(body["windows"])
            change["windows"] = list(body["windows"])
        dep.setdefault("changes", []).append(change)
        payload = {"deployment": _deployments_record(dep)}
        self.store_response(caller, key, path, body, 200, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(200, payload)


@route("POST", "/freezes")
def freezes_post(self, query=None):
    path = urlsplit(self.path).path
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] not in ("team", "ops"):
            return self.fail(403, "forbidden")

        body = self.body_json()
        if body is None:
            return
        if set(body) != {"deployment_id", "from", "until", "day"}:
            return self.fail(422, "validation_failed", "body must carry exactly: deployment_id, from, until, day")

        deployment_id, from_, until, day = body["deployment_id"], body["from"], body["until"], body["day"]
        if not is_id(deployment_id):
            return self.fail(422, "validation_failed", "bad deployment_id")
        for value, label in ((from_, "from"), (until, "until"), (day, "day")):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                return self.fail(422, "validation_failed", f"{label} must be an integer >= 0")
        if from_ < day:
            return self.fail(422, "validation_failed", "from must be >= day")
        if until < from_:
            return self.fail(422, "validation_failed", "until must be >= from")

        key = self.idempotency_key()
        if key is None:
            return
        replay = self.replay_or_fresh(caller, key, path, body)
        if replay is not None:
            if replay == ("stop",):
                return
            return self.send_json(replay[0], replay[1])
        if not self.check_day(day):
            return

        state = load_state()
        dep = _find_deployment(state, deployment_id)
        if dep is None:
            payload = {"error": {"code": "not_found", "message": "unknown deployment"}}
            self.store_response(caller, key, path, body, 404, payload)
            save_state()
            return self.send_json(404, payload)
        if caller["role"] == "team" and dep["team_id"] != caller["team_id"]:
            payload = {"error": {"code": "not_found", "message": "unknown deployment"}}
            self.store_response(caller, key, path, body, 404, payload)
            save_state()
            return self.send_json(404, payload)

        freeze = {"deployment_id": deployment_id, "from": from_, "until": until, "day": day}
        state.setdefault("freezes", []).append(freeze)
        payload = {"freeze": freeze}
        self.store_response(caller, key, path, body, 201, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(201, payload)
