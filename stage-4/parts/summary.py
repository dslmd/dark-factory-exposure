"""GET /summary — stage 4 (builder-b, W2): moment-based reads over the core.

`day` = `as_of`. open_exposures counts the derived exposures open at the
end of the day read; `overdue` counts those not accepted on the day read
with the day read > fix_by; `exploited_open` counts those with
exploited_day ≤ the day read (in the world the prefix describes); `risk`
sums weight(...) on the day read (weight 0 on accepted days). `known` is
validated as in GET /exposures (checked after as_of, after `after`/`limit`
— here there is no after/limit): `as_of <= known <= highest accepted day`
and `known` without `as_of` is 422 validation_failed.
"""
import re
from urllib.parse import urlsplit, parse_qs

from app import route, load_state, LOCK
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


def _parse_day_param(self, raw_name, state):
    raw = _raw_param(self, raw_name)
    if raw is None:
        return None
    if not isinstance(raw, str) or re.fullmatch(r"[0-9]+", raw) is None:
        self.fail(422, "validation_failed", f"{raw_name} must be a day (an integer >= 0)")
        return False
    day = int(raw)
    floor = max(state.get("as_of_floor", 0), 0)
    if day < floor or day > state["highest_day"]:
        self.fail(422, "validation_failed", f"{raw_name} must be a day between {floor} and {state['highest_day']}")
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
        as_of = _parse_day_param(self, "as_of", state)
        if as_of is False:
            return
        known = _parse_day_param(self, "known", state)
        if known is False:
            return
        if known is not None:
            if as_of is None:
                return self.fail(422, "validation_failed", "known requires as_of")
            if known < as_of:
                return self.fail(422, "validation_failed", "known must be >= as_of")

        day = as_of if as_of is not None else state["highest_day"]
        open_list = exposures_core.open_exposures(state, day, known)

        open_exposures = 0
        overdue = 0
        exploited_open = 0
        risk = 0
        for exposure in open_list:
            open_exposures += 1
            if exposure.get("overdue"):
                overdue += 1
            if exposure.get("exploited"):
                exploited_open += 1
            risk += exposures_core.weight(state, exposure, day, known)

        payload = {
            "day": day,
            "open_exposures": open_exposures,
            "overdue": overdue,
            "exploited_open": exploited_open,
            "risk": risk,
        }
        self.send_json(200, payload)
