#!/usr/bin/env python3
"""cluster_keep.py: the ONE reader of L4's cluster keep list (rr/cluster-keep.tsv) for the build train. L6 14 Dec (XO order,
observer-accepted "ONE SERVER PRODUCT" split). Installs as rr/cluster_keep.py.

In plain English: the gated label sample_project-api[cluster-mode] used to run all 87 cluster-mode test files. Most of them test
multi-node cluster features the product no longer ships, so the label now runs only what L4's keep list names: a few whole
files (B rows) and single named tests out of the other files (ARM rows). The launcher (queue-X-gated-nx.sh) asks this script
for the label's command, and the grader (lintcut/gates34-sched.sh) asks it what to expect, so both read the list one way.

Keep file (tab separated; a line starting with '#' and a blank line are ignored):
  B<TAB><stem>                 the whole test file tests/<stem>.rs runs
  ARM<TAB><stem><TAB><path>    one named test; <path> as libtest prints it at a FOLDED sha: <stem>::<test> or
                               <stem>::<module>::<test>
Anything else (another kind, a wrong field count, a blank or padded field, a path not under <stem>::, a stem both B and ARM, a
repeated row, no row at all) is REFUSED: one "CLUSTER-KEEP-REFUSED <file>:<line>: <reason>" line on stderr, exit 3.

Subcommands (no cargo, no network; git only with --git/--sha, read-only):
  cmd --keep F --fold 0|1 [--git DIR --sha SHA40] < <row command>
      The label's step command. <row command> is the gated-rows.tsv command with $APIF already expanded ($TL stays literal):
      `<prefix> --test <stem> ... [<cargo flags>] [-- <libtest flags>]`. Output (no trailing newline):
        { <prefix> --test B1 ... --test Bn <flags> -- <libtest>; l6kr=$?; \
          <prefix> --test S1 <flags> -- <libtest> --exact <p> <p>; l6kx=$?; [ $l6kr -ne 0 ] || l6kr=$l6kx; ...; (exit $l6kr); }
      One cargo command for every B stem, one per ARM stem (the fold translator applies one libtest tail to every stem of a
      command, so per-stem --exact lists need their own commands). --fold 1: paths as written (<stem>::...); --fold 0 (a
      pre-fold sha, one binary per file): the leading "<stem>::" is stripped. With --git/--sha every stem must be a file
      tests/<stem>.rs at that sha, else refused. One "CLUSTER-KEEP ..." summary line on stderr.
  spec --keep F
      What the grader expects: "B <stem>", "ARM <stem> <n listed>", "PATH <stem> <path>" lines (file order).
"""
import os
import re
import subprocess
import sys

STEM = re.compile(r"[a-z][a-z0-9_]*")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
WORD = re.compile(r"[A-Za-z0-9_.,:=/+@%$-]+")
TESTS_REL = "backend/crates/sample_project-api/tests"


class Refuse(Exception):
    pass


def parse(path):
    """[(kind, stem, path-or-None)] in file order, or Refuse."""
    try:
        with open(path, encoding="utf-8", newline="") as fh:   # newline="": a CRLF stays visible and is refused
            text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        raise Refuse(f"{path}: cannot read the keep file ({e.__class__.__name__}: {e})")
    rows, bstems, armstems, seen = [], set(), set(), set()
    for no, line in enumerate(text.split("\n"), 1):
        where = f"{path}:{no}"
        if line.startswith("#") or line.strip() == "":
            if line.strip() == "" and line != "":
                raise Refuse(f"{where}: a line of only blanks (tabs or spaces); delete it or start it with #")
            continue
        if "\r" in line:
            raise Refuse(f"{where}: a carriage return (CRLF line end)")
        f = line.split("\t")
        for x in f:
            if x == "" or x != x.strip() or " " in x:
                raise Refuse(f"{where}: an empty, padded or space-holding field: {line!r}")
        kind = f[0]
        if kind == "B":
            if len(f) != 2:
                raise Refuse(f"{where}: a B row has 2 fields (B<TAB><stem>), this one has {len(f)}")
            stem = f[1]
            if not STEM.fullmatch(stem):
                raise Refuse(f"{where}: {stem!r} is not a test file stem")
            if stem in bstems:
                raise Refuse(f"{where}: B {stem} twice")
            if stem in armstems:
                raise Refuse(f"{where}: {stem} is both B and ARM")
            if any(k == "XARM" and s == stem for k, s, _ in rows):
                raise Refuse(f"{where}: B {stem} also has an XARM row (a whole kept file has nothing excluded)")
            bstems.add(stem)
            rows.append(("B", stem, None))
        elif kind == "ARM":
            if len(f) != 3:
                raise Refuse(f"{where}: an ARM row has 3 fields (ARM<TAB><stem><TAB><stem>::<test>), this one has {len(f)}")
            stem, p = f[1], f[2]
            if not STEM.fullmatch(stem):
                raise Refuse(f"{where}: {stem!r} is not a test file stem")
            if not p.startswith(stem + "::"):
                raise Refuse(f"{where}: path {p!r} does not start with {stem}::")
            segs = p[len(stem) + 2:].split("::")
            if not all(IDENT.fullmatch(s) for s in segs):
                raise Refuse(f"{where}: path {p!r} is not <stem>::<ident>[::<ident>...]")
            if stem in bstems:
                raise Refuse(f"{where}: {stem} is both B and ARM")
            if p in seen:
                raise Refuse(f"{where}: ARM {p} twice")
            seen.add(p)
            armstems.add(stem)
            rows.append(("ARM", stem, p))
        elif kind == "XARM":
            # L6 13 Dec (L4, window 2): an EXCLUDED named test (a cluster-subject arm inside an ordinary stem). The per-PR
            # recipe and grader ignore it (those arms never compile there); the window-2 CI13+cluster-mode filterset excludes it.
            if len(f) != 3:
                raise Refuse(f"{where}: an XARM row has 3 fields (XARM<TAB><stem><TAB><stem>::<test>), this one has {len(f)}")
            stem, p = f[1], f[2]
            if not STEM.fullmatch(stem):
                raise Refuse(f"{where}: {stem!r} is not a test file stem")
            if not p.startswith(stem + "::"):
                raise Refuse(f"{where}: path {p!r} does not start with {stem}::")
            segs = p[len(stem) + 2:].split("::")
            if not all(IDENT.fullmatch(s) for s in segs):
                raise Refuse(f"{where}: path {p!r} is not <stem>::<ident>[::<ident>...]")
            if stem in bstems:
                raise Refuse(f"{where}: XARM {p} sits in B stem {stem} (a whole kept file has nothing excluded)")
            if p in seen:
                raise Refuse(f"{where}: {p} is listed twice (ARM and XARM, or XARM twice)")
            seen.add(p)
            rows.append(("XARM", stem, p))
        else:
            raise Refuse(f"{where}: unknown kind {kind!r} (only B, ARM and XARM)")
    if not any(k in ("B", "ARM") for k, _, _ in rows):
        raise Refuse(f"{path}: no B or ARM row (an empty keep list would run nothing)")
    return rows


def grouped(rows):
    bs = [s for k, s, _ in rows if k == "B"]
    arms = {}
    for k, s, p in rows:
        if k == "ARM":
            arms.setdefault(s, []).append(p)
    return bs, arms


def split_row(cmd):
    """(prefix words, cargo flag words, libtest words) of the row command, or Refuse."""
    w = cmd.split()
    for x in w:
        if not WORD.fullmatch(x):
            raise Refuse(f"row command word {x!r} is not a plain word")
    if "--test" not in w:
        raise Refuse("row command names no --test")
    i = w.index("--test")
    pre = w[:i]
    if "cargo" not in pre or "test" not in pre or "-p" not in pre or "sample_project-api" not in pre or "--" in pre:
        raise Refuse("row command prefix is not `... cargo test ... -p sample_project-api ...` before its first --test")
    flags, lib, j = [], [], i
    while j < len(w):
        if w[j] == "--":
            lib = w[j + 1:]
            break
        if w[j] == "--test":
            if j + 1 >= len(w) or w[j + 1].startswith("-"):
                raise Refuse("row command has --test with no stem")
            j += 2
            continue
        if not w[j].startswith("-"):
            raise Refuse(f"row command has a positional word {w[j]!r} (a name filter) next to --test")
        flags.append(w[j])
        j += 1
    for x in lib:
        if not x.startswith("-") or x in ("--exact", "--skip") or x.startswith("--skip="):
            raise Refuse(f"row command already selects tests after -- ({x!r}); the keep list owns the selection")
    return pre, flags, lib


def check_stems(git, sha, stems):
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        raise Refuse(f"--sha {sha!r} is not 40 hex")
    q = "".join(f"{sha}:{TESTS_REL}/{s}.rs\n" for s in stems)
    p = subprocess.run(["git", "-C", git, "cat-file", "--batch-check"], input=q, capture_output=True, text=True, timeout=60)
    out = p.stdout.splitlines()
    if p.returncode != 0 or len(out) != len(stems):
        raise Refuse(f"git cat-file failed at {sha[:12]} (rc={p.returncode})")
    miss = [s for s, o in zip(stems, out) if len(o.split()) != 3 or o.split()[1] != "blob"]
    if miss:
        raise Refuse(f"{len(miss)} keep stem(s) are not test files at {sha[:12]}: {' '.join(miss)}")


def build_cmd(rows, cmd, fold):
    bs, arms = grouped(rows)
    pre, flags, lib = split_row(cmd)
    P, F = " ".join(pre), (" " + " ".join(flags) if flags else "")
    L = " ".join(lib)
    cmds = []
    if bs:
        cmds.append(f"{P} {' '.join('--test ' + s for s in bs)}{F} --" + (f" {L}" if L else ""))
    for s, ps in arms.items():
        names = ps if fold else [p[len(s) + 2:] for p in ps]
        cmds.append(f"{P} --test {s}{F} --" + (f" {L}" if L else "") + " --exact " + " ".join(names))
    parts = []
    for k, c in enumerate(cmds):
        parts.append(c)
        if k == 0:
            parts.append("l6kr=$?")
        else:
            parts.append("l6kx=$?")
            parts.append("[ $l6kr -ne 0 ] || l6kr=$l6kx")
    parts.append("(exit $l6kr)")
    return "{ " + "; ".join(parts) + "; }", bs, arms


def opt(argv, name, need=True):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    if need:
        raise Refuse(f"missing {name} <value>")
    return None


def main(argv):
    try:
        if not argv or argv[0] not in ("cmd", "spec"):
            raise Refuse("usage: cluster_keep.py cmd|spec --keep <file> [...]")
        keep = opt(argv, "--keep")
        rows = parse(keep)
        if argv[0] == "spec":
            bs, arms = grouped(rows)
            out = [f"B {s}" for s in bs] + [f"ARM {s} {len(ps)}" for s, ps in arms.items()]
            out += [f"PATH {s} {p}" for s, ps in arms.items() for p in ps]
            print("\n".join(out))
            return 0
        fold = opt(argv, "--fold")
        if fold not in ("0", "1"):
            raise Refuse(f"--fold must be 0 or 1, not {fold!r}")
        cmd = sys.stdin.read().strip("\n")
        if "\n" in cmd:
            raise Refuse("row command spans several lines")
        out, bs, arms = build_cmd(rows, cmd, fold == "1")
        git, sha = opt(argv, "--git", False), opt(argv, "--sha", False)
        if git or sha:
            check_stems(git or ".", sha, bs + list(arms))
        print(f"CLUSTER-KEEP {os.path.basename(keep)} b={len(bs)} arm_stems={len(arms)} arm_tests={sum(map(len, arms.values()))}"
              f" commands={len(bs) > 0 and 1 or 0}+{len(arms)} {'fold' if fold == '1' else 'pre-fold'}"
              + (f" sha={sha[:8]}" if sha else ""), file=sys.stderr)
        sys.stdout.write(out)
        return 0
    except Refuse as e:
        print(f"CLUSTER-KEEP-REFUSED {e}", file=sys.stderr)
        return 3
    except Exception as e:   # never a traceback as a pass: any surprise is a refusal
        print(f"CLUSTER-KEEP-REFUSED unexpected {e.__class__.__name__}: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
