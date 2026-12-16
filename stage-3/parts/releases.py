"""POST /releases (feed) — stage 3: requires. Spec §Requirements (stage-3) / stage-2
§Versions / §6.

A package is its ecosystem and its name together: libz in wren and libz in crane are
two packages, each with its own releases. Body is {"ecosystem"?, "package", "version",
"day", "requires"?}; without ecosystem the package is in plain. A release may carry
"requires": a list of up to 10 requirements, each naming another package of the same
ecosystem and a range of its versions. A release without "requires" requires nothing.

Releases are stored nested
state["releases"][ecosystem][package] = {version_text_as_released:
{"day": day, "requires": [{"package": ..., "range": {"introduced": ..., "fixed": ...}}]}};
the record always shows "requires", [] when the release requires nothing. Re-releasing
the same version (same key, written differently) is 409 already_released.
"""
from urllib.parse import urlsplit

from app import route, load_state, save_state, LOCK, is_package_name
from app import parse_version, parse_ecosystem
from parts import deps

ALLOWED_KEYS = {"ecosystem", "package", "version", "day", "requires"}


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
        if set(body) - ALLOWED_KEYS:
            return self.fail(422, "validation_failed", "body must carry only: ecosystem, package, version, day, requires")
        for key in ("package", "version", "day"):
            if key not in body:
                return self.fail(422, "validation_failed", "body must carry: package, version, day (ecosystem optional, requires optional)")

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

        # requires: absent means the release requires nothing; present means it is
        # validated and stored as published.
        if "requires" not in body:
            requires = []
        else:
            requires, error = deps.validate_requires(body["requires"], ecosystem, package)
            if error is not None:
                return self.fail(422, "validation_failed", error)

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
        versions = state["releases"].setdefault(ecosystem, {}).setdefault(package, {})
        for existing_text in list(versions):
            if parse_version(existing_text, ecosystem) == parse_version(version, ecosystem):
                payload = {"error": {"code": "already_released", "message": "already released"}}
                self.store_response(caller, key, path, body, 409, payload)
                save_state()
                return self.send_json(409, payload)

        versions[version] = {"day": day, "requires": requires}
        payload = {"release": {"ecosystem": ecosystem, "package": package, "version": version, "day": day, "requires": requires}}
        self.store_response(caller, key, path, body, 201, payload)
        self.set_highest_day(day)
        save_state()
        return self.send_json(201, payload)
