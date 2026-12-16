"""GET /summary — W5 (builder-a), §11.

Ops reads the fleet as of the highest accepted day: open_exposures, overdue,
exploited_open and the risk (the sum of the weights of the open exposures).
"""
from app import route, load_state, LOCK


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
        day = state["highest_day"]

        open_exposures = 0
        overdue = 0
        exploited_open = 0
        risk = 0

        for exp in state.get("exposures", []):
            if exp.get("closed_day") is not None:
                continue
            dep = state["deployments"].get(exp["deployment_id"])
            adv = state["advisories"].get(exp["advisory_id"])
            if dep is None or adv is None:
                continue
            open_exposures += 1
            exploited_day = adv.get("exploited_day")
            if exploited_day is not None:
                exploited_open += 1
            if day > exp["fix_by"]:
                overdue += 1
                factor = 5
            else:
                factor = 1
            crit = _criticality_on(dep, day)
            severity = adv.get("severity", 0)
            weight = crit * severity * factor
            if exploited_day is not None and exploited_day <= day:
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
