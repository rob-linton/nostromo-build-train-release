"""envdeny: judge a build host's row-environment report against the signer's deny list (watchdog rule ROW-ENV).

The signer refuses a row whose own text sets a variable that weakens a gate. It cannot see one the row INHERITS from the
build host (a start-up file, the launching session). train/host/rowscan.py reports, per host, the NAMES a row can inherit
(`profile`: assigned in a start-up file; `rows`: in the environment the row wrapper was started with) and the values of the
few settings the launcher itself writes. This module says which of those names are a problem. It never sees any other
value, and what rowscan cannot see (a line that never runs, a file reached through `source`) it cannot judge either.

Policy: lane 9's deny.json ({"GLOBAL": [names], "OWN": {gate script: [names]}}; a name ending in * is a prefix) when it
can be read, else the copy below (taken 6 Dec 2026). The launcher's exempt assignments are not in deny.json (they are
regular expressions inside lane 9's make-gatemap3.py), so they always come from EXEMPT here.
"""
import json
import re

# Copy of /var/tmp/lane-nine/after-cut/gatemap3/policy/deny.json as read 6 Dec 2026, used when the file cannot be read.
BUILTIN_GLOBAL = ["BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "BASH_FUNC_*", "PYTHONPATH", "PYTHONHOME", "PYTHONUSERBASE",
                  "PYTHONSTARTUP", "PYTHONINSPECT", "GIT_*", "LD_PRELOAD", "LD_LIBRARY_PATH", "PATH", "OPENSSL_CONF",
                  "OPENSSL_MODULES"]
_CARGO = ["CARGO_*", "RUST*", "RUSTC", "RUSTFLAGS", "RUSTDOCFLAGS", "NOSTROMO_CARGO_LOCK"]
_FLUTTER = ["FLUTTER_*", "DART_*", "PUB_*"]
BUILTIN_OWN = {
    "scripts/buildtrain/rr/test-slotpick.sh": ["L6_GATED_MODE", "SLOTPICK_HEAVY", "SLOTPICK_HEAVY_SLOTS", "SLOTPICK_JOB_MIN"],
    "scripts/check-bench-vector-tests.sh": _CARGO,
    "scripts/check-canary-baseline-arm.sh": _CARGO,
    "scripts/check-chat-tests.py": ["CHAT_TESTS_FLUTTER"] + _FLUTTER,
    "scripts/check-config-db-settings.sh": ["CONFIG_DB_SETTINGS_*"],
    "scripts/check-gv0-classify.sh": ["GV0_*", "SAMPLECI_TEST_PG_HOST", "SAMPLECI_TEST_REDIS", "SAMPLECI_TEST_LANE_MIGRATOR",
                                      "SAMPLECI_TEST_LANE_EMPTY_DB", "L6_PG_HOST"] + _CARGO,
    "scripts/check-mdbook-builds.sh": ["MDBOOK", "MDBOOK_*"],
    "scripts/check-migration-safety.py": ["MIGRATION_SAFETY_*"],
    "scripts/check-migrations-immutable.sh": ["MIGRATION_IMMUTABLE_BASE_REF", "MIGRATION_IMMUTABLE_ALLOW_RENAME",
                                              "MIGRATION_IMMUTABLE_*"],
    "scripts/check-ner-sidecar-fips-graph.sh": ["SAMPLECI_ORT_PINS"] + _CARGO,
    "scripts/check-routing-eval-evidence.sh": ["ROUTING_EVAL_*"] + _FLUTTER,
    "scripts/check-spill-cipher-tests.sh": _CARGO,
    "scripts/check-telemetry-redaction.py": ["SAMPLECI_TELEMETRY_GATE_CRATE_ROOTS", "SAMPLECI_TELEMETRY_*"],
    "scripts/check-vector-security-suite-manifest.py": ["VSSM_*"],
    "scripts/test-build-update-iso.sh": ["ISO_WRITER"] + _CARGO,
    "scripts/test-pipe-grep-sweep.sh": ["PIPE_GREP_*"],
}

# Assignments the row launcher itself writes into every row: a deny-listed name is let through in a ROW environment only
# with exactly this value (the whole value must match). rowscan.py sends the value of these names and of no other
# (its ENV_VALUE_CHECK must list the same names: test_envdeny checks that).
EXEMPT = (
    ("RUSTC_WRAPPER", r"/home/builduser/locks/rustc-sem\.sh"),
    ("CARGO_INCREMENTAL", r"0"),
    ("CARGO_PROFILE_DEV_DEBUG", r"0"),
    ("CARGO_PROFILE_TEST_DEBUG", r"0"),
    ("CARGO_PROFILE_DEV_STRIP", r"symbols"),
    ("CARGO_PROFILE_TEST_STRIP", r"symbols"),
    ("RUST_TEST_THREADS", r"1"),
    ("SAMPLECI_TEST_LANES", r"10-33"),
    ("SAMPLECI_TEST_LANE_WAIT", r"1800"),
    ("SAMPLECI_TEST_PG_HOST", r"127\.0\.0\.(2|12)"),
    ("NOSTROMO_CARGO_LOCK", r"/\S*\.buildlock|/home/builduser/locks/cargo-[0-9a-z]+\.lock"),
    ("L6_RAMPG_OFF", r"1"),
    ("PUB_CACHE", r"/var/tmp/builder-check-chat-tests-pub-cache"),
)

# ---- THE JUDGEMENT TABLE (the one place). A deny-listed name falls in exactly one class; first match wins.
# class -> (name patterns, verdict in a start-up file, verdict in a row's inherited environment, why it matters)
#   verdicts: "violation" | "info" | "nonstandard" (violation only for an assignment that is not a standard one, and only
#   when a row really carries the name) | "exempt-value" (violation unless the launcher's own name with its own value)
CLASSES = (
    # login: every login environment has PATH, and a launcher may set these, so the name alone says nothing. In a row
    # environment: info. In a start-up file: a violation only when the assignment is not a standard one AND it reaches a
    # row (a line below ~/.bashrc's "not interactive: return" guard never runs for a row; without a running row to show
    # it, the finding is info, not a page). For PATH "not standard" is any part outside the stock system folders, ~/bin,
    # ~/.local/bin and ~/.cargo/bin, and "reaches a row" is a sampled row whose inherited PATH has such a part: rowscan
    # decides both on the host and sends yes/no, since the value may not leave it. For LD_LIBRARY_PATH and GIT_* no
    # standard assignment exists, so any is non-standard, and it reaches a row when a sampled row carries the name.
    ("login", ("PATH", "LD_LIBRARY_PATH", "GIT_*"), "nonstandard", "info",
     {"PATH": "it decides which programs every gate runs",
      "LD_LIBRARY_PATH": "it decides which libraries every program in a row loads",
      "GIT_*": "it changes what git tells a gate (which commit, which tree, whose config)"}),
    # strict: nothing on a build host has a reason to set these, and each one changes every script or program in a row.
    # A violation wherever it is found; no exempt value.
    ("strict", ("BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "BASH_FUNC_*", "PYTHON*", "LD_PRELOAD", "OPENSSL_*"),
     "violation", "violation",
     {"BASH_ENV": "bash runs the file it names before every row script", "ENV": "a shell runs the file it names at start",
      "SHELLOPTS": "it changes how every bash script behaves (for example whether a failed step stops it)",
      "BASHOPTS": "it changes how every bash script behaves",
      "BASH_FUNC_*": "an exported shell function can stand in for a command a gate calls",
      "PYTHON*": "it changes what code every Python gate loads or how it starts",
      "LD_PRELOAD": "it loads other code into every program a row runs",
      "OPENSSL_*": "it changes the cryptography settings or modules the checks run with"}),
    # gate: the per-gate names (deny.json OWN) and any GLOBAL name not classed above. In a start-up file: a violation
    # (the launcher writes its settings into the row, never into a profile). In a row environment: a violation unless it
    # is one of the launcher's own assignments with the launcher's own value (EXEMPT).
    ("gate", ("*",), "violation", "exempt-value", {}),
)


def _is(pattern, name):
    return name.startswith(pattern[:-1]) if pattern.endswith("*") else name == pattern


def load_policy(path):
    """-> {"global": [...], "own": {gate: [...]}, "source": "deny.json" | "built-in list", "note": why}.
    The file is used only when it parses and has the expected shape; anything else falls back to the built-in copy."""
    note = ""
    try:
        with open(path) as f:
            d = json.load(f)
        g, own = d["GLOBAL"], d["OWN"]
        if (isinstance(g, list) and g and all(isinstance(x, str) for x in g) and isinstance(own, dict)
                and all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in own.values())):
            return {"global": list(g), "own": {k: list(v) for k, v in own.items()}, "source": "deny.json", "note": path}
        note = f"{path} does not have the expected shape"
    except (OSError, ValueError, KeyError, TypeError) as e:
        note = f"{path} could not be read ({type(e).__name__})"
    return {"global": list(BUILTIN_GLOBAL), "own": {k: list(v) for k, v in BUILTIN_OWN.items()}, "source": "built-in list",
            "note": note}


def denied(name, policy):
    """-> None when the name is not deny-listed, else (class row, the pattern that matched in the class, [gates])."""
    hit = any(_is(p, name) for p in policy["global"])
    gates = sorted(g for g, pats in policy["own"].items() if any(_is(p, name) for p in pats))
    if not hit and not gates:
        return None
    for row in CLASSES:          # the last class takes every name, so this always returns
        for p in row[1]:
            if _is(p, name):
                return row, p, gates


def _why(row, pat, gates):
    if row[4].get(pat):
        return row[4][pat]
    if gates:
        short = [g.rsplit("/", 1)[-1] for g in gates]
        return (f"it can change the verdict of {', '.join(short[:2])}" + (f" and {len(short) - 2} more gates" if len(short) > 2 else ""))
    return "it is on the deny list for every credited gate"


def exempt_value(name, vals):
    """True when `name` is one of the launcher's own assignments and every reported value is the launcher's value."""
    rx = dict(EXEMPT).get(name)
    if rx is None or not vals:
        return False
    return all(isinstance(v, str) and re.fullmatch(rx, v) for v in vals)


def judge(env_names, values, policy, report=None):
    """-> (violations, info): two lists of (name, where, why).
    env_names {"profile": [...], "rows": [...]}; values {name: value or [values]} for the launcher's names in row
    environments; report = the rest of rowscan's report (by_file, path_nonstd, rows_path_nonstd, rows_sampled), optional."""
    report = report or {}
    prof, rows = set((env_names or {}).get("profile") or []), set((env_names or {}).get("rows") or [])
    values = values or {}
    by_file = report.get("by_file") or {}
    nonstd = report.get("path_nonstd")
    sampled = report.get("rows_sampled")
    viol, info = [], []

    def where_file(name):
        files = sorted(f for f, names in by_file.items() if name in names)
        return "start-up file " + (", ".join(files) if files else "(file not named)")

    for name in sorted(prof | rows):
        d = denied(name, policy)
        if d is None:
            continue
        row, pat, gates = d
        why = _why(row, pat, gates)
        in_prof, in_rows = name in prof, name in rows
        if in_prof:
            if row[2] == "violation":
                seen = "" if in_rows or sampled is None else (
                    " (not in any of the %d running rows sampled)" % sampled if sampled else " (no row was running to compare)")
                viol.append((name, where_file(name) + seen, why))
            elif name == "PATH":
                rows_ns = report.get("rows_path_nonstd") if sampled else None
                at = "start-up file " + ", ".join(nonstd or [])
                if nonstd is None:
                    info.append((name, where_file(name), "could not be judged: the host did not say whether the assignment is standard"))
                elif nonstd and rows_ns:
                    viol.append((name, at + " (a folder outside the standard set, and running rows carry one)", why))
                elif nonstd and rows_ns is False:
                    info.append((name, at, "assigned with a folder outside the standard set, but the %d running rows sampled carry "
                                           "only standard folders: that line does not reach rows" % sampled))
                elif nonstd:
                    info.append((name, at, "assigned with a folder outside the standard set; no running row could show whether "
                                           "it reaches rows"))
            elif in_rows:   # LD_LIBRARY_PATH, GIT_*: any profile assignment is non-standard, and a row carries it
                viol.append((name, where_file(name) + " and the row environment", why))
            else:
                info.append((name, where_file(name), "assigned there but not seen in a running row (%s sampled)" % (sampled or "none")))
        if in_rows:
            if row[3] == "violation":
                viol.append((name, "row environment", why))
            elif row[3] == "info":
                if not any(v[0] == name for v in viol + info):
                    info.append((name, "row environment", "present in the row environment; expected: set by the launcher"))
            else:   # exempt-value
                vals = values.get(name)
                vals = [vals] if isinstance(vals, str) else list(vals or [])
                if not exempt_value(name, vals):
                    said = ("with a value that is not the launcher's own" if name in dict(EXEMPT) and vals else
                            "with no value reported" if name in dict(EXEMPT) else "which the launcher never sets")
                    viol.append((name, "row environment", f"{why}; inherited {said}"))
    return viol, info


def violations(env_names, values, policy, report=None):
    """-> [(name, where, why)]: the names that make rows on that host untrustworthy."""
    return judge(env_names, values, policy, report)[0]
