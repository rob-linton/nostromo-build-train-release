#!/usr/bin/env python3
"""ci-status-post.py <PR> [--post]: the build train's stand-in for main's 3 required CI contexts while GitHub CI is off
(Captain, Slack -ask 12 Dec 2026 06:17:07Z, option 1; observer terms 15:16 AEDT via the XO).

For one OPEN PR whose base is main, at its CURRENT head H:
  1. The signer must pass H with 0 reasons, read here (autosign-l9.py PR --json: head == H, verdict SIGN, no reasons).
  2. The PR's OWN file list is read complete (REST files API, paginated; count == changed_files, < 3000), else refuse.
  3. Per context, with ci.yml's own path filters (main ci.yml :163 Rust, :176 Dart):
       Detect Rust changes : success when 1 and 2 hold (the train read the full file list at H).
       Rustfmt            : Rust path matched -> a train row at H, ended, with a step [0, "T:rustfmt"] and no other rc for it;
                            no Rust path       -> success "not needed".
       Flutter analyze    : same with Dart paths and "T:flutter-analyze".
  4. Any context that cannot be proven -> nothing is posted for this PR (all three or none).
Lives in the build-train repo (train/bin/ci-status-post.py); run it from the installed checkout. Default is a DRY run (prints what it would post). --post writes the statuses and appends one JSON line per post to
~/train-v3/ci-status-posts.jsonl (sha, context, state, description, source row, log path, signer exit, UTC).
"""
import json, os, re, sqlite3, subprocess, sys, time

REPO = "ExampleOrg/sample_project"
SIGNER = "/var/tmp/lane-nine/autosign-l9.py"
STORE = os.path.expanduser("~/train-v3/state.db")
LOG = os.path.expanduser("~/train-v3/ci-status-posts.jsonl")
RUST_RE = re.compile(r'(\.rs$|(^|/)Cargo\.(toml|lock)$|^rust-toolchain|^backend/|^\.github/workflows/ci\.yml$|^scripts/check-test-lane-coverage\.py$)')
DART_RE = re.compile(r'(\.dart$|(^|/)pubspec\.(yaml|lock)$|^frontend/|^packages/|(^|/)analysis_options\.ya?ml$|^\.github/workflows/ci\.yml$)')


def gh(args, timeout=120):
    r = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:200]}")
    return r.stdout


def files_complete(pr):
    """-> list of the PR's own files, or raise when the list cannot be shown complete (ci.yml's fail-open becomes refuse)."""
    exp = int(gh(["api", f"repos/{REPO}/pulls/{pr}", "--jq", ".changed_files"]).strip())
    fl = [l for l in gh(["api", "--paginate", f"repos/{REPO}/pulls/{pr}/files?per_page=100", "--jq", ".[].filename"]).splitlines() if l]
    if exp == 0 or not fl or len(fl) < exp or len(fl) >= 3000:
        raise RuntimeError(f"file list incomplete: listed {len(fl)} of {exp}")
    return fl


def green_step(sha, label):
    """-> (tag, host) of an ended train row at this exact sha with a step [0, label] and no non-zero rc for that label, or None."""
    c = sqlite3.connect(f"file:{STORE}?mode=ro", uri=True)
    best = None
    for tag, host, steps, ended in c.execute("select tag, host, steps, ended_at from rows where sha=? and state='ended' order by ended_at", (sha,)):
        try:
            st = [s for s in json.loads(steps or "[]") if isinstance(s, list) and len(s) > 1 and s[1] == label]
        except ValueError:
            continue
        if st and all(s[0] == 0 for s in st):
            best = (tag, host)
    return best


def plan(pr):
    v = json.loads(gh(["pr", "view", str(pr), "-R", REPO, "--json", "state,baseRefName,headRefOid"]))
    if v["state"] != "OPEN" or v["baseRefName"] != "main":
        raise RuntimeError(f"#{pr} is {v['state']} on {v['baseRefName']}: only open main PRs")
    H = v["headRefOid"]
    sg = subprocess.run(["python3", SIGNER, str(pr), "--json"], capture_output=True, text=True, timeout=1800, cwd="/tmp")
    try:
        g = json.loads(sg.stdout)[str(pr)]
    except (ValueError, KeyError) as e:
        raise RuntimeError(f"signer dry read #{pr} unreadable ({type(e).__name__}): {sg.stderr.strip()[-200:]}")
    if g.get("head") != H or g.get("verdict") != "SIGN" or g.get("why"):
        raise RuntimeError(f"signer dry read #{pr}: head {str(g.get('head'))[:8]} verdict {g.get('verdict')} reasons {len(g.get('why') or [])} (need SIGN 0 at {H[:8]})")
    fl = files_complete(pr)
    rust, dart = any(RUST_RE.search(f) for f in fl), any(DART_RE.search(f) for f in fl)
    out = [("Detect Rust changes", f"train: full file list read at {H[:8]} ({len(fl)} files; rust={'yes' if rust else 'no'}, dart={'yes' if dart else 'no'}); signer SIGN 0", None)]
    for ctx, need, label in (("Rustfmt", rust, "T:rustfmt"), ("Flutter analyze", dart, "T:flutter-analyze")):
        if not need:
            out.append((ctx, f"train: not needed: no {'Rust' if ctx == 'Rustfmt' else 'Dart'} path in this PR's files (ci.yml filter)", None))
            continue
        g = green_step(H, label)
        if not g:
            raise RuntimeError(f"{ctx}: no green {label} train row at {H[:8]}")
        out.append((ctx, f"train {label} green: {g[0]} {g[1]}:~/review_lane/detached/{g[0]}.log", g))
    return H, out, 0


def main():
    a = sys.argv[1:]
    if not a or not a[0].isdigit():
        sys.exit(__doc__)
    pr, post = int(a[0]), "--post" in a
    try:
        H, out, sgx = plan(pr)
    except Exception as e:
        print(f"REFUSE #{pr}: {e}"); sys.exit(1)
    for ctx, desc, src in out:
        desc = desc[:140]
        if not post:
            print(f"DRY #{pr} {H[:10]} {ctx}: success '{desc}'"); continue
        gh(["api", "-X", "POST", f"repos/{REPO}/statuses/{H}", "-f", "state=success", "-f", f"context={ctx}", "-f", f"description={desc}"])
        with open(LOG, "a") as f:
            f.write(json.dumps({"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pr": pr, "sha": H, "context": ctx,
                                "state": "success", "description": desc, "row": src[0] if src else None,
                                "log": f"{src[1]}:~/review_lane/detached/{src[0]}.log" if src else None, "signer": "SIGN 0 (dry read)"}) + "\n")
        print(f"POSTED #{pr} {H[:10]} {ctx}")


if __name__ == "__main__":
    main()
