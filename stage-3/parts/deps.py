"""Stage-3 §Requirements / §Top-level packages / §Plans — shared dependencies machinery (W1).

One pure module (no I/O, no threading), imported as `from parts import deps` by
releases.py, exposures.py, plans.py and any later part. Everything here is read from
the published state (releases, running packages) and returns plain values.

Storage shape (stage-3): state["releases"][ecosystem][package][version_text] =
{"day": int, "requires": [{"package": <name>, "range": {"introduced": text|null,
"fixed": text|null}}]}. Every release record always carries `requires` ([] when the
release requires nothing).
"""

from app import is_package_name, parse_version, parse_range, range_contains

MAX_REQUIRES = 10
MAX_VERSION_LEN = 64


# ---- validation ----

def validate_requires(raw, ecosystem, own_package):
    """Validate the requires list of a release being published.

    raw must be a list of 0..10 items, each an object with exactly `package` and
    `range`. Returns (normalized_list, error_string): normalized_list is the
    published-shape list (order preserved), error_string is a 422 message or None.
    A release without `requires` requires nothing — the caller handles the
    absent case and never calls this.
    """
    if not isinstance(raw, list):
        return None, "requires must be a list"
    if len(raw) > MAX_REQUIRES:
        return None, f"requires must hold at most {MAX_REQUIRES} requirements"
    seen = set()
    normalized = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            return None, f"requires[{i}]: must be an object"
        if set(item) != {"package", "range"}:
            return None, f"requires[{i}]: must carry exactly package and range"
        pkg = item["package"]
        if not is_package_name(pkg):
            return None, f"requires[{i}]: bad package name"
        if pkg == own_package:
            return None, f"requires[{i}]: must not name the release's own package"
        if pkg in seen:
            return None, f"requires[{i}]: duplicate requirement for {pkg!r}"
        seen.add(pkg)
        rng = item["range"]
        if not isinstance(rng, dict) or set(rng) != {"introduced", "fixed"}:
            return None, f"requires[{i}]: bad range: {{\"introduced\": version|null, \"fixed\": version|null}}"
        intro_raw, fixed_raw = rng.get("introduced"), rng.get("fixed")
        if intro_raw is not None and not isinstance(intro_raw, str):
            return None, f"requires[{i}]: bad range: {{\"introduced\": version|null, \"fixed\": version|null}}"
        if fixed_raw is not None and not isinstance(fixed_raw, str):
            return None, f"requires[{i}]: bad range: {{\"introduced\": version|null, \"fixed\": version|null}}"
        if parse_range(rng, ecosystem) is None:
            return None, f"requires[{i}]: bad range: {{\"introduced\": version|null, \"fixed\": version|null}}, bounds must be versions of the release's ecosystem, introduced older than fixed when both"
        normalized.append({"package": pkg, "range": {"introduced": intro_raw, "fixed": fixed_raw}})
    return normalized, None


# ---- release lookup ----

def same_version_release(releases, ecosystem, package, version_text):
    """The release record in releases whose key is the same version as `version_text`
    (parse_version key equality — text written differently counts) or None."""
    if version_text is None:
        return None
    target = parse_version(version_text, ecosystem)
    if target is None:
        return None
    for text, rec in (releases.get(ecosystem, {}).get(package, {}) or {}).items():
        if parse_version(text, ecosystem) == target:
            return rec
    return None


def _requires_of(releases, ecosystem, package, version_text):
    """Raw requirement dicts (as stored, same ecosystem) for the release of the
    running version of (ecosystem, package); [] when there is none."""
    rec = same_version_release(releases, ecosystem, package, version_text)
    if rec is None:
        return []
    out = []
    for req in rec.get("requires") or []:
        if isinstance(req, dict):
            pkg = req.get("package")
            if is_package_name(pkg):
                out.append(pkg)
    return out


# ---- top-level packages and via ----

def top_level(packages, releases):
    """Set of (ecosystem, package) — packages listed in `packages` that no other
    package in `packages` requires (raw release requires of the running version)."""
    run = {}
    for p in packages:
        run[(p["ecosystem"], p["package"])] = p["version"]
    required_by = set()
    for (eco, pkg), version_text in list(run.items()):
        for r in _requires_of(releases, eco, pkg, version_text):
            if (eco, r) in run:
                required_by.add((eco, r))
    return set(k for k in run if k not in required_by)


def via(packages, releases, ecosystem, package):
    """The top-level packages from which (ecosystem, package) can be reached by
    following requirements between packages the deployment runs — including the
    package itself when it is top-level. Returns package names, sorted, no repeats;
    [] when no top-level package reaches it."""
    run = {}
    for p in packages:
        run[(p["ecosystem"], p["package"])] = p["version"]

    adjacency = {}
    for (eco, pkg), version_text in run.items():
        adjacency[(eco, pkg)] = [(eco, r) for r in _requires_of(releases, eco, pkg, version_text)
                                 if (eco, r) in run]

    named = (ecosystem, package)
    out = set()
    for t in top_level(packages, releases):
        seen = set()
        stack = [t]
        reached = False
        while stack:
            cur = stack.pop()
            if cur == named:
                reached = True
                break
            if cur in seen:
                continue
            seen.add(cur)
            for nxt in adjacency.get(cur, []):
                if nxt not in seen:
                    stack.append(nxt)
        if reached:
            out.add(t[1])
    return sorted(out)


# ---- carried-out state ----

def carried_out(packages, upgrades):
    """Dict {(ecosystem, package): version_text} — the packages after the deployment's
    upgrades are carried out together (an upgrade replaces the running version of that
    (ecosystem, package))."""
    carried = {}
    for p in packages:
        carried[(p["ecosystem"], p["package"])] = p["version"]
    for u in upgrades:
        carried[(u["ecosystem"], u["package"])] = u["version"]
    return carried


def requires_hold(releases, carried, upgraded_packages):
    """The rule-3 third-sentence check, carried out together.

    For every (ecosystem, package) in `upgraded_packages`, every requirement in the
    release of the upgraded package at the carried-out version holds (carried runs
    that required package at a version inside the requirement's range; the required
    package must be run at all). And for every running package in `carried`, every
    requirement in its release (at the carried-out version) that names an upgraded
    package holds (its carried-out version is inside the requirement's range).

    Nothing is checked for unchanged packages' own requirements or for requirements
    on unchanged packages.
    """
    upgraded = set(upgraded_packages)

    def version_inside(eco, pkg, rng):
        carried_version = carried.get((eco, pkg))
        if carried_version is None:
            return False
        return range_contains(carried_version, rng.get("introduced"), rng.get("fixed"), eco)

    def requires_of_carried(e, p):
        cv = carried.get((e, p))
        if cv is None:
            return None
        rec = same_version_release(releases, e, p, cv)
        return (rec or {}).get("requires") or []

    for (eco, pkg) in upgraded:
        # every requirement of the upgraded package (at the carried-out version) holds
        reqs = requires_of_carried(eco, pkg)
        if reqs is None:
            # the upgraded package is not carried — rule 3 cannot hold for it
            return False
        for req in reqs:
            if not isinstance(req, dict):
                return False
            q = req.get("package")
            rng = req.get("range") or {}
            if not is_package_name(q) or not isinstance(rng, dict):
                return False
            if not version_inside(eco, q, rng):
                return False

    for (eco, pkg), _version_text in list(carried.items()):
        # every requirement on an upgraded package, in a running package's release, holds
        reqs = requires_of_carried(eco, pkg)
        if reqs is None:
            continue
        for req in reqs:
            if not isinstance(req, dict):
                return False
            q = req.get("package")
            if (eco, q) not in upgraded:
                continue  # not on an upgraded package — not checked
            rng = req.get("range") or {}
            if not isinstance(rng, dict):
                return False
            if not version_inside(eco, q, rng):
                return False

    return True


# ---- slot counting (stage-2, unchanged) ----

def slot_cost(ecosystem, package, version_key, slot_keys):
    """0/1 as stage-2: shared for wren/heron/crane by package+version across
    deployments (the caller adds to `slot_keys` when the cost is 1), own slot per
    upgrade for plain."""
    if ecosystem == "plain":
        return 1
    if (ecosystem, package, version_key) in slot_keys:
        return 0
    return 1
