"""GET /_test/export and POST /_test/import — W6 (builder-a), §13.

The export returns a JSON document from which the import restores the service: the
teams, deployments and tokens of the reset, every release, advisory, scan, change, new
token, exposure and plan, the highest accepted day, and the completed §12 responses.
A successful import returns 204 and the service behaves as the exporting one would have.
An import of a document the service did not produce is 422 validation_failed and changes
nothing (the format marker is the discrimination).
"""
from app import route, load_state, save_state, LOCK

FORMAT = "exposure-stage-1"
VERSION = 1
STATE_SECTIONS = (
    "highest_day", "teams", "deployments", "tokens", "held_ever",
    "releases", "advisories", "plans", "idempotency", "exposures",
)


@route("GET", "/_test/export")
def test_export(self, query=None):
    with LOCK:
        state = load_state()
        payload = {"format": FORMAT, "version": VERSION, "state": state}
        self.send_json(200, payload)


@route("POST", "/_test/import")
def test_import(self, query=None):
    data = self.body_json()
    if data is None:
        return

    with LOCK:
        state = _validate_document(data)
        if state is None:
            self.fail(422, "validation_failed", "document is not one this service produced")
            return
        global_state = load_state()
        global_state.clear()
        global_state.update(state)
        save_state()
        self.send_json(204, None)


def _validate_document(data):
    """Returns the state dict from the document, or None if it was not produced by this
    service. The format marker and the state shape are both required."""
    if not isinstance(data, dict):
        return None
    if set(data) != {"format", "version", "state"}:
        return None
    if data.get("format") != FORMAT:
        return None
    if data.get("version") != VERSION:
        return None
    state = data.get("state")
    if not isinstance(state, dict):
        return None
    if set(state) != set(STATE_SECTIONS):
        return None
    if isinstance(state["highest_day"], bool) or not isinstance(state["highest_day"], int) or state["highest_day"] < 0:
        return None
    for key in ("teams", "deployments", "tokens", "releases", "advisories", "plans", "idempotency"):
        if not isinstance(state[key], dict):
            return None
    if not isinstance(state["held_ever"], list):
        return None
    if not isinstance(state["exposures"], list):
        return None
    if not all(isinstance(t, str) for t in state["held_ever"]):
        return None
    for rec in state["exposures"]:
        if not isinstance(rec, dict):
            return None
        if not set(rec) >= {"deployment_id", "advisory_id", "package", "version", "opened_day", "fix_by"}:
            return None
        if not isinstance(rec["deployment_id"], str) or not isinstance(rec["advisory_id"], str):
            return None
        if not isinstance(rec["package"], str) or not isinstance(rec["version"], str):
            return None
        if isinstance(rec["opened_day"], bool) or not isinstance(rec["opened_day"], int):
            return None
        if isinstance(rec["fix_by"], bool) or not isinstance(rec["fix_by"], int):
            return None
    return state
