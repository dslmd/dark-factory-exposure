"""POST /tokens — W2 (builder-a), §5.

Ops gives the feed, the scanner or a team a new token. The body carries exactly one
caller-identifying key plus `token` and `day`: `team_id` (a team grant, the spec's
example shape) or `role` with value `feed`/`scanner` (a feed/scanner grant); the literal
keys `feed` and `scanner` are also accepted as feed/scanner grants (the spec names them).
Anything else is 422. An unknown team is 404. A token any caller holds or has held is
409 token_taken. From then on the caller's old token is unknown and the new one acts as
that caller. Idempotency-Key required (§12).
"""
from app import route, is_id, load_state, save_state, LOCK


@route("POST", "/tokens")
def post_tokens(self, query=None):
    caller = self.caller()
    if caller is None:
        self.fail(401, "unauthenticated")
        return
    if caller["role"] != "ops":
        self.fail(403, "forbidden")
        return

    path = "/tokens"
    data = self.body_json()
    if data is None:
        return

    with LOCK:
        kind, team_id, token, day, error = _validate(data)
        if error is not None:
            self.fail(422, "validation_failed", error)
            return

        # the repeated key (§12), before stale_time
        key = self.idempotency_key()
        if key is None:
            return
        replay = self.replay_or_fresh(caller, key, path, data)
        if replay is not None:
            if replay == ("stop",):
                return
            replay_status, replay_payload = replay
            self.send_json(replay_status, replay_payload)
            return

        state = load_state()

        # stale_time (§3)
        if not self.check_day(day):
            self.store_response(caller, key, path, data, 409,
                               {"error": {"code": "stale_time", "message": f"day {day} is below the highest accepted day {load_state()['highest_day']}"}})
            save_state()
            return

        # the state the request needs (§5)
        if kind == "team" and team_id not in state["teams"]:
            self.fail(404, "not_found", f"unknown team_id {team_id!r}")
            self.store_response(caller, key, path, data, 404,
                               {"error": {"code": "not_found", "message": f"unknown team_id {team_id!r}"}})
            save_state()
            return
        held = set(state["tokens"]) | set(state["held_ever"])
        if token in held:
            self.fail(409, "token_taken", "token is already held or has been held")
            self.store_response(caller, key, path, data, 409,
                               {"error": {"code": "token_taken", "message": "token is already held or has been held"}})
            save_state()
            return

        # the grant (§5): the caller's old token is unknown and the new one acts as that caller
        if kind == "team":
            old_tokens = [t for t, rec in list(state["tokens"].items())
                          if rec["role"] == "team" and rec.get("team_id") == team_id]
        else:
            old_tokens = [t for t, rec in list(state["tokens"].items())
                          if rec["role"] == kind]
        for old in old_tokens:
            state["tokens"].pop(old, None)
        state["tokens"][token] = {"role": kind, "team_id": team_id if kind == "team" else None}
        state["held_ever"] = sorted(set(state["held_ever"]) | {token})
        self.set_highest_day(day)
        payload = {"token": {"team_id": team_id if kind == "team" else None, "day": day}}
        self.store_response(caller, key, path, data, 200, payload)
        save_state()
        self.send_json(200, payload)


def _validate(data):
    """Returns (kind, team_id, token, day, error). The body carries exactly one
    caller-identifying key plus token and day: `team_id` (team grant) or `role` with
    value feed/scanner (feed/scanner grant); the literal keys feed/scanner are also
    accepted as feed/scanner grants. Anything else is 422."""
    if not isinstance(data, dict):
        return None, None, None, None, "body must be a JSON object"

    grant_keys = [k for k in ("team_id", "role", "feed", "scanner") if k in data]
    if len(grant_keys) != 1:
        return None, None, None, None, "body must carry exactly one caller-identifying key (team_id, role, feed or scanner) plus token and day"

    key = grant_keys[0]
    if key == "team_id":
        kind = "team"
        team_id = data["team_id"]
        if not isinstance(team_id, str) or not is_id(team_id):
            return None, None, None, None, f"invalid team_id {team_id!r}"
    elif key == "role":
        kind = data["role"]
        if kind not in ("feed", "scanner"):
            return None, None, None, None, "role must be feed or scanner"
        team_id = None
    elif key == "feed":
        kind = "feed"
        team_id = None
    else:
        kind = "scanner"
        team_id = None

    if set(data) != {key} | {"token", "day"}:
        return None, None, None, None, "body must carry exactly one caller-identifying key plus token and day"

    token = data.get("token")
    day = data.get("day")
    if not isinstance(token, str) or not token.strip():
        return None, None, None, None, "token must be a non-empty string"
    if isinstance(day, bool) or not isinstance(day, int) or day < 0:
        return None, None, None, None, "day must be an integer >= 0"
    return kind, team_id, token, day, None
