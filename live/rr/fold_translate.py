#!/usr/bin/env python3
"""fold_translate.py: the python core of the L6 fold step translator (fold-translate.sh sources the shell side).

In plain English: after L2's fold, sample_project-api's tests/<stem>.rs files are compiled into a few test programs, so a
train step that says `cargo test -p sample_project-api --test <stem>` names a target that no longer exists. This rewrites
each such cargo test command into one invocation per stem, using L2's own rewriter (scripts/api-test-fold.py `args`,
taken from the row's sha), each preceded by its own marker command `echo "=== fold stem <stem> <program> ==="`.

Usage (python3 -I only; also `--map <stem>...` for the FOLD-MAP CLI, see fold-translate.sh):
  fold_translate.py --script <api-test-fold.py at the sha> --root <dir with the sha's groups.tsv + tests/*.rs>
                    --label <T:label>   < step command text (without the "T:<label>|" prefix)
Output: the translated command on stdout (no trailing newline added), one FOLD-TX line on stderr.
Exit 0 = translated or unchanged; 3 = refused (one "FOLD-TX-REFUSED <reason>" line on stderr). Never anything else on
purpose: an unexpected exception is caught and reported as a refusal.

Shape of one rewritten command (L9 signer constraint, 13 Dec): every marker is its own command, directly followed by
`;` and then the original prefix (@TL@ / env assignments / wrapper words) and the cargo call; one marker per call:
  { echo "=== fold build: P1 P2 ==="; <prefix>cargo test <common> --no-run --test P1 --test P2; echo "FOLD-BUILD-RC $?"; \
    echo "=== fold stem S1 P1 ==="; <prefix>cargo test <args1>; l6fxr=$?; \
    echo "=== fold stem S2 P2 ==="; <prefix>cargo test <args2>; l6fxx=$?; [ $l6fxr -ne 0 ] || l6fxr=$l6fxx; \
    (exit $l6fxr); } <original redirections>
  (L6 13 Dec: the leading build links every program once, in parallel, before the per-stem runs; <common> = a stem's
  args minus `--test P` and the libtest part, identical for all stems or the step is refused.)
A single stem: { echo "=== fold stem S P ==="; <prefix>cargo test <args>; } <redirections> (no build line)
Exit status of the group = the first non-zero invocation, else 0. Everything outside the rewritten command is kept
byte for byte, with ONE exception (coordinator ruling 13 Dec): when the rewritten command's stdout goes to a file, the
step's own extract `grep -E "<pattern>" <that file>` whose pattern holds `^ *Running ` gets `^=== fold stem |` inserted at
the start of the pattern (mark_extract_grep). No such grep: unchanged, and a FOLD-TX-NOMARK line on stderr.
"""
import os
import re
import shlex
import subprocess
import sys

PKG = "sample_project-api"
TESTS_REL = "backend/crates/sample_project-api/tests"
SAFE_WORD = re.compile(r"[A-Za-z0-9_.,:=/+@%-]+")
REDIR = re.compile(r"^[0-9]*(>>|>\||>&|<&|&>>|&>|<<<|<>|>|<)(.*)$")
LEAD_KEYWORDS = {"{", "if", "then", "do", "else", "elif", "while", "until", "!", "time"}
STEM_RE = re.compile(r"[a-z][a-z0-9_]*")
API_TEST_RE = re.compile(r"(?:^|[\s'\"])--test(?:=|\s+)['\"]?[A-Za-z_*./]")


class Refuse(Exception):
    pass


# ------------------------------------------------------------------ shell scanning


def _skip_single(s, i):
    j = s.find("'", i + 1)
    if j < 0:
        raise Refuse("unterminated single quote")
    return j + 1


def _skip_backtick(s, i):
    j = i + 1
    while j < len(s):
        if s[j] == "\\":
            j += 2
            continue
        if s[j] == "`":
            return j + 1
        j += 1
    raise Refuse("unterminated backtick")


def _skip_double(s, i):
    j = i + 1
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == '"':
            return j + 1
        if c == "`":
            j = _skip_backtick(s, j)
            continue
        if c == "$" and j + 1 < len(s) and s[j + 1] in "({":
            j = _skip_dollar(s, j)
            continue
        j += 1
    raise Refuse("unterminated double quote")


def _skip_dollar(s, i):
    """s[i] == '$' and s[i+1] in '({': skip to just past the matching close."""
    open_c = s[i + 1]
    close_c = ")" if open_c == "(" else "}"
    depth = 1
    j = i + 2
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "'" and open_c == "(":
            j = _skip_single(s, j)
            continue
        if c == '"':
            j = _skip_double(s, j)
            continue
        if c == "`":
            j = _skip_backtick(s, j)
            continue
        if c == "$" and j + 1 < len(s) and s[j + 1] in "({":
            j = _skip_dollar(s, j)
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise Refuse(f"unterminated ${open_c}")


def segments(s):
    """Top-level simple-command spans [(start, end)], split on unquoted ; & && || | |& ( ) newline.
    A `&` that is part of a redirection (2>&1, &>, >&) is not a separator. Comments are their own spans."""
    out, start, i, n = [], 0, 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            i = _skip_single(s, i)
            continue
        if c == '"':
            i = _skip_double(s, i)
            continue
        if c == "`":
            i = _skip_backtick(s, i)
            continue
        if c == "$" and i + 1 < n and s[i + 1] in "({":
            i = _skip_dollar(s, i)
            continue
        if c == "#" and (i == 0 or s[i - 1] in " \t\n;&|()"):
            j = s.find("\n", i)
            j = n if j < 0 else j
            out.append((start, i))
            out.append((i, j))
            start = i = j
            continue
        if c == "&" and ((i > 0 and s[i - 1] in "<>") or (i + 1 < n and s[i + 1] == ">")):
            i += 1
            continue
        if c in ";&|()\n":
            out.append((start, i))
            i += 2 if s[i:i + 2] in ("&&", "||", ";;", "|&") else 1
            start = i
            continue
        i += 1
    out.append((start, n))
    return out


def words(s, a, b):
    """Words of s[a:b] as (start, end) spans, splitting on unquoted blanks."""
    out, i = [], a
    while i < b:
        while i < b and s[i] in " \t":
            i += 1
        if i >= b:
            break
        j = i
        while j < b and s[j] not in " \t":
            c = s[j]
            if c == "\\":
                j += 2
            elif c == "'":
                j = _skip_single(s, j)
            elif c == '"':
                j = _skip_double(s, j)
            elif c == "`":
                j = _skip_backtick(s, j)
            elif c == "$" and j + 1 < b and s[j + 1] in "({":
                j = _skip_dollar(s, j)
            else:
                j += 1
        if j > b:
            raise Refuse("a word runs past its command")
        out.append((i, j))
        i = j
    return out


# ------------------------------------------------------------------ cargo test parsing


def mentions_api_test(text):
    return PKG in text and API_TEST_RE.search(text) is not None


def parse_candidate(s, a, b):
    """None when the span is not `... cargo test ...`; else a dict with the prefix/args/redirection spans."""
    ws = words(s, a, b)
    toks = [s[x:y] for x, y in ws]
    k = 0
    while k < len(toks) and toks[k] in LEAD_KEYWORDS:
        k += 1
    ci = None
    for m in range(k, len(toks) - 1):
        if toks[m] == "cargo" and toks[m + 1] == "test":
            ci = m
            break
    if ci is None:
        return None
    lead_end = ws[k][0] if k < len(ws) else b
    prefix = s[lead_end:ws[ci][0]]
    arg_idx, red_idx, m = [], [], ci + 2
    while m < len(toks):
        t = toks[m]
        r = REDIR.match(t)
        if r:
            red_idx.append(m)
            if r.group(2) == "":
                if m + 1 >= len(toks):
                    raise Refuse("a redirection with no target")
                red_idx.append(m + 1)
                m += 2
            else:
                m += 1
            continue
        if red_idx:
            raise Refuse(f"cargo argument {t!r} after a redirection")
        arg_idx.append(m)
        m += 1
    args = [toks[m] for m in arg_idx]
    return {
        "lead_end": lead_end,
        "prefix": prefix,
        "args": args,
        "cmd_end": ws[arg_idx[-1]][1] if arg_idx else ws[ci + 1][1],
        "redir_start": ws[red_idx[0]][0] if red_idx else None,
        "stdout_files": stdout_targets([toks[m] for m in red_idx]),
    }


def stdout_targets(red):
    """Files the command's stdout is redirected to (`> f`, `>> f`, `1> f`, `&> f`, `>f`); not `2>...` or `>&2`."""
    out, i = [], 0
    while i < len(red):
        r = REDIR.match(red[i])
        tgt = r.group(2) if r.group(2) else (red[i + 1] if i + 1 < len(red) else "")
        step = 1 if r.group(2) else 2
        fd = red[i][:r.start(1)]
        if r.group(1) in (">", ">>", ">|", "&>", "&>>") and fd in ("", "1") and tgt and not tgt.startswith("&"):
            out.append(tgt)
        i += step
    return out


def package_and_tests(args):
    head = args[:args.index("--")] if "--" in args else args
    pkgs, tests, i = [], [], 0
    while i < len(head):
        a = head[i]
        if a in ("-p", "--package", "--test") and i + 1 < len(head):
            (tests if a == "--test" else pkgs).append(head[i + 1])
            i += 2
            continue
        if a.startswith("--package=") or a.startswith("--test="):
            (tests if a.startswith("--test=") else pkgs).append(a.split("=", 1)[1])
        elif a.startswith("-p") and len(a) > 2:
            pkgs.append(a[2:])
        i += 1
    return pkgs, tests


# ------------------------------------------------------------------ fold script


def run_fold(script, root, *argv):
    p = subprocess.run([sys.executable, "-I", script, "--root", root, *argv],
                       capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        msg = (p.stderr.strip().splitlines() or [f"rc={p.returncode}"])[-1]
        raise Refuse(f"api-test-fold.py {argv[0]} refused: {msg}")
    return p.stdout


def lookup(script, root, all_stems, names):
    """THE stem -> program lookup (one code path for the translator and the `map` CLI): each name (a stem or
    tests/<stem>.rs) must be a test file at the sha, then ONE `api-test-fold.py map` call at the sha names its program.
    Returns (stems in the given order, {stem: program}); raises Refuse otherwise."""
    stems = []
    for t in names:
        st = os.path.basename(t)
        st = st[:-3] if st.endswith(".rs") else st
        if not STEM_RE.fullmatch(st) or st not in all_stems:
            raise Refuse(f"--test {t} is not a sample_project-api test file at this sha (not in the fold map)")
        stems.append(st)
    uniq = sorted(set(stems))
    mp = {}
    for line in run_fold(script, root, "map", *uniq).splitlines():
        cols = line.split("\t")
        if len(cols) == 4:
            mp[cols[0]] = cols[1]
    if set(mp) != set(uniq):
        raise Refuse(f"api-test-fold.py map did not name every stem ({len(mp)} of {len(uniq)})")
    return stems, mp


# L6 13 Dec (first fold-sha row, l6one16374 at 2cccd187, FOLD-TX-REFUSED): auto-one's gated steps carry the shell word
# `$APIF,<feature>` from rr/gated-rows.tsv. On the build host nothing sets APIF for these rows (the remote input of
# l6one16058-16393937-o names $APIF once and defines it nowhere), so bash runs them with `--features ,<feature>`. The
# translator expands exactly this one variable the way that shell does (empty; L6_FOLD_TX_APIF overrides, for tests), so the
# folded command gets the same features the unfolded one would have. Any other $ word is still refused. In plain English:
# one known placeholder is filled in the same way the build machine fills it; anything else unusual still stops the row.
APIF_RX = re.compile(r"\$(?:APIF(?![A-Za-z0-9_])|\{APIF\})")


def expand_apif(w):
    return APIF_RX.sub(lambda m: os.environ.get("L6_FOLD_TX_APIF", ""), w)


def translate_command(cand, script, root, all_stems, info):
    args = [expand_apif(w) for w in cand["args"]]
    for w in args:
        if not SAFE_WORD.fullmatch(w):
            raise Refuse(f"cargo argument {w!r} is not a plain word (quotes, $ or globs); cannot rewrite it safely")
    pkgs, tests = package_and_tests(args)
    if len(set(pkgs)) > 1:
        raise Refuse(f"--test with several packages ({','.join(sorted(set(pkgs)))}) in one command; split the step")
    stems, mp = lookup(script, root, all_stems, tests)
    if len(set(stems)) != len(stems):
        raise Refuse("the same --test stem twice in one command")
    lines = [l for l in run_fold(script, root, "args", " ".join(args)).splitlines() if l.strip()]
    if len(lines) != len(stems):
        raise Refuse(f"api-test-fold.py args gave {len(lines)} lines for {len(stems)} stems "
                     "(another selector such as --lib next to --test?); split the step")
    out = []
    for st, line in zip(stems, lines):
        try:
            lw = shlex.split(line)
        except ValueError as e:
            raise Refuse(f"api-test-fold.py args line does not parse: {e}")
        for w in lw:
            if not SAFE_WORD.fullmatch(w):
                raise Refuse(f"api-test-fold.py args gave a word {w!r} that is not plain")
        ti = [i for i, w in enumerate(lw) if w == "--test"]
        if len(ti) != 1 or ti[0] + 1 >= len(lw) or lw[ti[0] + 1] != mp[st] or "--" not in lw:
            raise Refuse(f"api-test-fold.py args line for {st} is not `... --test {mp[st]} -- ...`: {line}")
        out.append((st, mp[st], " ".join(lw)))
    info.extend((st, prog) for st, prog, _ in out)
    pre = cand["prefix"]
    parts = []
    if len(out) > 1:
        # L6 13 Dec (XO speed job; L4 evidence: 17 serial per-stem first links, 412 s in l6one16058-c7692a97-2e step 9):
        # ONE up-front build of every program the stems use, so cargo links them in parallel; each stem then runs as
        # before (one process per stem, same command, same marker). The common args are each stem line minus its
        # `--test X` and everything from `--`; they must be identical across stems, else refuse. The build's rc is folded
        # printed as FOLD-BUILD-RC (not folded into the step rc, see below) and the stems still run after a failed
        # build, so each stem's own compile error stays in its block. Marker `=== fold build: <programs> ===` (the form L6_KEEP_X keeps).
        commons, progs = [], []
        for st, prog, line in out:
            lw = line.split()
            cut = lw.index("--")
            ti = lw.index("--test")
            commons.append(lw[:ti] + lw[ti + 2:cut])
            if prog not in progs:
                progs.append(prog)
        if any(c != commons[0] for c in commons):
            raise Refuse("api-test-fold.py args lines differ in more than --test and the libtest args "
                         "(features or flags per program); cannot build them in one command")
        tl = " ".join(f"--test {p}" for p in progs)
        parts.append(f'echo "=== fold build: {" ".join(progs)} ==="')
        parts.append(f"{pre}cargo test {' '.join(commons[0])} --no-run {tl}")
        # L4 review MED (L6 choice, 13 Dec): the build's rc is PRINTED, never folded into the step rc. A real compile
        # error fails every stem that needs it (each stem still compiles its own program), so the step stays red; a
        # build that fails only for itself (say an OOM-killed parallel link) while every stem compiles and passes must
        # not turn a green step red.
        parts.append('echo "FOLD-BUILD-RC $?"')
    for k, (st, prog, line) in enumerate(out):
        parts.append(f'echo "=== fold stem {st} {prog} ==="')
        parts.append(f"{pre}cargo test {line}")
        if len(out) > 1:
            if k == 0:
                parts.append("l6fxr=$?")
            else:
                parts.append("l6fxx=$?")
                parts.append("[ $l6fxr -ne 0 ] || l6fxr=$l6fxx")
    if len(out) > 1:
        parts.append("(exit $l6fxr)")
    return "{ " + "; ".join(parts) + "; }"


_PROGS = {}


def fold_programs(script, root):
    """Every program name of the fold at this sha (L2 13 Dec FOLDTX finding: a step already in folded form, e.g.
    `--test api_05`, must pass through, not be refused): `api-test-fold.py programs` with every feature groups.tsv names."""
    if root not in _PROGS:
        feats = []
        with open(os.path.join(root, TESTS_REL, "fold", "groups.tsv")) as fh:
            for ln in fh:
                c = ln.rstrip("\n").split("\t")
                if ln.startswith("#") or not c[0] or c[0] in ("-", "default"):
                    continue
                if c[0] not in feats:
                    feats.append(c[0])
        out = run_fold(script, root, "programs", "--features", ",".join(feats)) if feats else run_fold(script, root, "programs")
        _PROGS[root] = {l.strip() for l in out.splitlines() if l.strip()}
        if not _PROGS[root]:
            raise Refuse("api-test-fold.py programs named no program")
    return _PROGS[root]


def translate_step(cmd, script, root, all_stems):
    info, pieces, pos, files = [], [], 0, []
    for a, b in segments(cmd):
        seg = cmd[a:b]
        if seg.lstrip().startswith("#") or not mentions_api_test(seg):
            continue
        cand = parse_candidate(cmd, a, b)
        if cand is None:
            raise Refuse("sample_project-api with --test in a command that is not a plain `cargo test` "
                         f"(quoted, nextest or other wrapper): {seg.strip()[:120]}")
        pkgs, tests = package_and_tests(cand["args"])
        if pkgs and PKG not in pkgs:
            # L6 20 Dec (observer YES pending; #87819): every -p names another crate whose name merely contains
            # "sample_project-api" (sample_project-api-verify): not a sample_project-api test command, so it passes through
            # unchanged. No -p at all still refuses below.
            continue
        if PKG not in pkgs or not tests:
            raise Refuse(f"sample_project-api and --test in one command, but not as -p {PKG} ... --test <stem>: "
                         f"{seg.strip()[:120]}")
        progs = fold_programs(script, root)
        isprog = [t in progs for t in tests]
        if all(isprog):
            continue   # already in folded form (every --test names a fold program): byte-identical, no marker
        if any(isprog):
            raise Refuse("--test mixes fold program names (" + ",".join(t for t, x in zip(tests, isprog) if x)
                         + ") with test-file stems in one command; split the step")
        group = translate_command(cand, script, root, all_stems, info)
        files += cand["stdout_files"]
        pieces.append(cmd[pos:cand["lead_end"]])
        pieces.append(group)
        pos = cand["cmd_end"]
    pieces.append(cmd[pos:])
    out, nomark = "".join(pieces), False
    if files:
        out, n = mark_extract_grep(out, files)
        nomark = n == 0
    return out, info, nomark


MARK_PAT = "^=== fold stem |"


def mark_extract_grep(s, files):
    """Coordinator ruling 13 Dec: in a rewritten step whose cargo output goes to a file, the step's own extract grep (a
    `grep -E <pattern> <that file>` whose pattern holds `^ *Running `) gets `^=== fold stem |` at the start of its pattern,
    so the row log shows marker, Running, test lines and test result per stem, in file order. Only that edit. Returns
    (new text, number of patterns edited)."""
    edits = []
    for a, b in segments(s):
        ws = words(s, a, b)
        toks = [s[x:y] for x, y in ws]
        if not toks or toks[0] != "grep":
            continue
        ei = next((k for k, t in enumerate(toks[1:], 1) if re.fullmatch(r"-[A-Za-z]*E[A-Za-z]*", t)), None)
        if ei is None or ei + 1 >= len(toks):
            continue
        pat = toks[ei + 1]
        if "^ *Running " not in pat or "=== fold stem" in pat or pat[:1] not in "\"'":
            continue
        if not any(t in files for t in toks[ei + 2:]):
            continue
        edits.append(ws[ei + 1][0] + 1)   # just after the opening quote
    for at in sorted(edits, reverse=True):
        s = s[:at] + MARK_PAT + s[at:]
    return s, len(edits)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--label", default="T:?")
    ap.add_argument("--map", nargs="+", metavar="STEM", help="print FOLD-MAP <stem> <program> per stem (stdout); "
                    "refusal: FOLD-MAP-REFUSED <reason>, exit 3. Reads no stdin.")
    ns = ap.parse_args(argv)
    if ns.map:
        try:
            tdir = os.path.join(ns.root, TESTS_REL)
            if not os.path.isfile(os.path.join(tdir, "fold", "groups.tsv")):
                raise Refuse(f"--root {ns.root} holds no groups.tsv")
            stems, mp = lookup(ns.script, ns.root, {f[:-3] for f in os.listdir(tdir) if f.endswith(".rs")}, ns.map)
        except Refuse as e:
            print(f"FOLD-MAP-REFUSED {e}")
            return 3
        except Exception as e:  # fail closed
            print(f"FOLD-MAP-REFUSED map error {type(e).__name__}: {e}")
            return 3
        for st in stems:
            print(f"FOLD-MAP {st} {mp[st]}")
        return 0
    raw = sys.stdin.buffer.read()
    try:
        cmd = raw.decode("utf-8", "surrogateescape")
        tdir = os.path.join(ns.root, TESTS_REL)
        if not os.path.isfile(os.path.join(tdir, "fold", "groups.tsv")):
            raise Refuse(f"--root {ns.root} holds no groups.tsv")
        all_stems = {f[:-3] for f in os.listdir(tdir) if f.endswith(".rs")}
        new, info, nomark = translate_step(cmd, ns.script, ns.root, all_stems)
    except Refuse as e:
        print(f"FOLD-TX-REFUSED {ns.label}: {e}", file=sys.stderr)
        return 3
    except Exception as e:  # fail closed on anything unexpected
        print(f"FOLD-TX-REFUSED {ns.label}: translator error {type(e).__name__}: {e}", file=sys.stderr)
        return 3
    sys.stdout.buffer.write(new.encode("utf-8", "surrogateescape"))
    if info:
        progs = []
        for _, p in info:
            if p not in progs:
                progs.append(p)
        print(f"FOLD-TX {ns.label} {len(info)} stems -> {','.join(progs)}", file=sys.stderr)
        if nomark:
            print(f"FOLD-TX-NOMARK {ns.label}: output goes to a file and no `grep -E \"^ *Running ...\" <file>` extract "
                  "was found, so the row log gets no fold marker (the signer gives no credit)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
