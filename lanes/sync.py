#!/usr/bin/env python3
"""lanes/sync.py: the build-train repo as the source of the merge path (docs/SOURCE-CONTROL.md, part C2 and C3).

  sync.py status [--json]          read-only: each manifest file, repo copy against live file
  sync.py import <repo_path>       copy the LIVE file into the repo copy (a lane adopting a file, or taking an in-place
                                   edit into the repo). Writes only inside this checkout; commit it afterwards
  sync.py install <repo_path> [--apply] [--adopt-live-edit] [--unpushed-ok]
                                   put the committed repo copy at the live path. Dry unless --apply. Refuses when the repo
                                   copy has uncommitted changes or its commit is on no remote branch (observer 13 Dec:
                                   the repo must stay the record; --unpushed-ok overrides and is logged UNPUSHED), when
                                   the live file differs from the last install record
                                   (an edit made in place: take it into the repo with `import` first, or pass
                                   --adopt-live-edit to overwrite it knowingly), or when a shell or Python syntax check fails.
                                   On --apply: a .bak-lanes-<UTC> beside the live file, an atomic replace keeping the live
                                   file's mode, a sha256 read-back, a line in the owner's change log and in the install record.

Status words: SAME (live equals repo); DRIFT (live differs: an in-place edit not in the repo, or a repo change not yet
installed; the install record tells which); NO-LIVE (the live file is absent); NO-REPO (not yet imported).
It never stops anything: a DRIFT is a line on the page, and merges go on (the operator's order of 9 Dec 2026).
LANES_STATE (default ~/train-v3/lanes-installed.tsv) is the install record: utc, repo_path, sha256, commit, who."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.environ.get("LANES_DIR", os.path.dirname(os.path.abspath(__file__)))   # LANES_DIR: tests only
REPO = HERE
MANIFEST = os.environ.get("LANES_MANIFEST", os.path.join(HERE, "manifest.tsv"))
STATE = os.environ.get("LANES_STATE", os.path.expanduser("~/train-v3/lanes-installed.tsv"))


def utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def manifest():
    rows = []
    for ln in open(MANIFEST):
        if not ln.strip() or ln.startswith("#"):
            continue
        f = ln.rstrip("\n").split("\t")
        if len(f) != 4:
            raise SystemExit(f"manifest line has {len(f)} fields, not 4: {ln!r}")
        rows.append(dict(repo=f[0], live=f[1], owner=f[2], log=f[3]))
    return rows


def last_installed():
    d = {}
    if os.path.exists(STATE):
        for ln in open(STATE):
            f = ln.rstrip("\n").split("\t")
            if len(f) >= 3:
                d[f[1]] = f[2]
    return d


def status_rows():
    inst = last_installed(); out = []
    for m in manifest():
        rp = os.path.join(HERE, m["repo"]); rs, ls = sha(rp), sha(m["live"])
        if rs is None:
            st, why = "NO-REPO", "not imported yet"
        elif ls is None:
            st, why = "NO-LIVE", "the live file is absent"
        elif rs == ls:
            st, why = "SAME", ""
        elif inst.get(m["repo"]) == ls:
            st, why = "DRIFT", "repo changed since the last install: not installed yet"
        elif inst.get(m["repo"]):
            st, why = "DRIFT", "live edited in place since the last install"
        else:
            st, why = "DRIFT", "live differs from the repo (no install record yet)"
        out.append(dict(m, status=st, why=why, repo_sha=(rs or "")[:16], live_sha=(ls or "")[:16]))
    return out


def git(*a):
    return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True)


def syntax_ok(path):
    if path.endswith(".sh"):
        r = subprocess.run(["bash", "-n", path], capture_output=True, text=True)
    elif path.endswith(".py"):
        r = subprocess.run([sys.executable, "-c", "import ast,sys; ast.parse(open(sys.argv[1]).read())", path],
                           capture_output=True, text=True)
    else:
        return True, ""
    return r.returncode == 0, (r.stderr or "").strip()[:300]


def find(repo_path):
    for m in manifest():
        if m["repo"] == repo_path:
            return m
    raise SystemExit(f"{repo_path}: not in {MANIFEST}")


def cmd_import(repo_path):
    m = find(repo_path); rp = os.path.join(HERE, m["repo"])
    if sha(m["live"]) is None:
        raise SystemExit(f"REFUSE: {m['live']} is absent")
    os.makedirs(os.path.dirname(rp), exist_ok=True)
    shutil.copyfile(m["live"], rp)
    print(f"IMPORTED {m['live']} -> lanes/{m['repo']} sha256 {sha(rp)[:16]}: commit it, with the reason")


def cmd_install(repo_path, apply, adopt, unpushed_ok=False):
    m = find(repo_path); rp = os.path.join(HERE, m["repo"]); live = m["live"]
    rs = sha(rp)
    if rs is None:
        raise SystemExit(f"REFUSE: lanes/{m['repo']} does not exist (import it first)")
    if git("status", "--porcelain", "--", rp).stdout.strip():
        raise SystemExit(f"REFUSE: lanes/{m['repo']} has uncommitted changes: commit (and have it read) first")
    commit = git("log", "-1", "--format=%h", "--", rp).stdout.strip() or "?"
    full = git("log", "-1", "--format=%H", "--", rp).stdout.strip()
    pushed = bool(full) and bool(git("branch", "-r", "--contains", full).stdout.strip())
    if not pushed and not unpushed_ok:
        raise SystemExit(f"REFUSE: lanes/{m['repo']} at {commit} is not on any remote branch: push it first (the repo is the "
                         f"record), or pass --unpushed-ok, which is logged as UNPUSHED")
    ok, err = syntax_ok(rp)
    if not ok:
        raise SystemExit(f"REFUSE: syntax check failed on lanes/{m['repo']}: {err}")
    ls = sha(live); rec = last_installed().get(m["repo"])
    if ls == rs:
        print(f"SAME {live} already equals lanes/{m['repo']} ({rs[:16]}); nothing to do"); return 0
    if ls is not None and rec is not None and ls != rec and not adopt:
        raise SystemExit(f"REFUSE: {live} ({ls[:16]}) was edited in place since the last install ({rec[:16]}). "
                         f"Take the edit into the repo with `sync.py import {m['repo']}`, or pass --adopt-live-edit")
    if ls is not None and rec is None and not adopt:
        raise SystemExit(f"REFUSE: {live} ({ls[:16]}) has no install record and differs from the repo ({rs[:16]}): "
                         f"import it first so its current state is in the repo, or pass --adopt-live-edit")
    plan = f"{live}: {(ls or 'absent')[:16]} -> {rs[:16]} (lanes/{m['repo']} at {commit})"
    if not apply:
        print(f"DRY would install {plan}; pass --apply"); return 0
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()); bak = None
    if ls is not None:
        bak = f"{live}.bak-lanes-{ts}"; shutil.copy2(live, bak)
    mode = os.stat(live).st_mode & 0o7777 if ls is not None else 0o755
    tmp = f"{live}.lanes-tmp-{os.getpid()}"
    shutil.copyfile(rp, tmp); os.chmod(tmp, mode); os.replace(tmp, live)
    back = sha(live)
    if back != rs:
        raise SystemExit(f"READ-BACK FAILED: {live} is {back} not {rs}; restore from {bak}")
    who = os.environ.get("LANES_WHO", "unknown") + ("" if pushed else "; UNPUSHED commit, --unpushed-ok")
    line = (f"{utc()} lanes/sync.py install ({who}): {live} {(ls or 'absent')[:16]} -> {rs[:16]} from build-train "
            f"lanes/{m['repo']} {commit}; bak {bak or 'none'}; undo: cp -p {bak} {live}" if bak else
            f"{utc()} lanes/sync.py install ({who}): {live} new, {rs[:16]} from build-train lanes/{m['repo']} {commit}")
    with open(m["log"], "a") as f:
        f.write(line + "\n")
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "a") as f:
        f.write(f"{utc()}\t{m['repo']}\t{rs}\t{commit}\t{who}\n")
    print(f"INSTALLED {plan}; read-back {back[:16]}; bak {bak}; logged in {m['log']}")
    return 0


def main(a):
    if not a or a[0] == "status":
        rows = status_rows()
        if "--json" in a:
            print(json.dumps(rows)); return 0
        for r in rows:
            print(f"{r['status']:8s} {r['owner']} lanes/{r['repo']:32s} repo {r['repo_sha'] or '-':16s} live {r['live_sha'] or '-':16s} {r['why']}")
        n = {}
        for r in rows:
            n[r["status"]] = n.get(r["status"], 0) + 1
        print("totals: " + ", ".join(f"{k} {v}" for k, v in sorted(n.items())))
        return 0
    if a[0] == "import" and len(a) == 2:
        cmd_import(a[1]); return 0
    if a[0] == "install" and len(a) >= 2:
        return cmd_install(a[1], "--apply" in a, "--adopt-live-edit" in a, "--unpushed-ok" in a)
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
