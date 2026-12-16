#!/usr/bin/env python3
"""Exposure stage-1 service — W1 skeleton (builder-a).

A ThreadingHTTPServer app. Route table + load_parts() for the parts modules
(W2+), the shared helpers every part relies on (auth, validation, storage,
idempotency, stale-time), and the two W1-owned endpoints: GET /health and
POST /_test/reset (§4). Parts import `from app import route` and register their
own routes at import time; nothing serves until main() runs.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import socket
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

ROUTES = []  # (method, compiled path pattern, handler)
LOCK = threading.Lock()  # one process-wide lock for the store

_state = None  # loaded lazily at first request


# ---------------------------------------------------------------- storage

def default_state():
    return {
        "highest_day": 0,                       # §3: highest day accepted so far
        "teams": {},                            # team_id -> {"team_id", "token"}
        "deployments": {},                      # deployment_id -> record (§4/§8)
        "tokens": {},                           # token -> {"role", "team_id"}
        "held_ever": [],                        # every token ever granted (§5)
        "releases": {},                         # ecosystem -> {package -> {version_text: day}}
        "advisories": {},                       # advisory_id -> record
        "plans": {},                            # day (as string) -> {"day", "slots", "upgrades"}
        "idempotency": {},                      # caller_identity -> {key: {path, body, status, payload}}
        "exposures": [],                        # open exposures (§9): opened_day/fix_by never change
        "yanks": [],                            # list of {"ecosystem", "package", "version", "day"}
        "freezes": [],                          # list of {"deployment_id", "from", "until", "day"}
        "as_of_floor": 0,                      # int >= 0: as_of floor after a document import (stage-3)
        "seq": 0,                              # int: number of stored records (stage-4)
        "acceptances": [],                     # list of {"deployment_id", "advisory_id", "from", "until", "seq"} (stage-4)
    }


def _read_state_file():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("state file is not an object")
    except FileNotFoundError:
        return default_state()
    except (ValueError, OSError) as e:
        raise RuntimeError(f"state.json is unreadable: {e}") from e
    # Backfill keys added by stage 2 (yanks/freezes) for a state written before they
    # existed. Stage-2 state files always carry them; an import that predates them
    # gets them as empty lists.
    for key, default in default_state().items():
        if key not in data:
            data[key] = default
    return data


def load_state():
    global _state
    if _state is None:
        _state = _read_state_file()
    return _state


def save_state():
    """Atomic temp file + os.replace. Caller holds LOCK."""
    state = load_state()
    tmp = STATE_FILE + f".tmp.{os.getpid()}.{threading.get_ident()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_FILE)


def next_seq():
    """Stage-4: a global acceptance counter, one increment per stored record.
    Caller holds LOCK."""
    state = load_state()
    state["seq"] = state.get("seq", 0) + 1
    return state["seq"]


# ---------------------------------------------------------------- routing

def route(method, pattern):
    def add(handler):
        ROUTES.append((method, re.compile(pattern), handler))
        return handler
    return add


def find(method, target):
    """-> (handler, path groups, query, status). status is 0 on match, 404/405 otherwise."""
    try:
        url = urlsplit(target)
    except (ValueError, TypeError):
        return None, (), {}, 404
    try:
        query = parse_qs(url.query)
    except (ValueError, TypeError):
        query = {}
    status = 404
    for m, pattern, handler in ROUTES:
        match = pattern.fullmatch(url.path)
        if match:
            if m == method:
                return handler, match.groups(), query, 0
            status = 405
    return None, (), query, status


def load_parts(names):
    """Import each planned part. A part that is not written yet is skipped; a part that
    exists but throws on import fails loudly."""
    for name in names:
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as e:
            if not e.name or (e.name != name and not name.startswith(e.name + ".")):
                raise


# ---------------------------------------------------------------- validation

from versions import (
    ECOSYSTEMS, parse_ecosystem, parse_version, parse_range, range_contains,
    MAX_VERSION_LEN,
)  # stage-2 §Versions: per-ecosystem version machinery (re-exported for the parts)


def is_package_name(text):
    return isinstance(text, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", text) is not None


def is_id(text):
    return isinstance(text, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", text) is not None


def compare_version(a, b):
    return (a > b) - (a < b)


# ---------------------------------------------------------------- handler

# A declared body larger than this is rejected before a single byte is read (§4: a
# malformed body is 422 validation_failed). Large enough for any export/import or reset
# fixture the spec allows (§2: 20 teams, 300 deployments, 100 packages, 3,000 releases,
# 600 advisories, 30 packages per deployment, 180 days).
MAX_BODY = 10 * 1024 * 1024

# The per-request budget (§2): 1 s for normal calls, 10 s for the reset/import
# endpoints. setup() bounds a stalled connection at the same 10 s hard cap.
NORMAL_REQUEST_TIMEOUT = 1.0
TEST_REQUEST_TIMEOUT = 10.0


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "exposure"
    timeout = TEST_REQUEST_TIMEOUT  # hard cap per connection (§2)

    def log_message(self, *args):
        pass

    def setup(self):
        # Bound every request: a stalled client must never hold a thread past the cap.
        super().setup()
        try:
            self.connection.settimeout(self.timeout)
        except Exception:
            pass

    def handle_one_request(self):
        # One request per connection: a half-read body or a double response would
        # otherwise corrupt the next reply on the same socket (§4).
        self._responded = False
        try:
            super().handle_one_request()
        except Exception:
            # A request that failed before or during dispatch must still end cleanly,
            # not kill the thread. Log it so the server log shows what happened.
            traceback.print_exc()
            if not self._responded:
                try:
                    self.fail(500, "internal_error", "unexpected error")
                except Exception:
                    pass
        self.close_connection = True

    # ---- plumbing ----
    def send_json(self, status, payload=None):
        # Never send two responses on one connection.
        if getattr(self, "_responded", False):
            return
        self._responded = True
        try:
            body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        except (TypeError, ValueError):
            body = b""
        try:
            self.send_response(status)
            if body:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            if body:
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, socket.timeout, OSError):
                    pass
        except (BrokenPipeError, ConnectionResetError, socket.timeout, OSError):
            # The client is gone; nothing can be sent. Not worth a crash.
            pass
        self.close_connection = True

    def send_error(self, code, message=None, explain=None):
        # The stdlib skips the status line entirely when the request line was
        # unparseable (request_version defaults to HTTP/0.9), leaving raw headers with
        # no status line — never omit it.
        self.request_version = "HTTP/1.1"
        # BaseHTTPRequestHandler's default sends an HTML page. The service's contract
        # (§4) is the JSON error shape, so every stdlib-generated error goes through it.
        code_map = {
            400: "bad_request",
            408: "bad_request",
            413: "validation_failed",
            416: "bad_request",
            429: "bad_request",
            421: "bad_request",
            431: "bad_request",
            500: "internal_error",
            501: "method_not_allowed",
            505: "bad_request",
        }
        code_name = code_map.get(code, "bad_request")
        short = str(message)[:200] if message else code_name
        try:
            self.send_json(code, {"error": {"code": code_name, "message": short}})
        except Exception:
            pass

    def fail(self, status, code, message=None):
        self.send_json(status, {"error": {"code": code, "message": (message or code)[:500]}})

    def read_body(self):
        """The raw request body. Sends the 422 and returns None when the body cannot be
        read or is not shaped as a JSON-carried request (§4: a malformed body is
        422 validation_failed)."""
        header = self.headers.get("Content-Length")
        if header is None:
            # No Content-Length header: for POST the body is empty.
            return b""
        header = header.strip()
        try:
            length = int(header)
        except (ValueError, OverflowError):
            self.fail(422, "validation_failed", "malformed Content-Length")
            return None
        if length < 0 or length > MAX_BODY:
            self.fail(422, "validation_failed", "body too large")
            return None
        try:
            path = urlsplit(self.path).path
        except Exception:
            path = ""
        budget = TEST_REQUEST_TIMEOUT if path.startswith("/_test/") else NORMAL_REQUEST_TIMEOUT
        deadline = time.monotonic() + budget
        raw = b""
        while len(raw) < length:
            remaining = length - len(raw)
            time_left = deadline - time.monotonic()
            if time_left <= 0:
                self.fail(422, "validation_failed", "request body incomplete")
                return None
            try:
                self.connection.settimeout(time_left)
            except Exception:
                pass
            try:
                chunk = self.rfile.read(remaining)
            except (socket.timeout, TimeoutError):
                self.fail(422, "validation_failed", "request body incomplete")
                return None
            except (BrokenPipeError, ConnectionResetError, OSError):
                return None  # the client went away mid-body; nothing to send
            if not chunk:
                self.fail(422, "validation_failed", "request body incomplete")
                return None
            raw += chunk
        return raw

    def body_json(self):
        """The JSON object in the request body. A non-object or non-JSON body is the
        caller's 422 validation_failed (§4). Sends the 422 and returns None on failure."""
        raw = self.read_body()
        if raw is None:
            return None
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except ValueError:
            self.fail(422, "validation_failed", "body is not JSON")
            return None
        if not isinstance(parsed, dict):
            self.fail(422, "validation_failed", "body must be a JSON object")
            return None
        return parsed

    def caller(self):
        """-> {"role", "token", "team_id"} or None (§5)."""
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return None
        token = auth[len("Bearer "):].strip()
        if not token:
            return None
        state = load_state()
        rec = state["tokens"].get(token)
        if rec is None:
            return None
        return {"role": rec["role"], "token": token, "team_id": rec.get("team_id")}

    def caller_identity(self, caller):
        """§12: the caller, not its token — keys survive a token refresh."""
        if caller["role"] == "team":
            # A team grant without a team_id should never happen, but it must not crash.
            team_id = caller.get("team_id") or caller.get("token") or "unknown"
            return "team:" + team_id
        return caller["role"]

    def check_day(self, day):
        """§3 stale_time: returns True, or sends 409 and returns False."""
        state = load_state()
        if isinstance(day, bool) or not isinstance(day, int):
            self.fail(422, "validation_failed", "day must be an integer >= 0")
            return False
        if day < 0:
            self.fail(422, "validation_failed", "day must be an integer >= 0")
            return False
        if day < state["highest_day"]:
            self.fail(409, "stale_time", f"day {day} is below the highest accepted day {state['highest_day']}")
            return False
        return True

    def set_highest_day(self, day):
        state = load_state()
        if day > state["highest_day"]:
            state["highest_day"] = day

    def idempotency_key(self):
        """§12: the Idempotency-Key header, or a 422 and None."""
        key = self.headers.get("Idempotency-Key")
        if key is None or not (1 <= len(key) <= 200):
            self.fail(422, "validation_failed", "Idempotency-Key must be 1-200 characters")
            return None
        return key

    def replay_or_fresh(self, caller, key, path, body):
        """§12: a repeated (caller-scoped key + same body on the same path) returns the
        first response again. Returns (replay_status, replay_payload) to replay as-is,
        ("stop",) when a response was already sent (422 missing key / 409 reuse), or None to proceed.
        Caller holds LOCK; caller passes the parsed body."""
        state = load_state()
        entry = state["idempotency"].get(self.caller_identity(caller), {}).get(key)
        if entry is None:
            return None
        if entry["path"] == path and entry["body"] == body:
            return entry["status"], entry["payload"]
        self.fail(409, "idempotency_key_reuse")
        return ("stop",)

    def store_response(self, caller, key, path, body, status, payload):
        """§12: the first response (including refusals) is stored and replayed later."""
        state = load_state()
        caller_id = self.caller_identity(caller)
        state["idempotency"].setdefault(caller_id, {})[key] = {
            "path": path,
            "body": body,
            "status": status,
            "payload": payload,
        }

    # ---- dispatch ----
    def _dispatch(self, method):
        try:
            handler, groups, query, status = find(method, self.path)
            if handler is None:
                if status == 405:
                    self.fail(405, "method_not_allowed")
                else:
                    self.fail(404, "not_found")
                return
            try:
                handler(self, *groups, query=query)
            except Exception:
                # A part that fails must never take the service down with it. Log it,
                # then answer 500 only if nothing has been sent yet (§4).
                traceback.print_exc()
                if not getattr(self, "_responded", False):
                    self.fail(500, "internal_error", "unexpected error")
        except Exception:
            traceback.print_exc()
            if not getattr(self, "_responded", False):
                try:
                    self.fail(500, "internal_error", "unexpected error")
                except Exception:
                    pass

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PATCH(self):
        self._dispatch("PATCH")


# ---------------------------------------------------------------- W1 routes

@route("GET", "/health")
def health(self, query=None):
    self.send_json(200, {"status": "ok"})


@route("POST", "/_test/reset")
def test_reset(self, query=None):
    data = self.body_json()
    if data is None:
        return
    with LOCK:
        state = load_state()
        error = self._validate_fixture(data)
        if error is not None:
            self.fail(422, "validation_failed", error)
            return
        state.clear()
        state.update(_fixture_state(data))
        save_state()
        self.send_json(204, None)


def _fixture_state(data):
    """Build the reset state: teams/deployments/tokens from the fixture; everything else
    cleared (§4). Tokens (teams + feed/scanner/ops) become the caller tokens."""
    teams = {}
    deployments = {}
    tokens = {}
    held_ever = []
    for team in data["teams"]:
        teams[team["team_id"]] = {"team_id": team["team_id"], "token": team["token"]}
        tokens[team["token"]] = {"role": "team", "team_id": team["team_id"]}
        held_ever.append(team["token"])
    for dep in data["deployments"]:
        deployments[dep["deployment_id"]] = {
            "deployment_id": dep["deployment_id"],
            "team_id": dep["team_id"],
            "criticality": dep["criticality"],
            "windows": list(dep["windows"]),
            "base_criticality": dep["criticality"],
            "base_windows": list(dep["windows"]),
            "packages": [],
            "last_scan_day": None,
            "changes": [],  # list of {"day", "criticality"?, "windows"?} (§8)
        }
    feed, scanner, ops = data["feed_token"], data["scanner_token"], data["ops_token"]
    for token, role in ((feed, "feed"), (scanner, "scanner"), (ops, "ops")):
        tokens[token] = {"role": role, "team_id": None}
        held_ever.append(token)
    return {
        "highest_day": 0,
        "teams": teams,
        "deployments": deployments,
        "tokens": tokens,
        "held_ever": sorted(set(held_ever)),
        "releases": {},
        "advisories": {},
        "plans": {},
        "idempotency": {},
        "exposures": [],
        "yanks": [],
        "freezes": [],
        "seq": 0,
        "acceptances": [],
    }


def _validate_fixture(self, data):
    """Returns a short error string (→ 422) or None. §4: exact field names, unique ids and
    tokens, criticality 1–5, windows non-empty/distinct/0–6, every deployment's team is a listed team."""
    if not isinstance(data, dict):
        return "body must be a JSON object"
    if set(data) != {"teams", "deployments", "feed_token", "scanner_token", "ops_token"}:
        return "body must carry exactly teams, deployments, feed_token, scanner_token and ops_token"
    teams, deployments = data["teams"], data["deployments"]
    if not isinstance(teams, list):
        return "teams must be a list"
    if not isinstance(deployments, list):
        return "deployments must be a list"
    for key in ("feed_token", "scanner_token", "ops_token"):
        token = data[key]
        if not isinstance(token, str) or not token.strip():
            return f"{key} must be a non-empty string"
    seen_tokens = set()
    team_ids = set()
    for team in teams:
        if not isinstance(team, dict):
            return "teams entries must be objects"
        if set(team) != {"team_id", "token"}:
            return "teams entries must carry exactly team_id and token"
        tid, tok = team["team_id"], team["token"]
        if not is_id(tid):
            return f"invalid team_id {tid!r}"
        if not isinstance(tok, str) or not tok.strip():
            return "team tokens must be non-empty strings"
        if tid in team_ids:
            return f"duplicate team_id {tid!r}"
        if tok in seen_tokens:
            return f"duplicate token {tok!r}"
        team_ids.add(tid)
        seen_tokens.add(tok)
    for key in ("feed_token", "scanner_token", "ops_token"):
        tok = data[key]
        if tok in seen_tokens:
            return f"duplicate token {tok!r}"
        seen_tokens.add(tok)
    seen_ids = set(team_ids)
    for dep in deployments:
        if not isinstance(dep, dict):
            return "deployments entries must be objects"
        if set(dep) != {"deployment_id", "team_id", "criticality", "windows"}:
            return "deployments entries must carry exactly deployment_id, team_id, criticality and windows"
        did, tid, crit, windows = dep["deployment_id"], dep["team_id"], dep["criticality"], dep["windows"]
        if not is_id(did):
            return f"invalid deployment_id {did!r}"
        if did in seen_ids:
            return f"duplicate id {did!r}"
        seen_ids.add(did)
        if not is_id(tid):
            return f"invalid team_id {tid!r}"
        if tid not in team_ids:
            return f"unknown team_id {tid!r}"
        if isinstance(crit, bool) or not isinstance(crit, int):
            return "criticality must be an integer"
        if not (1 <= crit <= 5):
            return "criticality must be 1-5"
        if not isinstance(windows, list) or not windows:
            return "windows must be a non-empty list"
        for w in windows:
            if isinstance(w, bool) or not isinstance(w, int):
                return "windows entries must be integers 0-6"
            if not (0 <= w <= 6):
                return "windows entries must be integers 0-6"
        if len(set(windows)) != len(windows):
            return "windows must be distinct"
    return None


# method dispatch on self; reset/health handlers are registered above by decorator
Handler._validate_fixture = _validate_fixture


def main():
    """Serve on PORT (default 8080) until killed."""
    if __name__ == "__main__":
        # Parts import `from app import ...`. When app.py is run directly, this __main__
        # module is a *different* copy from the `app` module — alias it so parts register
        # into the same ROUTES the server dispatches on.
        import sys
        sys.modules.setdefault("app", sys.modules["__main__"])
    port = int(os.environ.get("PORT", "8080"))  # the harness sets PORT
    print(f"listening on 0.0.0.0:{port}", flush=True)
    load_parts([
        "parts.releases",
        "parts.advisories",
        "parts.deployments",
        "parts.exposures",
        "parts.tokens",
        "parts.plans",
        "parts.summary",
        "parts.state_transfer",
        "parts.yanks",
        "parts.dashboard",
        "parts.acceptances",
    ])
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
