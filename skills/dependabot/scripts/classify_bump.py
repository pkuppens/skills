#!/usr/bin/env python3
"""Classify dependabot version bumps in a PR diff by semver severity.

Reads a unified diff (e.g. `gh pr diff <number>`) from stdin or a file
argument, extracts every '"<package>": "<old>"' -> '"<package>": "<new>"'
pair changed in a package.json-style diff, and classifies each as
major/minor/patch/downgrade using numeric tuple comparison — never string
comparison, so "1.9.0" -> "1.11.0" is correctly seen as a minor bump, not
a downgrade.

Handles dependabot "group" PRs (multiple packages bumped in one PR) by
reporting every package plus the overall (worst) severity across all of
them.

Beyond the severity, prints a GATE verdict applying the auto-merge rule:
a bump is auto-mergeable only when the major component is unchanged AND
the new version is an overall semver increase. Everything else -- major
bumps, any decrease, an unparseable pair -- is HOLD, for a human.

For npm it reads only `package.json` hunks — `package-lock.json` records each resolved dependency's version under a bare "version"
key with no package name on that line, which would otherwise produce noisy,
mislabeled duplicate entries for every transitive dependency the lockfile
also bumped.

That omission has a real consequence on group PRs: when a package's
existing range already covers the new version (`^5.0.2` covering 5.0.3),
dependabot updates only the lock file and the manifest diff shows nothing,
so the package goes unreported. Pass `--body <file>` with the PR body
(`gh pr view <n> --json body --jq .body`) to reconcile against dependabot's
own authoritative "Updates `pkg` from X to Y" lines — this recovers the
lock-only bumps without parsing the lock file, and flags any disagreement
between the two sources rather than silently preferring one.

For uv and pip it reads `uv.lock`, `pyproject.toml` and `requirements*.txt`
hunks, file by file. A stale manifest can make a PR title claim an upgrade
while another file in the same diff lowers the live version
(pkuppens/sir-read-a-lot#60: title 1.0.0 -> 1.2.2, uv.lock 1.2.4 -> 1.2.2).
Any decrease in the diff wins: it reports "downgrade", or "conflict" when the
PR body claims something else.

Usage:
    gh pr diff 109 | python classify_bump.py
    python classify_bump.py pr109.diff
    python classify_bump.py pr109.diff --body pr109-body.md
    python classify_bump.py pr109.diff --body pr109-body.md --manifest package.json
    python classify_bump.py --self-test   # verify the gate rule itself

--manifest (repeatable) names the project's own manifest files. With it every
package is tagged direct or indirect, and a MAJOR-USE line says whether every
major is indirect. Without it a lock-only package is tagged unknown.
"""
import json
import re
import sys

FILE_HEADER = re.compile(r'^\+\+\+ b/(.*)$')
VERSION_LINE = re.compile(
    r'^([+-])\s*"([^"]+)"\s*:\s*"[\^~]?([0-9]+(?:\.[0-9]+){0,2}[^"]*)"'
)

# `uses: owner/repo@v5` in a workflow or composite-action file.
ACTION_USES = re.compile(r'^([+-])\s*(?:-\s*)?uses:\s*([^@\s]+)@(v?[0-9][^\s#]*)')
WORKFLOW_FILE = re.compile(r'(^|/)\.github/(workflows/[^/]+\.ya?ml|actions/.+\.ya?ml)$|(^|/)action\.ya?ml$')

# Dependabot writes one of these per package in every PR body it opens,
# for single and group PRs alike. It is generated from the update metadata
# rather than from the diff, which is what makes it a usable cross-check.
BODY_UPDATE_LINE = re.compile(
    r'Updates\s+`([^`]+)`\s+from\s+([0-9][^\s]*)\s+to\s+([0-9][^\s]*)'
)
# A group PR body opens with a "| Package | From | To |" table naming every
# package. GitHub truncates long bodies, which can cut off the trailing
# "Updates" lines (babblr#343: 13 in the table, 9 "Updates" lines), but the
# table comes first and survives.
BODY_TABLE_ROW = re.compile(
    r'^\|\s*(?:\[([^\]]+)\]\([^)]*\)|([^|\s]+))\s*\|\s*`([0-9][^`]*)`\s*\|\s*`([0-9][^`]*)`\s*\|',
    re.M,
)
# A single-package PR body has no "Updates" line, only
# "Bumps [pkg](url) from X to Y."
BODY_BUMPS_LINE = re.compile(
    r'^Bumps\s+(?:\[([^\]]+)\]\([^)]*\)|`?([^\s`\[]+)`?)\s+from\s+([0-9]\S*)\s+to\s+([0-9]\S*)', re.M
)
# The "with N updates" claim in a group PR's opening sentence.
BODY_GROUP_COUNT = re.compile(r'with\s+(\d+)\s+updates?')

SEVERITY_ORDER = {"downgrade": 5, "major": 4, "minor": 3, "tag": 2, "patch": 1, "unchanged": 0}

# The only severities that may be approved and merged without a human
# looking (patch, minor, and the GitHub-Actions-only "tag"). Keep this in sync with the decision table in SKILL.md -- every
# key in SEVERITY_ORDER needs a row there, which is what makes "downgrade"
# and "unchanged" defined outcomes rather than silent fall-throughs.
# "tag" is an increase of a single-level version of a GitHub Action
# (`@v5` -> `@v7`): there is no major.minor.patch to read a risk level from,
# so CI decides. It is deliberately limited to Actions seen in workflow files
# -- Docker tags (`node:20` -> `22`) and calver (`2024` -> `2025`) are single
# integers too, but a runtime or schema change there is not exercised by PR CI.
AUTO_MERGEABLE = {"patch", "minor", "tag"}

# A version with one numeric component and nothing else ("5", "v7"). Semver
# needs three components, so these are tag-style identifiers (GitHub Actions
# major tags, Docker major tags), where "major" carries no breaking-change
# signal of its own.
SINGLE_LEVEL = re.compile(r"^v?(\d+)$")


def single_level(v: str) -> int | None:
    """Return the integer for a single-level version like "5" or "v7", else None."""
    m = SINGLE_LEVEL.match(v.strip())
    return int(m.group(1)) if m else None


def classify_versions(old: str, new: str, is_action: bool = False) -> str:
    """Classify an old -> new pair of version strings.

    Both sides single-level AND the package is a GitHub Action -> compare as
    integers and report "tag" for an increase. Anything else goes through
    semver, so a single-level Docker/calver bump reads as "major" and holds.
    """
    o, n = single_level(old), single_level(new)
    if is_action and o is not None and n is not None:
        return "tag" if n > o else "downgrade" if n < o else "unchanged"
    return classify(parse_version(old), parse_version(new))


def parse_version(v: str) -> tuple[int, int, int]:
    v = v.split("-")[0].split("+")[0]  # drop pre-release/build metadata
    parts = v.split(".")
    nums = []
    for p in parts[:3]:
        m = re.match(r"\d+", p)
        nums.append(int(m.group()) if m else 0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)  # type: ignore[return-value]


def classify(old: tuple[int, int, int], new: tuple[int, int, int]) -> str:
    """Severity of an old -> new pair of (major, minor, patch) tuples.

    SemVer 2.0.0 item 4: while the major is 0, anything MAY change at any
    time. It does not say how to read 0.y.z, so this follows the npm caret
    and Cargo convention, the strictest common reading: the leftmost non-zero
    component is the breaking one. Hence 0.1.2 -> 0.2.0 is "major", and so is
    0.0.1 -> 0.0.2 (^0.0.1 admits no other version). 0.1.2 -> 0.1.5 stays "patch".
    """
    if new > old:
        if new[0] != old[0]:
            return "major"
        if old[0] == 0:
            if new[1] != old[1]:
                return "major"
            if old[1] == 0:
                return "major"
            return "patch"
        if new[1] != old[1]:
            return "minor"
        return "patch"
    if new < old:
        return "downgrade"
    return "unchanged"


def gate(severity: str) -> tuple[str, str]:
    """Apply the auto-merge rule to an overall severity.

    Returns (verdict, reason). The rule is deliberately stated in terms of
    the semver comparison rather than per-component arithmetic: a minor bump
    normally resets the patch component (1.2.3 -> 1.3.1), which is an
    increase overall even though the patch number went down. Comparing the
    tuples as a whole gets that right, where checking each component in
    isolation would wrongly read it as a decrease.
    """
    if severity == "tag":
        return "AUTO", "single-level tag increase (no semver) -- green CI and a clean rebase decide"
    if severity in AUTO_MERGEABLE:
        return "AUTO", f"{severity} bump, major unchanged and version increased"
    if severity == "major":
        return "HOLD", "major bump -- can be breaking even with green CI"
    if severity == "downgrade":
        return "HOLD", "version decreases -- never an expected dependabot bump"
    if severity == "unchanged":
        return "HOLD", "no effective version change -- nothing to approve"
    if severity == "conflict":
        return "HOLD", "the diff and the PR body disagree about the change"
    return "HOLD", f"unclassifiable severity {severity!r}"


QUOTED = re.compile(r'"([^"\n]+)"')
PEP508_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*(?:\[[^\]]*\])?\s*(?:[<>=!~;@(]|$)")
CONTAINER_KEYS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")


def norm_name(name: str) -> str:
    """Normalise a package name: PyPI treats `-`, `_` and `.` alike and ignores case."""
    return re.sub(r"[-_.]+", "-", name).lower()


def manifest_names(path: str, text: str) -> set[str]:
    """Names a project declares itself: its direct dependencies.

    package.json: the dependency tables. pyproject.toml: every quoted
    PEP 508 requirement string. Anything else is read as requirements.txt,
    one name per line. Deliberately loose for pyproject (it may also pick up a
    quoted word that is not a dependency): a false "direct" only sends a
    package down the stricter path, never the looser one.
    """
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    names: set[str] = set()
    if base == "package.json":
        try:
            data = json.loads(text)
        except ValueError:
            return names
        for key in CONTAINER_KEYS:
            names.update(norm_name(n) for n in (data.get(key) or {}))
    elif base.endswith(".toml"):
        for m in QUOTED.finditer(text):
            req = PEP508_NAME.match(m.group(1))
            if req:
                names.add(norm_name(req.group(1)))
    else:
        for line in text.splitlines():
            req = PEP508_NAME.match(line)
            if req and not line.lstrip().startswith("-"):
                names.add(norm_name(req.group(1)))
    return names


def use_of(pkg: str, source: str, names: set[str] | None, is_action: bool = False) -> str:
    """direct | indirect | unknown for one package.

    An Action `uses:` line or a manifest-diff entry is direct by definition.
    A lock-only package is direct when the manifest names it, else indirect.
    Without any manifest to read, a lock-only package is unknown (never
    guessed), and callers treat unknown like direct.
    """
    if is_action or source == "manifest":
        return "direct"
    if names is None:
        return "unknown"
    return "direct" if norm_name(pkg) in names else "indirect"


COOLDOWN_RANK = {"ok": 0, "notice": 1, "review": 2, "hold": 3}


def cooldown_outcome(severity: str, young: bool, advisory: bool = False) -> str:
    """Review outcome of one package against the cooldown, by its own severity.

    ok      cooldown met, or a security update (advisory in the PR body)
    notice  patch or Actions tag still young: may pass, print the notice
    review  minor still young: comment, ask for a human look, do not merge
    hold    major still young: hold, name the date it matures
    """
    if not young or advisory:
        return "ok"
    if severity == "major":
        return "hold"
    if severity == "minor":
        return "review"
    if severity in ("patch", "tag"):
        return "notice"
    return "hold"  # downgrade, unchanged, conflict: never pass on a young version


def group_cooldown_outcome(outcomes: list[str]) -> str:
    """A PR cannot be split, so the worst package decides."""
    return max(outcomes, key=COOLDOWN_RANK.__getitem__, default="ok")


def parse_diff(text: str) -> dict[str, tuple[str, str]]:
    """Extract {package: (old, new)} from manifest hunks of a unified diff."""
    removed: dict[str, str] = {}
    found: dict[str, tuple[str, str]] = {}
    in_manifest = False

    for line in text.splitlines():
        header = FILE_HEADER.match(line)
        if header:
            in_manifest = header.group(1).endswith("package.json")
            removed.clear()
            continue
        if not in_manifest:
            continue
        m = VERSION_LINE.match(line)
        if not m:
            continue
        sign, pkg, ver = m.groups()
        if sign == "-":
            removed[pkg] = ver
        elif pkg in removed:
            found[pkg] = (removed.pop(pkg), ver)
    return found


# `name==1.2` / `"name[extra]>=1.2",` in pyproject.toml or requirements*.txt.
PY_REQUIREMENT = re.compile(
    r'^\s*"?([A-Za-z0-9][A-Za-z0-9_.-]*)\s*(?:\[[^\]]*\])?\s*(==|>=|~=)\s*([0-9][^\s,;"\']*)'
)
TOML_NAME = re.compile(r'^name = "([^"]+)"')
TOML_VERSION = re.compile(r'^version = "([^"]+)"')
# Which file's numbers to report: the resolved version beats a pin, a pin beats a floor.
PY_RANK = {"lock": 0, "==": 1, "~=": 2, ">=": 2}


def parse_python(text: str) -> dict[str, tuple[str, str, str]]:
    """Extract {package: (old, new, source)} from uv/pip hunks of a unified diff.

    Every file is read on its own, because a stale requirements file and the
    live lock file can move the same package in opposite directions. If any
    of them lowers the version, that pair is returned. source is "lock-only"
    when only uv.lock mentions the package, else "manifest".
    """
    seen: dict[str, list[tuple[str, str, str]]] = {}  # name -> (old, new, kind)
    removed: dict[tuple[str, str], str] = {}
    kind_of_file, lock_name = "", None

    def pair(name: str, kind: str, sign: str, ver: str) -> None:
        if sign == "-":
            removed[(name, kind)] = ver
        elif (name, kind) in removed:
            seen.setdefault(name, []).append((removed.pop((name, kind)), ver, kind))

    for line in text.splitlines():
        header = FILE_HEADER.match(line)
        if header:
            base = header.group(1).rsplit("/", 1)[-1]
            if base == "uv.lock":
                kind_of_file = "lock"
            elif base == "pyproject.toml" or (base.startswith("requirements") and base.endswith(".txt")):
                kind_of_file = "manifest"
            else:
                kind_of_file = ""
            removed.clear()
            lock_name = None
            continue
        if line.startswith("@@"):
            removed.clear()
            lock_name = None
            continue
        if not kind_of_file or not line or line[0] not in " +-":
            continue
        sign, body = line[0], line[1:]
        if kind_of_file == "lock":
            if body.startswith("[[package]]"):
                lock_name = None
            name = TOML_NAME.match(body)
            if name:
                lock_name = norm_name(name.group(1))
            ver = TOML_VERSION.match(body)
            if ver and lock_name and sign != " ":
                pair(lock_name, "lock", sign, ver.group(1))
        elif sign != " ":
            req = PY_REQUIREMENT.match(body)
            if req:
                pair(norm_name(req.group(1)), req.group(2), sign, req.group(3))

    found: dict[str, tuple[str, str, str]] = {}
    for name, pairs in seen.items():
        down = [p for p in pairs if parse_version(p[1]) < parse_version(p[0])]
        old, new, _ = min(down or pairs, key=lambda p: PY_RANK[p[2]])
        source = "lock-only" if all(p[2] == "lock" for p in pairs) else "manifest"
        found[name] = (old, new, source)
    return found


def parse_actions(text: str) -> dict[str, tuple[str, str]]:
    """Extract {action: (old, new)} from `uses:` lines in workflow files of a diff."""
    removed: dict[str, str] = {}
    found: dict[str, tuple[str, str]] = {}
    in_workflow = False
    for line in text.splitlines():
        header = FILE_HEADER.match(line)
        if header:
            in_workflow = bool(WORKFLOW_FILE.search(header.group(1)))
            removed.clear()
            continue
        if not in_workflow:
            continue
        m = ACTION_USES.match(line)
        if not m:
            continue
        sign, action, ver = m.groups()
        if sign == "-":
            removed[action] = ver
        elif action in removed:
            found[action] = (removed.pop(action).lstrip("v"), ver.lstrip("v"))  # body writes "5", not "v5"
    return found


def parse_body(text: str) -> tuple[dict[str, tuple[str, str]], int | None]:
    """Extract {package: (old, new)} and the claimed update count from a PR body."""
    found = {
        (m.group(1) or m.group(2)): (m.group(3).rstrip("."), m.group(4).rstrip("."))
        for m in BODY_BUMPS_LINE.finditer(text)
    }
    found.update({(m.group(1) or m.group(2)): (m.group(3), m.group(4)) for m in BODY_TABLE_ROW.finditer(text)})
    found.update({m.group(1): (m.group(2), m.group(3)) for m in BODY_UPDATE_LINE.finditer(text)})
    # Only the opening text: quoted release notes further down have their own "with N updates".
    claim = BODY_GROUP_COUNT.search(text.split("<details>")[0])
    return found, int(claim.group(1)) if claim else None


def reconcile(
    diff_pkgs: dict[str, tuple[str, str]],
    body_pkgs: dict[str, tuple[str, str]],
    actions: frozenset[str] = frozenset(),
    python: dict[str, tuple[str, str, str]] | None = None,
) -> tuple[list[tuple[str, str, str, str, str]], list[str]]:
    """Merge diff and body findings into one package list, plus any warnings.

    Returns (rows, warnings) where each row is
    (package, old, new, severity, source). Disagreement between the two
    sources is reported as a warning and classified as "conflict" rather
    than resolved by preferring one — if the manifest and dependabot's own
    metadata disagree about a version, that is exactly the case a human
    should look at.
    """
    rows: list[tuple[str, str, str, str, str]] = []
    warnings: list[str] = []

    # PyPI treats `Foo_bar` and `foo-bar` as one package: key them as the body writes them.
    body_names = {norm_name(n): n for n in body_pkgs}
    python = {body_names.get(n, n): v for n, v in (python or {}).items()}

    for pkg in sorted(set(diff_pkgs) | set(body_pkgs) | set(python)):
        if pkg in python:
            old, new, source = python[pkg]
            severity = classify_versions(old, new)
            claim = body_pkgs.get(pkg)
            # The old side may differ between a floor and a resolved version, so
            # compare targets and direction, not the whole pair.
            if claim and (parse_version(claim[1]) != parse_version(new)
                          or (severity == "downgrade") != (classify_versions(*claim) == "downgrade")):
                warnings.append(
                    f"{pkg}: the diff says {old} -> {new} but PR body says {claim[0]} -> {claim[1]} -- sources disagree"
                )
                severity = "conflict"
            elif claim and severity != "downgrade":
                severity = max(severity, classify_versions(*claim), key=SEVERITY_ORDER.__getitem__)
            rows.append((pkg, old, new, severity, source))
            continue
        in_diff, in_body = diff_pkgs.get(pkg), body_pkgs.get(pkg)
        if in_diff and in_body and in_diff != in_body:
            warnings.append(
                f"{pkg}: manifest says {in_diff[0]} -> {in_diff[1]} but PR body says "
                f"{in_body[0]} -> {in_body[1]} -- sources disagree"
            )
            rows.append((pkg, in_diff[0], in_diff[1], "conflict", "diff/body"))
            continue
        old, new = in_diff or in_body  # type: ignore[misc]
        # Present in the manifest diff = an explicit range change. Present
        # only in the body = dependabot bumped the lock file because the
        # existing range already covered the new version.
        source = "manifest" if in_diff else "lock-only"
        rows.append((pkg, old, new, classify_versions(old, new, pkg in actions), source))

    return rows, warnings


def self_test() -> int:
    """Verify the gate rule and the reconciliation against known cases.

    Executable so the rule in SKILL.md is checked by running it, not by
    re-reading prose. Covers each example in the rule, the two non-bump
    severities the classifier can emit, and the real group-PR case that
    motivated reconciliation (babblr#325: 3 packages claimed, 2 visible
    in the manifest).
    """
    cases = [
        # (old, new, expected_severity, expected_verdict)
        ("1.2.3", "1.3.0", "minor", "AUTO"),      # minor bump, patch reset
        ("1.2.3", "1.2.4", "patch", "AUTO"),      # plain patch bump
        ("1.2.3", "1.3.1", "minor", "AUTO"),      # minor up, patch lower: still an increase
        ("1.2.3", "1.1.0", "downgrade", "HOLD"),  # minor decrease
        ("1.2.3", "1.2.1", "downgrade", "HOLD"),  # patch decrease
        ("1.2.3", "2.0.0", "major", "HOLD"),      # major bump
        ("1.9.0", "1.11.0", "minor", "AUTO"),     # numeric, not lexicographic
        ("1.2.3", "1.2.3", "unchanged", "HOLD"),  # no-op
        # 0.y.z: the leftmost non-zero component is the breaking one (SemVer 2.0.0 item 4).
        ("0.9.0", "0.10.0", "major", "HOLD"),     # 0.x minor bump may break
        ("0.1.2", "0.2.0", "major", "HOLD"),
        ("0.1.2", "0.1.5", "patch", "AUTO"),      # same 0.x: patch
        ("0.0.1", "0.0.2", "major", "HOLD"),      # 0.0.x: every release may break
        ("0.0.3", "0.1.0", "major", "HOLD"),
        ("0.9.0", "1.0.0", "major", "HOLD"),
        ("0.1.2", "0.1.1", "downgrade", "HOLD"),
        # Single-level versions: AUTO only for a GitHub Action seen in a workflow file.
        ("5", "7", "tag", "AUTO", "action"),          # actions/checkout@v5 -> @v7
        ("v5", "v7", "tag", "AUTO", "action"),        # same with a v prefix
        ("7", "5", "downgrade", "HOLD", "action"),    # a tag going backwards still holds
        ("7", "7", "unchanged", "HOLD", "action"),    # no-op tag
        ("5", "6.0.0", "major", "HOLD", "action"),    # mixed shapes fall back to semver
        ("5", "5.0.1", "patch", "AUTO", "action"),    # mixed shapes fall back to semver
        ("20", "22", "major", "HOLD"),                # Docker-style tag: not an action, so semver major
        ("2024", "2025", "major", "HOLD"),            # calver: not an action, so semver major
    ]
    failures = 0
    for old, new, want_sev, want_verdict, *rest in cases:
        is_action = bool(rest and rest[0] == "action")
        got_sev = classify_versions(old, new, is_action)
        got_verdict, _ = gate(got_sev)
        ok = got_sev == want_sev and got_verdict == want_verdict
        failures += not ok
        print(
            f"{'PASS' if ok else 'FAIL'} {old:>8s} -> {new:<8s} "
            f"severity={got_sev} (want {want_sev}) "
            f"verdict={got_verdict} (want {want_verdict})"
        )

    # Every severity the classifier can produce must have a defined verdict.
    for severity in SEVERITY_ORDER:
        verdict, reason = gate(severity)
        if verdict not in {"AUTO", "HOLD"} or not reason:
            print(f"FAIL severity {severity!r} has no defined gate verdict")
            failures += 1

    # Reconciliation: the babblr#325 shape -- vitest is bumped only in the
    # lock file because ^5.0.2 already covered 5.0.3, so the manifest diff
    # shows 2 of the 3 packages the body names.
    body = (
        "Bumps the monthly-updates group in /frontend with 3 updates: "
        "@vitest/ui, electron and vitest.\n"
        "Updates `@vitest/ui` from 5.0.2 to 5.0.3\n"
        "Updates `electron` from 44.5.0 to 44.5.1\n"
        "Updates `vitest` from 5.0.2 to 5.0.3\n"
    )
    body_pkgs, claim = parse_body(body)
    diff_pkgs = {"@vitest/ui": ("5.0.2", "5.0.3"), "electron": ("44.5.0", "44.5.1")}
    rows, warnings = reconcile(diff_pkgs, body_pkgs)
    recon_checks = [
        ("body names 3 packages", len(body_pkgs) == 3),
        ("claimed count parsed as 3", claim == 3),
        ("reconciled list has all 3", len(rows) == 3),
        ("vitest recovered as lock-only", any(r[0] == "vitest" and r[4] == "lock-only" for r in rows)),
        ("no false conflicts", not warnings),
        ("overall still patch", max(rows, key=lambda r: SEVERITY_ORDER.get(r[3], 99))[3] == "patch"),
    ]
    for label, ok in recon_checks:
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} reconcile: {label}")

    # A genuine disagreement must surface as a conflict, not be smoothed over.
    rows, warnings = reconcile({"lodash": ("4.17.20", "5.0.0")}, {"lodash": ("4.17.20", "4.17.21")})
    conflict_ok = len(warnings) == 1 and rows[0][3] == "conflict"
    gate_ok = gate("conflict")[0] == "HOLD"
    failures += not conflict_ok
    failures += not gate_ok
    print(f"{'PASS' if conflict_ok else 'FAIL'} reconcile: source disagreement raises a conflict")
    print(f"{'PASS' if gate_ok else 'FAIL'} reconcile: a conflict gates to HOLD")

    # Truncated body (babblr#343 shape): vitest is in the opening table but
    # its "Updates" line was cut off, and it is lock-only in the diff.
    body = (
        "Bumps the monthly-updates group in /frontend with 2 updates:\n\n"
        "| Package | From | To |\n| --- | --- | --- |\n"
        "| [jsdom](https://github.com/jsdom/jsdom) | `30.1.2` | `30.1.3` |\n"
        "| [vitest](https://github.com/vitest-dev/vitest) | `5.0.4` | `5.0.5` |\n\n"
        "Updates `jsdom` from 30.1.2 to 30.1.3\n"
    )
    body_pkgs, claim = parse_body(body)
    table_ok = body_pkgs.get("vitest") == ("5.0.4", "5.0.5") and len(body_pkgs) == claim == 2
    failures += not table_ok
    print(f"{'PASS' if table_ok else 'FAIL'} parse_body: table row recovers a truncated 'Updates' line")

    # Group PR: a tag bump alongside a patch bump reports as tag (ranked above patch),
    # and alongside a major it still reports major.
    rows, _ = reconcile({"a/x": ("5", "7"), "p": ("1.0.0", "1.0.1")}, {}, frozenset({"a/x"}))
    group_ok = max(rows, key=lambda r: SEVERITY_ORDER[r[3]])[3] == "tag"
    rows, _ = reconcile({"a/x": ("5", "7"), "p": ("1.0.0", "2.0.0")}, {}, frozenset({"a/x"}))
    group_ok = group_ok and max(rows, key=lambda r: SEVERITY_ORDER[r[3]])[3] == "major"
    failures += not group_ok
    print(f"{'PASS' if group_ok else 'FAIL'} reconcile: group ordering tag > patch, major > tag")

    # Workflow-file parsing: only `uses:` lines under .github/workflows count.
    wf = chr(10).join([
        "+++ b/.github/workflows/ci.yml",
        "-      - uses: actions/checkout@v5",
        "+      - uses: actions/checkout@v7",
        "+++ b/docker/Dockerfile",
        "-uses: node@20",
        "+uses: node@22",
    ])
    wf_ok = parse_actions(wf) == {"actions/checkout": ("5", "7")}
    failures += not wf_ok
    print(f"{'PASS' if wf_ok else 'FAIL'} parse_actions: workflow `uses:` lines only")

    # Direct / indirect: manifest names decide for lock-only packages.
    pj = '{"dependencies": {"react": "^19"}, "devDependencies": {"@scope/Tool": "^1"}}'
    pyp = 'dependencies = [\n  "Requests[socks]>=2.31",\n  "my_pkg~=1.0",\n]\n'
    names = manifest_names("package.json", pj) | manifest_names("pyproject.toml", pyp)
    names |= manifest_names("requirements.txt", "# c\nflask==3.0\n-r other.txt\n")
    use_checks = [
        ("package.json dependency is direct", use_of("react", "lock-only", names) == "direct"),
        ("scoped devDependency is direct", use_of("@scope/tool", "lock-only", names) == "direct"),
        ("pyproject name is normalised", use_of("my-pkg", "lock-only", names) == "direct"),
        ("extras are stripped", use_of("requests", "lock-only", names) == "direct"),
        ("requirements.txt name is direct", use_of("Flask", "lock-only", names) == "direct"),
        ("lock-only and not named is indirect", use_of("whatwg-url", "lock-only", names) == "indirect"),
        ("manifest-diff entry is direct", use_of("whatwg-url", "manifest", names) == "direct"),
        ("action is direct", use_of("actions/checkout", "manifest", None, True) == "direct"),
        ("lock-only without a manifest is unknown", use_of("whatwg-url", "lock-only", None) == "unknown"),
    ]
    for label, ok in use_checks:
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} use: {label}")

    # Cooldown by severity (issue #103): severity, young, advisory, outcome.
    cool = [
        ("major", True, False, "hold"),
        ("major", False, False, "ok"),
        ("minor", True, False, "review"),
        ("patch", True, False, "notice"),
        ("tag", True, False, "notice"),
        ("major", True, True, "ok"),  # security update: exempt
        ("downgrade", True, False, "hold"),
    ]
    for sev, young, adv, want in cool:
        got = cooldown_outcome(sev, young, adv)
        ok = got == want
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} cooldown: {sev} young={young} advisory={adv} -> {got} (want {want})")
    # babblr#373 shape: major old enough, minors and patches young -> review, not hold.
    g373 = group_cooldown_outcome(
        [cooldown_outcome("major", False), cooldown_outcome("minor", True), cooldown_outcome("patch", True)]
    )
    g_young_major = group_cooldown_outcome([cooldown_outcome("major", True), cooldown_outcome("minor", True)])
    g_patch_only = group_cooldown_outcome([cooldown_outcome("minor", False), cooldown_outcome("patch", True)])
    grp_ok = g373 == "review" and g_young_major == "hold" and g_patch_only == "notice"
    grp_ok = grp_ok and group_cooldown_outcome([]) == "ok"
    failures += not grp_ok
    print(f"{'PASS' if grp_ok else 'FAIL'} cooldown: the worst package decides for a group")

    # Downgrade presented as an upgrade (sir-read-a-lot#60 shape).
    diff = chr(10).join([
        "+++ b/backend/pyproject.toml",
        "@@ -11,7 +11,7 @@ dependencies = [",
        '-    "python-dotenv==1.2.4",',
        '+    "python-dotenv==1.2.2",',
        "+++ b/backend/requirements.txt",
        "@@ -5,5 +5,5 @@",
        "-python-dotenv==1.0.0",
        "+python-dotenv==1.2.2",
        "+++ b/backend/uv.lock",
        "@@ -900,7 +900,7 @@",
        " [[package]]",
        ' name = "python-dotenv"',
        '-version = "1.2.4"',
        '+version = "1.2.2"',
    ])
    claim = parse_body("Bumps [python-dotenv](https://example.invalid) from 1.0.0 to 1.2.2.")[0]
    rows, _ = reconcile({}, claim, python=parse_python(diff))
    lock_only = chr(10).join([
        "+++ b/uv.lock", "@@ -1,3 +1,3 @@", ' name = "urllib3"', '-version = "2.6.3"', '+version = "2.8.0"',
    ])
    lock_rows, lock_warn = reconcile({}, {"urllib3": ("2.6.3", "2.8.0")}, python=parse_python(lock_only))
    floor = chr(10).join([
        "+++ b/pyproject.toml", '-    "My_Pkg>=2.31",', '+    "My_Pkg>=2.32.3",',
        "+++ b/uv.lock", ' name = "my-pkg"', '-version = "2.32.1"', '+version = "2.32.3"',
    ])
    floor_rows, floor_warn = reconcile({}, {"my_pkg": ("2.32.1", "2.32.3")}, python=parse_python(floor))
    group, _ = reconcile({"a": ("1.2.0", "1.3.0"), "b": ("2.0.0", "1.9.0")}, {})
    py_checks = [
        ("single-PR body 'Bumps' line is read", claim == {"python-dotenv": ("1.0.0", "1.2.2")}),
        ("title up, diff down is a conflict", [r[3] for r in rows] == ["conflict"]),
        ("that conflict gates to HOLD", gate(rows[0][3])[0] == "HOLD"),
        ("downgrade without a body still holds", reconcile({}, {}, python=parse_python(diff))[0][0][3] == "downgrade"),
        ("lock-only uv bump is found", [(r[3], r[4]) for r in lock_rows] == [("minor", "lock-only")] and not lock_warn),
        ("floor and lock agree, names normalised", [r[3] for r in floor_rows] == ["patch"] and not floor_warn),
        ("a downgrade outranks a minor in a group", max(group, key=lambda r: SEVERITY_ORDER[r[3]])[3] == "downgrade"),
    ]
    for label, ok in py_checks:
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} python: {label}")

    total = len(cases) + len(recon_checks) + 5 + len(use_checks) + len(cool) + 1 + len(py_checks)
    print(f"\n{total} checks, {failures} failure(s)")
    return 1 if failures else 0


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] == "--self-test":
        sys.exit(self_test())

    body_path = None
    if "--body" in args:
        i = args.index("--body")
        try:
            body_path = args[i + 1]
        except IndexError:
            print("--body needs a file path", file=sys.stderr)
            sys.exit(2)
        del args[i : i + 2]

    manifests: list[str] = []
    while "--manifest" in args:
        i = args.index("--manifest")
        try:
            manifests.append(args[i + 1])
        except IndexError:
            print("--manifest needs a file path", file=sys.stderr)
            sys.exit(2)
        del args[i : i + 2]
    names: set[str] | None = None
    if manifests:
        names = set()
        for mp in manifests:
            names |= manifest_names(mp, open(mp, encoding="utf-8").read())

    text = open(args[0], encoding="utf-8").read() if args else sys.stdin.read()
    action_pkgs = parse_actions(text)
    diff_pkgs = {**parse_diff(text), **action_pkgs}
    python_pkgs = parse_python(text)

    body_pkgs: dict[str, tuple[str, str]] = {}
    claimed: int | None = None
    if body_path:
        body_pkgs, claimed = parse_body(open(body_path, encoding="utf-8").read())

    if not diff_pkgs and not body_pkgs and not python_pkgs:
        print("NO_VERSION_CHANGES_FOUND")
        print("Neither the manifest diff nor the PR body yielded a version pair --", file=sys.stderr)
        print("fall back to parsing the PR title's 'from X to Y' wording by hand.", file=sys.stderr)
        return

    rows, warnings = reconcile(diff_pkgs, body_pkgs, frozenset(action_pkgs), python_pkgs)
    overall = max(rows, key=lambda r: SEVERITY_ORDER.get(r[3], 99))[3]

    uses = {r[0]: use_of(r[0], r[4], names, r[0] in action_pkgs) for r in rows}
    for pkg, old_v, new_v, level, source in rows:
        suffix = "" if source == "manifest" else f"  [{source}]"
        print(f"{level.upper():10s} {pkg}: {old_v} -> {new_v}{suffix}  ({uses[pkg]})")

    # Only meaningful when a body was supplied; without one, a count
    # mismatch is expected rather than a finding, so stay quiet about it.
    if body_path and claimed is not None and claimed != len(rows):
        warnings.append(
            f"PR body claims {claimed} updates but {len(rows)} were resolved -- "
            "some package was named in neither the manifest nor the PR body's table or 'Updates' lines"
        )
    if body_path and not body_pkgs:
        warnings.append(
            "PR body had no 'Updates `pkg` from X to Y' lines -- reconciliation "
            "contributed nothing, so lock-only bumps may still be missing"
        )
    if not body_path and len(diff_pkgs) + len(python_pkgs) > 1:
        warnings.append(
            "group PR classified from the manifest alone -- pass --body to catch "
            "packages bumped only in the lock file"
        )

    verdict, reason = gate(overall)
    print(f"\nOVERALL: {overall.upper()}")
    print(f"GATE:    {verdict} ({reason})")
    majors = [r[0] for r in rows if r[3] == "major"]
    if majors:
        if all(uses[p] == "indirect" for p in majors):
            print("MAJOR-USE: indirect-only (the indirect-major rule in major-bumps.md may apply)")
        else:
            print("MAJOR-USE: " + ", ".join(f"{p} {uses[p]}" for p in majors) + " (major path)")
    for w in warnings:
        print(f"WARN:    {w}")


if __name__ == "__main__":
    main()
