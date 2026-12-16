"""POST /releases (feed). Spec §6.

A package exists once it has a release. Releasing a package and version that are
already released is 409 already_released. The (package, version) pair is stored
under state["releases"][package][version] = day.
"""
from urllib.parse import urlsplit

from app import route, load_state, save_state, LOCK, is_package_name, parse_version


@route("POST", "/releases")
def releases_post(self, query=None):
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
        if set(body) != {"package", "version", "day"}:
            return self.fail(422, "validation_failed", "body must carry exactly: package, version, day")

        package, version, day = body["package"], body["version"], body["day"]
        if not is_package_name(package):
            return self.fail(422, "validation_failed", "bad package name")
        if parse_version(version) is None:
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
        if version in state["releases"].get(package, {}):
            payload = {"error": {"code": "already_released", "message": "already released"}}
            self.store_response(caller, key, path, body, 409, payload)
            save_state()
            return self.send_json(409, payload)

        state["releases"].setdefault(package, {})[version] = day
        payload = {"release": {"package": package, "version": version, "day": day}}
        self.store_response(caller, key, path, body, 201, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(201, payload)
