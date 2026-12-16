"""Per-ecosystem version machinery (stage-2 spec §Versions).

Every package belongs to one of four ecosystems: plain, wren, heron, crane. Each
ecosystem has its own version text and its own order. Two versions are the same
version when neither is older than the other, even when written differently. Every
rule that compares versions uses this order, and every rule about a released version
means the same version, not the same text.

Where a version is expected, text that is not a version of the package's ecosystem,
or is longer than 64 characters, is invalid (→ 422 validation_failed).

A number is a non-negative integer written in decimal with at most 9 digits and no
leading zero (`0` itself is allowed). Strings compare character by character as in
stage-1 §3.

parse_version returns a tuple "key" such that, within one ecosystem, keys compare
with the ecosystem's order and two equal keys mean the same version. Keys from
different ecosystems are never compared (a loud TypeError, never a wrong answer).
"""
from __future__ import annotations

import re

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
MAX_VERSION_LEN = 64

_IDENT_RE = re.compile(r"[0-9A-Za-z-]+")


def parse_ecosystem(text):
    """One of ECOSYSTEMS, or None (→ 422 validation_failed)."""
    if isinstance(text, str) and text in ECOSYSTEMS:
        return text
    return None


def _is_number(text):
    # A number is a non-negative integer written in decimal: ASCII 0-9 only, at
    # most 9 digits, no leading zero (`0` itself allowed). str.isdigit() would
    # accept Unicode digit characters that int() also parses ("٣" -> 3); reject them.
    if not isinstance(text, str) or len(text) < 1 or len(text) > 9:
        return None
    if not re.fullmatch(r"[0-9]+", text):
        return None
    if len(text) > 1 and text.startswith("0"):
        return None
    return int(text)


def _split_dot_ids(s):
    """One or more identifiers separated by dots (each 1+ [0-9A-Za-z-]). -> list or None."""
    if not s:
        return None
    ids = s.split(".")
    if any(not _IDENT_RE.fullmatch(i) for i in ids):
        return None
    return ids


# ---- plain ----

def _parse_plain(text):
    parts = text.split(".")
    if len(parts) != 3:
        return None
    vals = []
    for p in parts:
        n = _is_number(p)
        if n is None:
            return None
        vals.append(n)
    return (0, vals[0], vals[1], vals[2])


# ---- wren ----

def _parse_wren(text):
    if text.count("+") > 1:
        return None
    core = text
    if "+" in core:
        core, build_text = core.split("+", 1)
        if _split_dot_ids(build_text) is None:
            return None
        # build metadata is ignored for comparison, only validated
    pre_ids = None
    if "-" in core:
        base, pre_text = core.split("-", 1)
        pre_ids = _split_dot_ids(pre_text)
        if pre_ids is None:
            return None
    else:
        base = core
    parts = base.split(".")
    if len(parts) != 3:
        return None
    vals = []
    for p in parts:
        n = _is_number(p)
        if n is None:
            return None
        vals.append(n)
    if pre_ids is None:
        return (0, vals[0], vals[1], vals[2], 1, ())
    enc = []
    for ident in pre_ids:
        if ident.isdigit():
            n = _is_number(ident)
            if n is None:
                return None
            enc.append((1, n, ""))
        else:
            enc.append((0, 0, ident))
    return (0, vals[0], vals[1], vals[2], 0, tuple(enc))


# ---- heron ----

_HERON_SUFFIX_RE = re.compile(r"(\.(?:post|dev)[0-9]{1,9}|(?:a|b|rc)[0-9]{1,9})$")

def _parse_heron(text):
    core = text
    epoch = 0
    if "!" in core:
        e_text, rest = core.split("!", 1)
        e = _is_number(e_text)
        if e is None or "!" in rest:
            return None
        epoch = e
        core = rest
    m = _HERON_SUFFIX_RE.search(core)
    suffix_text = m.group(1) if m else ""
    release_text = core[:m.start()] if m else core
    release_parts = release_text.split(".")
    if not (1 <= len(release_parts) <= 5):
        return None
    release = []
    for p in release_parts:
        n = _is_number(p)
        if n is None:
            return None
        release.append(n)
    release = tuple((release + [0, 0, 0, 0, 0])[:5])
    if suffix_text == "":
        rank, num = 4, 0
    else:
        mm = re.fullmatch(r"(\.post|\.dev|a|b|rc)([0-9]{1,9})", suffix_text)
        if mm is None:
            return None
        kind, num_text = mm.group(1), mm.group(2)
        n = _is_number(num_text)
        if n is None:
            return None
        rank = {".dev": 0, "a": 1, "b": 2, "rc": 3, ".post": 5}[kind]
        num = n
    return (0, epoch, release, rank, num)


# ---- crane ----

_ND_RANK = {"~": 1, ".": 4, "+": 5}
_END = (2, "")


def _nd_rank(c):
    return _ND_RANK.get(c, 3)  # a letter


_EMPTY_ND = ((2, ""),)
_EMPTY_D = (0, 0)


class _Part(tuple):
    """The runs of a crane part (upstream or revision), encoded per position:
    run 0 is non-digit, run 1 digit, run 2 non-digit, ... A run that does not exist
    yet compares as its empty counterpart (a digit run with value 0; a non-digit run
    with no characters)."""
    __slots__ = ()

    def __lt__(self, other):
        return _compare_part(self, other) < 0
    def __le__(self, other):
        return _compare_part(self, other) <= 0
    def __gt__(self, other):
        return _compare_part(self, other) > 0
    def __ge__(self, other):
        return _compare_part(self, other) >= 0
    def __eq__(self, other):
        return _compare_part(self, other) == 0
    def __ne__(self, other):
        return _compare_part(self, other) != 0
    def __hash__(self):
        return hash(tuple(self))


def _compare_part(a, b):
    n = max(len(a), len(b))
    for i in range(n):
        arun = a[i] if i < len(a) else (_EMPTY_ND if i % 2 == 0 else _EMPTY_D)
        brun = b[i] if i < len(b) else (_EMPTY_ND if i % 2 == 0 else _EMPTY_D)
        r = _compare_runs(arun, brun)
        if r != 0:
            return r
    return 0


def _compare_runs(a, b):
    i = 0
    while i < len(a) or i < len(b):
        x = a[i] if i < len(a) else _END
        y = b[i] if i < len(b) else _END
        if x != y:
            return (x > y) - (x < y)
        i += 1
    return 0


def _split_runs(s):
    """Split from the left into alternating runs: a run of characters that are not
    digits (perhaps empty), then a run of digits (perhaps empty), and so on to the end."""
    runs = []
    n = len(s)
    j = 0
    while j < n and not s[j].isdigit():
        j += 1
    runs.append(("n", s[0:j]))
    i = j
    while i < n:
        j = i
        while j < n and s[j].isdigit():
            j += 1
        runs.append(("d", s[i:j]))
        i = j
        if i >= n:
            return runs
        j = i
        while j < n and not s[j].isdigit():
            j += 1
        runs.append(("n", s[i:j]))
        i = j
    return runs


def _crane_part_key(part):
    if not part:
        return None
    if len(part) > 64:
        return None
    enc = []
    for kind, run in _split_runs(part):
        if kind == "d":
            if len(run) > 9:
                return None
            enc.append((0, int(run) if run else 0))
        else:
            enc.append(tuple((_nd_rank(c), c) for c in run) + ((2, ""),))
    return _Part(tuple(enc))


def _crane_validate(part, check_first_digit):
    if not isinstance(part, str) or not part:
        return None
    if len(part) > 64:
        return None
    if check_first_digit and not part[0].isdigit():
        return None
    if not re.fullmatch(r"[0-9A-Za-z.+~]+", part):
        return None
    return _crane_part_key(part)


def _parse_crane(text):
    core = text
    epoch = 0
    if ":" in core:
        e_text, rest = core.split(":", 1)
        e = _is_number(e_text)
        if e is None or ":" in rest:
            return None
        epoch = e
        core = rest
    revision_text = None
    if "-" in core:
        upstream_text, revision_text = core.split("-", 1)
        if not revision_text or "-" in revision_text:
            return None
    else:
        upstream_text = core
    upstream_key = _crane_validate(upstream_text, check_first_digit=True)
    if upstream_key is None:
        return None
    if revision_text is None:
        revision_key = _crane_part_key("0")
    else:
        revision_key = _crane_validate(revision_text, check_first_digit=False)
        if revision_key is None:
            return None
    return (0, epoch, upstream_key, revision_key)


# ---- dispatch ----

_PARSERS = {
    "plain": _parse_plain,
    "wren": _parse_wren,
    "heron": _parse_heron,
    "crane": _parse_crane,
}


def parse_version(text, ecosystem="plain"):
    """The comparable key for `text` in `ecosystem`, or None."""
    if not isinstance(text, str):
        return None
    if len(text) < 1 or len(text) > MAX_VERSION_LEN:
        return None
    parser = _PARSERS.get(ecosystem)
    if parser is None:
        return None
    try:
        return parser(text)
    except Exception:
        return None


def parse_range(value, ecosystem="plain"):
    """Parse {"introduced": text|null, "fixed": text|null} (bounds in the advisory's
    own ecosystem). introduced must be older than fixed when both are versions.
    Returns (introduced_key, fixed_key) or None."""
    if not isinstance(value, dict):
        return None
    if set(value) != {"introduced", "fixed"}:
        return None
    intro_raw, fixed_raw = value["introduced"], value["fixed"]
    if intro_raw is not None and not isinstance(intro_raw, str):
        return None
    if fixed_raw is not None and not isinstance(fixed_raw, str):
        return None
    intro = parse_version(intro_raw, ecosystem) if intro_raw is not None else None
    fixed = parse_version(fixed_raw, ecosystem) if fixed_raw is not None else None
    if intro_raw is not None and intro is None:
        return None
    if fixed_raw is not None and fixed is None:
        return None
    if intro is not None and fixed is not None and not (intro < fixed):
        return None
    return (intro, fixed)


def range_contains(version_text, introduced_text, fixed_text, ecosystem="plain"):
    """True when the version is inside the range: introduced null -> open lower bound;
    fixed null -> open upper bound; fixed is exclusive."""
    v = parse_version(version_text, ecosystem)
    if v is None:
        return False
    intro = parse_version(introduced_text, ecosystem) if introduced_text is not None else None
    fixed = parse_version(fixed_text, ecosystem) if fixed_text is not None else None
    if introduced_text is not None and intro is None:
        return False
    if fixed_text is not None and fixed is None:
        return False
    if intro is not None and v < intro:
        return False
    if fixed is not None and v >= fixed:
        return False
    return True
