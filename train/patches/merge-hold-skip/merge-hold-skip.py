#!/usr/bin/env python3
# L6 13 Dec (XO ~21:3xZ, install-first, observer reviews): the main merge loop stops re-polling a PR held by a hold label.
# merge-hold-skip.py round        once per loop round: ONE gh pr list (labels of every open PR) + ONE graphql read of the
#                                 release PRs named on the held PRs' rr/HOLD-<PR>.txt "Release event" lines; writes the snapshot
#                                 (PR <tab> fingerprint) of the PRs that carry a hold label. Any gh failure = empty snapshot.
# merge-hold-skip.py check <PR>   SKIP when the PR is held now AND its fingerprint equals the one recorded at its last hold
#                                 refusal; RUN otherwise (label gone or changed, hold file changed, a release PR's state changed).
# merge-hold-skip.py record <PR>  after a "hold label" refusal: remember the PR's current fingerprint.
# In plain English: a held PR is looked at once; it is looked at again only when its hold label, its hold file or the state
# of the PR it waits for changes. If anything cannot be read, nothing is skipped (the old behaviour).
import hashlib, json, os, re, subprocess, sys, time
RR = os.environ.get("MHS_RR", os.path.dirname(os.path.abspath(__file__)))   # the directory it is installed in (rr/)
SNAP = os.environ.get("MHS_SNAP", RR + "/merge-hold-snapshot.tsv")
CACHE = os.environ.get("MHS_CACHE", RR + "/merge-hold-skip.tsv")
REPO = os.environ.get("MHS_REPO", "ExampleOrg/sample_project")
GH_TIMEOUT = int(os.environ.get("MHS_GH_TIMEOUT", "60"))
MAX_AGE = int(os.environ.get("MHS_MAX_AGE", "180"))   # observer 14 Dec 08:33 AEDT: a snapshot older than ~two rounds skips nothing

def gh(*a):
    return subprocess.run(["gh", *a], capture_output=True, text=True, timeout=GH_TIMEOUT, stdin=subprocess.DEVNULL)

def load(path):
    d = {}
    try:
        for ln in open(path):
            f = ln.rstrip("\n").split("\t")
            if len(f) >= 2 and f[0].isdigit():
                d[f[0]] = f[1]
    except OSError:
        pass
    return d

def write(path, rows):
    tmp = path + ".n"
    with open(tmp, "w") as fh:
        for r in rows:
            fh.write("\t".join(r) + "\n")
    os.replace(tmp, path)

def release_prs(pr):
    try:
        txt = open(os.path.join(RR, "HOLD-%s.txt" % pr), "rb").read()
    except OSError:
        return "nofile", []
    nums = []
    for ln in txt.decode("utf-8", "replace").splitlines():
        if "release event" in ln.lower():
            for n in re.findall(r"#(\d{4,6})", ln):
                if n != pr and n not in nums:      # dedupe within a line too (#86379 listed 14993 twice)
                    nums.append(n)
    return hashlib.sha256(txt).hexdigest()[:16], nums

def round_():
    # observer 14 Dec 08:33 AEDT (fail open): the empty snapshot is written FIRST, so a round that dies part-way (a gh
    # timeout, an unparsable hold file, any exception) leaves nothing to skip rather than the previous round's snapshot.
    write(SNAP, [])
    try:
        round_body()
    except Exception as e:
        write(SNAP, []); print("ROUND-NOSNAP %s: nothing is skipped this round" % type(e).__name__)

def round_body():
    r = gh("pr", "list", "--repo", REPO, "--state", "open", "--limit", "500", "--json", "number,labels")
    held = {}
    if r.returncode == 0:
        try:
            for p in json.loads(r.stdout or "[]"):
                L = sorted(l["name"] for l in p.get("labels") or [] if "hold" in l["name"].lower())
                if L:
                    held[str(p["number"])] = L
        except (ValueError, KeyError, TypeError):
            held = None
    else:
        held = None
    if held is None:
        write(SNAP, []); print("ROUND-NOSNAP gh pr list failed: nothing is skipped this round"); return
    info = {p: release_prs(p) for p in held}
    rel = sorted({n for _, ns in info.values() for n in ns}, key=int)
    state = {}
    if rel:
        owner, name = REPO.split("/", 1)
        q = "query{repository(owner:%s,name:%s){%s}}" % (json.dumps(owner), json.dumps(name),
            " ".join("p%s:pullRequest(number:%s){state}" % (n, n) for n in rel))
        g = gh("api", "graphql", "-f", "query=" + q)
        try:
            repo = json.loads(g.stdout)["data"]["repository"] if g.returncode == 0 else None
            state = {n: (repo.get("p" + n) or {}).get("state", "NONE") for n in rel} if repo else None
        except (ValueError, KeyError, TypeError, AttributeError):
            state = None
        if state is None:
            write(SNAP, []); print("ROUND-NOSNAP release-PR read failed: nothing is skipped this round"); return
    rows = []
    for p, L in sorted(held.items(), key=lambda x: int(x[0])):
        fsha, ns = info[p]
        rows.append((p, "labels=%s;file=%s;release=%s" % (",".join(L), fsha, ",".join("%s:%s" % (n, state[n]) for n in ns) or "none")))
    write(SNAP, rows); print("ROUND held=%d release=%d" % (len(rows), len(rel)))

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "round":
        return round_()
    pr = sys.argv[2] if len(sys.argv) > 2 else ""
    snap = load(SNAP)
    if cmd == "check":
        try:
            fresh = time.time() - os.path.getmtime(SNAP) <= MAX_AGE
        except OSError:
            fresh = False
        if not fresh:
            print("RUN"); return
        print("SKIP" if pr in snap and load(CACHE).get(pr) == snap[pr] else "RUN"); return
    if cmd == "record":
        if pr not in snap:
            return
        rows = []
        try:
            for ln in open(CACHE):
                f = ln.rstrip("\n").split("\t")
                if len(f) >= 2 and f[0] != pr and f[0] in snap:
                    rows.append((f[0], f[1], f[2] if len(f) > 2 else ""))
        except OSError:
            pass
        rows.append((pr, snap[pr], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        write(CACHE, rows); return
    print("usage: merge-hold-skip.py round | check <PR> | record <PR>", file=sys.stderr); sys.exit(2)

main()
