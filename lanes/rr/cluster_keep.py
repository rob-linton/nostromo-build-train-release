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
  nextest --keep F [--bins api_cluster_0,api_cluster_1] [--git DIR --sha SHA40]
      Window 2's filterset (CI13 + cluster-mode at a FOLDED sha, one nextest run): one cargo-nextest -E expression, no
      trailing newline. In the cluster-mode binaries (--bins, default api_cluster_0,api_cluster_1) only B stems (every test
      under <stem>::) and ARM paths (exact names) run; every other binary runs whole; XARM paths are excluded everywhere:
        ((not (binary(=c0) | binary(=c1))) | ((binary(=c0) | binary(=c1)) & (test(/^(b1|b2)::/) | test(=a1) | ...)))
          & not (test(=x1) | ...)
      With --git/--sha: every stem must be a file tests/<stem>.rs AND every --bins name a [[test]] name in the crate's
      Cargo.toml at that sha (a pre-fold sha has no api_cluster_N, so it is refused), AND every XARM path a real test under a
      #[cfg(feature = "cluster-mode")] gate (on the fn, an enclosing module in the path, or the file's #![cfg]; never inside
      not(...) or any(...)); cmd --git/--sha applies the same XARM check. One "CLUSTER-KEEP-NEXTEST ..." line on
      stderr.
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


# ---- XARM guard (XO 13 Dec 16:3xZ, observer review): with --git/--sha an XARM path must be a test that compiles only with
# cluster-mode, so XARM cannot be used to switch off an arbitrary API test. Gated = a #[cfg(...)] carrying
# feature = "cluster-mode" (bare or inside all(...); never under not(...) or any(...)) on the test fn, on an enclosing
# module named in the path, or as the file's #![cfg(...)].
def mask(src):
    """src with comments and string/char literals blanked (same length, newlines kept), for brace and item scanning."""
    out, i, n = list(src), 0, len(src)
    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i); j = n if j < 0 else j; blank(i, j); i = j
        elif src.startswith("/*", i):
            d, j = 1, i + 2
            while j < n and d:
                if src.startswith("/*", j): d += 1; j += 2
                elif src.startswith("*/", j): d -= 1; j += 2
                else: j += 1
            blank(i, j); i = j
        elif c == "r" and re.match(r'r#*"', src[i:i + 70]) and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] == "_")):
            h = re.match(r'r(#*)"', src[i:]).group(1); end = src.find('"' + h, i + 2 + len(h))
            end = n if end < 0 else end + 1 + len(h); blank(i, end); i = end
        elif c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            blank(i, j + 1); i = j + 1
        elif c == "'":
            m = re.match(r"'(\\(x[0-9a-fA-F]{2}|u\{[0-9a-fA-F]+\}|.)|[^\\'\n])'", src[i:])
            if m:
                blank(i, i + m.end()); i += m.end()
            else:
                i += 1   # a lifetime
        else:
            i += 1
    return "".join(out)


def close_of(m, at):
    """Index of the } matching the { at m[at]."""
    d = 0
    for k in range(at, len(m)):
        if m[k] == "{": d += 1
        elif m[k] == "}":
            d -= 1
            if d == 0:
                return k
    return len(m)


def top_level(m, a, b, rx):
    """First match of rx inside m[a:b] at brace depth 0 relative to a."""
    d, k = 0, a
    for mt in re.finditer(rx, m[a:b]):
        while k < a + mt.start():
            d += m[k] == "{"; d -= m[k] == "}"; k += 1
        if d == 0:
            return a + mt.start(), mt
    return None, None


TEST_ATTR = re.compile(r"#\[\s*(?:[A-Za-z_][A-Za-z0-9_]*::)*test\b")
GATE_FEATURE = re.compile(r'feature\s*=\s*"cluster-mode"')


def gates(attr):
    a = re.sub(r"\s+", "", attr)
    return a.startswith(("#[cfg(", "#![cfg(")) and GATE_FEATURE.search(attr) and "not(" not in a and "any(" not in a


def attrs_before(src, m, pos):
    """The outer attributes directly before the item starting at pos (original text slices)."""
    out, k = [], pos
    while True:
        j = k
        while j > 0 and m[j - 1].isspace(): j -= 1
        if j == 0 or m[j - 1] != "]":
            return out
        d, q = 0, j - 1
        while q >= 0:
            if m[q] == "]": d += 1
            elif m[q] == "[":
                d -= 1
                if d == 0: break
            q -= 1
        if q <= 0 or m[q - 1] != "#":
            return out
        out.append(src[q - 1:j]); k = q - 1


def check_xarm_gated(git, sha, xarms):
    bad = []
    for p in xarms:
        parts = p.split("::"); stem, mods, test = parts[0], parts[1:-1], parts[-1]
        r = subprocess.run(["git", "-C", git, "show", f"{sha}:{TESTS_REL}/{stem}.rs"], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise Refuse(f"XARM {p}: cannot read {TESTS_REL}/{stem}.rs at {sha[:12]}")
        src = r.stdout; m = mask(src)
        gated = any(gates(a.group(0)) for a in re.finditer(r"#!\[[^\]]*\]", src[:len(src)]) if m[a.start()] == "#")
        a, b = 0, len(m)
        for mod in mods:
            at, mt = top_level(m, a, b, rf"\bmod\s+{re.escape(mod)}\s*\{{")
            if at is None:
                raise Refuse(f"XARM {p}: no module {mod} at {sha[:12]} (a path must name a real test)")
            st = at
            pv = re.search(r"(\bpub(\([a-z ]+\))?\s+)$", m[:at])
            st = pv.start() if pv else at
            gated = gated or any(gates(x) for x in attrs_before(src, m, st))
            brace = at + (mt.end() - mt.start()) - 1; a, b = brace + 1, close_of(m, brace)   # mt is slice-relative
        at, mt = top_level(m, a, b, rf"\bfn\s+{re.escape(test)}\s*[(<]")
        if at is None:
            raise Refuse(f"XARM {p}: no fn {test} at {sha[:12]} (a path must name a real test)")
        pv = re.search(r"((\bpub(\([a-z ]+\))?|\basync|\bunsafe|\bconst)\s+)+$", m[:at])
        st = pv.start() if pv else at
        fattrs = attrs_before(src, m, st)
        if not any(TEST_ATTR.match(x) for x in fattrs):
            raise Refuse(f"XARM {p}: fn {test} at {sha[:12]} has no test attribute (#[test], #[tokio::test], ...): not a test")
        gated = gated or any(gates(x) for x in fattrs)
        if not gated:
            bad.append(p)
    if bad:
        raise Refuse(f"{len(bad)} XARM path(s) are not under a cfg(feature = \"cluster-mode\") gate at {sha[:12]}"
                     f" (XARM excludes only cluster-mode-only tests): {' '.join(bad)}")


BIN = re.compile(r"[a-z][a-z0-9_]*")


def check_bins(git, sha, bins):
    """Every bin is a [[test]] name = "<bin>" in sample_project-api's Cargo.toml at sha, or Refuse."""
    if not sha or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Refuse(f"--sha must be a 40-hex sha, not {sha!r}")
    try:
        toml = subprocess.run(["git", "-C", git, "show", f"{sha}:backend/crates/sample_project-api/Cargo.toml"],
                              capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        raise Refuse(f"cannot read sample_project-api Cargo.toml at {sha[:8]} ({e.__class__.__name__})")
    names = set(re.findall(r'^name\s*=\s*"([^"]+)"', toml, re.M))
    missing = [b for b in bins if b not in names]
    if missing:
        raise Refuse(f"no [[test]] {' '.join(missing)} in sample_project-api at {sha[:8]} (a pre-fold sha has no cluster binaries)")


def build_nextest(rows, bins):
    bs, arms = grouped(rows)
    xarms = [p for k, _, p in rows if k == "XARM"]
    cl = " | ".join(f"binary(={b})" for b in bins)
    keep = []
    if bs:
        keep.append("test(/^(" + "|".join(bs) + ")::/)")
    keep += [f"test(={p})" for ps in arms.values() for p in ps]
    expr = f"((not ({cl})) | (({cl}) & ({' | '.join(keep)})))"   # explicit parens: no reliance on & over | precedence
    if xarms:
        expr += " & not (" + " | ".join(f"test(={p})" for p in xarms) + ")"
    return expr, bs, arms, xarms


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
        if not argv or argv[0] not in ("cmd", "spec", "nextest"):
            raise Refuse("usage: cluster_keep.py cmd|spec|nextest --keep <file> [...]")
        keep = opt(argv, "--keep")
        rows = parse(keep)
        if argv[0] == "spec":
            bs, arms = grouped(rows)
            out = [f"B {s}" for s in bs] + [f"ARM {s} {len(ps)}" for s, ps in arms.items()]
            out += [f"PATH {s} {p}" for s, ps in arms.items() for p in ps]
            print("\n".join(out))
            return 0
        if argv[0] == "nextest":
            bins = (opt(argv, "--bins", False) or "api_cluster_0,api_cluster_1").split(",")
            if not all(BIN.fullmatch(b) for b in bins) or len(set(bins)) != len(bins):
                raise Refuse(f"--bins must be distinct comma-separated [a-z0-9_] names, not {','.join(bins)!r}")
            expr, bs, arms, xarms = build_nextest(rows, bins)
            git, sha = opt(argv, "--git", False), opt(argv, "--sha", False)
            if git or sha:
                check_stems(git or ".", sha, bs + list(arms) + sorted({p.split("::")[0] for p in xarms}))
                check_bins(git or ".", sha, bins)
                check_xarm_gated(git or ".", sha, xarms)
            print(f"CLUSTER-KEEP-NEXTEST {os.path.basename(keep)} bins={','.join(bins)} b={len(bs)} arm_tests="
                  f"{sum(map(len, arms.values()))} xarm={len(xarms)}" + (f" sha={sha[:8]}" if sha else ""), file=sys.stderr)
            sys.stdout.write(expr)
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
            check_xarm_gated(git or ".", sha, [x for k, _, x in rows if k == "XARM"])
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
