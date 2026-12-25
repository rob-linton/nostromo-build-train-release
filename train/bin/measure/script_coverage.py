#!/usr/bin/env python3
"""script_coverage.py [--hosts] [--json]: read-only. Is every script the build train runs in this repo and under
version control? (The Captain, 14 Dec 2026: "make sure all scripts are in the repo and under version control".)

Finds the scripts the train actually runs: those named by the user units (and their drop-ins), by the running processes
and by the crontab, on the fleet box and (with --hosts) on each host in train/bin/host-mirror.conf. Each is one of:
  RECORDED   copied by the recorder (train/bin/snapshot.py SOURCES) and in live/ with the same bytes
  LAG        in a recorded place, changed in the last 20 min: the next recorder pass (every 10 min) takes it
  DIFFERS    in a recorded place, but live/ holds other bytes and the file is older than 20 min
  MISSING    in no recorded place: not under version control here. The recorder's SOURCES or host-mirror.conf needs it
  ELSEWHERE  in another git repo (its own history), in this repo itself, or a generated or product file: the row scripts a
             launch writes (~/review_lane/detached/), the product's own scripts in a worktree, temp files, the observer
             repo's tools, a session's shell snapshot
  LANE       a lane's own scratch work under /var/tmp/l<N>-*, /tmp/l<N>-* (not a train script)
  STAGED     a change being tried in a staging area (bt-narrow-stage, l6-stage, l9-review): versioned in
             train/patches/<name>/ when it is proposed
Exit 0 when nothing is MISSING or DIFFERS, else 1. Prints one line per finding, then a count by kind."""
import glob, json, os, re, subprocess, sys, time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "train", "bin"))
import snapshot as S  # noqa: E402

CONF = os.path.join(REPO, "train", "bin", "host-mirror.conf")
MIRROR = os.environ.get("HOST_MIRROR", "/var/tmp/bt-host-mirror")
LAG_S = 1200
PATH_RE = re.compile(r"(?:/var/tmp|/tmp|/home/[a-z]+|/opt|/usr/local)/[^\s\"';|&)]*\.(?:sh|py)")
GENERATED = re.compile(r"/review_lane/detached/|^/tmp/l6[a-z]{2,3}\.(?:[0-9]+|\$\$)\.sh$|/gatearm/wt-[^/]*/|/REHEARSAL-[^/]+/(?:run/)?wt/|/tmp\.[A-Za-z0-9]{10}/|/remote-wt/|/tmp/tmp[^/]*/|/var/tmp/tmp\.[^/]*/|^/(?:var/)?tmp/[^/]+\.[A-Za-z0-9]{6}/|/\.claude/|"
                       r"^/tmp/[A-Za-z0-9_.-]+-[a-z0-9_]{8}/|^/tmp/l6pkgcmd\.[^/]*\.sh$|/tmp/claude-|/src/example-observer/|/src/build-train/|/shell-snapshots/|/remote-target[^/]*/|/target/(?:debug|release)/|^/tmp/tmp[^/]*\.(?:sh|py)$|^/tmp/l[0-9][a-z]{2}(?:[-.](?:[0-9]+|\$\$))?\.sh$|/prepush/wt/")
# staging areas: a staged change is versioned when it is proposed (train/patches/<name>/), not while it is tried
STAGED = re.compile(r"^/var/tmp/bt-narrow-stage/|^/var/tmp/l6-stage/|^/tmp/lane_six/[^/]*-stage/|^/var/tmp/l9-review/")
# a lane's own work folder: /var/tmp/l7-kit, /tmp/l10_x, /var/tmp/l7/ (14 Dec: lane 7's show-gates.sh)
LANE = re.compile(r"^/(?:var/)?tmp/l\d+(?:[-_/])")
# A remote lane's own clone of the product repo (25 Dec 2026): its scripts have the product repo's history; the train runs none of them there.
LANE_CLONE = re.compile(r"^/home/reviewer/src/remote-l\d+/")


def sha(p):
    try:
        return S.sha(p)
    except OSError:
        return None


def in_git_repo(p):
    d = os.path.dirname(p)
    while d and d != "/":
        if os.path.exists(os.path.join(d, ".git")):
            return True
        d = os.path.dirname(d)
    return False


def recorded_path(p, sources):
    """Pure. -> the path in live/ the recorder copies p to, or None when p is in no recorded place."""
    for e in sources:
        name, src, subs = e[0], e[1], e[2]
        if p.startswith(src.rstrip("/") + "/"):
            rel = p[len(src.rstrip("/")) + 1:]
            top = rel.split("/")[0]
            if "/" not in rel or (rel.count("/") == 1 and top in subs):
                only = e[3] if len(e) > 3 else None
                if S.wanted(os.path.basename(p), name, only):
                    return os.path.join(name, rel)
    return None


def classify(p, sources, now, live_root, local=True):
    """-> (kind, detail). local=False: a host path, judged by host-mirror.conf in remote_kind()."""
    if GENERATED.search(p):
        return "ELSEWHERE", "generated, product, temp or another repo's tool"
    if LANE.search(p):
        return "LANE", "a lane's scratch work"
    if STAGED.search(p):
        return "STAGED", "a staging area: versioned in train/patches/ when proposed"
    if local and in_git_repo(p):
        return "ELSEWHERE", "inside another git work tree"
    rp = recorded_path(p, sources)
    if not rp:
        return "MISSING", "in no place the recorder copies (snapshot.py SOURCES)"
    lp = os.path.join(live_root, rp)
    if not os.path.exists(lp):
        return ("LAG", "live/" + rp + " not written yet") if now - os.stat(p).st_mtime < LAG_S else ("MISSING", "live/" + rp + " absent")
    if sha(lp) == sha(p):
        return "RECORDED", "live/" + rp
    return ("LAG", "live/" + rp + " older") if now - os.stat(p).st_mtime < LAG_S else ("DIFFERS", "live/" + rp + " holds other bytes")


def conf_lines(conf=CONF):
    out = []
    for line in open(conf):
        f = line.split()
        if len(f) >= 5 and not line.startswith("#"):
            out.append(f[:5])
    return out


def remote_kind(host, p, lines):
    """Pure. A path that a process, unit or crontab names on a host -> (kind, detail)."""
    if GENERATED.search(p):
        return "ELSEWHERE", "generated, product, temp or another repo's tool"
    if LANE.search(p):
        return "LANE", "a lane's scratch work"
    if LANE_CLONE.search(p):
        return "ELSEWHERE", "a lane's own clone of the product repo"
    for h, _a, d, g, s in lines:
        rel = p[len(d.rstrip("/")) + 1:] if p.startswith(d.rstrip("/") + "/") else None
        if h == host and rel and rel.count("/") == g.count("/") and glob.fnmatch.fnmatch(rel, g):
            mp = os.path.join(MIRROR, h, s, rel.replace("/", "--"))
            return ("RECORDED", "live/host-%s/%s/%s" % (h, s, rel.replace("/", "--"))) if os.path.exists(mp) else \
                ("LAG", "named in host-mirror.conf, not mirrored yet")
    return "MISSING", "in no host-mirror.conf line"


# 24 Dec 2026: a process that only handles files names scripts it does not run. `rm -r /var/tmp/<old folder>/...` during a disk
# clean-up read as 1,700 and then 627 unrecorded train scripts. Such a command line is left out, here and on the hosts.
NOT_RUNNING = r"^([^ ]*/)?(sudo |nice (-n ?-?[0-9]+ )?|ionice (-c ?[0-9] )?)*([^ ]*/)?(rm|du|find|tar|cp|mv|ls|stat|chmod|chown|grep|rsync|scp|gzip|sha256sum|cat|tail|head) "
SCAN = r'''{ grep -h -o -E '(/var/tmp|/tmp|/home/[a-z]+|/opt|/usr/local)/[^ "'"'"']*\.(sh|py)' ~/.config/systemd/user/*.service ~/.config/systemd/user/*.d/*.conf /etc/systemd/system/*.service 2>/dev/null; ps -eo args | grep -vE '__NR__'; crontab -l 2>/dev/null; } | grep -o -E '(/var/tmp|/tmp|/home/[a-z]+|/opt|/usr/local)/[^ ;|&)]*\.(sh|py)' | sort -u'''.replace("__NR__", NOT_RUNNING)


def running(ps_text):
    """Pure. ps's lines without the commands that only handle files."""
    return "\n".join(l for l in ps_text.splitlines() if not re.search(NOT_RUNNING, l)) + "\n"


def named_local():
    units = glob.glob(os.path.expanduser("~/.config/systemd/user/*.service")) + glob.glob(os.path.expanduser("~/.config/systemd/user/*.d/*.conf"))
    text = ""
    for u in units:
        try:
            text += open(u, errors="replace").read().replace("%h", os.path.expanduser("~")) + "\n"
        except OSError:
            pass
    text += running(subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout)
    text += subprocess.run("crontab -l 2>/dev/null", shell=True, capture_output=True, text=True).stdout
    return sorted({p for p in PATH_RE.findall(text) if os.path.isfile(p)})


def named_remote(host, acc):
    if acc.startswith("rcmd:"):
        r = subprocess.run(["timeout", "90", "bash", "/var/tmp/example-lane/rr/rcmd-l6.sh", "cover-" + acc[5:]],
                           env=dict(os.environ, L6CMD=SCAN), capture_output=True, text=True)
    else:
        r = subprocess.run(["timeout", "90", "ssh", "-n", "-i", os.path.expanduser("~/.review-disabled/identity-unavailable"), "-o", "IdentitiesOnly=yes",
                            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=15", acc[4:], SCAN],
                           capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return sorted(set(r.stdout.split()))


def main():
    now = time.time(); live_root = os.path.join(REPO, "live"); res = []
    for p in named_local():
        k, d = classify(p, S.SOURCES, now, live_root)
        res.append(("fleet-box", p, k, d))
    if "--hosts" in sys.argv:
        lines = conf_lines()
        st = os.path.join(MIRROR, ".stamp")
        age = (now - os.stat(st).st_mtime) / 3600 if os.path.exists(st) else None
        if age is None or age > 2:
            res.append(("mirror", MIRROR, "MISSING", "no host mirror in the last 2 h (host-mirror.sh, run by drift.sh)"))
        for host in sorted({l[0] for l in lines}):
            acc = next(l[1] for l in lines if l[0] == host)
            ps = named_remote(host, acc)
            if ps is None:
                res.append((host, "-", "MISSING", "could not read the host"))
                continue
            for p in ps:
                k, d = remote_kind(host, p, lines)
                res.append((host, p, k, d))
    if "--json" in sys.argv:
        print(json.dumps([dict(zip(("host", "path", "kind", "detail"), r)) for r in res]))
    else:
        order = {"MISSING": 0, "DIFFERS": 1, "LAG": 2, "RECORDED": 3, "STAGED": 4, "LANE": 5, "ELSEWHERE": 6}
        for r in sorted(res, key=lambda r: (order[r[2]], r[0], r[1])):
            if r[2] in ("MISSING", "DIFFERS", "LAG"):
                print("%-9s %-10s %s (%s)" % (r[2], r[0], r[1], r[3]))
        cnt = {}
        for r in res:
            cnt[r[2]] = cnt.get(r[2], 0) + 1
        print("SCRIPT-COVERAGE " + " ".join("%s=%d" % (k, cnt.get(k, 0)) for k in order))
    return 1 if any(r[2] in ("MISSING", "DIFFERS") for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
