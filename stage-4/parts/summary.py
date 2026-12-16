"""GET /summary — stage 3 (builder-b, W4). §11 + stage-3 §Reading the past.

Ops reads the fleet as of the highest accepted day, or as of the day `as_of`
names: the exposures open at the end of that day (opened_day <= as_of and
closed_day is None or closed_day > as_of), the summary's `day` is `as_of`,
and the counts and risk are worked out from those exposures with weights on
that day (criticality on that day, exploited_day <= as_of, as_of > fix_by).
`as_of` is an integer from 0 to the highest accepted day, at least the
import floor (`as_of_floor`); anything else is 422 validation_failed.
"""
import re
from urllib.parse import urlsplit, parse_qs

from app import route, load_state, LOCK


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
    """-> as_of int or None (no as_of given); sends 422 and returns False."""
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


@route("GET", "/summary")
def get_summary(self, query=None):
    caller = self.caller()
    if caller is None:
        self.fail(401, "unauthenticated")
        return
    if caller["role"] != "ops":
        self.fail(403, "forbidden")
        return

    with LOCK:
        state = load_state()
        as_of = _parse_as_of(self, query, state)
        if as_of is False:
            return
        day = as_of if as_of is not None else state["highest_day"]

        open_exposures = 0
        overdue = 0
        exploited_open = 0
        risk = 0

        for exp in state.get("exposures", []):
            opened = exp.get("opened_day")
            if opened is None or opened > day:
                continue
            closed = exp.get("closed_day")
            if closed is not None and closed <= day:
                continue
            dep = state["deployments"].get(exp["deployment_id"])
            adv = state["advisories"].get(exp["advisory_id"])
            if dep is None or adv is None:
                continue
            open_exposures += 1
            exploited_day = adv.get("exploited_day")
            exploited = exploited_day is not None and exploited_day <= day
            if exploited:
                exploited_open += 1
            if day > exp["fix_by"]:
                overdue += 1
                factor = 5
            else:
                factor = 1
            crit = _criticality_on(dep, day)
            severity = adv.get("severity", 0)
            weight = crit * severity * factor
            if exploited:
                weight *= 10
            risk += weight

        payload = {
            "day": day,
            "open_exposures": open_exposures,
            "overdue": overdue,
            "exploited_open": exploited_open,
            "risk": risk,
        }
        self.send_json(200, payload)


def _criticality_on(dep, day):
    crit = dep.get("base_criticality", dep.get("criticality", 3))
    for ch in sorted(dep.get("changes", []), key=lambda c: c.get("day", 0)):
        if ch.get("day", 0) > day:
            break
        if "criticality" in ch:
            crit = ch["criticality"]
    return crit
