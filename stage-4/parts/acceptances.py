"""POST /acceptances — stage 4 (builder-b, W4): accepted risk.

Team (own deployments) or ops. Body: exactly {"deployment_id", "advisory_id",
"until", "day"}. `until` is a day, at least `day` (else 422 validation_failed).
`day` follows the normal (non-scan) §3 rule. Idempotency-Key required (§12).

An unknown deployment, or another team's to a team, is 404 not_found — checked
before the advisory. An advisory to which the deployment has no open exposure,
including an unknown one, is 409 not_exposed (checked against the current
derived exposures — open at the current end of the timeline). 201
{"acceptance": {"deployment_id", "advisory_id", "from", "until"}} — `from` is
the day the request carried, stored in state["acceptances"] with seq.
"""
from urllib.parse import urlsplit

from app import (
    route, load_state, save_state, LOCK, next_seq,
    is_id,
)
from parts import exposures_core


@route("POST", "/acceptances")
def acceptances_post(self, query=None):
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
        if set(body) != {"deployment_id", "advisory_id", "until", "day"}:
            return self.fail(422, "validation_failed", "body must carry exactly: deployment_id, advisory_id, until, day")

        deployment_id, advisory_id = body["deployment_id"], body["advisory_id"]
        if not is_id(deployment_id) or not is_id(advisory_id):
            return self.fail(422, "validation_failed", "bad deployment_id or advisory_id")
        for value, label in ((body["until"], "until"), (body["day"], "day")):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                return self.fail(422, "validation_failed", f"{label} must be an integer >= 0")
        if body["until"] < body["day"]:
            return self.fail(422, "validation_failed", "until must be >= day")

        key = self.idempotency_key()
        if key is None:
            return
        replay = self.replay_or_fresh(caller, key, path, body)
        if replay is not None:
            if replay == ("stop",):
                return
            return self.send_json(replay[0], replay[1])
        if not self.check_day(body["day"]):
            return

        state = load_state()
        dep = state["deployments"].get(deployment_id)
        if dep is None:
            payload = {"error": {"code": "not_found", "message": "unknown deployment"}}
            self.store_response(caller, key, path, body, 404, payload)
            save_state()
            return self.send_json(404, payload)
        if caller["role"] == "team" and dep.get("team_id") != caller["team_id"]:
            payload = {"error": {"code": "not_found", "message": "unknown deployment"}}
            self.store_response(caller, key, path, body, 404, payload)
            save_state()
            return self.send_json(404, payload)

        # the advisory check: the deployment has an open exposure to it,
        # open at the current end of the timeline (unknown advisory included)
        open_list = exposures_core.open_exposures(state, state["highest_day"])
        if not any(e["deployment_id"] == deployment_id and e["advisory_id"] == advisory_id
                   for e in open_list):
            payload = {"error": {"code": "not_exposed", "message": "no open exposure to this advisory"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        acceptance = {
            "deployment_id": deployment_id,
            "advisory_id": advisory_id,
            "from": body["day"],
            "until": body["until"],
            "seq": next_seq(),
        }
        state.setdefault("acceptances", []).append(acceptance)
        payload = {"acceptance": {
            "deployment_id": acceptance["deployment_id"],
            "advisory_id": acceptance["advisory_id"],
            "from": acceptance["from"],
            "until": acceptance["until"],
        }}
        self.store_response(caller, key, path, body, 201, payload)
        self.set_highest_day(body["day"])
        save_state()
        return self.send_json(201, payload)
