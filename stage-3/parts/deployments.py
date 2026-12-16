"""POST /deployments/{id}/scans, GET /deployments/{id}, POST /deployments/{id}/changes,
POST /freezes — stage 2: ecosystems. Spec §8/§9 / §Ecosystems / §Freezes.

Scans store packages sorted by ecosystem name, then package name (string compare),
entries as written (ecosystem default plain). unknown_release is keyed on
(ecosystem, package, same-version). Expiries every exposure open for the deployment
via the advisory's (ecosystem, package). POST /freezes records a freeze of a
deployment.
"""
from urllib.parse import urlsplit

from app import (
    route, load_state, save_state, LOCK,
    is_package_name, is_id, parse_version, parse_range, parse_ecosystem,
)

def _delta(severity):
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def _rng_covers(rng, version):
    intro, fixed = rng
    if intro is not None and version < intro:
        return False
    if fixed is not None and version >= fixed:
        return False
    return True


def _find_deployment(state, deployment_id):
    return state["deployments"].get(deployment_id)


def _pkg_sort_key(p):
    return (p["ecosystem"], p["package"])


def deployment_json(dep):
    packages = sorted(dep["packages"], key=_pkg_sort_key)
    return {
        "deployment_id": dep["deployment_id"],
        "team_id": dep["team_id"],
        "criticality": dep["criticality"],
        "windows": list(dep["windows"]),
        "packages": [{"ecosystem": p["ecosystem"], "package": p["package"], "version": p["version"]} for p in packages],
        "last_scan_day": dep["last_scan_day"],
    }


def _sync_exposures(state, dep, packages, day):
    """Open/close/update exposures for one deployment after a scan on `day`."""
    state.setdefault("exposures", [])
    exp_by_advisory = {}
    for e in state["exposures"]:
        if e["deployment_id"] == dep["deployment_id"] and e["closed_day"] is None:
            exp_by_advisory[e["advisory_id"]] = e

    new_versions = {}
    for p in packages:
        new_versions[(p["ecosystem"], p["package"])] = p

    for advisory in state["advisories"].values():
        key = (advisory["ecosystem"], advisory["package"])
        pkg = new_versions.get(key)
        hold = False
        if pkg is not None:
            version_t = parse_version(pkg["version"], advisory["ecosystem"])
            for r in advisory["ranges"]:
                rng = parse_range(r, advisory["ecosystem"])
                if rng is not None and _rng_covers(rng, version_t):
                    hold = True
                    break
        open_record = exp_by_advisory.get(advisory["advisory_id"])
        if hold:
            if open_record is None:
                delta = _delta(advisory["severity"])
                state["exposures"].append({
                    "deployment_id": dep["deployment_id"],
                    "advisory_id": advisory["advisory_id"],
                    "ecosystem": pkg["ecosystem"],
                    "package": pkg["package"],
                    "version": pkg["version"],
                    "opened_day": day,
                    "fix_by": day + delta,
                    "closed_day": None,
                })
            else:
                open_record["version"] = pkg["version"]
        else:
            if open_record is not None:
                open_record["closed_day"] = day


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
        if not self.check_day(day):
            return

        for p in packages:
            released = state["releases"].get(p["ecosystem"], {}).get(p["package"], {})
            same = [t for t in released
                    if parse_version(t, p["ecosystem"]) == parse_version(p["version"], p["ecosystem"])]
            if not same:
                payload = {"error": {"code": "unknown_release", "message": "package and version not released"}}
                self.store_response(caller, key, path, body, 409, payload)
                save_state()
                return self.send_json(409, payload)

        dep["packages"] = [dict(p) for p in packages]
        dep["last_scan_day"] = day
        dep.setdefault("scans", []).append({"day": day, "packages": [dict(p) for p in packages]})
        _sync_exposures(state, dep, dep["packages"], day)
        payload = {"deployment": deployment_json(dep)}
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
        return self.send_json(200, {"deployment": deployment_json(dep)})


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

        change = {"day": day}
        if "criticality" in body:
            dep["criticality"] = body["criticality"]
            change["criticality"] = body["criticality"]
        if "windows" in body:
            dep["windows"] = list(body["windows"])
            change["windows"] = list(body["windows"])
        dep.setdefault("changes", []).append(change)
        payload = {"deployment": deployment_json(dep)}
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
