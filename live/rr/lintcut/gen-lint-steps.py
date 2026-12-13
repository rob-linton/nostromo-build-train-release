#!/usr/bin/env python3
"""Emit the whole-lint step lists (Captain 12 Dec 07:11Z "lint at cut, option 1"; LINT-AT-CUT-ORDER.md step 3).
Usage: gen-lint-steps.py <repo> <sha40> backend|tools  -> one "T:<label>|<cmd>" step per line (steps run in backend/).
backend: workspace clippy (the order's line), ci-nightly's clippy line (s3,azure), and one clippy per gated-rows.tsv label
with that row's crates and features (the gated rows' compile set). tools: one clippy per tools/* crate with a Cargo.toml and a Cargo.lock
(the cut's T:clippy-ctl form). --keep-going so one red crate does not hide the rest (a baseline needs the whole list)."""
import os, re, subprocess, sys
repo, sha, kind = sys.argv[1:4]
def git(*a): return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout
CL = "--all-targets --keep-going -- -D warnings"
_names = None
def crate_names():   # every package name in a Cargo.toml at the sha (L6 12 Dec, SKIP-ABSENT)
    global _names
    if _names is None: _names = set(re.findall(r'^name = "([^"]+)"', git("grep", "-h", "^name = ", sha, "--", "*Cargo.toml"), re.M))
    return _names
def have(path): return subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{sha}:{path}"], capture_output=True).returncode == 0
out = []
if kind == "backend":
    out.append(f"T:clippy-workspace|( cargo clippy --locked --workspace {CL} && echo CLIPPY-OK )")
    out.append(f'T:clippy-workspace-s3-azure|( cargo clippy --locked --all --features "s3,azure" {CL} && echo CLIPPY-OK )')
    nx = git("show", f"{sha}:scripts/buildtrain/rr/queue-X-gated-nx.sh")
    apif = re.search(r'^APIF="([^"]+)"', nx, re.M)
    apif = apif.group(1) if apif else None
    for line in git("show", f"{sha}:scripts/buildtrain/rr/gated-rows.tsv").splitlines():
        if not line.strip() or line.startswith("#"): continue
        crates, label, cmd = line.split("\t")[:3]
        m = re.search(r"--features (\S+)", cmd)
        if not m: sys.exit(f"NO-FEATURES {label}")
        feats = m.group(1)
        if "$APIF" in feats:
            if not apif: sys.exit("NO-APIF")
            feats = feats.replace("$APIF", apif)
        slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
        pre = ""
        if "embedded-frontend" in feats: pre = "mkdir -p ../frontend/build/web && cp -rn ../frontend/web/. ../frontend/build/web/ && "
        if "--manifest-path" in cmd:
            mp = re.search(r"--manifest-path (\S+)", cmd).group(1)
            if "gliner-onnx" in feats: pre = 'export ORT_LIB_LOCATION=$(bash ../scripts/fetch-pinned-onnxruntime.sh $(rustc -vV | sed -n "s/^host: //p") | tail -1) && '
            sel = f"--manifest-path {mp}"
        else:
            ps = re.findall(r"(?<!\S)-p (\S+)", cmd[cmd.index("cargo test"):])
            sel = " ".join(f"-p {p}" for p in ps)
        # L6 12 Dec: gated-rows.tsv is one table for main AND int, so a row can name a crate this sha does not have (sampleci-agent
        # is an int crate: at main 0a321f74 its clippy step failed "cannot specify features for packages outside of workspace",
        # a false red in l6clw). Skip such a row and say so on stderr; a crate that IS here is linted exactly as before.
        if "--manifest-path" in cmd:
            gone = [] if have(os.path.normpath(os.path.join("backend", mp))) else [mp]
        else:
            gone = [p for p in ps if p not in crate_names()]
        if gone:
            sys.stderr.write(f"SKIP-ABSENT T:clippy-gated-{slug}: {' '.join(gone)} not in {sha[:8]}\n"); continue
        out.append(f"T:clippy-gated-{slug}|( {pre}cargo clippy --locked {sel} --features {feats} {CL} && echo CLIPPY-OK )")
elif kind == "tools":
    files = set(p for p in git("ls-tree", "-r", "--name-only", sha, "tools/").splitlines() if p.count("/") == 2)
    # a crate = Cargo.toml AND Cargo.lock (tools/lakekeeper-fips is a lockfile with no Cargo.toml: its advisories run in the deny row)
    for d in sorted(set(p.split("/")[1] for p in files if p.endswith("/Cargo.lock") and p[:-len("Cargo.lock")] + "Cargo.toml" in files)):
        out.append(f"T:clippy-tools-{d}|( cargo clippy --locked --manifest-path ../tools/{d}/Cargo.toml {CL} && echo CLIPPY-OK )")
else: sys.exit("kind?")
print("\n".join(out))
