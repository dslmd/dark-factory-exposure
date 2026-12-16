"""GET /exposures — stage 2: ecosystems. Spec §9 / §Ecosystems.

Open exposures, ordered by deployment_id then advisory_id. Team sees only its own
deployments' exposures; ops sees all. Optional query params: deployment_id (only that
deployment's; 404 unknown or another team's), ecosystem (only that ecosystem; any other
value is 422), limit (1-500, default 100; 422 out of range), after ("<deploy>/<advisory>";
422 if not two ids joined by /).
"""
from app import route, load_state, LOCK, is_id, parse_ecosystem


def _advisory_by_id(state, advisory_id):
    return state["advisories"].get(advisory_id)


def _exposure_json(e, state):
    advisory = _advisory_by_id(state, e["advisory_id"])
    return {
        "deployment_id": e["deployment_id"],
        "advisory_id": e["advisory_id"],
        "ecosystem": e["ecosystem"],
        "package": e["package"],
        "version": e["version"],
        "opened_day": e["opened_day"],
        "fix_by": e["fix_by"],
        "exploited": advisory is not None and advisory["exploited_day"] is not None,
        "overdue": state["highest_day"] > e["fix_by"],
    }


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

        raw_dep = query.get("deployment_id", [None])[0]
        if raw_dep is not None:
            dep = state["deployments"].get(raw_dep)
            if dep is None:
                return self.fail(404, "not_found", "unknown deployment")
            if caller["role"] == "team" and dep["team_id"] != caller["team_id"]:
                return self.fail(404, "not_found", "unknown deployment")

        open_list = [e for e in state["exposures"] if e["closed_day"] is None]
        if raw_dep is not None:
            open_list = [e for e in open_list if e["deployment_id"] == raw_dep]
        if raw_eco is not None:
            open_list = [e for e in open_list if e["ecosystem"] == raw_eco]
        if caller["role"] == "team":
            open_list = [e for e in open_list if state["deployments"].get(e["deployment_id"], {}).get("team_id") == caller["team_id"]]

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

        return self.send_json(200, {
            "exposures": [_exposure_json(e, state) for e in page],
            "has_more": bool(rest),
        })
