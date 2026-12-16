"""GET /exposures — stage 4 (builder-b, W2): moment-based reads over the core.

Keeps the stage-3 shape and parameters; gains `known` alongside `as_of`:
`known` is a day from `as_of` up to the highest accepted day (at least
`as_of_floor`), else 422 validation_failed, checked after limit, after,
as_of and deployment_id; `known` without `as_of` is 422 validation_failed.

With `known`, the response shows day `as_of` as the service knew it at the
end of day `known` — as if the only requests made were those it accepted
before it first accepted a request with a day greater than `known`. Without
`known`, the response shows the day `as_of` (or the highest accepted day) as
the service knew it now — including what a late scan received afterwards
says about it (no prefix filter). Every other query parameter applies as
without `as_of`.

Everything comes from the moment core (parts/exposures_core.py); the handler
never recomputes.
"""
import re
from urllib.parse import urlsplit, parse_qs

from app import route, load_state, LOCK, is_id, parse_ecosystem
from parts import exposures_core


def _raw_param(self, raw_name):
    """The raw value from the query string, or None when the parameter is absent.
    parse_qs drops present-but-empty values, so presence is read from the raw
    query (keep_blank_values=True): "" is returned for a present-but-empty value."""
    try:
        raw = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get(raw_name)
    except Exception:
        return None
    if raw is None:
        return None
    return raw[0] if raw else ""


def _parse_day_param(self, name, query, state, label="day"):
    """-> (int value, is_present) ; sends 422 and returns False on failure.
    Returns None when the parameter is absent."""
    raw = _raw_param(self, name)
    if raw is None:
        return None
    if not isinstance(raw, str) or re.fullmatch(r"[0-9]+", raw) is None:
        self.fail(422, "validation_failed", f"{name} must be a day (an integer >= 0)")
        return False
    day = int(raw)
    floor = max(state.get("as_of_floor", 0), 0)
    if day < floor or day > state["highest_day"]:
        self.fail(422, "validation_failed", f"{name} must be a day between {floor} and {state['highest_day']}")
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

        as_of = _parse_day_param(self, "as_of", query, state)
        if as_of is False:
            return

        raw_dep = query.get("deployment_id", [None])[0]
        if raw_dep is not None:
            dep = state["deployments"].get(raw_dep)
            if dep is None:
                return self.fail(404, "not_found", "unknown deployment")
            if caller["role"] == "team" and dep["team_id"] != caller["team_id"]:
                return self.fail(404, "not_found", "unknown deployment")

        known = _parse_day_param(self, "known", query, state)
        if known is False:
            return
        if known is not None:
            if as_of is None:
                return self.fail(422, "validation_failed", "known requires as_of")
            if known < as_of:
                return self.fail(422, "validation_failed", "known must be >= as_of")

        day = as_of if as_of is not None else state["highest_day"]
        open_list = exposures_core.open_exposures(state, day, known)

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

        items = [{
            "deployment_id": e["deployment_id"],
            "advisory_id": e["advisory_id"],
            "ecosystem": e["ecosystem"],
            "package": e["package"],
            "version": e["version"],
            "via": e["via"],
            "opened_day": e["opened_day"],
            "fix_by": e["fix_by"],
            "exploited": e["exploited"],
            "overdue": e["overdue"],
            "accepted_until": e["accepted_until"],
        } for e in page]

        return self.send_json(200, {"exposures": items, "has_more": bool(rest)})
