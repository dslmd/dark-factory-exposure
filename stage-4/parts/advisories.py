"""POST /advisories, POST /advisories/{id}/amendments, POST /advisories/{id}/withdrawal,
POST /advisories/{id}/exploited, GET /advisories/{id} — stage 4.
Spec §7 / stage-4 §Amendments and withdrawals / §Exploits found late.

Publication carries day + at least one of ranges/severity (a full record); the stored
advisory gains an amendment history (each amendment one-seq), amended_day (the day of its
last amendment, or null) and withdrawn_day (or null). The outward record has the stage-3
shape plus amended_day and withdrawn_day (current ranges/severity; no history, no seqs).
Exploited may carry `since` (an integer 0..day); anything else is 422 validation_failed;
since < published_day is 409 before_publication. A withdrawn advisory answers 409
withdrawn to amend/withdraw/flag (never 409 already_exploited).
"""
from urllib.parse import urlsplit

from app import (
    route, load_state, save_state, LOCK, next_seq,
    is_package_name, is_id, parse_version, parse_ecosystem, parse_range,
)

ALLOWED_KEYS = {"ecosystem", "advisory_id", "package", "ranges", "severity", "likelihood", "day"}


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
        "amended_day": a.get("amended_day"),
        "withdrawn_day": a.get("withdrawn_day"),
    }


def _raw_ranges(body_ranges):
    return [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in body_ranges]


def _validate_ranges(raw, ecosystem):
    """Ranges as in §7: 1-10 ranges, each introduced/fixed versions of the ecosystem.
    Returns the normalized list, or None."""
    if not isinstance(raw, list):
        return None
    if not (1 <= len(raw) <= 10):
        return None
    out = []
    for r in raw:
        if parse_range(r, ecosystem) is None:
            return None
        out.append({"introduced": r["introduced"], "fixed": r["fixed"]})
    return out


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
        ranges = _validate_ranges(body["ranges"], ecosystem)
        if ranges is None:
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
            "ranges": ranges,
            "severity": severity,
            "published_ranges": [dict(r) for r in ranges],
            "published_severity": severity,
            "likelihood": likelihood,
            "published_day": day,
            "exploited_day": None,
            "exploited_request_day": None,
            "amended_day": None,
            "withdrawn_day": None,
            "amendments": [],
            "published_seq": next_seq(),
            "withdrawn_seq": None,
            "exploited_seq": None,
        }
        state["advisories"][advisory_id] = advisory
        payload = {"advisory": _advisory_json(advisory)}
        self.store_response(caller, key, path, body, 201, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(201, payload)


@route("POST", "/advisories/([A-Za-z0-9_.:-]{1,64})/amendments")
def amendments_post(self, advisory_id, query=None):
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
        if set(body) - {"day", "ranges", "severity"}:
            return self.fail(422, "validation_failed", "body must carry only: day, ranges, severity")
        if "day" not in body:
            return self.fail(422, "validation_failed", "day is required")
        if "ranges" not in body and "severity" not in body:
            return self.fail(422, "validation_failed", "at least one of ranges or severity is required")
        day = body["day"]
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return self.fail(422, "validation_failed", "day must be an integer >= 0")
        ranges = None
        if "ranges" in body:
            ranges = _validate_ranges(body["ranges"], advisory["ecosystem"])
            if ranges is None:
                return self.fail(422, "validation_failed", "bad range: {\"introduced\": version|null, \"fixed\": version|null}, introduced older than fixed when both")
        severity = None
        if "severity" in body:
            severity = body["severity"]
            if isinstance(severity, bool) or not isinstance(severity, int) or not (0 <= severity <= 100):
                return self.fail(422, "validation_failed", "severity must be an integer 0-100")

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

        if advisory.get("withdrawn_day") is not None:
            payload = {"error": {"code": "withdrawn", "message": "advisory is withdrawn"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        amendment = {"day": day, "seq": next_seq(), "ranges": ranges, "severity": severity}
        if ranges is not None:
            advisory["ranges"] = ranges
        if severity is not None:
            advisory["severity"] = severity
        advisory.setdefault("amendments", []).append(amendment)
        advisory["amended_day"] = day
        payload = {"advisory": _advisory_json(advisory)}
        self.store_response(caller, key, path, body, 200, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(200, payload)


@route("POST", "/advisories/([A-Za-z0-9_.:-]{1,64})/withdrawal")
def withdrawal_post(self, advisory_id, query=None):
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

        if advisory.get("withdrawn_day") is not None:
            payload = {"error": {"code": "withdrawn", "message": "advisory is withdrawn"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        advisory["withdrawn_day"] = day
        advisory["withdrawn_seq"] = next_seq()
        payload = {"advisory": _advisory_json(advisory)}
        self.store_response(caller, key, path, body, 200, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(200, payload)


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
        if set(body) - {"day", "since"}:
            return self.fail(422, "validation_failed", "body must carry only: day, since")
        if "day" not in body:
            return self.fail(422, "validation_failed", "day is required")
        day = body["day"]
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return self.fail(422, "validation_failed", "day must be an integer >= 0")
        since = body.get("since")
        if since is not None and (isinstance(since, bool) or not isinstance(since, int) or not (0 <= since <= day)):
            return self.fail(422, "validation_failed", "since must be an integer from 0 to the flag's day")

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

        if advisory.get("withdrawn_day") is not None:
            payload = {"error": {"code": "withdrawn", "message": "advisory is withdrawn"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        if advisory.get("exploited_day") is not None:
            payload = {"error": {"code": "already_exploited", "message": "advisory already flagged"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        if since is not None and since < advisory["published_day"]:
            payload = {"error": {"code": "before_publication", "message": "since is earlier than the advisory's published day"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        advisory["exploited_day"] = since if since is not None else day
        advisory["exploited_request_day"] = day
        advisory["exploited_seq"] = next_seq()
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
