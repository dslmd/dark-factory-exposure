"""GET /_test/export and POST /_test/import — stage 3 (builder-b, W5): also accepts a
document exported by the stage-2 service. §13 + stage-2 §Upgrades + stage-3 §Upgrades.

The export returns the service's own document: the teams, deployments, tokens and
highest-accepted-day of the reset, every release, advisory, exposure, plan, yank and
freeze, and the completed §12 responses — plus `as_of_floor` (an integer) once a
stage-1/stage-2 import has set it. The format marker stays `exposure-stage-1`
version 1.

Imports distinguish shape:
- stage-1 document (flat releases, records without ecosystems, no yanks/freezes):
  normalized in memory — every package is `plain`, releases get nested records with
  `requires: []` — and imported as-is; `as_of_floor` is set to the document's
  highest_day;
- stage-2 document (nested releases `{ecosystem: {package: {version_text: day}}}`,
  records with ecosystems, yanks, freezes): releases become nested records with
  `requires: []`; every package keeps its ecosystem; `as_of_floor` is set to the
  document's highest_day;
- stage-3 document (stage-2 sections + `as_of_floor`): accepted as-is, validated.

A document with the wrong marker/version, or a shape that matches none of these, is
422 validation_failed and changes nothing. A successful import returns 204 and the
service behaves as the exporting one would have — completed §12 responses travel
with the export and are repeated exactly as they were.
"""
from app import (route, load_state, save_state, LOCK, parse_ecosystem, parse_version,
                 is_package_name, is_id)

FORMAT = "exposure-stage-1"
VERSION = 1
STAGE2_SECTIONS = (
    "highest_day", "teams", "deployments", "tokens", "held_ever",
    "releases", "advisories", "plans", "idempotency", "exposures",
    "yanks", "freezes",
)
STAGE1_SECTIONS = (
    "highest_day", "teams", "deployments", "tokens", "held_ever",
    "releases", "advisories", "plans", "idempotency", "exposures",
)


@route("GET", "/_test/export")
def test_export(self, query=None):
    with LOCK:
        state = load_state()
        # The export is the service's own document: materialize the floor
        # default so a fresh service exports a stage-3 document it can re-import.
        # (A copy, so the live state is never mutated.)
        export_state = dict(state)
        export_state.setdefault("as_of_floor", 0)
        payload = {"format": FORMAT, "version": VERSION, "state": export_state}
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
        current = load_state()
        current.clear()
        current.update(state)
        save_state()
        self.send_json(204, None)


def _validate_document(data):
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
    keys = set(state)
    if "as_of_floor" in keys:
        return _validate_stage3(state, keys)
    if "yanks" in keys or "freezes" in keys:
        return _validate_stage2(state, keys)
    return _validate_stage1(state, keys)


# ---------- shared section checks ----------

def _check_common(state):
    day = state.get("highest_day")
    if isinstance(day, bool) or not isinstance(day, int) or day < 0:
        return False
    for key in ("teams", "deployments", "tokens", "advisories", "plans", "idempotency"):
        if not isinstance(state.get(key), dict):
            return False
    if not isinstance(state.get("held_ever"), list):
        return False
    if not all(isinstance(t, str) for t in state["held_ever"]):
        return False
    if not isinstance(state.get("exposures"), list):
        return False
    for tid, rec in state["teams"].items():
        if not is_id(tid) or not isinstance(rec, dict) or rec.get("team_id") != tid:
            return False
        if not isinstance(rec.get("token"), str):
            return False
    for token, rec in state["tokens"].items():
        if not isinstance(token, str) or not isinstance(rec, dict):
            return False
        if rec.get("role") not in ("team", "feed", "scanner", "ops"):
            return False
        if rec.get("role") == "team" and not isinstance(rec.get("team_id"), str):
            return False
    return True


def _check_idempotency(state):
    for caller_id, entries in state["idempotency"].items():
        if not isinstance(caller_id, str) or not isinstance(entries, dict):
            return False
        for key, entry in entries.items():
            if not isinstance(key, str) or not (1 <= len(key) <= 200):
                return False
            if not isinstance(entry, dict):
                return False
            if not set(entry.keys()) >= {"path", "body", "status", "payload"}:
                return False
            if not isinstance(entry.get("path"), str):
                return False
            if not isinstance(entry.get("body"), dict):
                return False
            if isinstance(entry.get("status"), bool) or not isinstance(entry.get("status"), int):
                return False
            if not isinstance(entry.get("payload"), dict):
                return False
    return True


def _check_ranges(ranges, ecosystem):
    if not isinstance(ranges, list) or not (1 <= len(ranges) <= 10):
        return False
    for r in ranges:
        if not isinstance(r, dict):
            return False
        if set(r) != {"introduced", "fixed"}:
            return False
        intro, fixed = r.get("introduced"), r.get("fixed")
        if intro is not None and parse_version(intro, ecosystem) is None:
            return False
        if fixed is not None and parse_version(fixed, ecosystem) is None:
            return False
        if intro is not None and fixed is not None:
            if not (parse_version(intro, ecosystem) < parse_version(fixed, ecosystem)):
                return False
    return True


def _check_advisory_common(rec):
    if not isinstance(rec, dict):
        return False
    sev = rec.get("severity")
    if isinstance(sev, bool) or not isinstance(sev, int) or not (0 <= sev <= 100):
        return False
    lik = rec.get("likelihood")
    if isinstance(lik, bool) or not isinstance(lik, int) or not (0 <= lik <= 1000):
        return False
    day = rec.get("published_day")
    if isinstance(day, bool) or not isinstance(day, int) or day < 0:
        return False
    ex = rec.get("exploited_day")
    if ex is not None and (isinstance(ex, bool) or not isinstance(ex, int) or ex < 0):
        return False
    return True


def _check_deployment_common(dep):
    if not isinstance(dep, dict):
        return False
    if not isinstance(dep.get("team_id"), str):
        return False
    crit = dep.get("criticality")
    if isinstance(crit, bool) or not isinstance(crit, int) or not (1 <= crit <= 5):
        return False
    if not isinstance(dep.get("windows"), list) or not dep["windows"]:
        return False
    for w in dep["windows"]:
        if isinstance(w, bool) or not isinstance(w, int) or not (0 <= w <= 6):
            return False
    if len(set(dep["windows"])) != len(dep["windows"]):
        return False
    if not isinstance(dep.get("packages"), list):
        return False
    last = dep.get("last_scan_day")
    if last is not None and (isinstance(last, bool) or not isinstance(last, int) or last < 0):
        return False
    if dep.get("changes") is not None and not isinstance(dep.get("changes"), list):
        return False
    if dep.get("scans") is not None and not isinstance(dep.get("scans"), list):
        return False
    return True


def _check_exposure_common(rec):
    if not isinstance(rec, dict):
        return False
    if not set(rec) >= {"deployment_id", "advisory_id", "package", "version", "opened_day", "fix_by"}:
        return False
    if not is_id(rec.get("deployment_id")) or not is_id(rec.get("advisory_id")):
        return False
    if not is_package_name(rec.get("package")):
        return False
    od = rec.get("opened_day")
    if isinstance(od, bool) or not isinstance(od, int):
        return False
    fb = rec.get("fix_by")
    if isinstance(fb, bool) or not isinstance(fb, int):
        return False
    cd = rec.get("closed_day")
    if cd is not None and (isinstance(cd, bool) or not isinstance(cd, int)):
        return False
    return True


def _check_plan_common(plan, day_key):
    if not isinstance(plan, dict):
        return False
    if isinstance(plan.get("day"), bool) or not isinstance(plan.get("day"), int) or plan.get("day") < 0:
        return False
    if str(plan["day"]) != str(day_key):
        return False
    slots = plan.get("slots")
    if isinstance(slots, bool) or not isinstance(slots, int) or not (0 <= slots <= 1000):
        return False
    if not isinstance(plan.get("upgrades"), list):
        return False
    return True


# ---------- stage-1 ----------

def _validate_stage1(state, keys):
    """Stage-1 document: flat releases, records without ecosystems, no yanks/freezes.
    Normalized in memory — every package is `plain`."""
    if keys != set(STAGE1_SECTIONS):
        return None
    if not _check_common(state):
        return None
    # releases: flat {package: {version_text: day}}
    releases = state["releases"]
    if not isinstance(releases, dict):
        return None
    for pkg, versions in releases.items():
        if not is_package_name(pkg) or not isinstance(versions, dict):
            return None
        for text, day in versions.items():
            if parse_version(text, "plain") is None:
                return None
            if isinstance(day, bool) or not isinstance(day, int) or day < 0:
                return None
    # deployments: no ecosystem in packages
    for did, dep in state["deployments"].items():
        if not is_id(did) or dep.get("deployment_id") != did:
            return None
        if not _check_deployment_common(dep):
            return None
        seen = set()
        for p in dep["packages"]:
            if not isinstance(p, dict) or set(p.keys()) != {"package", "version"}:
                return None
            if not is_package_name(p.get("package")):
                return None
            if parse_version(p.get("version"), "plain") is None:
                return None
            if p["package"] in seen:
                return None
            seen.add(p["package"])
    # advisories: no ecosystem
    for aid, rec in state["advisories"].items():
        if not is_id(aid) or not isinstance(rec, dict):
            return None
        if rec.get("advisory_id") != aid:
            return None
        if "ecosystem" in rec:
            return None
        if not is_package_name(rec.get("package")):
            return None
        if not _check_ranges(rec.get("ranges"), "plain"):
            return None
        if not _check_advisory_common(rec):
            return None
    # plans: upgrades carry no ecosystem
    for day, plan in state["plans"].items():
        if not _check_plan_common(plan, day):
            return None
        for u in plan["upgrades"]:
            if not isinstance(u, dict) or set(u.keys()) != {"deployment_id", "package", "version"}:
                return None
            if not is_id(u.get("deployment_id")):
                return None
            if not is_package_name(u.get("package")):
                return None
            if parse_version(u.get("version"), "plain") is None:
                return None
    # exposures: no ecosystem
    for rec in state["exposures"]:
        if "ecosystem" in rec:
            return None
        if not set(rec.keys()).issubset({"deployment_id", "advisory_id", "package", "version",
                                         "opened_day", "fix_by", "closed_day"}):
            return None
        if not _check_exposure_common(rec):
            return None
        if parse_version(rec.get("version"), "plain") is None:
            return None
    if not _check_idempotency(state):
        return None

    # normalize to stage-3: every package in plain, nested release records
    normalized_releases = {}
    for pkg, versions in releases.items():
        normalized_releases[pkg] = {text: {"day": day, "requires": []}
                                     for text, day in versions.items()}
    normalized_releases = {"plain": normalized_releases}
    normalized_advisories = {}
    for aid, rec in state["advisories"].items():
        new = dict(rec)
        new["ecosystem"] = "plain"
        normalized_advisories[aid] = new
    normalized_exposures = []
    for rec in state["exposures"]:
        new = dict(rec)
        new["ecosystem"] = "plain"
        normalized_exposures.append(new)
    normalized_deployments = {}
    for did, dep in state["deployments"].items():
        new_dep = dict(dep)
        new_dep["packages"] = [{"ecosystem": "plain", "package": p["package"], "version": p["version"]}
                               for p in dep["packages"]]
        normalized_deployments[did] = new_dep
    normalized_plans = {}
    for day, plan in state["plans"].items():
        new_plan = dict(plan)
        new_plan["upgrades"] = [{"deployment_id": u["deployment_id"], "ecosystem": "plain",
                                 "package": u["package"], "version": u["version"]}
                                for u in plan["upgrades"]]
        normalized_plans[day] = new_plan
    return {
        **state,
        "releases": normalized_releases,
        "advisories": normalized_advisories,
        "deployments": normalized_deployments,
        "plans": normalized_plans,
        "exposures": normalized_exposures,
        "yanks": [],
        "freezes": [],
        "as_of_floor": state["highest_day"],
    }


# ---------- stage-2 ----------

def _check_eco_layout(state):
    """The stage-2/3 sections shared by both: deployments, advisories, plans,
    exposures, yanks, freezes, idempotency."""
    # deployments
    for did, dep in state["deployments"].items():
        if not is_id(did) or dep.get("deployment_id") != did:
            return None
        if not _check_deployment_common(dep):
            return None
        seen = set()
        for p in dep["packages"]:
            if not isinstance(p, dict) or set(p.keys()) != {"ecosystem", "package", "version"}:
                return None
            eco = parse_ecosystem(p.get("ecosystem"))
            if eco is None:
                return None
            if not is_package_name(p.get("package")):
                return None
            if parse_version(p.get("version"), eco) is None:
                return None
            if (eco, p["package"]) in seen:
                return None
            seen.add((eco, p["package"]))
    # advisories: ecosystem required
    for aid, rec in state["advisories"].items():
        if not is_id(aid) or not isinstance(rec, dict):
            return None
        if rec.get("advisory_id") != aid:
            return None
        if "ecosystem" not in rec:
            return None
        eco = parse_ecosystem(rec.get("ecosystem"))
        if eco is None:
            return None
        if not is_package_name(rec.get("package")):
            return None
        if not _check_ranges(rec.get("ranges"), eco):
            return None
        if not _check_advisory_common(rec):
            return None
    # plans: upgrades carry ecosystem
    for day, plan in state["plans"].items():
        if not _check_plan_common(plan, day):
            return None
        for u in plan["upgrades"]:
            if not isinstance(u, dict) or set(u.keys()) != {"deployment_id", "ecosystem", "package", "version"}:
                return None
            eco = parse_ecosystem(u.get("ecosystem"))
            if eco is None:
                return None
            if not is_id(u.get("deployment_id")):
                return None
            if not is_package_name(u.get("package")):
                return None
            if parse_version(u.get("version"), eco) is None:
                return None
    # exposures: ecosystem required
    for rec in state["exposures"]:
        if "ecosystem" not in rec or not isinstance(rec, dict):
            return None
        if not set(rec.keys()).issubset({"deployment_id", "advisory_id", "ecosystem", "package",
                                         "version", "opened_day", "fix_by", "closed_day"}):
            return None
        if not _check_exposure_common(rec):
            return None
        eco = parse_ecosystem(rec.get("ecosystem"))
        if eco is None:
            return None
        if parse_version(rec.get("version"), eco) is None:
            return None
    # yanks
    for y in state["yanks"]:
        if not isinstance(y, dict):
            return None
        if set(y.keys()) != {"ecosystem", "package", "version", "day"}:
            return None
        eco = parse_ecosystem(y.get("ecosystem"))
        if eco is None:
            return None
        if not is_package_name(y.get("package")):
            return None
        if parse_version(y.get("version"), eco) is None:
            return None
        day = y.get("day")
        if isinstance(day, bool) or not isinstance(day, int) or day < 0:
            return None
    # freezes
    for f in state["freezes"]:
        if not isinstance(f, dict):
            return None
        if set(f.keys()) != {"deployment_id", "from", "until", "day"}:
            return None
        if not is_id(f.get("deployment_id")):
            return None
        for key in ("from", "until", "day"):
            v = f.get(key)
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                return None
        if f["until"] < f["from"]:
            return None
        if f["from"] < f["day"]:
            return None
    return _check_idempotency(state)


def _validate_stage2(state, keys):
    """Stage-2 document: nested releases, records carrying ecosystems, yanks, freezes."""
    if keys != set(STAGE2_SECTIONS):
        return None
    if not _check_common(state):
        return None
    releases = state["releases"]
    if not isinstance(releases, dict):
        return None
    normalized_releases = {}
    for eco, per_pkg in releases.items():
        if parse_ecosystem(eco) is None:
            return None
        if not isinstance(per_pkg, dict):
            return None
        norm_eco = {}
        for pkg, versions in per_pkg.items():
            if not is_package_name(pkg):
                return None
            if not isinstance(versions, dict):
                return None
            norm_pkg = {}
            for text, day in versions.items():
                if parse_version(text, eco) is None:
                    return None
                if isinstance(day, bool) or not isinstance(day, int) or day < 0:
                    return None
                norm_pkg[text] = {"day": day, "requires": []}
            norm_eco[pkg] = norm_pkg
        normalized_releases[eco] = norm_eco
    state["releases"] = normalized_releases
    if _check_eco_layout(state) is None:
        return None
    # after a stage-1/stage-2 document import, as_of_floor = the imported
    # document's highest_day (the floor is never lowered by anything but an import)
    state["as_of_floor"] = state["highest_day"]
    return state


def _validate_stage3(state, keys):
    """Stage-3 document: stage-2 sections + `as_of_floor`; releases are nested
    records carrying requires, which are validated."""
    if keys != set(STAGE2_SECTIONS) | {"as_of_floor"}:
        return None
    if not _check_common(state):
        return None
    floor = state.get("as_of_floor")
    if isinstance(floor, bool) or not isinstance(floor, int) or floor < 0 or floor > state["highest_day"]:
        return None
    releases = state["releases"]
    if not isinstance(releases, dict):
        return None
    for eco, per_pkg in releases.items():
        if parse_ecosystem(eco) is None:
            return None
        if not isinstance(per_pkg, dict):
            return None
        for pkg, versions in per_pkg.items():
            if not is_package_name(pkg):
                return None
            if not isinstance(versions, dict):
                return None
            for text, rec in versions.items():
                if parse_version(text, eco) is None:
                    return None
                if not isinstance(rec, dict) or set(rec) != {"day", "requires"}:
                    return None
                if isinstance(rec.get("day"), bool) or not isinstance(rec.get("day"), int) or rec.get("day") < 0:
                    return None
                if _check_requires(rec.get("requires"), eco, pkg) is None:
                    return None
    if _check_eco_layout(state) is None:
        return None
    return state


def _check_requires(raw, ecosystem, own_package):
    """-> the raw list or None (a 422 in the service's voice, here just a flag)."""
    if not isinstance(raw, list) or len(raw) > 10:
        return None
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            return None
        if set(item) != {"package", "range"}:
            return None
        pkg = item.get("package")
        if not is_package_name(pkg):
            return None
        if pkg == own_package:
            return None
        if pkg in seen:
            return None
        seen.add(pkg)
        rng = item.get("range")
        if not isinstance(rng, dict) or set(rng) != {"introduced", "fixed"}:
            return None
        intro, fixed = rng.get("introduced"), rng.get("fixed")
        if intro is not None and (not isinstance(intro, str) or parse_version(intro, ecosystem) is None):
            return None
        if fixed is not None and (not isinstance(fixed, str) or parse_version(fixed, ecosystem) is None):
            return None
        if intro is not None and fixed is not None and not (parse_version(intro, ecosystem) < parse_version(fixed, ecosystem)):
            return None
    return raw
