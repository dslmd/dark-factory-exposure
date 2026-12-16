"""POST /yanks (feed) — stage 2: yanked releases. Spec §Yanked releases.

Body: {"ecosystem"?, "package", "version", "day"}. The answer names the released
version as it was released. A version that was not released is 409 unknown_release;
an already-yanked release is 409 already_yanked. Idempotency-Key §12 required.
"""
from urllib.parse import urlsplit

from app import route, load_state, save_state, LOCK, is_package_name
from app import parse_version, parse_ecosystem

ALLOWED_KEYS = {"ecosystem", "package", "version", "day"}


@route("POST", "/yanks")
def yanks_post(self, query=None):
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
            return self.fail(422, "validation_failed", "body must carry only: ecosystem, package, version, day")
        for key in ("package", "version", "day"):
            if key not in body:
                return self.fail(422, "validation_failed", "body must carry: package, version, day (ecosystem optional)")

        ecosystem = body.get("ecosystem", "plain")
        if not isinstance(ecosystem, str) or parse_ecosystem(ecosystem) is None:
            return self.fail(422, "validation_failed", "ecosystem must be one of: plain, wren, heron, crane")

        package, version, day = body["package"], body["version"], body["day"]
        if not is_package_name(package):
            return self.fail(422, "validation_failed", "bad package name")
        if parse_version(version, ecosystem) is None:
            return self.fail(422, "validation_failed", "bad version")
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
        released = state["releases"].get(ecosystem, {}).get(package, {})
        released_text = None
        for text in released:
            if parse_version(text, ecosystem) == parse_version(version, ecosystem):
                released_text = text
                break
        if released_text is None:
            payload = {"error": {"code": "unknown_release", "message": "package and version not released"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        for yank in state.setdefault("yanks", []):
            if yank["ecosystem"] == ecosystem and yank["package"] == package:
                if parse_version(yank["version"], ecosystem) == parse_version(version, ecosystem):
                    payload = {"error": {"code": "already_yanked", "message": "already yanked"}}
                    self.store_response(caller, key, path, body, 409, payload)
                    save_state()
                    return self.send_json(409, payload)

        yank = {"ecosystem": ecosystem, "package": package, "version": released_text, "day": day}
        state["yanks"].append(yank)
        payload = {"yank": yank}
        self.store_response(caller, key, path, body, 200, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(200, payload)
