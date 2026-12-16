"""POST /advisories, POST /advisories/{id}/exploited, GET /advisories/{id} — stage 2.
Spec §7 / §Ecosystems / §Versions.

Body: {"advisory_id", "ecosystem"?, "package", "ranges", "severity", "likelihood", "day"};
without ecosystem the package is in plain. Ranges' bounds are versions of the advisory's
ecosystem (both bounds ≤ 64 chars). Ranges are stored and returned as published.
"""
from urllib.parse import urlsplit

from app import (
    route, load_state, save_state, LOCK,
    is_package_name, is_id, parse_version, parse_ecosystem, parse_range,
)

ALLOWED_KEYS = {"ecosystem", "advisory_id", "package", "ranges", "severity", "likelihood", "day"}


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


def _rngs_of(advisory):
    return [parse_range(r, advisory["ecosystem"]) for r in advisory["ranges"]]


def _advisory_json(a):
    return {
        "advisory_id": a["advisory_id"],
        "ecosystem": a["ecosystem"],
        "package": a["package"],
        "ranges": a["ranges"],
        "severity": a["severity"],
        "likelihood": a["likelihood"],
        "published_day": a["published_day"],
        "exploited_day": a["exploited_day"],
    }


def _open_exposures_for(state, advisory):
    """Open one exposure per deployment that already runs the advisory's (ecosystem, package)
    at a version inside one of its ranges. opened_day = published_day."""
    state.setdefault("exposures", [])
    rngs = _rngs_of(advisory)
    day = advisory["published_day"]
    delta = _delta(advisory["severity"])
    for dep in state["deployments"].values():
        version = None
        pnpm = None
        for p in dep["packages"]:
            if p["ecosystem"] == advisory["ecosystem"] and p["package"] == advisory["package"]:
                version = p["version"]
                pnpm = p
                break
        if version is None:
            continue
        version_t = parse_version(version, advisory["ecosystem"])
        if not any(_rng_covers(rng, version_t) for rng in rngs if rng is not None):
            continue
        already = any(
            e["deployment_id"] == dep["deployment_id"]
            and e["advisory_id"] == advisory["advisory_id"]
            and e["closed_day"] is None
            for e in state["exposures"]
        )
        if already:
            continue
        state["exposures"].append({
            "deployment_id": dep["deployment_id"],
            "advisory_id": advisory["advisory_id"],
            "ecosystem": pnpm["ecosystem"],
            "package": pnpm["package"],
            "version": version,
            "opened_day": day,
            "fix_by": day + delta,
            "closed_day": None,
        })


@route("POST", "/advisories")
def advisories_post(self, query=None):
    path = urlsplit(self.path).path
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] != "feed":
            return self.fail(403, "forbidden")

        body = self.body_json()
        if body is None:
            return
        if set(body) - ALLOWED_KEYS:
            return self.fail(422, "validation_failed", "body must carry only: ecosystem, advisory_id, package, ranges, severity, likelihood, day")
        for key in ("advisory_id", "package", "ranges", "severity", "likelihood", "day"):
            if key not in body:
                return self.fail(422, "validation_failed", "body must carry: advisory_id, package, ranges, severity, likelihood, day (ecosystem optional)")

        ecosystem = body.get("ecosystem", "plain")
        if not isinstance(ecosystem, str) or parse_ecosystem(ecosystem) is None:
            return self.fail(422, "validation_failed", "ecosystem must be one of: plain, wren, heron, crane")

        advisory_id = body["advisory_id"]
        if not is_id(advisory_id):
            return self.fail(422, "validation_failed", "bad advisory_id")
        if not is_package_name(body["package"]):
            return self.fail(422, "validation_failed", "bad package name")
        if not isinstance(body["ranges"], list):
            return self.fail(422, "validation_failed", "ranges must be a list")
        if not (1 <= len(body["ranges"]) <= 10):
            return self.fail(422, "validation_failed", "ranges must hold 1 to 10 ranges")
        for r in body["ranges"]:
            if parse_range(r, ecosystem) is None:
                return self.fail(422, "validation_failed", "bad range: {\"introduced\": version|null, \"fixed\": version|null}, introduced older than fixed when both")
        severity, likelihood, day = body["severity"], body["likelihood"], body["day"]
        if isinstance(severity, bool) or not isinstance(severity, int) or not (0 <= severity <= 100):
            return self.fail(422, "validation_failed", "severity must be an integer 0-100")
        if isinstance(likelihood, bool) or not isinstance(likelihood, int) or not (0 <= likelihood <= 1000):
            return self.fail(422, "validation_failed", "likelihood must be an integer 0-1000")
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return self.fail(422, "validation_failed", "day must be an integer >= 0")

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
        if advisory_id in state["advisories"]:
            payload = {"error": {"code": "already_exists", "message": "advisory already exists"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        advisory = {
            "advisory_id": advisory_id,
            "ecosystem": ecosystem,
            "package": body["package"],
            "ranges": [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in body["ranges"]],
            "severity": severity,
            "likelihood": likelihood,
            "published_day": day,
            "exploited_day": None,
        }
        state["advisories"][advisory_id] = advisory
        _open_exposures_for(state, advisory)
        payload = {"advisory": _advisory_json(advisory)}
        self.store_response(caller, key, path, body, 201, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(201, payload)


@route("POST", "/advisories/([A-Za-z0-9_.:-]{1,64})/exploited")
def exploited_post(self, advisory_id, query=None):
    path = urlsplit(self.path).path
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] != "feed":
            return self.fail(403, "forbidden")

        state = load_state()
        advisory = state["advisories"].get(advisory_id)
        if advisory is None:
            return self.fail(404, "not_found", "unknown advisory")

        body = self.body_json()
        if body is None:
            return
        if set(body) != {"day"}:
            return self.fail(422, "validation_failed", "body must carry exactly: day")
        day = body["day"]
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return self.fail(422, "validation_failed", "day must be an integer >= 0")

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

        if advisory["exploited_day"] is not None:
            payload = {"error": {"code": "already_exploited", "message": "advisory already flagged"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        advisory["exploited_day"] = day
        payload = {"advisory": _advisory_json(advisory)}
        self.store_response(caller, key, path, body, 200, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(200, payload)


@route("GET", "/advisories/([A-Za-z0-9_.:-]{1,64})")
def advisories_get(self, advisory_id, query=None):
    with LOCK:
        caller = self.caller()
        if caller is None:
            return self.fail(401, "unauthenticated")
        if caller["role"] != "ops":
            return self.fail(403, "forbidden")

        state = load_state()
        advisory = state["advisories"].get(advisory_id)
        if advisory is None:
            return self.fail(404, "not_found", "unknown advisory")
        return self.send_json(200, {"advisory": _advisory_json(advisory)})
