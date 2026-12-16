"""GET /_test/export and POST /_test/import — stage 4 (builder-b, W6).

The export returns the service's own document: the teams, deployments, tokens and
highest-accepted-day of the reset, every release, advisory (with its amendment
history and the publication/withdrawal/exploit seqs), plan, yank, freeze and
acceptance, the completed §12 responses, plus `seq` and `acceptances`. The
stored "exposures" are the derived records as of the export (the stage-3 flat
shape, `fix_by` the current reading). The format stays `exposure-stage-1`
version 1.

Import accepts stage-1, stage-2, stage-3 and stage-4 documents, distinguished by
shape. A stage-1 document is normalized as stage-3 does (every package plain).
A stage-2 document normalizes as stage-3 (every package keeps its ecosystem,
releases get requires: [], floor = the document's highest_day). A stage-3
document (stage-2 sections + as_of_floor) is normalized with amendments: [],
amended_day: null, withdrawn_day: null, published_seq: null, withdrawn_seq:
null, exploited_seq: null, acceptances: [], seq: 0 — then the import assigns
fresh seq values (starting at 1) to the imported records so the moment ordering
is total. A stage-4 document keeps its record shape; its flat exposures records
are validated for shape then discarded (exposures are derived on read).

After a stage-3 (or stage-2/stage-1) document import, as_of_floor = the
document's highest_day — the floor for `known` (earlier is 422) and the floor
for scans (dated before it is 409 stale_time; enforced by parts/deployments.py).
Responses completed before the export are repeated exactly as they were.
"""
from app import (route, load_state, save_state, LOCK, parse_ecosystem, parse_version,
                 is_package_name, is_id)
from parts import exposures_core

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
STAGE3_SECTIONS = set(STAGE2_SECTIONS) | {"as_of_floor"}
STAGE4_SECTIONS = STAGE3_SECTIONS | {"seq", "acceptances"}

ADVISORY_KEYS = (
    "advisory_id", "ecosystem", "package", "ranges", "severity", "likelihood",
    "published_ranges", "published_severity", "published_day", "exploited_day",
    "exploited_request_day", "amendments", "amended_day", "withdrawn_day",
    "published_seq", "withdrawn_seq", "exploited_seq",
)


# ---------------------------------------------------------------- export

def _derived_exposures(state):
    """The exposures the service knows as of the export, in (deployment_id,
    advisory_id, opened_day) order: the stage-3 flat shape."""
    out = []
    for dep in state.get("deployments", {}).values():
        if not isinstance(dep, dict):
            continue
        deployment_id = dep.get("deployment_id")
        if not isinstance(deployment_id, str):
            continue
        for adv in state.get("advisories", {}).values():
            if not isinstance(adv, dict):
                continue
            intervals = exposures_core.exposure_intervals(dep, adv, state, None)
            if not intervals:
                continue
            advisory_id = adv.get("advisory_id")
            timeline = exposures_core.advisory_timeline(adv, None)
            if timeline is None:
                continue
            ecosystem = timeline.get("ecosystem")
            package = timeline.get("package")
            severity = exposures_core._advisory_severity_on(adv, state.get("highest_day", 0), None)
            for interval in intervals:
                opened = interval["opened_day"]
                fix_by = opened + exposures_core._delta(severity if isinstance(severity, int) else 0)
                out.append({
                    "deployment_id": deployment_id,
                    "advisory_id": advisory_id,
                    "ecosystem": ecosystem,
                    "package": package,
                    "opened_day": opened,
                    "fix_by": fix_by,
                    "closed_day": interval["closed_day"],
                })
    out.sort(key=lambda e: (e["deployment_id"], e["advisory_id"], e["opened_day"]))
    return out


def _advisory_export_record(adv):
    """The exported advisory record: the stage-3 record shape plus the
    amendment history and the publication/withdrawal/exploit seqs. Without
    leaking anything else."""
    return {
        "advisory_id": adv.get("advisory_id"),
        "ecosystem": adv.get("ecosystem"),
        "package": adv.get("package"),
        "ranges": adv.get("ranges") if isinstance(adv.get("ranges"), list) else [],
        "severity": adv.get("severity"),
        "likelihood": adv.get("likelihood"),
        "published_ranges": [dict(r) for r in (adv.get("published_ranges") or [])]
        if isinstance(adv.get("published_ranges"), list) else None,
        "published_severity": adv.get("published_severity"),
        "published_day": adv.get("published_day"),
        "exploited_day": adv.get("exploited_day"),
        "exploited_request_day": adv.get("exploited_request_day"),
        "amendments": [dict(a) for a in (adv.get("amendments") or [])],
        "amended_day": adv.get("amended_day"),
        "withdrawn_day": adv.get("withdrawn_day"),
        "published_seq": adv.get("published_seq"),
        "withdrawn_seq": adv.get("withdrawn_seq"),
        "exploited_seq": adv.get("exploited_seq"),
    }


@route("GET", "/_test/export")
def test_export(self, query=None):
    with LOCK:
        state = load_state()
        export_state = dict(state)
        export_state.setdefault("as_of_floor", 0)
        export_state.setdefault("seq", 0)
        export_state.setdefault("acceptances", [])
        export_state.setdefault("exposures", [])
        # exposures are derived on read; the export carries the derived records
        export_state["exposures"] = _derived_exposures(state)
        advisories = {}
        for aid, adv in (state.get("advisories") or {}).items():
            if isinstance(adv, dict):
                advisories[aid] = _advisory_export_record(adv)
        export_state["advisories"] = advisories
        export_state["acceptances"] = [dict(a) for a in (state.get("acceptances") or [])]
        export_state["seq"] = state.get("seq", 0)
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


# -------------------------------------------------------------- import

def _validate_document_inner(data):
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
    if "seq" in keys or "acceptances" in keys:
        return _validate_stage4(state, keys)
    if "as_of_floor" in keys:
        return _validate_stage3(state, keys)
    if "yanks" in keys or "freezes" in keys:
        return _validate_stage2(state, keys)
    return _validate_stage1(state, keys)


# ---------- shared section checks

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


def _check_changes(changes, ecosystem_for_packages=None):
    if not isinstance(changes, list):
        return False
    for ch in changes:
        if not isinstance(ch, dict):
            return False
        if set(ch) - {"day", "seq", "criticality", "windows"}:
            return False
        d = ch.get("day")
        if isinstance(d, bool) or not isinstance(d, int) or d < 0:
            return False
        s = ch.get("seq")
        if s is not None and (isinstance(s, bool) or not isinstance(s, int) or s < 1):
            return False
        if "criticality" in ch:
            c = ch.get("criticality")
            if isinstance(c, bool) or not isinstance(c, int) or not (1 <= c <= 5):
                return False
        if "windows" in ch:
            w = ch.get("windows")
            if not isinstance(w, list) or not w or len(set(w)) != len(w):
                return False
            for x in w:
                if isinstance(x, bool) or not isinstance(x, int) or not (0 <= x <= 6):
                    return False
        if "criticality" not in ch and "windows" not in ch:
            return False
    return True


def _check_scans(scans, stage1=False):
    if not isinstance(scans, list):
        return False
    for s in scans:
        if not isinstance(s, dict):
            return False
        if set(s) - {"day", "seq", "packages"}:
            return False
        d = s.get("day")
        if isinstance(d, bool) or not isinstance(d, int) or d < 0:
            return False
        q = s.get("seq")
        if s.get("seq") is not None and (isinstance(q, bool) or not isinstance(q, int) or q < 1):
            return False
        packages = s.get("packages")
        if not isinstance(packages, list):
            return False
        seen = set()
        for p in packages:
            if stage1:
                # stage-1: no ecosystem key
                if not isinstance(p, dict) or set(p) != {"package", "version"}:
                    return False
                eco = "plain"
                pkg = p.get("package")
                ver = p.get("version")
            else:
                if not isinstance(p, dict) or set(p) != {"ecosystem", "package", "version"}:
                    return False
                eco = parse_ecosystem(p.get("ecosystem"))
                if eco is None:
                    return False
                pkg = p.get("package")
                ver = p.get("version")
            if not is_package_name(pkg):
                return False
            if parse_version(ver, eco) is None:
                return False
            if (eco, pkg) in seen:
                return False
            seen.add((eco, pkg))
    return True


def _check_exposure_common(rec):
    if not isinstance(rec, dict):
        return False
    if not set(rec) >= {"deployment_id", "advisory_id", "package", "opened_day", "fix_by"}:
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


# ---------- stage-1

def _validate_stage1(state, keys):
    if keys != set(STAGE1_SECTIONS):
        return None
    if not _check_common(state):
        return None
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
    for did, dep in state["deployments"].items():
        if not is_id(did) or dep.get("deployment_id") != did:
            return None
        if not _check_deployment_common(dep):
            return None
        if not _check_scans(dep.get("scans", []), stage1=True):
            return None
        if not _check_changes(dep.get("changes", [])):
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

    # normalize to stage-4: every package plain, nested release records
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
    normalized_deployments = {}
    for did, dep in state["deployments"].items():
        new_dep = dict(dep)
        new_dep["packages"] = [{"ecosystem": "plain", "package": p["package"], "version": p["version"]}
                              for p in dep["packages"]]
        scans = []
        for scan in dep.get("scans", []):
            scans.append({
                "day": scan.get("day"),
                "seq": scan.get("seq"),
                "packages": [{"ecosystem": "plain", "package": p["package"], "version": p["version"]}
                              for p in scan.get("packages", []) if isinstance(p, dict)],
            })
        new_dep["scans"] = scans
        changes = []
        for change in dep.get("changes", []):
            new_change = dict(change)
            changes.append(new_change)
        new_dep["changes"] = changes
        normalized_deployments[did] = new_dep
    normalized_plans = {}
    for day, plan in state["plans"].items():
        new_plan = dict(plan)
        new_plan["upgrades"] = [{"deployment_id": u["deployment_id"], "ecosystem": "plain",
                                 "package": u["package"], "version": u["version"]}
                                for u in plan["upgrades"]]
        normalized_plans[day] = new_plan
    state["releases"] = normalized_releases
    state["advisories"] = normalized_advisories
    state["deployments"] = normalized_deployments
    state["plans"] = normalized_plans
    state["exposures"] = []  # derived on read
    state["yanks"] = []
    state["freezes"] = []
    state["as_of_floor"] = state["highest_day"]
    state["acceptances"] = []
    state["seq"] = 0
    state["idempotency"] = {k: v for k, v in state["idempotency"].items()}
    return _normalize_advisory_records(state)


# ---------- stage-2

def _check_eco_layout(state, check_scans=True, stage4_exposures=False):
    for did, dep in state["deployments"].items():
        if not is_id(did) or dep.get("deployment_id") != did:
            return None
        if not _check_deployment_common(dep):
            return None
        if check_scans and not _check_scans(dep.get("scans", [])):
            return None
        if not _check_changes(dep.get("changes", [])):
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
    for rec in state["exposures"]:
        if "ecosystem" not in rec or not isinstance(rec, dict):
            return None
        if stage4_exposures:
            # the stage-4 derived shape: no version, exactly these keys
            if set(rec.keys()) != {"deployment_id", "advisory_id", "ecosystem", "package",
                                   "opened_day", "fix_by", "closed_day"}:
                return None
        else:
            if not set(rec.keys()).issubset({"deployment_id", "advisory_id", "ecosystem", "package",
                                             "version", "opened_day", "fix_by", "closed_day"}):
                return None
        if not _check_exposure_common(rec):
            return None
        eco = parse_ecosystem(rec.get("ecosystem"))
        if eco is None:
            return None
        if not stage4_exposures:
            if parse_version(rec.get("version"), eco) is None:
                return None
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
    state["exposures"] = []
    state["acceptances"] = []
    state["seq"] = 0
    return _normalize_advisory_records(state)


# ---------- stage-3

def _check_requires(raw, ecosystem, own_package):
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


def _validate_stage3(state, keys):
    if keys != set(STAGE3_SECTIONS):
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
    # stage-4: the stage-3 document normalizes with amendments: [], amended_day: null,
    # withdrawn_day: null, published_seq: null, withdrawn_seq: null, exploited_seq: null,
    # acceptances: [], seq: 0 — the import re-assigns fresh seqs.
    state["exposures"] = []  # derived on read
    state["acceptances"] = []
    state["seq"] = 0
    state["as_of_floor"] = state["highest_day"]
    return _normalize_advisory_records(state)


# ---------- stage-4

def _validate_stage4(state, keys):
    if keys != set(STAGE4_SECTIONS):
        return None
    if not _check_common(state):
        return None
    floor = state.get("as_of_floor")
    if isinstance(floor, bool) or not isinstance(floor, int) or floor < 0 or floor > state["highest_day"]:
        return None
    seq = state.get("seq")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
        return None
    acceptances = state.get("acceptances")
    if not isinstance(acceptances, list):
        return None
    for acc in acceptances:
        if not isinstance(acc, dict):
            return None
        if set(acc) != {"deployment_id", "advisory_id", "from", "until", "seq"}:
            return None
        if not is_id(acc.get("deployment_id")) or not is_id(acc.get("advisory_id")):
            return None
        for key in ("from", "until"):
            v = acc.get(key)
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                return None
        if acc["until"] < acc["from"]:
            return None
        q = acc.get("seq")
        if isinstance(q, bool) or not isinstance(q, int) or q < 1:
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
    if _check_eco_layout(state, stage4_exposures=True) is None:
        return None
    # deployments: scans and changes carry seq
    for did, dep in state["deployments"].items():
        scans = dep.get("scans") or []
        if not _check_scans(scans):
            return None
        for s in scans:
            if s.get("seq") is None:
                return None
        changes = dep.get("changes") or []
        if not _check_changes(changes):
            return None
        for ch in changes:
            if ch.get("seq") is None:
                return None
    # advisories: stage-4 records with amendment fields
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
        amendments = rec.get("amendments")
        if not isinstance(amendments, list):
            return None
        for amendment in amendments:
            if not isinstance(amendment, dict):
                return None
            if set(amendment) != {"day", "seq", "ranges", "severity"}:
                return None
            d = amendment.get("day")
            if isinstance(d, bool) or not isinstance(d, int) or d < 0:
                return None
            q = amendment.get("seq")
            if isinstance(q, bool) or not isinstance(q, int) or q < 1:
                return None
            ranges = amendment.get("ranges")
            if ranges is not None:
                if not _check_ranges(ranges, eco):
                    return None
            severity = amendment.get("severity")
            if severity is not None:
                if isinstance(severity, bool) or not isinstance(severity, int) or not (0 <= severity <= 100):
                    return None
            if ranges is None and severity is None:
                return None
        amended_day = rec.get("amended_day")
        if amended_day is not None and (isinstance(amended_day, bool) or not isinstance(amended_day, int) or amended_day < 0):
            return None
        withdrawn_day = rec.get("withdrawn_day")
        if withdrawn_day is not None and (isinstance(withdrawn_day, bool) or not isinstance(withdrawn_day, int) or withdrawn_day < 0):
            return None
        pub_seq = rec.get("published_seq")
        if isinstance(pub_seq, bool) or not isinstance(pub_seq, int) or pub_seq < 1:
            return None
        withdrawn_seq = rec.get("withdrawn_seq")
        if withdrawn_seq is not None and (isinstance(withdrawn_seq, bool) or not isinstance(withdrawn_seq, int) or withdrawn_seq < 1):
            return None
        exploited_seq = rec.get("exploited_seq")
        if exploited_seq is not None and (isinstance(exploited_seq, bool) or not isinstance(exploited_seq, int) or exploited_seq < 1):
            return None
        if (withdrawn_day is None) != (withdrawn_seq is None):
            return None
        if (rec.get("exploited_day") is None) != (exploited_seq is None):
            return None
        # published values stored at publication (W1): shape + validity
        published_ranges = rec.get("published_ranges")
        if not _check_ranges(published_ranges, eco):
            return None
        published_severity = rec.get("published_severity")
        if isinstance(published_severity, bool) or not isinstance(published_severity, int) or not (0 <= published_severity <= 100):
            return None
        # the flag's request day: always present when the flag is set, never
        # when it is not; when present it is an int at least the flag's since day
        exploited_request_day = rec.get("exploited_request_day")
        if (rec.get("exploited_day") is None) != (exploited_request_day is None):
            return None
        if exploited_request_day is not None and (
            isinstance(exploited_request_day, bool) or not isinstance(exploited_request_day, int) or exploited_request_day < 0
            or (rec.get("exploited_day") is not None and exploited_request_day < rec.get("exploited_day"))
        ):
            return None
    # exposures (validated for shape, then discarded — derived on read)
    for rec in state["exposures"]:
        if not isinstance(rec, dict):
            return None
        if set(rec) != {"deployment_id", "advisory_id", "ecosystem", "package",
                        "opened_day", "fix_by", "closed_day"}:
            return None
        if not _check_exposure_common(rec):
            return None
        eco = parse_ecosystem(rec.get("ecosystem"))
        if eco is None:
            return None
    return _normalize_stage4(state)


# ---- helpers used by both paths

def _normalize_advisory_records(state):
    """Fill the stage-4 advisory fields that were missing (stage-3-era
    documents). Seqs stay null until _resequence_state assigns them."""
    for aid, rec in state.get("advisories", {}).items():
        if not isinstance(rec, dict):
            continue
        if set(rec) != set(ADVISORY_KEYS):
            # stage-1/2/3 records never amended: the current values ARE the
            # published values; the flag's request day is its recorded day.
            rec = {
                "advisory_id": rec.get("advisory_id"),
                "ecosystem": rec.get("ecosystem"),
                "package": rec.get("package"),
                "ranges": rec.get("ranges"),
                "severity": rec.get("severity"),
                "published_ranges": [dict(r) for r in rec.get("ranges", [])] if isinstance(rec.get("ranges"), list) else None,
                "published_severity": rec.get("severity"),
                "likelihood": rec.get("likelihood"),
                "published_day": rec.get("published_day"),
                "exploited_day": rec.get("exploited_day"),
                "exploited_request_day": rec.get("exploited_day") if isinstance(rec.get("exploited_day"), int) and not isinstance(rec.get("exploited_day"), bool) else None,
                "amendments": rec.get("amendments") if isinstance(rec.get("amendments"), list) else [],
                "amended_day": rec.get("amended_day"),
                "withdrawn_day": rec.get("withdrawn_day"),
                "published_seq": rec.get("published_seq"),
                "withdrawn_seq": rec.get("withdrawn_seq"),
                "exploited_seq": rec.get("exploited_seq"),
            }
            state["advisories"][aid] = rec
    return state


def _normalize_stage4(state):
    """Stage-4 document: keep the shape (amendment fields required); flat
    exposures are validated above and discarded (derived on read)."""
    state["exposures"] = []
    return state


def _resequence_state(state):
    """Assign fresh seq values to the imported records, starting at 1 — scans
    in stored order, then advisories in stored order (each advisory's
    publication, then its amendments in stored order, then its withdrawal,
    then its exploited flag), then changes in stored order, then acceptances
    in stored order — so the moment ordering is total."""
    counter = 0

    def bump():
        nonlocal counter
        counter += 1
        return counter

    for dep in state.get("deployments", {}).values():
        for scan in dep.get("scans", []) or []:
            scan["seq"] = bump()
    for adv in state.get("advisories", {}).values():
        adv["published_seq"] = bump()
        for amendment in adv.get("amendments", []) or []:
            amendment["seq"] = bump()
        if adv.get("withdrawn_day") is not None:
            adv["withdrawn_seq"] = bump()
        elif adv.get("withdrawn_seq") is not None:
            adv["withdrawn_seq"] = None
        if adv.get("exploited_day") is not None:
            adv["exploited_seq"] = bump()
        elif adv.get("exploited_seq") is not None:
            adv["exploited_seq"] = None
    for dep in state.get("deployments", {}).values():
        for change in dep.get("changes", []) or []:
            change["seq"] = bump()
    for acceptance in state.get("acceptances", []) or []:
        acceptance["seq"] = bump()
    state["seq"] = counter
    return state


def _validate_document(data):
    state = _validate_document_inner(data)
    if state is None:
        return None
    return _resequence_state(state)
