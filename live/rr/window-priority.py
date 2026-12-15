#!/usr/bin/env python3
# window-priority.py: L6 15 Dec (Captain 15 Dec, relayed by the observer: "give the chat branch priority to merge once a day").
# Priority, NOT a pause of main. While rr/WINDOW-PRIORITY is live (present, readable, before its expiry), the main merge loop
# (automerge-loop2.sh) asks this helper before it merges any other change P:
#   round                once per loop round: lapse the file at expiry (or when the window is already in main), read the
#                        main tip and make sure the window head is local; writes rr/window-priority-state. One STATUS line.
#   order <queue>        prints the queue with the window PR's line(s) first while the file is live (the window is taken
#                        first in the pass); otherwise the queue unchanged. Any error: the queue unchanged.
#   check <PR> <head40>  prints "WAIT <log line>" the first time P at this head would leave the window head conflicting
#                        (main+P, then +window, by git merge-tree), "WAIT" on later passes, otherwise "GO <why>".
#                        Never WAIT for: the window PR itself, a PR with a live red-fix line in rr/crit-prs.txt
#                        ("<PR> crit=redfix until=<epoch> ..."), a P that conflicts with main by itself (its own sim refuses
#                        it). When the window already conflicts with main alone, P waits only if it adds a conflicted
#                        file beyond that set (else main would be paused, which the Captain did not order).
#   merged <PR> <head40> after an AUTOMERGED: when PR is the window, the file lapses ("window merged").
# Fail open: anything this helper cannot read (the file, the main tip, a commit, a merge-tree error, a crash, a timeout in
# the loop) makes nothing wait; that is logged once per cause. Only an output starting with the exact word WAIT holds P.
# Lapse = rename to WINDOW-PRIORITY.lapsed-<stamp> (kept for the record) + one line in automerge.log. An expired file that
# is still present is the watchdog's WINDOW-PRIORITY-STALE page (train/bin/watchdog.py rule_window_priority).
# In plain English: once a day the chat branch gets a window of up to 3 hours (until it merges); during it, a change that would make the chat
# branch's merge conflict waits, everything else merges as usual, and red fixes never wait.
# Forward (observer 15 Dec): each wait also appends ONE line per (PR, head) to rr/window-priority-forward.log,
#   "<utc> WINDOW-WAIT pr=<P> head=<h8> window=<W> files=<a,b> :: it will need a restack after the window lands";
#   the file itself is the record (a line for that pr= head= already there = not written again; a new head writes anew).
# Test hooks (fixture only): WP_RR, WP_FILE, WP_LOG, WP_SEEN, WP_STATE, WP_CRIT, WP_FWD, WP_REPO, WP_NOW.
import hashlib, json, os, re, subprocess, sys, time

RR = os.environ.get("WP_RR", os.path.dirname(os.path.abspath(__file__)))
FILE = os.environ.get("WP_FILE", RR + "/WINDOW-PRIORITY")
LOG = os.environ.get("WP_LOG", RR + "/automerge.log")
SEEN = os.environ.get("WP_SEEN", RR + "/window-priority-seen.tsv")
STATE = os.environ.get("WP_STATE", RR + "/window-priority-state")
CRIT = os.environ.get("WP_CRIT", RR + "/crit-prs.txt")
FWD = os.environ.get("WP_FWD", RR + "/window-priority-forward.log")   # observer 15 Dec: its watcher tails this to tell the lane
REPO = os.environ.get("WP_REPO", "/home/reviewer/src/sample_project6")
TTL_MAX = 10800           # the Captain ~19:22 AEDT 15 Dec "Until it merges, max 3 h": expiry at most 180 min after written-at (a re-pin keeps both)
STATE_MAX_AGE = 1800      # a round state older than this (round died, loop stuck) = could not look = nothing waits
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def now():
    return int(os.environ.get("WP_NOW") or time.time())


def stamp(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now() if t is None else t))


def log(msg):
    line = "%s %s" % (stamp(), msg)
    try:
        with open(LOG, "a") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    return msg


def once(key, msg):
    """Log msg only the first time key is seen (rr/window-priority-seen.tsv). -> msg when logged now, else ''."""
    try:
        with open(SEEN) as fh:
            if any(ln.rstrip("\n").rsplit("\t", 1)[0] == key for ln in fh):
                return ""
    except OSError:
        pass
    try:
        with open(SEEN, "a") as fh:
            fh.write("%s\t%d\n" % (key, now()))
    except OSError:
        pass
    return log(msg)


def git(*a, timeout=60):
    return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def have(sha):
    return git("cat-file", "-e", sha + "^{commit}").returncode == 0


def ensure(sha, ref, pr):
    """Make the commit local: fetch pull/<pr>/head into a private ref only when it is missing. -> bool"""
    if have(sha):
        return True
    for _ in range(2):
        git("fetch", "-q", "--no-write-fetch-head", "origin", "+refs/pull/%s/head:%s" % (pr, ref), timeout=120)
        if have(sha):
            return True
    return False


def read_window():
    """-> (None, None) absent; (None, why) present but unreadable/invalid; (dict, None) valid."""
    try:
        raw = open(FILE, "rb").read()
    except FileNotFoundError:
        return None, None
    except OSError as e:
        return None, "unreadable (%s)" % type(e).__name__
    kv = {}
    for ln in raw.decode("utf-8", "replace").splitlines():
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            kv[k.strip()] = v.strip()
    try:
        w = {"pr": kv["pr"], "head": kv["head"], "written": int(kv["written_at_epoch"]), "expires": int(kv["expires_at_epoch"]),
             "hash": hashlib.sha256(raw).hexdigest()[:12]}
    except (KeyError, ValueError) as e:
        return None, "invalid (missing or bad field %s; sha %s)" % (e, hashlib.sha256(raw).hexdigest()[:12])
    if not re.fullmatch(r"\d{4,6}", w["pr"]) or not HEX40.match(w["head"]):
        return None, "invalid (pr or head malformed; sha %s)" % w["hash"]
    if not 0 < w["expires"] - w["written"] <= TTL_MAX:
        return None, "invalid (expiry not within %d min of written-at; sha %%s)" % (TTL_MAX // 60) % w["hash"]
    return w, None


def desc(w):
    return "window #%s %s (written %s, expiry %s)" % (w["pr"], w["head"][:8], stamp(w["written"]), stamp(w["expires"]))


def lapse(w, why):
    dst = "%s.lapsed-%s" % (FILE, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now())))
    try:
        os.rename(FILE, dst)
    except OSError as e:
        once("lapse-fail\t%s" % w["hash"], "WINDOW-PRIORITY: could not lapse %s (%s: %s); nothing waits behind it (fail open)"
             % (desc(w), why, type(e).__name__))
        return
    log("WINDOW-PRIORITY: lapsed (%s): %s" % (why, desc(w)))


def live():
    """-> the live window dict or None (absent, unreadable, expired; expired is lapsed here)."""
    w, why = read_window()
    if why:
        once("failopen-file\t%s" % why, "WINDOW-PRIORITY: file %s %s: nothing waits (fail open)" % (FILE, why))
        return None
    if w is None:
        return None
    if now() >= w["expires"]:
        lapse(w, "expiry")
        return None
    return w


def write_state(d):
    tmp = STATE + ".n"
    with open(tmp, "w") as fh:
        json.dump(d, fh)
    os.replace(tmp, STATE)


def read_state():
    try:
        d = json.load(open(STATE))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def conflicts(out):
    """merge-tree --write-tree --name-only stdout on rc 1: line 1 the tree, then conflicted paths up to a blank line."""
    names = []
    for ln in out.splitlines()[1:]:
        if not ln.strip():
            break
        if ln not in names:
            names.append(ln)
    return names


def cmd_round():
    try:
        os.unlink(STATE)
    except OSError:
        pass
    w = live()
    if w is None:
        print("WINDOW-PRIORITY none live")
        return
    r = git("ls-remote", "origin", "refs/heads/main")
    tip = r.stdout.split("\t", 1)[0] if r.returncode == 0 else ""
    if not HEX40.match(tip):
        print(once("failopen-tip\t%s\t%d" % (w["hash"], now() // 600), "WINDOW-PRIORITY: main tip not read (ls-remote rc %d): nothing waits this round (fail open)" % r.returncode))
        return
    if not have(tip):
        git("fetch", "-q", "--no-write-fetch-head", "origin", "+refs/heads/main:refs/l6/wp-main", timeout=120)
    if not have(tip) or not ensure(w["head"], "refs/l6/wp-win", w["pr"]):
        print(once("failopen-obj\t%s\t%s" % (w["hash"], tip), "WINDOW-PRIORITY: main %s or %s not local after fetch: nothing waits this round (fail open)" % (tip[:8], desc(w))))
        return
    m = git("merge-tree", "--write-tree", "--name-only", tip, w["head"])
    mt = git("rev-parse", tip + "^{tree}").stdout.strip()
    if m.returncode == 0 and m.stdout.split("\n", 1)[0].strip() == mt:
        lapse(w, "window already in main %s (merge result = main tree)" % tip[:8])
        print("WINDOW-PRIORITY lapsed: window already in main")
        return
    if m.returncode not in (0, 1):
        print(once("failopen-base\t%s\t%s" % (w["hash"], tip), "WINDOW-PRIORITY: merge-tree main+window rc %d: nothing waits this round (fail open)" % m.returncode))
        return
    base = conflicts(m.stdout) if m.returncode == 1 else []
    if base:
        once("base-conflict\t%s\t%s" % (w["hash"], tip), "WINDOW-PRIORITY: %s already conflicts with main %s alone (%s): a change waits only if it adds a conflicted file; the window owner restacks"
             % (desc(w), tip[:8], ", ".join(base[:8])))
    write_state({"t": now(), "hash": w["hash"], "main": tip, "base_conflicts": base})
    print("WINDOW-PRIORITY live: %s main %s base conflicts %d" % (desc(w), tip[:8], len(base)))


def cmd_order(q):
    raw = open(q).read()   # unreadable queue: rc != 0 and the loop falls back to cat
    try:
        w = live()
        if w is None:
            sys.stdout.write(raw)
            return
        lines = raw.splitlines(True)
        first = [ln for ln in lines if ln.split()[:1] == [w["pr"]]]
        rest = [ln for ln in lines if ln.split()[:1] != [w["pr"]]]
        out = "".join(first + rest)
        if first and lines[0].split()[:1] != [w["pr"]]:
            once("first\t%s\t%s" % (w["hash"], first[0].split()[1] if len(first[0].split()) > 1 else ""),
                 "WINDOW-PRIORITY: window #%s is queued: taken first in the pass" % w["pr"])
        sys.stdout.write(out if out.endswith("\n") or not out else out + "\n")
    except Exception:   # noqa: BLE001  fail open: the queue as it is
        sys.stdout.write(raw)


def crit_live(p):
    try:
        for ln in open(CRIT):
            f = ln.split()
            if len(f) >= 3 and f[0] == p and "crit=redfix" in f:
                for x in f:
                    if x.startswith("until=") and x[6:].isdigit() and int(x[6:]) > now():
                        return int(x[6:])
    except OSError:
        pass
    return 0


def cmd_check(p, h):
    w = live()
    if w is None:
        return "GO no live window"
    if p == w["pr"]:
        return "GO window PR"
    cu = crit_live(p)
    if cu:
        once("crit\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: #%s %s has a live red-fix line in crit-prs.txt (until %s): never waits behind window #%s"
             % (p, h[:8], stamp(cu), w["pr"]))
        return "GO crit red-fix"
    st = read_state()
    if not st or st.get("hash") != w["hash"] or not HEX40.match(str(st.get("main", ""))) or not isinstance(st.get("base_conflicts"), list) \
            or now() - int(st.get("t", 0)) > STATE_MAX_AGE:
        once("failopen-state\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: no fresh round state for %s: #%s not checked (fail open)" % (desc(w), p))
        return "GO no round state"
    tip = st["main"]
    if not HEX40.match(h) or not ensure(h, "refs/l6/wp-pr%s" % p, p):
        once("failopen-p\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: #%s %s not local after fetch: not checked against window #%s (fail open)" % (p, h[:8], w["pr"]))
        return "GO P head not readable"
    a = git("merge-tree", "--write-tree", tip, h)
    if a.returncode == 1:
        return "GO P conflicts with main by itself (its own sim refuses it)"
    if a.returncode != 0:
        once("failopen-mt1\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: merge-tree main+#%s rc %d: not checked (fail open)" % (p, a.returncode))
        return "GO merge-tree error"
    c = git("commit-tree", a.stdout.split("\n", 1)[0].strip(), "-p", tip, "-p", h, "-m", "window-priority sim main+#%s" % p)
    if c.returncode != 0 or not HEX40.match(c.stdout.strip()):
        once("failopen-ct\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: commit-tree for main+#%s failed: not checked (fail open)" % p)
        return "GO commit-tree error"
    b = git("merge-tree", "--write-tree", "--name-only", c.stdout.strip(), w["head"])
    if b.returncode == 0:
        return "GO window stays clean after #%s" % p
    if b.returncode != 1:
        once("failopen-mt2\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: merge-tree (main+#%s)+window rc %d: not checked (fail open)" % (p, b.returncode))
        return "GO merge-tree error"
    files = [x for x in conflicts(b.stdout) if x not in st["base_conflicts"]]
    if not files:
        return "GO #%s adds no conflict beyond the window's own with main" % p
    msg = once("wait\t%s\t%s\t%s" % (w["hash"], p, h), "WINDOW-PRIORITY: #%s waits behind window #%s (would conflict: %s)"
               % (p, w["pr"], ", ".join(files[:8]) + (" +%d more" % (len(files) - 8) if len(files) > 8 else "")))
    forward(p, h, w, files)
    return ("WAIT " + msg) if msg else "WAIT"


def forward(p, h, w, files):
    """One WINDOW-WAIT line per (PR, head) in the forward file. Never raises."""
    tag = " WINDOW-WAIT pr=%s head=%s " % (p, h[:8])
    try:
        with open(FWD) as fh:
            if any(tag in ln for ln in fh):
                return
    except OSError:
        pass
    try:
        with open(FWD, "a") as fh:
            fh.write("%s WINDOW-WAIT pr=%s head=%s window=%s files=%s :: it will need a restack after the window lands\n"
                     % (stamp(), p, h[:8], w["pr"], ",".join(x.replace(" ", "_") for x in files[:20]) + (",+%d-more" % (len(files) - 20) if len(files) > 20 else "")))
    except OSError:
        pass


def cmd_merged(p, h):
    w, _ = read_window()
    if w and p == w["pr"]:
        lapse(w, "window merged: #%s %s AUTOMERGED%s" % (p, h[:8], "" if h == w["head"] else " (declared head %s)" % w["head"][:8]))


def main(a):
    if a[:1] == ["round"]:
        cmd_round()
    elif a[:1] == ["order"] and len(a) == 2:
        cmd_order(a[1])
    elif a[:1] == ["check"] and len(a) == 3:
        try:
            print(cmd_check(a[1], a[2]))
        except Exception as e:   # noqa: BLE001  fail open
            once("failopen-crash\t%s\t%s\t%s" % (a[1], a[2], type(e).__name__), "WINDOW-PRIORITY: check #%s crashed (%s): not checked (fail open)" % (a[1], type(e).__name__))
            print("GO crash %s" % type(e).__name__)
    elif a[:1] == ["merged"] and len(a) == 3:
        cmd_merged(a[1], a[2])
    else:
        print(__doc__ or "usage: window-priority.py round | order <queue> | check <PR> <head40> | merged <PR> <head40>", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
