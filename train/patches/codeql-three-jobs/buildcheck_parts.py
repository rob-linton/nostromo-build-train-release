#!/usr/bin/env python3
"""buildcheck_parts.py: the GitHub full run's buildcheck steps, made from the release cut's own (lane 6's rr/lintcut/buildcheck-steps.txt).
The cut scans Rust with CodeQL in one step. On GitHub that step met the 355-minute limit of a job (25 Dec 2026), so there it is three jobs, one part
each, and a fourth that gives the one verdict. The scanner, the queries, the baseline and the verdict's code stay the cut's: this program puts
codeql-parts.patch on the cut's buildcheck.sh and writes the lines again with the new bundle and its sha256.
In plain English: when the cut's bundle changes (a waiver, a pin), run this again; never edit the buildcheck lines of steps.*.txt by hand.
  buildcheck_parts.py --write [<the cut's steps file>]   rewrite steps.main.txt and steps.int.txt beside this file (in runner/)"""
import base64, gzip, hashlib, io, os, re, subprocess, sys, tarfile, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CUT = "/var/tmp/example-lane/rr/lintcut/buildcheck-steps.txt"
PARTS = 3
# a job of its own has neither the bundle nor the tools: it runs the list's own buildcheck-tools step first
TOOLS = 'sed -n "s/^T:buildcheck-tools|//p" ../.github/full-run/steps.txt > /tmp/buildcheck-tools-step && bash /tmp/buildcheck-tools-step && '


def bundle(tools_line):
    b64 = max(re.findall(r"[A-Za-z0-9+/=]{200,}", tools_line), key=len)
    t = tarfile.open(fileobj=io.BytesIO(gzip.decompress(base64.b64decode(b64))))
    return b64, {os.path.basename(m.name): t.extractfile(m).read() for m in t.getmembers() if m.isfile()}, t


def pin(files):
    return hashlib.sha256(files["buildcheck.sh"] + files["codeql-baseline.tsv"]).hexdigest()[:16]


def patched(sh):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "buildcheck.sh")
        with open(p, "wb") as f:
            f.write(sh)
        subprocess.run(["patch", "--quiet", "--fuzz=0", "--no-backup-if-mismatch", p, os.path.join(HERE, "codeql-parts.patch")], check=True, stdout=sys.stderr)
        with open(p, "rb") as f:
            return f.read()


def parts(lines):
    """the cut's buildcheck lines -> the full run's"""
    tools = [l for l in lines if l.startswith("T:buildcheck-tools|")]
    one = [i for i, l in enumerate(lines) if l.startswith("T:buildcheck-codeql|")]
    if len(tools) != 1 or len(one) != 1:
        raise SystemExit("buildcheck_parts.py: not one buildcheck-tools and one buildcheck-codeql line")
    b64, files, tar = bundle(tools[0])
    old = pin(files)
    if any(set(re.findall(r"buildcheck/lib/([0-9a-f]{16})", l)) != {old} for l in lines):
        raise SystemExit("buildcheck_parts.py: a line does not name the bundle's own sha256")
    files = dict(files, **{"buildcheck.sh": patched(files["buildcheck.sh"])})
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as out:
        for m in tar.getmembers():
            x = files.get(os.path.basename(m.name)) if m.isfile() else None
            m.size = len(x or b"")
            out.addfile(m, io.BytesIO(x) if x is not None else None)
    new64 = base64.b64encode(gzip.compress(raw.getvalue(), 9, mtime=0)).decode()
    lines = [l.replace(b64, new64).replace(old, pin(files)) for l in lines]
    body, end = lines[one[0]].split("|", 1)[1], "bash $D/buildcheck.sh codeql)"
    if not body.endswith(end):
        raise SystemExit("buildcheck_parts.py: the buildcheck-codeql line does not end as expected")
    body = body[:-len(end)]
    split = [f"T:buildcheck-codeqlpart-{n}|{TOOLS}{body.replace('step=codeql ', 'step=codeqlpart ')}BUILDCHECK_CODEQL_PART={n} bash $D/buildcheck.sh codeqlpart)" for n in range(1, PARTS + 1)]
    return lines[:one[0]] + split + [f"T:buildcheck-codeql|{TOOLS}{body}BUILDCHECK_CODEQL_JOIN=$HOME/fr-parts {end}"] + lines[one[0] + 1:]


def main(argv):
    if argv[:1] != ["--write"]:
        raise SystemExit(__doc__)
    new = parts([l for l in open(argv[1] if len(argv) > 1 else CUT).read().split("\n") if l])
    for b in ("main", "int"):
        p = os.path.join(HERE, "runner", f"steps.{b}.txt")
        L = open(p).read().split("\n")
        at = [i for i, l in enumerate(L) if l.startswith("T:buildcheck-")]
        if at != list(range(at[0], at[-1] + 1)):
            raise SystemExit(f"buildcheck_parts.py: the buildcheck lines of {p} are not together")
        L[at[0]:at[-1] + 1] = new
        with open(p, "w") as f:
            f.write("\n".join(L))
        print(p, "buildcheck lines", len(new), "bundle", re.search(r"buildcheck/lib/([0-9a-f]{16})", new[0])[1])


if __name__ == "__main__":
    main(sys.argv[1:])
