#!/usr/bin/env python3
"""lastgreen.py [--log FILE] [--out DIR] [--repo DIR] [--dry]: the last GREEN commit of EACH scheduled check, per branch.

Why (13 Dec 2026): rr/main-last-green.txt and rr/int-last-green.txt are written by the scheduled grade
(rr/lintcut/sched-wholesuite-grade.sh) only when every gate, variant and lint step is green with nothing pending. The branch
tips always carry some red (clippy, check-tests-lane ...), so neither file had ever been written, and the red-owner scripts
(rr/main-red-owner.sh, rr/branch-red-owner.sh) had no last green to count suspects from. Per check, a last green exists.

Reads the grade log (default rr/lintcut/state/grade-tick.log; read-only). Each tick starts "== <UTC> <main|int> <sha8> rc=<n>";
a verdict line is "GRADE <KIND> ... <tag>-<sha8> GREEN|RED|MISSING ..." (MISSING is red; "row still running" or "not ended" is no
verdict yet) or "GRADE LINT <tag>-<sha8> <T:step> rc=<n>" (rc 0 green). The check is "<KIND> <name>": for G34 the gate script, for
STEPS/VAR/LINT/BUILDCHECK/FLOOR/ZERO-LEAK the row tag with its sha8 and slot cut off. PENDING lines are ignored; the LAST verdict for
a check at a sha wins (a later tick regrades). Writes <out>/<branch>.tsv (default ~/train-v3/lastgreen/), one line per check:
check, last green sha40 (or -), its tick UTC, newest graded sha40, its verdict, and the merges between (first-parent subjects'
#numbers, at most 8) when the newest is RED. sha8 is expanded with git in --repo (default the sample_project6 checkout; read-only).
--dry prints and writes nothing. It changes nothing in the train."""
import collections
import os
import re
import subprocess
import sys

A = sys.argv[1:]
def opt(name, default):
    return A[A.index(name) + 1] if name in A else default
LOG = opt("--log", "/var/tmp/example-lane/rr/lintcut/state/grade-tick.log")
OUT = opt("--out", os.path.expanduser("~/train-v3/lastgreen"))
REPO = opt("--repo", "/home/reviewer/src/sample_project6")
DRY = "--dry" in A

TICK = re.compile(r"^== (\S+) (main|int) ([0-9a-f]{8}) rc=")
VERD = re.compile(r"^GRADE (\S+) (.*?)(\S+)-([0-9a-f]{8})(?:-\S+)? (GREEN|RED|MISSING)\b(.*)$")
LINT = re.compile(r"^GRADE LINT (\S+)-([0-9a-f]{8}) (T:\S+) rc=(\d+)")


def check_name(kind, pre, tag):
    if kind == "G34":
        return f"G34 {pre.strip()}"            # the gate script
    return f"{kind} {tag}"


def parse(lines):
    """-> {branch: {check: [(tick_utc, sha8, verdict), ...]}} in log order; verdicts outside a tick are skipped."""
    out = collections.defaultdict(lambda: collections.defaultdict(list)); cur = None
    for ln in lines:
        m = TICK.match(ln)
        if m:
            cur = (m.group(1), m.group(2), m.group(3)); continue
        if cur is None:
            continue
        lm = LINT.match(ln)
        if lm:                                  # one lint step: rc 0 green, anything else red
            tag, s8, step, rc = lm.groups()
            if s8 == cur[2]:
                out[cur[1]][f"LINT {step}"].append((cur[0], s8, "GREEN" if rc == "0" else "RED"))
            continue
        v = VERD.match(ln)
        if not v:
            continue
        kind, pre, tag, s8, verdict, rest = v.groups()
        if "still running" in rest or "not ended" in rest:
            continue                            # graded RED only because the row has not ended: no verdict yet
        if verdict == "MISSING":
            verdict = "RED"                     # the grade counts a gate with no verdict line in an ended row as red
        if s8 != cur[2]:
            continue                            # a line about another commit: not this tick's grade
        out[cur[1]][check_name(kind, pre, tag)].append((cur[0], s8, verdict))
    return out


def expand(s8):
    r = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "-q", s8 + "^{commit}"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else s8


def between(g40, r40):
    if len(g40) != 40 or len(r40) != 40:
        return ""
    r = subprocess.run(["git", "-C", REPO, "log", "--first-parent", "--format=%s", f"{g40}..{r40}"], capture_output=True, text=True)
    seen = []
    for n in re.findall(r"#(\d+)", r.stdout):
        if n not in seen:
            seen.append(n)
    return " ".join("#" + n for n in seen[:8])


def table(parsed):
    rows = {}
    for br, checks in parsed.items():
        lines = []
        for chk, vs in sorted(checks.items()):
            final = collections.OrderedDict()
            for t, s8, v in vs:                  # the last verdict per sha wins; keep sha order of first appearance
                final.pop(s8, None); final[s8] = (t, v)
            items = list(final.items())
            newest_s8, (newest_t, newest_v) = items[-1]
            greens = [(s8, t) for s8, (t, v) in items if v == "GREEN"]
            g8, gt = greens[-1] if greens else ("-", "-")
            g40 = expand(g8) if g8 != "-" else "-"; n40 = expand(newest_s8)
            sus = between(g40, n40) if newest_v == "RED" and g40 != "-" else ""
            lines.append((chk, g40, gt, n40, newest_v, sus))
        rows[br] = lines
    return rows


def main():
    try:
        lines = open(LOG, errors="replace").read().splitlines()
    except OSError as e:
        print(f"LASTGREEN cannot read {LOG}: {e}"); return 2
    rows = table(parse(lines))
    for br, ls in sorted(rows.items()):
        g = sum(1 for x in ls if x[1] != "-"); red = sum(1 for x in ls if x[4] == "RED")
        print(f"{br}: {len(ls)} checks graded; {g} have a last green; newest verdict RED for {red}")
        for chk, g40, gt, n40, v, sus in ls:
            if v == "RED":
                print(f"  RED {chk}: last green {g40[:8] if g40 != '-' else 'never (in this log)'}"
                      + (f" ({gt}); merges since: {sus or 'none found'}" if g40 != "-" else ""))
        if not DRY:
            os.makedirs(OUT, exist_ok=True)
            tmp = os.path.join(OUT, f".{br}.tsv.tmp")
            with open(tmp, "w") as f:
                f.write("# check\tlast_green_sha\tlast_green_tick_utc\tnewest_sha\tnewest_verdict\tmerges_since_green\n")
                for x in ls:
                    f.write("\t".join(x) + "\n")
            os.replace(tmp, os.path.join(OUT, f"{br}.tsv"))
    if not DRY:
        print(f"written: {OUT}/<branch>.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
