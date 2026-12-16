"""parts/exposures_core.py — stage-4 W2: the moment core (pure, no I/O, no LOCK).

Requests are ordered by day, and by the order the service accepted them
(`seq`). The core re-derives, from the raw timeline, everything the read
paths show: exposure intervals (§1 rule 2, restated by moment in stage-4),
plus the per-day derivations (version/via/fix_by/exploited/overdue/
accepted_until) and the §11 weight. Handlers (exposures.py, summary.py)
never recompute; they call into this module.

Pre-W1 state files (no `seq` on records) are tolerated: a record without a
seq counts as "in every prefix" and sorts under its day only. Stage-4
states written by the stage-4 service always carry seqs.
"""
from __future__ import annotations

from app import parse_version, parse_range
from parts import deps


def _delta(severity):
    """Stage-1 §9: 7 days at 90+, 30 at 70-89, 90 at 40-69, 180 below 40."""
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


# ---------------------------------------------------------------- records

def _seq(record):
    """The record's stored seq (int) or None (pre-W1 state files)."""
    if isinstance(record, dict):
        seq = record.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool):
            return seq
    return None


def _day(record):
    if isinstance(record, dict):
        day = record.get("day")
        if isinstance(day, int) and not isinstance(day, bool):
            return day
    return None


def _change_day_seq(change):
    """A change's (day, seq) — both are ints for stage-4 records."""
    if isinstance(change, dict):
        d, s = change.get("day"), _seq(change)
        if isinstance(d, int) and not isinstance(d, bool):
            return d, s
    return None, None


# ------------------------------------------------------------ prefix

def prefix_cutoff(state, known):
    """seq of the first stored record whose day > known, or None when known is absent.

    Every record with seq < cutoff is in the known world. Records without a
    seq (pre-W1 state files) are never counted for the cutoff: they are kept
    in the prefix world as-is.
    """
    if known is None:
        return None
    cutoff = None

    def consider(day, seq):
        nonlocal cutoff
        if not isinstance(day, int) or isinstance(day, bool):
            return
        if day <= known:
            return
        if seq is None:
            return
        if cutoff is None or seq < cutoff:
            cutoff = seq

    for dep in state.get("deployments", {}).values():
        for scan in dep.get("scans", []):
            consider(_day(scan), _seq(scan))
        for change in dep.get("changes", []):
            d, s = _change_day_seq(change)
            consider(d, s)
    for adv in state.get("advisories", {}).values():
        if not isinstance(adv, dict):
            continue
        consider(adv.get("published_day"), adv.get("published_seq"))
        for amendment in adv.get("amendments", []) or []:
            consider(_day(amendment), _seq(amendment))
        withdrawn = adv.get("withdrawn_day")
        consider(withdrawn, adv.get("withdrawn_seq"))
        # the exploited flag: the request day the flag was filed (W1 stores
        # it; pre-W1 state files fall back to the recorded exploited_day)
        flag_day = adv.get("exploited_request_day")
        if not isinstance(flag_day, int) or isinstance(flag_day, bool):
            flag_day = adv.get("exploited_day")
        consider(flag_day, adv.get("exploited_seq"))
    for acceptance in state.get("acceptances", []) or []:
        if not isinstance(acceptance, dict):
            continue
        from_ = acceptance.get("from")
        consider(from_, _seq(acceptance))
    return cutoff


# ----------------------------------------------------------- timelines

def scan_timeline(dep, cutoff=None):
    """[{"day", "seq", "packages"}] sorted by (day, seq); seq >= cutoff dropped."""
    out = []
    for scan in dep.get("scans", []) or []:
        if not isinstance(scan, dict):
            continue
        day = _day(scan)
        if day is None:
            continue
        seq = _seq(scan)
        if cutoff is not None and seq is not None and seq >= cutoff:
            continue
        packages = scan.get("packages") or []
        out.append({"day": day, "seq": seq, "packages": [dict(p) for p in packages if isinstance(p, dict)]})
    out.sort(key=lambda s: (s["day"], s["seq"] if s["seq"] is not None else 0))
    return out


def advisory_timeline(adv, cutoff=None):
    """{published_day, published_ranges, published_severity, amendments, withdrawn_day,
    withdrawn_seq, exploited_day, exploited_seq, published_seq}, prefix-filtered.

    None when the publication of the advisory is not in the prefix world.
    """
    if not isinstance(adv, dict):
        return None
    published_seq = adv.get("published_seq")
    if cutoff is not None and published_seq is not None and published_seq >= cutoff:
        return None
    published_day = adv.get("published_day")
    if not isinstance(published_day, int) or isinstance(published_day, bool):
        return None
    # published ranges/severity: a record that keeps them (W1 stores them, or a
    # test may) carries them under these keys; otherwise the record's current
    # values are the best available (correct for never-amended advisories).
    published_ranges = adv.get("published_ranges")
    if not isinstance(published_ranges, list):
        published_ranges = adv.get("ranges") if isinstance(adv.get("ranges"), list) else None
    published_severity = adv.get("published_severity")
    if not isinstance(published_severity, int) or isinstance(published_severity, bool):
        sev = adv.get("severity")
        published_severity = sev if isinstance(sev, int) and not isinstance(sev, bool) else None
    amendments = []
    for amendment in adv.get("amendments", []) or []:
        if not isinstance(amendment, dict):
            continue
        seq = _seq(amendment)
        if cutoff is not None and seq is not None and seq >= cutoff:
            continue
        day = _day(amendment)
        if day is None:
            continue
        amendments.append({
            "day": day,
            "seq": seq,
            "ranges": amendment.get("ranges") if isinstance(amendment.get("ranges"), list) else None,
            "severity": amendment.get("severity") if isinstance(amendment.get("severity"), int) and not isinstance(amendment.get("severity"), bool) else None,
        })
    withdrawn_seq = adv.get("withdrawn_seq")
    if not isinstance(withdrawn_seq, int) or isinstance(withdrawn_seq, bool):
        withdrawn_seq = None
    if cutoff is not None and withdrawn_seq is not None and withdrawn_seq >= cutoff:
        withdrawn_seq = None
    withdrawn_day = adv.get("withdrawn_day")
    if withdrawn_seq is None:
        withdrawn_day = None
    elif not isinstance(withdrawn_day, int) or isinstance(withdrawn_day, bool):
        withdrawn_day = None
    exploited_seq = adv.get("exploited_seq")
    if not isinstance(exploited_seq, int) or isinstance(exploited_seq, bool):
        exploited_seq = None
    if cutoff is not None and exploited_seq is not None and exploited_seq >= cutoff:
        exploited_seq = None
    exploited_day = adv.get("exploited_day")
    if exploited_seq is None:
        exploited_day = None
    elif not isinstance(exploited_day, int) or isinstance(exploited_day, bool):
        exploited_day = None
    return {
        "published_day": published_day,
        "published_ranges": published_ranges,
        "published_severity": published_severity,
        "amendments": amendments,
        "withdrawn_day": withdrawn_day,
        "withdrawn_seq": withdrawn_seq,
        "exploited_day": exploited_day,
        "exploited_seq": exploited_seq,
        "published_seq": published_seq,
        "ecosystem": adv.get("ecosystem"),
        "package": adv.get("package"),
    }


# ------------------------------------------------------- moment reading

def _amendment_at(amendments, moment):
    """The last amendment with (day, seq) <= moment, or None."""
    chosen = None
    for amendment in amendments:
        m = (amendment["day"], amendment["seq"] if amendment["seq"] is not None else 0)
        if m <= moment:
            if chosen is None:
                chosen = amendment
                continue
            c = (chosen["day"], chosen["seq"] if chosen["seq"] is not None else 0)
            if m > c:
                chosen = amendment
    return chosen


def advisory_at(adv, moment, cutoff=None):
    """The advisory's ranges/severity at `moment` (a (day, seq) tuple), and whether it
    covers at that moment: covers = False at/before... no — False before the publication
    and at/after the withdrawal moment.
    """
    timeline = advisory_timeline(adv, cutoff)
    if timeline is None:
        return {"ranges": None, "severity": None, "covers": False}

    pub_moment = (timeline["published_day"], timeline["published_seq"] if timeline["published_seq"] is not None else 0)
    covers = moment >= pub_moment
    if covers and timeline["withdrawn_day"] is not None:
        withdrawal_moment = (timeline["withdrawn_day"], timeline["withdrawn_seq"] if timeline["withdrawn_seq"] is not None else 0)
        covers = moment < withdrawal_moment
    if not covers:
        return {"ranges": None, "severity": None, "covers": False}

    amendment = _amendment_at(timeline["amendments"], moment)
    if amendment is not None:
        ranges = amendment["ranges"] if amendment["ranges"] is not None else timeline["published_ranges"]
        severity = amendment["severity"] if amendment["severity"] is not None else timeline["published_severity"]
        # NOTE (plan gap): published_{ranges,severity} fall back to the record's
        # current values when the record does not store them.
    else:
        ranges = timeline["published_ranges"]
        severity = timeline["published_severity"]
    return {"ranges": ranges, "severity": severity, "covers": True}


def _running_packages(dep, moment, cutoff=None):
    """The packages the deployment ran at `moment` (last scan point <= moment)."""
    best = None
    for scan in scan_timeline(dep, cutoff):
        m = (scan["day"], scan["seq"] if scan["seq"] is not None else 0)
        if m <= moment:
            if best is None or m > (best["day"], best["seq"] if best["seq"] is not None else 0):
                best = scan
    return best["packages"] if best is not None else []


def _rule2_holds(dep, advisory, moment, timeline, cutoff=None):
    """§1 rule 2 at `moment`: the advisory covers, the deployment runs the
    advisory's package at a version inside one of its ranges."""
    adv_state = advisory_at(advisory, moment, cutoff)
    if not adv_state["covers"]:
        return False
    ranges = adv_state["ranges"]
    if not isinstance(ranges, list):
        return False
    ecosystem = timeline.get("ecosystem")
    package = timeline.get("package")
    packages = _running_packages(dep, moment, cutoff)
    running_version = None
    for p in packages:
        if isinstance(p, dict) and p.get("ecosystem") == ecosystem and p.get("package") == package:
            running_version = p.get("version")
            break
    if running_version is None:
        return False
    version_t = parse_version(running_version, ecosystem or "plain")
    if version_t is None:
        return False
    for r in ranges:
        rng = parse_range(r, ecosystem or "plain")
        if rng is None:
            continue
        if rng[0] is not None and version_t < rng[0]:
            continue
        if rng[1] is not None and version_t >= rng[1]:
            continue
        return True
    return False


def exposure_intervals(dep, advisory, state=None, cutoff=None):
    """[{"opened_day", "closed_day"}] — one interval per hold stretch.

    `state` is accepted, unused, for interface compatibility. A close-then-
    reopen is a new exposure. `closed_day` is the day of the moment rule 2
    last failed to hold (None while open).
    """
    timeline = advisory_timeline(advisory, cutoff)
    if timeline is None:
        return []
    points = []
    pub_seq = timeline["published_seq"]
    points.append((timeline["published_day"], pub_seq if pub_seq is not None else 0, "publication"))
    for amendment in timeline["amendments"]:
        seq = amendment["seq"]
        points.append((amendment["day"], seq if seq is not None else 0, "amendment"))
    if timeline["withdrawn_day"] is not None:
        wseq = timeline["withdrawn_seq"]
        points.append((timeline["withdrawn_day"], wseq if wseq is not None else 0, "withdrawal"))
    for scan in scan_timeline(dep, cutoff):
        seq = scan["seq"]
        points.append((scan["day"], seq if seq is not None else 0, "scan"))
    points.sort(key=lambda p: (p[0], p[1]))

    intervals = []
    stretch_start = None
    seen_times = set()
    for day, seq, _kind in points:
        key = (day, seq)
        if key in seen_times:
            continue
        seen_times.add(key)
        moment = (day, seq)
        if _rule2_holds(dep, advisory, moment, timeline, cutoff):
            if stretch_start is None:
                stretch_start = moment
        else:
            if stretch_start is not None:
                intervals.append({"opened_day": stretch_start[0], "closed_day": day})
                stretch_start = None
    if stretch_start is not None:
        intervals.append({"opened_day": stretch_start[0], "closed_day": None})
    return intervals


# ------------------------------------------------------ prefix reads

def _accepted_on(state, deployment_id, advisory_id, day, cutoff=None):
    """The highest until among acceptances covering `day` (from <= day <= until), or None."""
    best = None
    for acceptance in state.get("acceptances", []) or []:
        if not isinstance(acceptance, dict):
            continue
        if acceptance.get("deployment_id") != deployment_id:
            continue
        if acceptance.get("advisory_id") != advisory_id:
            continue
        seq = _seq(acceptance)
        if cutoff is not None and seq is not None and seq >= cutoff:
            continue
        from_ = acceptance.get("from")
        until = acceptance.get("until")
        if not isinstance(from_, int) or isinstance(from_, bool):
            continue
        if not isinstance(until, int) or isinstance(until, bool):
            continue
        if from_ <= day <= until:
            if best is None or until > best:
                best = until
    return best


def _criticality_on(dep, day, cutoff=None):
    """The criticality the deployment has on `day` (§11), walking its change
    history (prefix-filtered)."""
    crit = dep.get("base_criticality", dep.get("criticality", 3))
    changes = []
    for change in dep.get("changes", []) or []:
        day_, seq = _change_day_seq(change)
        if day_ is None:
            continue
        if cutoff is not None and seq is not None and seq >= cutoff:
            continue
        changes.append((day_, seq if seq is not None else 0, change))
    changes.sort(key=lambda c: (c[0], c[1]))
    for day_, _seq, change in changes:
        if day_ > day:
            break
        if "criticality" in change:
            crit = change["criticality"]
    return crit


def _day_moment(day):
    """The 'end of day' moment: a (day, +inf) marker so every record with
    day <= the read is up to it."""
    return (day, float("inf"))


def _advisory_severity_on(adv, day, cutoff=None):
    """The severity on the end of `day` (the day read)."""
    timeline = advisory_timeline(adv, cutoff)
    if timeline is None:
        return None
    moment = _day_moment(day)
    amendment = _amendment_at(timeline["amendments"], moment)
    if amendment is not None and amendment["severity"] is not None:
        return amendment["severity"]
    return timeline["published_severity"]


def open_exposures(state, day, known=None):
    """The derived exposures open at the end of `day`, in (deployment_id,
    advisory_id) order. Every open interval (opened_day <= day and (closed_day
    is None or closed_day > day)), re-derived; anything inconsistent with
    the state (no running version for the exposure's package at the day
    read) is not shown.
    """
    cutoff = prefix_cutoff(state, known)
    out = []
    for dep in state.get("deployments", {}).values():
        if not isinstance(dep, dict):
            continue
        deployment_id = dep.get("deployment_id")
        for adv in state.get("advisories", {}).values():
            if not isinstance(adv, dict):
                continue
            intervals = exposure_intervals(dep, adv, state, cutoff)
            for interval in intervals:
                if interval["opened_day"] > day:
                    continue
                closed = interval["closed_day"]
                if closed is not None and closed <= day:
                    continue
                timeline = advisory_timeline(adv, cutoff)
                if timeline is None:
                    continue
                ecosystem = timeline.get("ecosystem")
                package = timeline.get("package")
                # running packages at the end of the day read
                moment = _day_moment(day)
                packages = _running_packages(dep, moment, cutoff)
                version = None
                for p in packages:
                    if isinstance(p, dict) and p.get("ecosystem") == ecosystem and p.get("package") == package:
                        version = p.get("version")
                        break
                if version is None:
                    continue  # the exposure is not consistent with the state
                via = deps.via(packages, state.get("releases", {}), ecosystem, package) if packages else []
                fix_by = interval["opened_day"] + _delta(_advisory_severity_on(adv, day, cutoff) or 0)
                exploited_day = timeline.get("exploited_day")
                exploited = exploited_day is not None and exploited_day <= day
                accepted_until = _accepted_on(state, deployment_id, adv.get("advisory_id"), day, cutoff)
                overdue = day > fix_by and accepted_until is None
                out.append({
                    "deployment_id": deployment_id,
                    "advisory_id": adv.get("advisory_id"),
                    "ecosystem": ecosystem,
                    "package": package,
                    "version": version,
                    "via": via,
                    "opened_day": interval["opened_day"],
                    "closed_day": closed,
                    "fix_by": fix_by,
                    "exploited": exploited,
                    "overdue": overdue,
                    "accepted_until": accepted_until,
                })
    out.sort(key=lambda e: (e["deployment_id"], e["advisory_id"]))
    return out


def weight(state, exposure, day, known=None):
    """§11: criticality on that day x severity x (10 if exploited_day <= day)
    x (5 if day > fix_by and not accepted) — 0 when the exposure is accepted
    on the day."""
    if not isinstance(exposure, dict):
        return 0
    cutoff = prefix_cutoff(state, known)
    deployment_id = exposure.get("deployment_id")
    advisory_id = exposure.get("advisory_id")
    dep = state.get("deployments", {}).get(deployment_id)
    adv = state.get("advisories", {}).get(advisory_id)
    if dep is None or adv is None:
        return 0
    crit = _criticality_on(dep, day, cutoff)
    severity = _advisory_severity_on(adv, day, cutoff)
    if not isinstance(severity, int) or isinstance(severity, bool):
        severity = 0
    timeline = advisory_timeline(adv, cutoff)
    exploited_day = timeline.get("exploited_day") if timeline is not None else None
    exploited = exploited_day is not None and exploited_day <= day
    accepted_until = _accepted_on(state, deployment_id, advisory_id, day, cutoff)
    if accepted_until is not None:
        return 0
    fix_by = exposure.get("fix_by")
    weight_value = crit * severity
    if exploited:
        weight_value *= 10
    if day > fix_by:
        weight_value *= 5
    return weight_value
