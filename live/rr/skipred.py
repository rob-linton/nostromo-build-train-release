#!/usr/bin/env python3
"""skipred-v2.py (STAGED, not installed): classify each step of a build-train row log.

  python3 -I skipred-v2.py <row.log> [--label T:x] [--fd <FD-KEPT file>]... [--plan <row .in file>] [--tag <tag>]
                           [--flake <who/why>]

--plan: the row's .in file when the log header only says "bash .../<tag>.in" (gives planned labels and the
        command text own-script-missing needs). --tag: row tag for the planner name when the file is not <tag>.log.

--flake: the fold input marks this row a flake; every red step becomes RE-RUN "FLAKE-OVERRIDE <who/why>".
        A row tag whose stem (text before the first "-") ends in "fk" does the same (rr/headgate-allow.txt "fk$").

One line per step on stdout:
  <label> rc=<N> CLASS=<SKIP-RED|RE-RUN|STEP-FORM|GREEN> why=<pattern id>: <excerpt>
  A SKIP-RED line ends "need=OPEN credit=NONE": the fold skips only the RE-RUN; the label stays an uncredited
  need, so the head cannot sign on it, and a new head re-runs it.
Machine lines on stderr: "STEP-FORM <label> <planner>" and "COLLECT2-RERUN tag=<tag> label=<label>".

Precedence (observer + optimiser rulings 12 Dec): rc 0 => GREEN. Flake override => RE-RUN. Otherwise B (infra)
beats C (step form) beats A (PR fault); nothing matched => RE-RUN (fail open). Stdlib only.
"""
import os
import re
import sys

# ---------------------------------------------------------------------------------------------
# PATTERN TABLE. (class, id, scope, regex). class: A=SKIP-RED, B=RE-RUN, C=STEP-FORM.
# scope "step" = the step's own output lines plus any --fd file (command-echo lines are dropped first);
# scope "fd" = the --fd (FD-KEPT) file lines only;
# scope "run" = the REMOTE-RUN START/END lines of the run the step belongs to.
# regex: one string, or a tuple of strings that must ALL match (each on some line of the scope); a string
# starting with "!" must match NO line. The excerpt is the line the first positive string matched.
# ---------------------------------------------------------------------------------------------
PATTERNS = [
    # --- B: infrastructure death; never skip --------------------------------------------------
    # link-time OOM: gcc's "collect2: fatal error: ld terminated with signal 9 [Killed]".
    ("B", "ld-signal", "step", r"ld terminated with signal"),
    # any collect2 line (the ruling names collect2 bare; see README open question 2).
    ("B", "collect2", "step", r"\bcollect2\b"),
    # bash/kernel job message: "bash: line 198: 2539758 Killed   env ..." or "Out of memory: Killed process".
    ("B", "killed", "step", r"(?:^|\s)Killed(?:\s|$)"),
    # cargo reports a child (rustc, clippy-driver, a test binary) that died by signal: "(signal: 9, SIGKILL: kill)".
    ("B", "signal", "step", r"\(signal: \d+, SIG[A-Z]+"),
    # nextest status column for a test binary killed by a signal: "    SIGKILL [  12.3s] crate::t".
    ("B", "signal-nextest", "step", r"^\s*SIG(?:KILL|TERM|BUS) \["),
    # bash's SIGTERM job message, alone on a line or as "<pid> Terminated   <cmd>".
    ("B", "terminated", "step", r"^Terminated\s*$|\d+ Terminated\s"),
    # Redis not answering PONG, inside the step (test-lane, private-redis, remote-lane wordings).
    ("B", "redis-pong", "step",
     r"no PONG|(?i:redis(?: is)?[ -](?:not reachable|unreachable|down)\b|could not connect to redis)"
     r"|redis://\S+.*Connection refused"),
    # Redis or PostgreSQL DOWN on the runner's own REMOTE-RUN START/END probe line (redis=<not PONG>, pg=DOWN).
    ("B", "run-probe-down", "run", r"\bredis=(?!PONG\b)\S+|\bpg=(?!ok\b)\S+"),
    # the repo's DB-prerequisite panic: "PREREQUISITE MISSING: ... no Postgres reachable at the configured DATABASE_URL".
    ("B", "no-postgres", "step", r"no Postgres reachable"),
    # libpq's classic wording for an unreachable server.
    ("B", "pg-could-not-connect", "step", r"could not connect to server"),
    # "Connection refused" naming the database (psql/postgres/5432/database/sqlx) on the same line.
    ("B", "db-refused", "step",
     r"(?i:psql|postgres|5432|database|sqlx)[^\n]*Connection refused|Connection refused[^\n]*(?i:5432|postgres)"),
    # disk full, from any writer (cargo, rustc, ld, PostgreSQL "could not extend file").
    ("B", "disk-full", "step", r"No space left"),
    # ADDED under the ruling's "database unreachable" (real logs gated84987-43ffc1ff-9, l4pb14987-43ffc1ff-2):
    # PostgreSQL in crash recovery or restarting; without this a 32-target DB outage graded SKIP-RED.
    ("B", "db-not-accepting", "step",
     r"the database system is (?:not yet accepting connections|starting up|shutting down|in recovery mode)"),
    # ADDED: sqlx's and modern libpq's wordings of "could not connect to server".
    ("B", "pg-failed-to-connect", "step", r"Failed to connect to postgres|connection to server at \S+ port \d+ failed"),
    # ADDED: the lane wrappers' own "the command did not run" when they cannot create the lane database.
    ("B", "lane-db-create-failed", "step", r"could not create (?:an empty lane database|sample_project_test_\w+ on)"),
    # ADDED: the lane wrappers failing to DROP a lane database. 0 of the 400 newest row logs on worker_b carry it;
    # every older log that does had PostgreSQL down or in recovery (gated84987: 95 nextest FAILs, no other DB text).
    ("B", "lane-db-drop-failed", "step", r"could not drop sample_project_test_\w+"),
    # v2 (ruling 4): the gate script itself died: its GATEEV-VERDICT rc is 126/127 (not executable, not found)
    # or a signal (128+N). Real: bt15217m-d7b3b993-2 "script=check-bin-target-tests rc=127".
    ("B", "gateev-script-died", "step", r"^GATEEV-VERDICT script=\S+ rc=(?:12[6-9]|1[3-9]\d|2\d\d)\b"),
    # v2 (ruling 4): GATEEV-BAD lines but no GATEEV-VERDICT line: the gate never reached its verdict.
    ("B", "gateev-no-verdict", "step", (r"^GATEEV-BAD\b", r"!^GATEEV-VERDICT ")),

    # --- C: step form; neither PR nor machine ------------------------------------------------
    # cargo -p <name> naming a package that is not in this workspace at this head.
    ("C", "pkg-did-not-match", "step", r"package ID specification .* did not match any packages"),
    # cargo --manifest-path to a Cargo.toml that does not exist at this head.
    ("C", "manifest-path", "step", r"manifest path .* does not exist"),
    # cargo subcommand not installed on the host ("error: no such command: `nextest`").
    ("C", "no-such-command", "step", r"no such command"),
    # clap/argparse refusing a flag the step passed ("error: unexpected argument '--x' found").
    ("C", "unexpected-argument", "step", r"unexpected argument"),
    # v2 (ruling 4): cargo --features on a -p that is not a workspace member (l6clw-0a321f74-2j).
    ("C", "features-outside-workspace", "step", r"cannot specify features for packages outside of workspace"),
    # the step's own script is missing: "bash: scripts/x.sh: No such file or directory" or
    # "python3: can't open file '.../x.py': [Errno 2] No such file or directory". The script must be
    # named in the row's command text when that text is known (see own_script_ok()).
    ("C", "own-script-missing", "step",
     r"(?P<script>[\w./-]+\.(?:sh|py|bash))'?:? (?:\[Errno 2\] )?No such file or directory"),

    # --- A: a real PR fault; skip until the PR pushes ----------------------------------------
    # libtest named failure line: "test zero_leak::bulk_results ... FAILED".
    ("A", "test-failed", "step", r"^test \S.* \.\.\. FAILED\s*$"),
    # libtest per-failure header: "---- <name> stdout ----".
    ("A", "test-stdout", "step", r"^---- \S.* stdout ----\s*$"),
    # nextest named failure: "        FAIL [   0.123s] crate::module::test".
    ("A", "nextest-fail", "step", r"^\s+FAIL \[\s*[\d.]+s\] \S"),
    # rustc error with a code: "error[E0062]: field ... specified more than once".
    ("A", "rustc-error-code", "step", r"^error\[E\d+\]"),
    # cargo's compile summary (also clippy -D warnings lints, which carry no E-code).
    ("A", "could-not-compile", "step", r"^error: could not compile "),
    # a gate script's own failure line ("FAIL deb unexpected entry ...").
    ("A", "gate-fail-line", "step", r"^FAIL "),
    # a gate script's verdict line ("SAMPLECI-PACKAGE-MANIFEST VERDICT=FAIL ...").
    ("A", "gate-verdict-fail", "step", r"VERDICT=FAIL\b"),
    # v2 (ruling 4): cargo fmt --check output "Diff in /path/file.rs:<line>:" (l6nr16231-edaeece7-t T:rustfmt).
    ("A", "rustfmt-diff", "step", r"^Diff in \S+"),
    # v2 (ruling 4): FD-KEPT file only: a libtest panic "thread '<name>' (<tid>) panicked at" AND a FAILED line
    # (bare "FAILED" after interleaved output, or "test result: FAILED."). Real: l6sc-189f3d05-2m FD file.
    ("A", "fd-panicked-failed", "fd",
     (r"^thread '[^']+' (?:\(\d+\) )?panicked at ", r"^FAILED\s*$|^test result: FAILED\.")),
    # v2 (ruling 4): the gate's own check failed: a GATEEV-BAD ... FAILED line AND a GATEEV-VERDICT whose rc is
    # 1..125 (a real verdict, not a death; deaths are B gateev-*). Real: cover14943gb5f1-8a7fe50c-2g.
    ("A", "gateev-bad-failed", "step",
     (r"^GATEEV-BAD\b.*\bFAILED\b", r"^GATEEV-VERDICT script=\S+ rc=(?:[1-9]|[1-9]\d|1[01]\d|12[0-5])\b")),
]

# rc-only B rules (no text needed): 137 = SIGKILL, 143 = SIGTERM; any 128+N (N 1..31) is a signal death.
SIGNAL_RCS = set(range(129, 160))

CLASS_NAME = {"A": "SKIP-RED", "B": "RE-RUN", "C": "STEP-FORM"}
RC_LINE = re.compile(r"^== rc=(\S*) (T:\S+)\s*$")
RUN_START = re.compile(r"^REMOTE-RUN START ")
RUN_END = re.compile(r"^REMOTE-RUN END ")
DETACHED_END = re.compile(r"^DETACHED-END rc=(\S+)")
PLANNED = [re.compile(r"case (T:\S+) in"), re.compile(r"== rc=\$r (T:[^\s\"']+)")]
# Command-echo lines (the runner prints the row's shell text) carry the very patterns we look for.
ECHO_MARKERS = ("'\"'\"'", "/tmp/l6o.$$")


def compile_table(table):
    out = []
    for c, i, s, r in table:
        parts = (r,) if isinstance(r, str) else tuple(r)
        out.append((c, i, s, [(p.startswith("!"), re.compile(p[1:] if p.startswith("!") else p)) for p in parts]))
    return out


def match_row(parts, lines):
    """All positive parts match some line and no negative part matches any line => (line, match) of the
    first positive part; else None."""
    first = None
    for neg, rx in parts:
        hit = None
        for line in lines:
            m = rx.search(line)
            if m:
                hit = (line, m)
                break
        if neg and hit:
            return None
        if not neg and not hit:
            return None
        if not neg and first is None:
            first = hit
    return first


def flake_stem(tag):
    """rr/headgate-allow.txt convention: the tag stem (text before the first "-") matches "fk$"."""
    stem = tag.split("-", 1)[0]
    return stem if re.search(r"fk$", stem) else None


def is_echo(line):
    return any(m in line for m in ECHO_MARKERS)


def excerpt(s, n=140):
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 3] + "..."


def sanitize(label):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", label)


def planner_of(path):
    """Planner lane = the tag's leading l<N> (l6bm14152-... -> l6); anything else -> unknown."""
    tag = os.path.basename(path)
    tag = tag[:-4] if tag.endswith(".log") else tag
    m = re.match(r"(l\d+)", tag)
    return m.group(1) if m else "unknown"


def parse(text):
    """Split a row log into runs and steps. Returns (steps, runs, header_text, detached_end, tail_lines)."""
    steps, runs = [], [{"probe": []}]
    seg, header = [], []
    in_run = False
    detached = None
    for line in text.splitlines():
        if RUN_START.match(line):
            if in_run or steps:
                runs.append({"probe": []})
            in_run = True
            runs[-1]["probe"].append(line.split(" cmd=", 1)[0])
            header.append(line)
            seg = []
            continue
        if RUN_END.match(line):
            runs[-1]["probe"].append(line.split(" cmd=", 1)[0])
            continue
        m = DETACHED_END.match(line)
        if m:
            detached = line
            continue
        m = RC_LINE.match(line)
        if m:
            steps.append({"label": m.group(2), "rc": m.group(1), "run": len(runs) - 1, "lines": seg})
            seg = []
            continue
        if is_echo(line):
            header.append(line)
            continue
        if not in_run and not steps:
            header.append(line)
        seg.append(line)
    return steps, runs, "\n".join(header), detached, seg


def own_script_ok(m, context):
    """C own-script-missing counts only when the row's known command text (log header, --plan) names that script."""
    return bool(context) and os.path.basename(m.group("script")) in context


def classify(rc, lines, fdlines, probe, table, context):
    if rc == "0":
        return "GREEN", "rc0", ""
    # The "why" is the first pattern in TABLE order (most specific first) that matches.
    hits = {"A": None, "B": None, "C": None}
    for cls, pid, scope, parts in table:
        if hits[cls] is not None:
            continue
        hit = match_row(parts, {"step": lines, "fd": fdlines, "run": probe}[scope])
        if not hit:
            continue
        if pid == "own-script-missing" and not own_script_ok(hit[1], context):
            continue
        hits[cls] = (pid, hit[0])
    try:
        n = int(rc)
    except ValueError:
        n = None
    if n is None:
        return "RE-RUN", "unparsed-rc", "rc=" + rc
    if n in SIGNAL_RCS:
        why = "rc%d-signal" % n
        return "RE-RUN", why, excerpt(hits["B"][1]) if hits["B"] else "exit status %d = 128+%d" % (n, n - 128)
    for cls in ("B", "C", "A"):
        if hits[cls]:
            return CLASS_NAME[cls], hits[cls][0], excerpt(hits[cls][1])
    last = next((l for l in reversed(lines) if l.strip() and not l.startswith(("STEPSECS", "-- tail"))), "")
    if n == 101:
        return "RE-RUN", "rc101-no-error-no-named-test", excerpt(last)
    return "RE-RUN", "unknown-red-fail-open", excerpt(last)


def main(argv):
    args, label, fds, plan, tag, flake = [], None, [], None, None, None
    it = iter(argv)
    for a in it:
        if a == "--label":
            label = next(it, None)
        elif a == "--fd":
            fds.append(next(it, None))
        elif a == "--plan":
            plan = next(it, None)
        elif a == "--tag":
            tag = next(it, None)
        elif a == "--flake":
            flake = next(it, None)
            if flake is None:
                args.append(None)  # forces the usage error below
        elif a in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        else:
            args.append(a)
    if len(args) != 1 or None in args or (label is not None and not label.startswith("T:")) or None in fds:
        print("usage: skipred-v2.py <row.log> [--label T:x] [--fd <file>]... [--plan <file>] [--tag <row tag>]"
              " [--flake <who/why>]", file=sys.stderr)
        return 2
    table = compile_table(PATTERNS)
    with open(args[0], encoding="utf-8", errors="replace") as f:
        text = f.read()
    steps, runs, header, detached, tail = parse(text)
    context = header
    if plan:
        with open(plan, encoding="utf-8", errors="replace") as f:
            context += "\n" + f.read()
    # FD-KEPT files: attach to --label's step, else to the step whose sanitized label is in the file name.
    for fd in fds:
        with open(fd, encoding="utf-8", errors="replace") as f:
            fdl = [l for l in f.read().splitlines() if not is_echo(l)]
        base = os.path.basename(fd)
        tgt = [s for s in steps if (label and s["label"] == label)
               or (not label and "-fd-" + sanitize(s["label"]) + "-" in base)]
        if not tgt:
            print("NOTE --fd %s matched no step" % base, file=sys.stderr)
        for s in tgt[-1:]:
            s["lines"] = s["lines"] + fdl
            s["fd"] = s.get("fd", []) + fdl
    planned = []
    for rx in PLANNED:
        for m in rx.finditer(context):
            if m.group(1) not in planned:
                planned.append(m.group(1))
    out = []
    seen = set()
    for s in steps:
        seen.add(s["label"])
        if label and s["label"] != label:
            continue
        cls, why, ex = classify(s["rc"], s["lines"], s.get("fd", []), runs[s["run"]]["probe"], table, context)
        out.append((s["label"], s["rc"], cls, why, ex))
    missing = [p for p in planned if p not in seen]
    if label and label not in seen and label not in missing:
        missing.append(label)
    for p in missing:
        if label and p != label:
            continue
        b = None
        for cls, pid, scope, parts in table:
            if cls == "B" and scope == "step" and b is None:
                hit = match_row(parts, tail)
                b = (pid, hit[0]) if hit else None
        if detached:
            ex = excerpt(detached) + ((" | " + b[0] + ": " + excerpt(b[1], 90)) if b else "")
        else:
            ex = "no DETACHED-END (row may still be running)"
        out.append((p, "NONE", "RE-RUN", "no-step-rc", ex))
    rowtag = os.path.basename(tag or args[0])
    rowtag = rowtag[:-4] if rowtag.endswith(".log") else rowtag
    stem = flake_stem(rowtag)
    flake_why = None
    if flake is not None or stem:
        flake_why = " ".join(x for x in ((flake or "").strip(), ("tag-stem=%s (fk$)" % stem) if stem else "") if x)
    for lab, rc, cls, why, ex in out:
        extra = ""
        if flake_why is not None and cls != "GREEN":
            # Ruling (b): a flake-tagged row or fold input is RE-RUN whatever the text says.
            print("%s rc=%s CLASS=RE-RUN why=FLAKE-OVERRIDE %s: was %s/%s" % (lab, rc, flake_why or "-", cls, why))
            continue
        if cls == "SKIP-RED":
            # Ruling (a): skip only the re-run; the need stays open and uncredited.
            extra = " need=OPEN credit=NONE"
        if cls == "STEP-FORM":
            pl = planner_of(tag or args[0])
            extra = " planner=" + pl
            print("STEP-FORM %s %s" % (lab, pl), file=sys.stderr)
        if cls == "RE-RUN" and why == "collect2":
            print("COLLECT2-RERUN tag=%s label=%s" % (rowtag, lab), file=sys.stderr)
        print("%s rc=%s CLASS=%s why=%s: %s%s" % (lab, rc, cls, why, ex, extra))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
