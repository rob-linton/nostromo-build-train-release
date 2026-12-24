#!/usr/bin/env python3
"""slot-mover.py (L6 2 Dec, XO 03:52 / Captain): no row waits more than ~5 min behind a busy slot while a slot of its
kind is empty. Every 2 min it reads rr/launch/<tag>.json (written by detached-rr.py at launch, from slotdefault.sh), and
for each row still QUEUED (its detached log has no REMOTE-RUN START and no DETACHED-END) for over 5 min it asks
slotpick.sh for a slot of the same kind (SLOTPICK_HEAVY = the row's heavy flag, so heavy rows only go to heavy slots).
It moves the row only when that slot is EMPTY (0 holders and waiters) and differs from the row's own slot, through
move-queued.sh, which launches the copy first and cancels the queued original only if it never started (a started
row is never touched). A launch that queued several tags at once (one launch_id) is not moved (it would relaunch them
all); it is logged as MOVE-SKIP multi. Every decision is one log line.

Usage: slot-mover.py [--once] [--self-test]     (loop: every 120 s until a 115-min cap, then exit 5 to be re-armed)
"""
import glob, json, os, re, shutil, subprocess, sys, time

RR = "/var/tmp/example-lane/rr"
QUEUED_MIN_S, PERIOD_S, CAP_S, MAX_AGE_S = 120, 60, 115 * 60, 6 * 3600   # XO 3 Dec 02:4xZ: QUEUED_MIN 300 -> 120 s; L6 3 Dec 14:xxZ: PERIOD 120 -> 60 s (rounds now take seconds, see one_round)
DONE_FILE = f"{RR}/launch/.mover-done"


def log(m):
    print(f"{time.strftime('%H:%M:%SZ', time.gmtime())} {m}", flush=True)


HOST_OF = {}
for _x in "h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e".split(): HOST_OF[_x] = "worker_a"   # L6 3 Dec (XO GO, L9): +1b..1e
for _x in "l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u".split(): HOST_OF[_x] = "worker_b"   # L6 12 Dec (optimiser ask): +2h..2o
for _x in [f"3{c}" for c in "abcdefghijklmnopqrstuvwx"]: HOST_OF[_x] = "worker_c"   # L6 2 Dec 23:4xZ (L9 finding, XO GO)


HOST_STOPPED_DIR = "/var/tmp/lane-nine"   # HOST-STOPPED-<host> is written when a host is stopped on purpose (the signer skips it too)
TERMINATED_HOSTS = {"worker_c"}   # L6 2 Dec (Captain order 21:36 AEDT): no third build machine unless the Captain directs it


def host_up(slot, d=None):
    """L6 2 Dec 09:2xZ (XO): never hand a row to a slot whose host is unknown or marked stopped. A row moved to a stopped
    host can never run, and one that ran there can no longer be read or credited (#85212 lost six covers to worker_c)."""
    h = HOST_OF.get(slot or "")
    if h in TERMINATED_HOSTS: return False   # Captain 2 Dec 21:36 AEDT: worker_c terminated; never a target, marker or not
    return bool(h) and not os.path.exists(f"{d or HOST_STOPPED_DIR}/HOST-STOPPED-{h}")


def poll_states(tags):
    """{tag: QUEUED/STARTED/ENDED/UNKNOWN}, read from each WHOLE detached log on its host (one ssh per host, read-only).
    STARTED/ENDED win over everything, so a long log whose START scrolled out of a tail is never taken for queued."""
    out, by = {}, {}
    for t in tags:
        by.setdefault(HOST_OF.get(t.rsplit("-", 1)[-1], ""), []).append(t)
    for host, ts in by.items():
        if not host:
            for t in ts: out[t] = "UNKNOWN"
            continue
        script = "cd $HOME/review_lane/detached || exit 0\n" + "".join(
            f"f={t}.log; if [ ! -f $f ]; then echo '{t} NOLOG'; elif grep -aqE '^DETACHED-END|^NOT-RUN' $f; then echo '{t} ENDED'; "
            f"elif grep -aq 'REMOTE-RUN START' $f; then echo '{t} STARTED'; else echo '{t} QUEUED'; fi\n" for t in ts)
        try:
            o = subprocess.run(["bash", f"{RR}/ssh-interim.sh", host], input=script, capture_output=True, text=True,
                               timeout=120).stdout
        except Exception:
            o = ""
        got = dict(l.split(" ", 1) for l in o.splitlines() if " " in l)
        for t in ts:
            v = got.get(t, "UNKNOWN"); out[t] = v if v in ("QUEUED", "STARTED", "ENDED") else "UNKNOWN"
    return out


# L6 3 Dec (XO): the mover runs no load check of its own; it remembers the 5-min loads and the hold that slotpick printed
# on its last pick ("[load5 worker_a=.. worker_b=.. hold 90]" or "LOAD-HOLD 90: load5 ..."), to find rows queued on a hot host.
LAST_LOADS, LAST_HOLD = {}, None
def _note_loads(err):
    global LAST_LOADS, LAST_HOLD
    for line in reversed((err or "").splitlines()):
        m = re.search(r"load5((?: [a-z0-9]+=[0-9.?]+)+)", line)
        h = re.search(r"(?:\bhold |LOAD-HOLD )([0-9]+(?:\.[0-9]+)?)", line)
        if m and h:
            LAST_LOADS = {k: float(v) for k, v in re.findall(r"([a-z0-9]+)=([0-9.]+)", m.group(1))}
            LAST_HOLD = float(h.group(1)); return


def host_hot(host):
    return LAST_HOLD is not None and LAST_LOADS.get(host, 0.0) > LAST_HOLD


def prio_hint(tag, path=None):
    """L6 4 Dec (L9's PRIO pace bypass, release 34): the tag, when it names a PR in rr/PRIO-PRS.txt (first field, digits not part
    of a longer number), else "". slotpick skips its start gap and pick charge for such a hint; LOAD-HOLD still applies."""
    try:
        prs = [l.split()[0] for l in open(path or os.environ.get("SLOTPICK_PRIO_FILE", f"{RR}/PRIO-PRS.txt"))
               if l.split() and not l.lstrip().startswith("#") and l.split()[0].isdigit()]
    except OSError:
        return ""
    return tag if any(re.search(rf"(?<!\d){p}(?!\d)", tag) for p in prs) else ""


def pick_empty(heavy, script="", hint=""):
    """(slot, queue_len) from slotpick.sh for this kind; queue_len parsed from its score line. L6 2 Dec 23:3xZ (L9 #142): a union
    row (queue-X-l9union.sh) re-picks with SLOTPICK_DB=0 (unions may use DB-avoided hosts); every other row keeps slotpick's DB default."""
    env = dict(os.environ, SLOTPICK_HEAVY="1" if heavy == "1" else "0", SLOTPICK_LEDGER="/tmp/l6-slotmover-ledger.txt",
               SLOTPICK_HOLD_OK="1")   # L9 3 Dec contract: HOLD on stdout only when asked (else empty stdout, rc 4)
    if os.path.basename(script or "") == "queue-X-l9union.sh": env["SLOTPICK_DB"] = "0"
    if hint: env["SLOTPICK_TAGHINT"] = hint   # a PRIO row is not paced on a move either (L9 follow-up, 4 Dec)
    r = subprocess.run(["bash", f"{RR}/slotpick.sh"], capture_output=True, text=True, timeout=120, env=env,
                       stdin=subprocess.DEVNULL)
    s = r.stdout.strip()
    _note_loads(r.stderr)
    if not s:
        return None, None
    m = re.search(rf"(?:^|\s){re.escape(s)}=(\d+)/", r.stderr)
    return s, (int(m.group(1)) if m else None)


def _launch(rec, slot):
    env = dict(os.environ); env.pop("L6_SLOT", None)
    if slot:
        env["L6_SLOT"] = slot
    cmd = f"cd {RR} && {rec['env']} bash {rec['script']} {rec['args']}"
    r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=300, env=env, stdin=subprocess.DEVNULL)
    global LAST_LAUNCH_OUT; LAST_LAUNCH_OUT = r.stdout + r.stderr
    m = re.search(r"(\S+) DETACHED-LAUNCH rc=0", r.stdout + r.stderr)
    return m.group(1) if m else None


MOVE_JOURNAL = f"{RR}/move-inflight"
CONFIRM_S, CONFIRM_EVERY_S = 300, 10


def _cancel_queued(tag, why):
    """True when ec2-cancel-queued.sh TERMed <tag> (it refuses a row that started)."""
    env = dict(os.environ, L6_CANCEL_REASON=why)
    c = subprocess.run(["bash", f"{RR}/ec2-cancel-queued.sh", tag], capture_output=True, text=True, timeout=180,
                       env=env, stdin=subprocess.DEVNULL, cwd=RR)
    return "TERMed" in (c.stdout + c.stderr)


def _on_lock(tag, deadline_s=CONFIRM_S, every_s=CONFIRM_EVERY_S, sleep=time.sleep):
    """True once <tag>'s detached log shows it on a slot lock (a QUEUE line) or started; False after deadline_s."""
    host = HOST_OF.get(tag.rsplit("-", 1)[-1], "")
    if not host: return False
    t0 = time.time()
    while True:
        try:
            o = subprocess.run(["bash", f"{RR}/ssh-interim.sh", host], capture_output=True, text=True, timeout=90,
                               input=f"grep -aqE '^QUEUE |REMOTE-RUN START' $HOME/review_lane/detached/{tag}.log 2>/dev/null && echo ONLOCK\n").stdout
        except Exception: o = ""
        if "ONLOCK" in o: return True
        if time.time() - t0 >= deadline_s: return False
        sleep(every_s)


def _journal(tag, data, d=None):
    d = d or MOVE_JOURNAL; os.makedirs(d, exist_ok=True); f = os.path.join(d, tag + ".json")
    if data is None:
        try: os.remove(f)
        except OSError: pass
        return
    with open(f + ".new", "w") as fh: json.dump(data, fh)
    os.replace(f + ".new", f)


def _patch_moved_record(nt, rec):
    """The copy's launch record keeps the row's first-queued time and counts its moves (XO 3 Dec anti-churn)."""
    f = f"{RR}/launch/{nt}.json"
    try:
        d = json.load(open(f))
        d["first_t"] = rec.get("first_t", rec.get("t")); d["moves"] = int(rec.get("moves", 0)) + 1; d["moved_from"] = rec["tag"]
        with open(f + ".new", "w") as fh: json.dump(d, fh)
        os.replace(f + ".new", f)
    except Exception as e:
        log(f"MOVE-STEP {nt} could not patch its record ({type(e).__name__}); first_t/moves not kept")


def move(rec, new, launch=None, on_lock=None, cancel=None, state=None, jdir=None, patch=None, mark=None):
    """XO 3 Dec (MAJOR, a row lost to a mover restart mid-move): LAUNCH the copy first, confirm it is on a slot lock,
    and only then cancel the original. A journal (rr/move-inflight/<tag>.json) records each step, so a mover killed at
    any point is reconciled at the next start (reconcile_moves) and the row is never left unqueued. At worst a crash
    leaves two queued copies, and reconcile cancels one. Each step is logged when it happens."""
    launch = launch or _launch; on_lock = on_lock or _on_lock; cancel = cancel or _cancel_queued
    state = state or (lambda t: poll_states([t]).get(t, "UNKNOWN")); patch = patch or _patch_moved_record
    tag = rec["tag"]
    # L6 4 Dec (XO, the 23:06Z race: cover15063g517c's copy launched 3 s after the original STARTED, both ran): the QUEUED
    # read that chose this row is from the start of the round; re-read the original's state right before the copy goes out
    # and move only a row that is still QUEUED now (STARTED/ENDED/UNKNOWN: nothing is launched, nothing cancelled).
    st0 = state(tag)
    if st0 != "QUEUED":
        log(f"MOVE-STEP {tag} re-read before the copy: original is {st0}; no copy launched")
        return "SKIP", f"original {st0} at the re-read just before the copy; nothing launched, nothing cancelled"
    _journal(tag, {"rec": rec, "new": new, "phase": "launching", "t": int(time.time())}, jdir)
    log(f"MOVE-STEP {tag} launching a copy on {new} (original stays queued)")
    nt = launch(rec, new) or launch(rec, "")
    if not nt:
        _journal(tag, None, jdir)
        if "TL-NOFIX" in LAST_LAUNCH_OUT and "nothing launched" in LAST_LAUNCH_OUT:
            return "SKIP", "TL-NOFIX: the copy would launch nothing; original left queued"
        return "SKIP", "the copy did not launch (both picks failed); original left queued, nothing cancelled"
    _journal(tag, {"rec": rec, "new": new, "phase": "launched", "new_tag": nt, "t": int(time.time())}, jdir)
    log(f"MOVE-STEP {tag} copy launched as {nt}; waiting for its lock line")
    try:
        with open(f"{RR}/tags-interim.txt", "a") as f: f.write(nt + "\n")
    except OSError: pass
    patch(nt, rec)
    return _finish(rec, nt, on_lock, cancel, state, jdir, mark)


def _finish(rec, nt, on_lock, cancel, state, jdir, mark=None):
    tag = rec["tag"]
    if not on_lock(nt):
        c2 = cancel(nt, f"move-copy-not-on-lock-{tag}")
        _journal(tag, None, jdir)
        log(f"MOVE-STEP {tag} copy {nt} never reached a lock; copy cancelled={c2}; original left queued")
        return "SKIP", f"copy {nt} never reached a slot lock in {CONFIRM_S} s; copy cancelled={c2}, original left queued"
    _journal(tag, {"rec": rec, "phase": "cancelling", "new_tag": nt, "t": int(time.time())}, jdir)
    if cancel(tag, f"moved-by-slot-mover-to-{nt.rsplit('-', 1)[-1]}"):
        _journal(tag, None, jdir)
        log(f"MOVE-STEP {tag} original cancelled; {nt} is the row")
        (mark or _mark_moved)(tag, nt)
        return "MOVED", nt
    st = state(tag)
    if st == "ENDED":   # cancelled before (a reconcile after a crash in this phase)
        _journal(tag, None, jdir); return "MOVED", nt
    c2 = cancel(nt, f"original-{tag}-started")
    _journal(tag, None, jdir)
    log(f"MOVE-STEP {tag} original {st} (not cancelled); copy {nt} cancelled={c2}")
    if c2: return "SKIP", f"original {st} before its cancel; the copy {nt} was cancelled, the original runs"
    return "SKIP", f"MOVE-DUP original {st} and copy {nt} both past cancel: both run (report it; never stopped by the mover)"


def _mark_moved(tag, nt):
    try:
        subprocess.run(["bash", f"{RR}/ssh-interim.sh", HOST_OF.get(tag.rsplit("-", 1)[-1], "worker_a")],
                       input=f"echo 'MOVED-TO {nt} by slot-mover' >> $HOME/review_lane/detached/{tag}.log\n",
                       capture_output=True, text=True, timeout=90)
    except Exception:
        pass


def reconcile_moves(recs, jdir=None, on_lock=None, cancel=None, state=None, mark=None):
    """At start and every round: finish or undo each journalled move a killed mover left half done."""
    d = jdir or MOVE_JOURNAL; out = []
    on_lock = on_lock or _on_lock; cancel = cancel or _cancel_queued
    state = state or (lambda t: poll_states([t]).get(t, "UNKNOWN"))
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        try: j = json.load(open(f))
        except Exception: continue
        rec = j["rec"]; tag = rec["tag"]; nt = j.get("new_tag")
        if not nt:   # crashed while launching: find a copy launched after the journal (same sha, script, args)
            c = [r for r in recs if r.get("tag") != tag and r.get("sha") == rec.get("sha") and r.get("script") == rec.get("script")
                 and r.get("args") == rec.get("args") and r.get("t", 0) >= j.get("t", 0) - 5]
            if not c:
                _journal(tag, None, d); out.append(("RECONCILE", tag, "no copy was launched; the original was never cancelled")); continue
            nt = sorted(c, key=lambda r: r["t"])[0]["tag"]
        kind, detail = _finish(rec, nt, on_lock, cancel, state, d, mark)
        out.append(("RECONCILE", tag, f"{kind}: {detail}"))
    return out


LOST_DIR = f"{RR}/move-lost"
LAST_LAUNCH_OUT = ""
LANE_SOCK = {"XO": "299866", "L1": "312465", "L2": "312796", "L3": "313345", "L4": "313612", "L5": "313939",
             "L7": "314489", "L8": "314693", "L9": "1609767", "L6": "L6-self"}


def owner_of(tag):
    """The lane that launched a row, from its tag prefix (l1..l9 -> L1..L9); every other prefix is an L6 row."""
    m = re.match(r"l([1-9])", tag)
    return f"L{m.group(1)}" if m else "L6"


def record_lost(rec, detail, lost_dir=None):
    """XO 1 Dec: a MOVE-LOST must reach the row's owner when it happens. Writes <lost_dir>/<tag>.json with the owner,
    its socket and the full launch record (the relaunch line); the caller exits 6 so L6's session is notified at once
    and relays it to the owner."""
    d = lost_dir or LOST_DIR; os.makedirs(d, exist_ok=True)
    own = owner_of(rec["tag"])
    out = {"tag": rec["tag"], "owner": own, "socket": f"/run/user/1000/cc-socks/{LANE_SOCK.get(own, '?')}.sock",
           "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "why": detail, "launch_record": rec}
    f = os.path.join(d, rec["tag"] + ".json")
    with open(f + ".new", "w") as fh: json.dump(out, fh, indent=1)
    os.replace(f + ".new", f)
    return f, own


# L6 2 Dec (XO order, #85257): a PR-head row (cover/gate/gatefsc<PR>...-<sha8>-<slot>) whose PR head moved after launch is
# never relaunched: the mover re-reads the PR head before each move. Moved head = STALE (the queued row is cancelled, not
# moved); head unreadable = STAY (fail closed, never a blind move). Other tags (tests-lane heads, gated-<sha>) are not PR heads.
PR_ROW_RE = re.compile(r"^(?:cover|gatefsc|gate)(\d{4,5})(?:[a-z][0-9a-z]*)?-([0-9a-f]{8})-[0-9a-z]+$")
_PRHEAD = {}
def pr_head(n):
    if n not in _PRHEAD or time.time() - _PRHEAD[n][1] > 60:
        try:
            r = subprocess.run(["gh", "pr", "view", str(n), "--repo", "ExampleOrg/sample_project", "--json", "headRefOid", "-q", ".headRefOid"],
                               capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            h = r.stdout.strip() if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", r.stdout.strip()) else ""
        except Exception: h = ""
        _PRHEAD[n] = (h, time.time())
    return _PRHEAD[n][0]

def head_check(tag, head=None, anc=None):
    """None = not a PR-head row, or its head is current. ('stale', why) = the PR head moved. ('unknown', why) = cannot read."""
    m = PR_ROW_RE.match(tag)
    if not m: return None
    h = (head or pr_head)(int(m.group(1)))
    if not h: return ("unknown", f"PR #{m.group(1)} head could not be read: not moved (fail closed)")
    if h[:8] != m.group(2):
        # L6 3 Dec: a test head (the PR head merged with main, e.g. l6/test-15162-on-main, built in this clone) carries the PR
        # head as an ancestor: not stale. A row sha this clone cannot resolve is an old PR head: stale, as before.
        if (anc or built_on)(h, m.group(2)): return None
        return ("stale", f"PR #{m.group(1)} head is now {h[:8]}, row is on {m.group(2)}: stale, cancelled, never relaunched")
    return None


def built_on(prhead, h8, g="/home/reviewer/src/sample_project6"):
    """True: the row's commit contains the PR head (a test head merged with main). False: it does not. None: unresolvable."""
    try:
        r = subprocess.run(["git", "-C", g, "rev-parse", "--verify", "-q", f"{h8}^{{commit}}"], capture_output=True, text=True, timeout=20)
        if r.returncode != 0: return None
        if subprocess.run(["git", "-C", g, "cat-file", "-e", f"{prhead}^{{commit}}"], capture_output=True, timeout=20).returncode != 0: return None
        return subprocess.run(["git", "-C", g, "merge-base", "--is-ancestor", prhead, r.stdout.strip()], capture_output=True, timeout=20).returncode == 0
    except Exception:
        return None

def cancel_stale(rec, why):
    env = dict(os.environ, L6_CANCEL_REASON="stale-pr-head")
    c = subprocess.run(["bash", f"{RR}/ec2-cancel-queued.sh", rec["tag"]], capture_output=True, text=True, timeout=180,
                       env=env, stdin=subprocess.DEVNULL, cwd=RR)
    return "TERMed" in (c.stdout + c.stderr)

REPEAT_MOVE_S = 1800   # XO 3 Dec anti-churn: a moved row waits 30 min on its new slot before the empty-slot rule moves it again
HOT_MIN_S = 30   # a row queued on a host over the hold may move after 30 s, not 120 (XO 3 Dec: narrow the already-queued gap)
RULED_WONT_RUN = re.compile(r"NOT-RUN|superseded|cancel|withdrawn|moot|void|stopped", re.I)


def ruled_tags(path=None, counts=None):
    """Tags whose rr/placements.log RULED line says the row will NOT run (L6 12 Dec, XO; observer's read: the mover
    twinned l6sr15200a/b and l4sgr16225-v at 23:00-23:02Z on 11 Dec, rows cancelled while queued and RULED NOT-RUN).
    Only the ruling text after "::" counts, and only these classes: NOT-RUN, superseded, cancel, withdrawn, moot, void,
    stopped. A "FALSE NOT-LAUNCHED" ruling says the row DID launch, so it is never skipped; nor is any other ruling.
    counts (a dict) gets one count per class kept, plus "false-not-launched" and "other" for the ones not kept.
    Unreadable log: an empty set (the log-state rule still applies)."""
    out = set()
    try:
        with open(path or f"{RR}/placements.log", errors="replace") as fh:
            for line in fh:
                f = line.split()
                if len(f) < 3 or f[1] != "RULED":
                    continue
                why = line.split("::", 1)[1] if "::" in line else ""
                if "FALSE NOT-LAUNCHED" in why.upper():
                    cls = "false-not-launched"
                else:
                    m = RULED_WONT_RUN.search(why)
                    cls = m.group(0).lower() if m else "other"
                if counts is not None:
                    counts[cls] = counts.get(cls, 0) + 1
                if cls not in ("false-not-launched", "other"):
                    out.add(f[2])
    except OSError:
        pass
    return out


def one_round(recs, now, poll=poll_states, pick=pick_empty, mv=move, done=None, norec=(), up=host_up, hc=head_check, cs=cancel_stale,
              hot=host_hot, ruled=None):
    ruled = ruled_tags() if ruled is None else ruled
    done = set() if done is None else done
    # L6 2 Dec 23:4xZ (L9 finding, XO GO): a row launched outside slotdefault has no rr/launch/<tag>.json, so it can never be
    # relaunched. norec = recently launched tags with no record; a QUEUED one gets one MOVE-SKIP no-record line (visible gap).
    nr = [t for t in norec if t not in done and t.rsplit("-", 1)[-1] in HOST_OF]
    ids = {}
    for r in recs:
        ids[r.get("launch_id", "")] = ids.get(r.get("launch_id", ""), 0) + 1
    out = []
    # L6 3 Dec (XO; observer 00:43 AEDT sighting: worker_a b, k and worker_b 2g empty while rows waited): a round called slotpick
    # once per queued row (~10 s each; 44 rows took 13:40:32 -> 13:48:06Z), so a slot that freed mid-round waited for that row's
    # turn or the next round. Now a pick that finds no empty slot is reused for every later row of the same kind in the round
    # (memo); only a MOVE clears it. The load rule lives in slotpick (L9, rr/LOAD-HOLD): its "HOLD" (every host over the hold)
    # means the row stays queued and is retried next round; it is never dropped, failed or counted NOT-RUN.
    memo = {}
    cand = [r for r in sorted(recs, key=lambda x: x["t"])
            if r["tag"] not in done and now - r["t"] <= MAX_AGE_S
            and (QUEUED_MIN_S <= now - r["t"] or (HOT_MIN_S <= now - r["t"] and hot(HOST_OF.get(r.get("slot", ""), ""))))]  # young rows stay (their slot may free) unless their host is over the hold
    states = poll([r["tag"] for r in cand] + nr) if (cand or nr) else {}
    for t in nr:
        st = states.get(t, "UNKNOWN")
        if st == "QUEUED": done.add(t); out.append(("MOVE-SKIP", t, "no rr/launch record (launched outside slotdefault): cannot be relaunched, never moved"))
        elif st in ("STARTED", "ENDED"): done.add(t)
    for r in cand:
        tag, age, st = r["tag"], now - r["t"], states.get(r["tag"], "UNKNOWN")
        if st in ("STARTED", "ENDED"):
            done.add(tag); out.append(("DONE", tag, st)); continue
        if st != "QUEUED":
            out.append(("STAY", tag, f"state {st}")); continue
        if tag in ruled:   # RULED in rr/placements.log (NOT-RUN, superseded, ...): decided, never moved
            done.add(tag); out.append(("MOVE-SKIP", tag, "RULED in rr/placements.log: decided, never moved or relaunched")); continue
        if tag.startswith("l9union"):   # XO 3 Dec ~00:5xZ: a moved l9unionc15373 was relaunched by union-chain as a second copy; never move a union row until L9's guard is in
            done.add(tag); out.append(("MOVE-SKIP", tag, "l9union row: never moved (XO 3 Dec, duplicate-union guard)")); continue
        if tag.startswith("l9") and "L6_ENV_U=1" not in str(r.get("env", "")):  # L6 3 Dec: a record with the L6_ENV_U marker keeps U_* (slotdefault.sh), so it may move. XO 1 Dec: L9's launchers take U_* env the launch record does not keep (2 MOVE-LOST)
            done.add(tag); out.append(("MOVE-SKIP", tag, "l9 row: its launcher needs env the launch record does not keep; never moved")); continue
        if r.get("launch_id") and ids.get(r["launch_id"], 0) > 1:
            done.add(tag); out.append(("MOVE-SKIP", tag, "multi: its launch queued several tags")); continue
        hk = hc(tag)
        if hk and hk[0] == "stale":
            done.add(tag); out.append(("STALE", tag, hk[1] + ("" if cs(r, hk[1]) else " (cancel refused: it started; stop it by hand)"))); continue
        if hk:
            out.append(("STAY", tag, f"queued {age // 60} min; {hk[1]}")); continue
        if int(r.get("moves", 0) or 0) >= 1 and age < REPEAT_MOVE_S:   # XO 3 Dec anti-churn
            out.append(("STAY", tag, f"queued {age // 60} min since its last move (moved {r.get('moves')}x): moves again only after {REPEAT_MOVE_S // 60} min")); continue
        hv, sc = r.get("heavy", "0"), r.get("script", "")
        ph = prio_hint(tag)   # a PRIO row picks with its tag hint and never shares a memo with paced rows
        kk = (hv, os.path.basename(sc or "") == "queue-X-l9union.sh", bool(ph))
        if kk in memo:
            new, qlen = memo[kk]
        else:
            new, qlen = pick(hv, sc, ph) if ph else pick(hv, sc)
        if new == "HOLD":
            memo[kk] = (new, qlen)
            out.append(("STAY", tag, f"queued {age // 60} min; slotpick HOLD (every host over rr/LOAD-HOLD): stays queued, retried next round"))
            continue
        if not new or new == r.get("slot") or qlen != 0:
            if new != r.get("slot"):   # a row that picked its own slot says nothing about the other rows of its kind
                memo[kk] = (new, qlen)
            out.append(("STAY", tag, f"queued {age // 60} min; no empty {'heavy ' if hv == '1' else ''}slot (pick {new} q={qlen}{', same-round pick' if kk in memo and memo[kk] == (new, qlen) else ''})"))
            continue
        if not up(new):
            out.append(("STAY", tag, f"queued {age // 60} min; picked slot {new} is on {HOST_OF.get(new, 'an unknown host')}, which is marked stopped or unknown: not moved"))
            continue
        kind, detail = mv(r, new)
        done.add(tag); memo.pop(kk, None)
        hn = HOST_OF.get(r.get("slot", ""), "")
        out.append(({"MOVED": "MOVE", "SKIP": "MOVE-SKIP", "LOST": "MOVE-LOST"}[kind], tag,
                    f"queued {age // 60} min on {r.get('slot')} -> {new}: {detail}" + (f" (off {hn}: over the hold, load5 {LAST_LOADS.get(hn)} > {LAST_HOLD})" if hot(hn) else "")))
    return out


# L6 3 Dec (XO 04:0x AEDT, observer direction): prio rows bound to a long holder move to a queue with no union/prio waiter
# whose holder is nearest its end (prio_move.plan). LOG-ONLY unless rr/PRIO-MOVE-LIVE exists. Each proposal is also written
# with the source and target lock text to rr/prio-propose.jsonl, for the read before the switch goes on.
PRIO_LIVE_FLAG = f"{RR}/PRIO-MOVE-LIVE"
PRIO_MAX_MOVES = 3   # each move waits up to CONFIRM_S for its copy's lock line
PRIO_LOG = f"{RR}/prio-propose.jsonl"
def prio_round(recs, now, done, poll=poll_states, mv=move, hc=head_check, up=host_up, read=None):
    import importlib, sys as _s
    if RR not in _s.path: _s.path.insert(0, RR)
    pm = importlib.import_module("prio_move")
    sp = open(f"{RR}/slotpick.sh").read(); ho = pm.parse_host_of(sp)
    if not ho: return [("PRIO-ERROR", "-", "host_of could not be parsed from slotpick.sh: no prio pass")]
    slots, lnow, hload = {}, None, {}
    for h in ("worker_a", "worker_b"):
        try:
            o = read(h) if read else subprocess.run(["bash", f"{RR}/ssh-interim.sh", h], input=pm.LOCK_READ, capture_output=True,
                                                    text=True, timeout=120).stdout
        except Exception: o = ""
        if "LOCKREAD-OK" not in o:
            return [("PRIO-ERROR", "-", f"lock read failed on {h}: no prio pass this round (fail closed)")]
        sl, n = pm.parse_locks(o); slots.update(sl); lnow = lnow or n
        hload[h] = pm.parse_load(o)   # None when absent: fail open (XO 04:17)
    now = lnow or now
    recs = [r for r in recs if now - r.get("t", 0) <= MAX_AGE_S]
    want = set()
    for x, sv in slots.items():
        for w in sv["waiting"]:
            if w.get("lane") == "prio":
                want |= {r["tag"] for r in recs if r.get("slot") == x and r.get("sha") == pm._sha(w)}
    states = poll(sorted(want)) if want else {}
    ex, av, avdb = pm.read_rr_lists()
    ids = {}
    for r in recs: ids[r.get("launch_id", "")] = ids.get(r.get("launch_id", ""), 0) + 1
    bytag = {r["tag"]: r for r in recs}
    live = os.path.exists(PRIO_LIVE_FLAG)
    out, keeps, nmoves = [], 0, 0
    for v, tag, src, dst, why in pm.plan(slots, recs, states, now, ho, pm.parse_list(sp, "HEAVY"), pm.parse_list(sp, "HEAVY_OK"),
                                         ex, av, avdb, up, load=hload):
        if v != "PROPOSE": keeps += 1; continue
        r = bytag.get(tag)
        skip = ("already moved this run" if tag in done else
                "l9union row: never moved (XO 3 Dec, duplicate-union guard)" if tag.startswith("l9union") else
                "l9 row without the L6_ENV_U marker" if tag.startswith("l9") and "L6_ENV_U=1" not in str(r.get("env", "")) else
                "multi: its launch queued several tags" if r.get("launch_id") and ids.get(r["launch_id"], 0) > 1 else "")
        hk = None if skip else hc(tag)
        if hk: skip = hk[1]
        snap = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tag": tag, "src": src, "dst": dst, "why": why,
                "live": live, "skip": skip, "src_lock": slots.get(src), "dst_lock": slots.get(dst)}
        try:
            with open(PRIO_LOG, "a") as f: f.write(json.dumps(snap) + "\n")
        except OSError: pass
        if skip:
            out.append(("PRIO-SKIP", tag, f"{src} -> {dst}: {skip}")); continue
        if not live:
            out.append(("PRIO-PROPOSE", tag, f"{src} -> {dst} (LOG-ONLY): {why}")); continue
        if nmoves >= PRIO_MAX_MOVES:
            out.append(("PRIO-SKIP", tag, f"{src} -> {dst}: {PRIO_MAX_MOVES} moves this round already; next round")); continue
        log(f"PRIO-MOVE-START {tag} {src} -> {dst}: {why}")
        kind, detail = mv(r, dst); done.add(tag); nmoves += 1
        out.append(({"MOVED": "PRIO-MOVE", "SKIP": "PRIO-MOVE-SKIP", "LOST": "MOVE-LOST"}[kind], tag, f"{src} -> {dst}: {detail}; {why}"))
    out.append(("PRIO-ROUND", "-", f"{'LIVE' if live else 'LOG-ONLY'} slots={len(slots)} prio-waiters-matched={len(want)} keep={keeps} "
                f"load5/cores " + " ".join(f"{h}={v[0]}/{v[1]}" if v else f"{h}=?" for h, v in hload.items())))
    return out


def load():
    recs = []
    for f in glob.glob(f"{RR}/launch/*.json"):
        try:
            recs.append(json.load(open(f)))
        except Exception:
            pass
    return recs


def self_test():
    bad = 0
    def ok(name, cond):
        nonlocal bad
        print(("PASS " if cond else "FAIL ") + name); bad += (not cond)
    now = 10_000
    base = {"sha": "a" * 40, "script": "/x/queue-X-t.sh", "args": "a", "env": "", "heavy": "0"}
    recs = [dict(base, tag="busy-queued-6min", slot="p", t=now - 360, launch_id="1"),
            dict(base, tag="slot-freed-started", slot="p", t=now - 360, launch_id="2"),
            dict(base, tag="young-3min", slot="p", t=now - 60, launch_id="3"),   # 1 min old: under QUEUED_MIN (120 s)
            dict(base, tag="heavy-no-empty-heavy", slot="g", t=now - 600, launch_id="4", heavy="1"),
            dict(base, tag="multi-a", slot="p", t=now - 600, launch_id="5"),
            dict(base, tag="multi-b", slot="q", t=now - 600, launch_id="5"),
            dict(base, tag="raced-started", slot="p", t=now - 400, launch_id="6"),
            dict(base, tag="ancient", slot="p", t=now - 7 * 3600, launch_id="7")]
    states = {"busy-queued-6min": "QUEUED", "slot-freed-started": "STARTED", "young-3min": "QUEUED",
              "heavy-no-empty-heavy": "QUEUED", "multi-a": "QUEUED", "multi-b": "QUEUED", "raced-started": "QUEUED",
              "ancient": "QUEUED"}
    moved, polled = [], []
    def poll(ts): polled.extend(ts); return {t: states[t] for t in ts}
    def pick(h, s=""): return ("0", 2) if h == "1" else ("2", 0)
    def mv(r, n):
        moved.append((r["tag"], n))
        return ("SKIP", "cancel refused: started") if r["tag"] == "raced-started" else ("MOVED", r["tag"] + "-new")
    out = {t: (k, w) for k, t, w in one_round(recs, now, poll, pick, mv)}
    ok("a row queued 6 min behind a busy slot moves to the empty slot", ("busy-queued-6min", "2") in moved)
    ok("a row whose slot freed (it started) stays and is never moved", out["slot-freed-started"][0] == "DONE"
       and not any(t == "slot-freed-started" for t, _ in moved))
    ok("a row queued under QUEUED_MIN (2 min) stays (not even polled)", "young-3min" not in out and "young-3min" not in polled)
    ok("a heavy row stays when no heavy slot is empty (never to a non-heavy slot)", out["heavy-no-empty-heavy"][0] == "STAY"
       and not any(t == "heavy-no-empty-heavy" for t, _ in moved))
    ok("a launch that queued several tags is skipped", out["multi-a"][0] == "MOVE-SKIP" and out["multi-b"][0] == "MOVE-SKIP")
    ok("a row that started while the move ran is NOT relaunched (cancel refused -> MOVE-SKIP)", out["raced-started"][0] == "MOVE-SKIP")
    ok("a record older than 6 h is not polled", "ancient" not in polled)
    ok("exactly two move attempts (one moved, one refused)", len(moved) == 2)
    done = {"busy-queued-6min"}; moved.clear()
    one_round(recs, now + 120, poll, pick, mv, done)
    ok("a moved row is not moved again next round", not any(t == "busy-queued-6min" for t, _ in moved))
    l9 = one_round([dict(base, tag="l9union15063-8aea7e63-c", slot="c", t=now - 400, launch_id="11")], now,
                   lambda ts: {t: "QUEUED" for t in ts}, lambda h, s="": ("2", 0), lambda r, n: ("LOST", "x"), set())
    ok("an l9 row is never moved (MOVE-SKIP, no move attempt)", [k for k, _, _ in l9] == ["MOVE-SKIP"])
    l6 = one_round([dict(base, tag="gated85063ef-8aea7e63-c", slot="c", t=now - 400, launch_id="12")], now,
                   lambda ts: {t: "QUEUED" for t in ts}, lambda h, s="": ("2", 0), lambda r, n: ("MOVED", "y"), set())
    ok("an L6 row is still moved", [k for k, _, _ in l6] == ["MOVE"])
    import tempfile
    td = tempfile.mkdtemp(prefix="l6-movelost-")
    f, own = record_lost(dict(base, tag="l9ctlchat-817c5834-c", slot="c", t=now, launch_id="9"), "both relaunches failed", td)
    j = json.load(open(f))
    ok("MOVE-LOST writes move-lost/<tag>.json naming the owner lane and its socket", own == "L9" and j["owner"] == "L9"
       and j["socket"].endswith("1609767.sock") and j["launch_record"]["script"] == "/x/queue-X-t.sh")
    ok("an unprefixed tag is an L6 row", owner_of("gated85063ef-8aea7e63-2c") == "L6")
    lost_out = [k for k, _, _ in one_round([dict(base, tag="lost-one", slot="p", t=now - 400, launch_id="10")], now,
                                         lambda ts: {t: "QUEUED" for t in ts}, lambda h, s="": ("2", 0), lambda r, n: ("LOST", "x"), set())]
    ok("a LOST move is reported as MOVE-LOST (the main loop then records it and exits 6)", lost_out == ["MOVE-LOST"])
    ok("a MOVED row writes no move-lost file", not os.path.exists(os.path.join(td, "busy-queued-6min.json")))
    shutil.rmtree(td, ignore_errors=True)
    # L6 2 Dec 23:4xZ (L9 finding, XO GO): worker_c slots are known; a queued row with no launch record is logged, never moved
    ok("a 3x slot tag maps to worker_c", HOST_OF.get("3a") == "worker_c" and HOST_OF.get("3x") == "worker_c")
    # stale PR head (XO order, #85257): a cover on an old head is cancelled, never moved; unreadable head = STAY; other tags unaffected
    ok("head_check: cover on the current head -> None; on an old head -> stale; unreadable -> unknown; tl/gated tags -> None",
       head_check("cover15257gb6e0-2226ea22-u", head=lambda n: "2226ea22" + "0" * 32) is None
       and head_check("cover15257gb6e0-07821edf-u", head=lambda n: "2226ea22" + "0" * 32)[0] == "stale"
       and head_check("gatefsc15246-d3c6c903-r", head=lambda n: "")[0] == "unknown"
       and head_check("tl15290-18a5812e-o", head=lambda n: "") is None and head_check("gated-ec0c73a8-w", head=lambda n: "") is None)
    sm, sc = [], []
    so = one_round([dict(tag="cover15257g8d97-07821edf-q", slot="q", t=now - 1300, heavy="0", script="x")], now,
                   poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s: ("3", 0), mv=lambda r, n: (sm.append(n), ("MOVED", "x"))[1],
                   done=set(), up=lambda s: True, hc=lambda t: head_check(t, head=lambda n: "2226ea22" + "0" * 32), cs=lambda r, w: (sc.append(r["tag"]), True)[1])
    ok("the #85257 case: a queued cover on the old head is STALE, cancelled, and never moved", [k for k, _, _ in so] == ["STALE"] and sm == [] and sc == ["cover15257g8d97-07821edf-q"])
    so2 = one_round([dict(tag="cover15257g8d97-07821edf-q", slot="q", t=now - 1300, heavy="0", script="x")], now,
                    poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s: ("3", 0), mv=lambda r, n: (sm.append(n), ("MOVED", "x"))[1],
                    done=set(), up=lambda s: True, hc=lambda t: head_check(t, head=lambda n: ""), cs=lambda r, w: True)
    ok("head unreadable -> STAY, no move", [k for k, _, _ in so2] == ["STAY"] and sm == [])
    ok("worker_c is terminated: a 3x slot is never up, even with no HOST-STOPPED marker", not host_up("3a", d=tempfile.mkdtemp()) and not host_up("3x", d=tempfile.mkdtemp()) and host_up("u", d=tempfile.mkdtemp()))
    rmv = []
    ro = one_round([dict(base, tag="l6sr15200b-e7ca8cef-e", slot="e", t=now - 600, launch_id="31")], now,
                   poll=lambda ts: {t: "QUEUED" for t in ts}, pick=pick, mv=lambda *a, **k: rmv.append(a) or ("MOVED", "x"), done=set(),
                   ruled={"l6sr15200b-e7ca8cef-e"})
    ok("a RULED queued row is never moved (MOVE-SKIP RULED, no move call)", [k for k, _, _ in ro] == ["MOVE-SKIP"] and "RULED" in ro[0][2] and rmv == [])
    ro2 = one_round([dict(base, tag="l6sr15200b-e7ca8cef-e", slot="e", t=now - 600, launch_id="32")], now,
                    poll=lambda ts: {t: "QUEUED" for t in ts}, pick=pick, mv=mv, done=set(), ruled=set())
    ok("the same row with no RULED line is not skipped as RULED", not any("RULED" in w for _, _, w in ro2))
    import tempfile as _tf
    _pl = _tf.NamedTemporaryFile("w", delete=False, suffix=".log")
    _pl.write("2026-12-11T22:52:16Z RULED l6sr15200b-e7ca8cef-e pr=15200 head=e7ca8cef :: L6 (XO 09:5x): NOT-RUN, queued, never started\n2026-12-11T22:49:19Z LAUNCHED l6sr15200b-e7ca8cef 198.51.100.66 e pr=15200\n"); _pl.close()
    ok("ruled_tags reads RULED lines only", ruled_tags(_pl.name) == {"l6sr15200b-e7ca8cef-e"} and ruled_tags("/nonexistent/x") == set())
    _pl2 = _tf.NamedTemporaryFile("w", delete=False, suffix=".log")
    _pl2.write("2026-12-09T09:36:32Z RULED l3nafe-e2edc722 pr=- head=e2edc722 :: FALSE NOT-LAUNCHED (lp.sh res() ...): the row LAUNCHED as l3nafe-file-e2edc722\n"
               "2026-12-10T01:00:00Z RULED l9x-11111111-a pr=1 head=11111111 :: DOCS-ONLY-NO-ROW by design (Captain order 9 Dec), not an error\n"
               "2026-12-11T22:55:53Z RULED l4sgr16225-e8667e4c-v pr=16225 head=e8667e4c :: L6 (XO 10:0x: voided by the fold; NOT-RUN): queued\n"
               "2026-12-12T01:22:40Z RULED l6gw16239-b393b081-6 pr=16239 head=b393b081 :: superseded by the #86227 re-merge\n"
               "2026-12-12T01:22:41Z RULED lane_six-22222222-b pr=2 head=22222222 :: withdrawn by the owner\n"); _pl2.close()
    _c2 = {}; _r2 = ruled_tags(_pl2.name, _c2)
    ok("a FALSE NOT-LAUNCHED ruling is NOT skipped (the row did launch)", "l3nafe-e2edc722" not in _r2)
    ok("a ruling with no will-not-run word is NOT skipped", "l9x-11111111-a" not in _r2)
    ok("NOT-RUN / superseded / withdrawn rulings ARE skipped", _r2 == {"l4sgr16225-e8667e4c-v", "l6gw16239-b393b081-6", "lane_six-22222222-b"})
    ok("counts by class", _c2 == {"false-not-launched": 1, "other": 1, "void": 1, "superseded": 1, "withdrawn": 1})
    os.unlink(_pl2.name)
    os.unlink(_pl.name)
    nrq = one_round([], now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=pick, mv=mv, done=set(), norec=["l1r14148-db886073-j", "l1c14130b-f9cd4ef2-3a"])
    ok("a queued row with no launch record: one MOVE-SKIP no-record line each (j and 3a), never moved",
       sorted((k, t) for k, t, _ in nrq) == [("MOVE-SKIP", "l1c14130b-f9cd4ef2-3a"), ("MOVE-SKIP", "l1r14148-db886073-j")] and all("no rr/launch record" in w for _, _, w in nrq))
    ok("a no-record row that already started: nothing logged", one_round([], now, poll=lambda ts: {t: "STARTED" for t in ts}, pick=pick, mv=mv, done=set(), norec=["x-aaaaaaaa-3b"]) == [])
    # L6 2 Dec 09:2xZ (XO): a stopped host is never a move target; a running one still is.
    sd = tempfile.mkdtemp(); open(os.path.join(sd, "HOST-STOPPED-worker_c"), "w").close()
    q1 = [dict(base, tag="to-stopped", slot="p", t=now - 600, launch_id="31")]
    hm = []
    o1 = one_round(q1, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": ("3a", 0),
                   mv=lambda r, n: (hm.append(n), ("MOVED", "x"))[1], done=set(), up=lambda sl: host_up(sl, sd))
    ok("a row is never moved to a slot on a host marked stopped (worker_c -> STAY, no move attempt)",
       [k for k, _, _ in o1] == ["STAY"] and hm == [] and "marked stopped" in o1[0][2])
    o2 = one_round(q1, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": ("2", 0),
                   mv=lambda r, n: (hm.append(n), ("MOVED", "x"))[1], done=set(), up=lambda sl: host_up(sl, sd))
    ok("the same row still moves to a slot on a running host (worker_b)", [k for k, _, _ in o2] == ["MOVE"] and hm == ["2"])
    ok("an unknown slot is never a target", not host_up("zz", sd))
    ok("the live marker dir is the signer's", HOST_STOPPED_DIR == "/var/tmp/lane-nine")
    # L6 3 Dec (XO): same-round memo + slotpick HOLD
    lq = [dict(base, tag=f"lq{i}", slot="p", t=now - 600 + i, launch_id=f"4{i}") for i in range(3)]
    calls = []
    def pk(h, s=""): calls.append(1); return ("q", 1)
    o = one_round(lq, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=pk, mv=lambda r, n: ("MOVED", "x"), done=set())
    ok("memo: 3 light rows, no empty slot -> ONE slotpick call, 3 STAY lines", len(calls) == 1 and [k for k, _, _ in o] == ["STAY"] * 3)
    calls.clear(); seq = iter([("h", 0), ("k", 0), ("q", 1)]); mvd = []
    def pk2(h, s=""): calls.append(1); return next(seq)
    o = one_round(lq, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=pk2, mv=lambda r, n: (mvd.append(n), ("MOVED", "x"))[1], done=set())
    ok("memo: a MOVE clears it, so each later row re-picks (h, k moved; third stays)", len(calls) == 3 and mvd == ["h", "k"] and o[2][0] == "STAY")
    calls.clear(); mvd = []
    o = one_round(lq, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": (calls.append(1), ("HOLD", None))[1],
                  mv=lambda r, n: (mvd.append(n), ("MOVED", "x"))[1], done=set())
    ok("HOLD: every row STAYs queued (not done, never moved, never NOT-RUN), one pick per kind",
       [k for k, _, _ in o] == ["STAY"] * 3 and mvd == [] and len(calls) == 1 and all("HOLD" in w and "retried next round" in w for _, _, w in o))
    d2 = set(); one_round(lq, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": ("HOLD", None), mv=lambda r, n: ("MOVED", "x"), done=d2)
    ok("HOLD: the rows are not marked done, so the next round retries them", not (d2 & {"lq0", "lq1", "lq2"}))
    calls.clear()
    ownseq = iter([("p", 0), ("h", 0)]); mvd = []
    o = one_round(lq[:2], now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": (calls.append(1), next(ownseq))[1],
                  mv=lambda r, n: (mvd.append(n), ("MOVED", "x"))[1], done=set())
    ok("a row that picked its own slot does not memo: the next row still picks and moves", len(calls) == 2 and mvd == ["h"])
    # L6 3 Dec (XO): rows queued on a host over the hold
    global LAST_LOADS, LAST_HOLD
    _note_loads("# 1 b (score 15 min) [load5 worker_a=60.5 worker_b=128.2 hold 90] of queue/deps b=1/2")
    ok("loads + hold parsed from slotpick's pick line", LAST_LOADS == {"worker_a": 60.5, "worker_b": 128.2} and LAST_HOLD == 90.0 and host_hot("worker_b") and not host_hot("worker_a"))
    _note_loads("slotpick: HOLD: LOAD-HOLD 90: load5 worker_a=95.0 worker_b=99.0; every read host is over")
    ok("loads parsed from a HOLD line too", LAST_LOADS == {"worker_a": 95.0, "worker_b": 99.0} and host_hot("worker_a"))
    yh = [dict(base, tag="young-on-hot", slot="2", t=now - 45, launch_id="61"), dict(base, tag="young-on-cool", slot="h", t=now - 45, launch_id="62")]
    hmv = []
    o = one_round(yh, now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": ("k", 0),
                  mv=lambda r, n: (hmv.append((r["tag"], n)), ("MOVED", "x"))[1], done=set(), hot=lambda hn: hn == "worker_b")
    ok("a row queued 45 s on a host over the hold moves to an empty slot on a host under it; a 45 s row on a cool host stays young",
       hmv == [("young-on-hot", "k")] and "over the hold" in o[0][2])
    o = one_round(yh[:1], now, poll=lambda ts: {t: "QUEUED" for t in ts}, pick=lambda h, s="": ("HOLD", None),
                  mv=lambda r, n: (hmv.append(n), ("MOVED", "x"))[1], done=set(), hot=lambda hn: True)
    ok("every host over the hold: the hot-host row STAYs (HOLD), not moved", o[0][0] == "STAY" and len(hmv) == 1)
    LAST_LOADS, LAST_HOLD = {}, None
    ok("no pick line seen yet = no host is hot (young rows keep the 120 s rule)", not host_hot("worker_b"))
    # L6 3 Dec: a test head built on the current PR head is not stale; an unresolvable row sha is never cancelled
    ok("test head containing the PR head -> not stale", head_check("cover15162cwm-11f1ca06-l", head=lambda n: "16e786c7" + "0" * 32, anc=lambda h, r: True) is None)
    ok("row sha not containing the PR head -> stale", (head_check("cover15162cwm-11f1ca06-l", head=lambda n: "16e786c7" + "0" * 32, anc=lambda h, r: False) or ("",))[0] == "stale")
    ok("row sha unresolvable here (an old PR head) -> stale, as before", (head_check("cover15162cwm-11f1ca06-l", head=lambda n: "16e786c7" + "0" * 32, anc=lambda h, r: None) or ("",))[0] == "stale")
    ok("live: 11f1ca06 contains #85162's 16e786c7 (real git)", built_on("e6d92ed139c211212c882279b1c17d469e2eaf81", "11f1ca06") is True)
    ok("live: 20462d5d (main) does not contain 16e786c7", built_on("e6d92ed139c211212c882279b1c17d469e2eaf81", "20462d5d") is False)
    # L6 3 Dec (XO 04:0x): the prio pass, fed a lock listing
    global PRIO_LIVE_FLAG, PRIO_LOG
    fl0, lg0 = PRIO_LIVE_FLAG, PRIO_LOG
    td2 = tempfile.mkdtemp(prefix="l6-prio-"); PRIO_LIVE_FLAG = os.path.join(td2, "LIVE"); PRIO_LOG = os.path.join(td2, "p.jsonl")
    from datetime import datetime as _dt, timezone as _tz
    pn = 1_800_000_000
    def iso(m): return _dt.fromtimestamp(pn - m * 60, _tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    def ent(lane, sha, m): return json.dumps({"lane": lane, "purpose": f"remote-run {sha * 40}", "since_utc": iso(m)})
    lst1 = "\n".join(["SLOT b 9000", "HOLDER " + ent("prio", "1", 20), "WAITING " + ent("prio", "2", 50), f"NOW {pn}", "LOCKREAD-OK"])
    lst2 = "\n".join(["SLOT h 9000", "HOLDER " + ent("train-owner", "4", 40), f"NOW {pn}", "LOCKREAD-OK"])
    rd = lambda h: lst1 if h == "worker_a" else lst2
    prs = [dict(base, tag="tlrun-11111111-b", slot="b", sha="1" * 40, t=pn - 1300, launch_id="p1"),
           dict(base, tag="gatep-22222222-b", slot="b", sha="2" * 40, t=pn - 3000, launch_id="p2", script="/x/queue-X-gaterow.sh"),
           dict(base, tag="cvh-44444444-h", slot="h", sha="4" * 40, t=pn - 2400, launch_id="p3", script="/x/queue-X-gaterow.sh")]
    pmv = []
    po = prio_round(prs, pn, set(), poll=lambda ts: {t: "QUEUED" for t in ts}, mv=lambda r, n: (pmv.append((r["tag"], n)), ("MOVED", "x"))[1],
                    hc=lambda t: None, up=lambda sl: True, read=rd)
    ok("prio pass LOG-ONLY: the waiting prio row is PROPOSED b -> h and nothing is moved",
       [(k, t) for k, t, _ in po if k.startswith("PRIO-PROPOSE")] == [("PRIO-PROPOSE", "gatep-22222222-b")] and pmv == [])
    ok("prio pass: the running HOLDER (its record polled QUEUED) is never proposed", not any(t == "tlrun-11111111-b" for _, t, _ in po))
    ok("prio pass: each proposal is written with both lock texts", json.loads(open(PRIO_LOG).readline())["dst_lock"]["holder"]["lane"] == "train-owner")
    open(PRIO_LIVE_FLAG, "w").close()
    po = prio_round(prs, pn, set(), poll=lambda ts: {t: "QUEUED" for t in ts}, mv=lambda r, n: (pmv.append((r["tag"], n)), ("MOVED", "x"))[1],
                    hc=lambda t: None, up=lambda sl: True, read=rd)
    ok("prio pass LIVE: exactly the waiting row moves, to h", pmv == [("gatep-22222222-b", "h")] and any(k == "PRIO-MOVE" for k, _, _ in po))
    pmv.clear()
    po = prio_round(prs, pn, set(), poll=lambda ts: {t: "STARTED" for t in ts}, mv=lambda r, n: (pmv.append(n), ("MOVED", "x"))[1],
                    hc=lambda t: None, up=lambda sl: True, read=rd)
    ok("prio pass LIVE: a waiter whose record reads STARTED is never moved", pmv == [])
    po = prio_round(prs, pn, set(), poll=lambda ts: {t: "QUEUED" for t in ts}, mv=lambda r, n: (pmv.append(n), ("MOVED", "x"))[1],
                    hc=lambda t: None, up=lambda sl: True, read=lambda h: "" if h == "worker_b" else lst1)
    ok("prio pass: a failed lock read on either host = PRIO-ERROR and no move (fail closed)", pmv == [] and po[0][0] == "PRIO-ERROR")
    po = prio_round(prs, pn, set(), poll=lambda ts: {t: "QUEUED" for t in ts}, mv=lambda r, n: (pmv.append(n), ("MOVED", "x"))[1],
                    hc=lambda t: ("stale", "head moved"), up=lambda sl: True, read=rd)
    ok("prio pass: a stale PR head is PRIO-SKIP, never moved", pmv == [] and any(k == "PRIO-SKIP" for k, _, _ in po))
    PRIO_LIVE_FLAG, PRIO_LOG = fl0, lg0; shutil.rmtree(td2, ignore_errors=True)
    # XO 3 Dec MAJOR (retfix-4085331d-7 lost to a restart mid-move): launch first, cancel last, journal, reconcile.
    class Crash(Exception): pass
    def world(crash_at=None, copy_before_crash=True, start_original_after_launch=False, copy_reaches_lock=True):
        W = {"queued": {"orig-aaaaaaaa-b"}, "started": set(), "ended": set(), "recs": [], "n": 0}
        orig = dict(base, tag="orig-aaaaaaaa-b", slot="b", t=1000, launch_id="o1")
        W["recs"].append(orig)
        def launch(rec, slot):
            if crash_at == "launch" and not copy_before_crash: raise Crash()
            W["n"] += 1; nt = f"orig-aaaaaaaa-{slot or 'x'}{W['n']}"
            W["queued"].add(nt); W["recs"].append(dict(rec, tag=nt, slot=slot, t=int(time.time())))
            if start_original_after_launch: W["queued"].discard(rec["tag"]); W["started"].add(rec["tag"])
            if crash_at == "launch": raise Crash()
            return nt
        def patch(nt, rec):
            if crash_at == "patch": raise Crash()
        def on_lock(t):
            if crash_at == "on_lock": raise Crash()
            return copy_reaches_lock and t in W["queued"]
        def cancel(t, why):
            if crash_at == "cancel-before" and t == "orig-aaaaaaaa-b": raise Crash()
            ok_ = t in W["queued"]
            if ok_: W["queued"].discard(t); W["ended"].add(t)
            if crash_at == "cancel-after" and t == "orig-aaaaaaaa-b": raise Crash()
            return ok_
        def state(t): return "QUEUED" if t in W["queued"] else "STARTED" if t in W["started"] else "ENDED" if t in W["ended"] else "UNKNOWN"
        def mark(t, nt):
            if crash_at == "mark": raise Crash()
        return W, orig, dict(launch=launch, patch=patch, on_lock=on_lock, cancel=cancel, state=state, mark=mark)
    for cp in ["launch-nocopy", "launch", "patch", "on_lock", "cancel-before", "cancel-after", "mark", None]:
        jd = tempfile.mkdtemp(prefix="l6-mvj-")
        crash_at = "launch" if cp == "launch-nocopy" else cp
        W, orig, f = world(crash_at, copy_before_crash=(cp != "launch-nocopy"))
        try: move(orig, "z", launch=f["launch"], on_lock=f["on_lock"], cancel=f["cancel"], state=f["state"], jdir=jd, patch=f["patch"], mark=f["mark"])
        except Crash: pass
        live_mid = len(W["queued"]) + len(W["started"])
        reconcile_moves(W["recs"], jdir=jd, on_lock=lambda t: t in W["queued"], cancel=f["cancel"] if cp not in ("cancel-before", "cancel-after") else
                        (lambda t, w: (W["queued"].discard(t), W["ended"].add(t), True)[2] if t in W["queued"] else False), state=f["state"], mark=lambda t, nt: None)
        ok(f"killed at {cp or 'no crash'}: the row is never unqueued (mid {live_mid} copies, after reconcile exactly 1 queued, journal empty)",
           live_mid >= 1 and len(W["queued"]) + len(W["started"]) == 1 and not os.listdir(jd))
        shutil.rmtree(jd, ignore_errors=True)
    jd = tempfile.mkdtemp(prefix="l6-mvj-"); W, orig, f = world(start_original_after_launch=True)
    k, d = move(orig, "z", launch=f["launch"], on_lock=f["on_lock"], cancel=f["cancel"], state=f["state"], jdir=jd, patch=f["patch"], mark=f["mark"])
    ok("the original starts during the move: the copy is cancelled, the original runs (one copy)", k == "SKIP" and W["started"] == {"orig-aaaaaaaa-b"} and not W["queued"])
    W, orig, f = world(copy_reaches_lock=False)
    k, d = move(orig, "z", launch=f["launch"], on_lock=f["on_lock"], cancel=f["cancel"], state=f["state"], jdir=jd, patch=f["patch"], mark=f["mark"])
    ok("the copy never reaches a lock: the copy is cancelled, the original stays queued", k == "SKIP" and W["queued"] == {"orig-aaaaaaaa-b"})
    W, orig, f = world()
    order = []
    k, d = move(orig, "z", launch=lambda r, s_: (order.append("launch"), f["launch"](r, s_))[1], on_lock=lambda t: (order.append("lock"), f["on_lock"](t))[1],
                cancel=lambda t, w: (order.append("cancel:" + t), f["cancel"](t, w))[1], state=f["state"], jdir=jd, patch=f["patch"], mark=f["mark"])
    ok("order: launch, lock line, then cancel the original (never cancel first)", k == "MOVED" and order[:3] == ["launch", "lock", "cancel:orig-aaaaaaaa-b"])
    shutil.rmtree(jd, ignore_errors=True)
    # L6 4 Dec (the 23:06Z race): the original STARTED between the round's poll and the move -> no copy at all
    jd = tempfile.mkdtemp(prefix="l6-mvj-"); W, orig, f = world(); W["queued"].discard(orig["tag"]); W["started"].add(orig["tag"]); calls = []
    k, d = move(orig, "z", launch=lambda r, s_: (calls.append("launch"), f["launch"](r, s_))[1], on_lock=f["on_lock"],
                cancel=lambda t, w: (calls.append("cancel"), f["cancel"](t, w))[1], state=f["state"], jdir=jd, patch=f["patch"], mark=f["mark"])
    ok("the original started before the copy (re-read): no copy launched, nothing cancelled, journal empty",
       k == "SKIP" and calls == [] and W["n"] == 0 and W["started"] == {orig["tag"]} and not os.listdir(jd))
    W, orig, f = world(); W["queued"].discard(orig["tag"]); calls = []   # unreadable (UNKNOWN) at the re-read: no copy either
    k, d = move(orig, "z", launch=lambda r, s_: (calls.append("launch"), f["launch"](r, s_))[1], on_lock=f["on_lock"], cancel=f["cancel"],
                state=f["state"], jdir=jd, patch=f["patch"], mark=f["mark"])
    ok("the original is unreadable at the re-read: no copy launched", k == "SKIP" and calls == [] and "UNKNOWN" in d)
    shutil.rmtree(jd, ignore_errors=True)
    # L6 4 Dec (L9 follow-up): a PRIO-PRS row picks with its tag as SLOTPICK_TAGHINT (own memo); other rows are unchanged
    pf = tempfile.mktemp(prefix="l6-prio-"); open(pf, "w").write("# x\n15563 test\n")
    ok("prio_hint: l4r34p15563-ee256727-k names 15563; 155631 and a sha-like db8d025... do not", prio_hint("l4r34p15563-ee256727-k", pf) == "l4r34p15563-ee256727-k"
       and prio_hint("cover155631-aaaaaaaa-b", pf) == "" and prio_hint("cover15564-06ca8c2a-b", pf) == "")
    os.environ["SLOTPICK_PRIO_FILE"] = pf; calls2 = []
    def pk(h, s="", hint=""): calls2.append(hint); return ("HOLD", None)
    one_round([dict(base, tag="cover15434-aaaaaaaa-b", slot="b", t=now - 600, launch_id="p1"),
               dict(base, tag="l4r34p15563-ee256727-k", slot="k", t=now - 600, launch_id="p2"),
               dict(base, tag="cover15540-bbbbbbbb-b", slot="b", t=now - 600, launch_id="p3")], now,
              poll=lambda ts: {t: "QUEUED" for t in ts}, pick=pk, mv=lambda r, n: ("MOVED", "x"), done=set(), hc=lambda r: None,
              up=lambda s: True, hot=lambda h: False)
    os.environ.pop("SLOTPICK_PRIO_FILE", None); os.remove(pf)
    ok("a PRIO row picks with its tag hint, apart from the paced memo (2 picks: '' then the tag; the third row reuses '')",
       calls2 == ["", "l4r34p15563-ee256727-k"])
    # anti-churn on the empty-slot rule
    mvd2 = []
    o = one_round([dict(base, tag="moved-once-aaaaaaaa-p", slot="p", t=now - 600, launch_id="m1", moves=1)], now, poll=lambda ts: {t: "QUEUED" for t in ts},
                  pick=lambda h, s="": ("2", 0), mv=lambda r, n: (mvd2.append(n), ("MOVED", "x"))[1], done=set())
    ok("anti-churn: a row moved once is not moved again within 30 min of its last move", mvd2 == [] and o[0][0] == "STAY" and "last move" in o[0][2])
    print("SLOT-MOVER-TEST " + ("PASS" if bad == 0 else f"FAIL ({bad})")); return 1 if bad else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    try:
        done = set(open(DONE_FILE).read().split())
    except OSError:
        done = set()
    t0 = time.time()
    _rc = {}; _rs = ruled_tags(counts=_rc)
    log("RULED-SKIP set: %d tag(s); by class: %s" % (len(_rs), " ".join("%s=%d" % kv for kv in sorted(_rc.items())) or "none"))
    while True:
        try:
            recs = load(); bytag = {r["tag"]: r for r in recs}; lost = []
            try: tl = [l.strip() for l in open(f"{RR}/tags-interim.txt").read().splitlines()[-300:] if l.strip()]
            except Exception: tl = []
            norec = sorted({t for t in tl if t not in bytag})
            _t0 = time.time()
            for _k, _t, _w in reconcile_moves(recs): log(f"{_k} {_t} {_w}")   # a move a killed mover left half done
            _res = one_round(recs, int(time.time()), done=done, norec=norec)
            try: _res += prio_round(recs, int(time.time()), done)
            except Exception as e: _res.append(("PRIO-ERROR", "-", f"{type(e).__name__}: {str(e)[:160]}"))
            log(f"ROUND secs={int(time.time() - _t0)} lines={len(_res)}")
            for kind, tag, why in _res:
                if kind != "DONE":
                    log(f"{kind} {tag} {why}")
                if kind == "MOVE-LOST":
                    f, own = record_lost(bytag[tag], why); lost.append((tag, own, f))
                    log(f"MOVE-LOST-NOTIFY owner={own} tag={tag} file={f}")
            with open(DONE_FILE + ".new", "w") as f: f.write("\n".join(sorted(done)) + "\n")
            os.replace(DONE_FILE + ".new", DONE_FILE)
        except Exception as e:
            log(f"ROUND-ERROR {type(e).__name__}: {str(e)[:200]}")
            lost = []
        if lost:  # XO 1 Dec: exit so L6's session is notified now and relays each loss to its owner (then re-arms the mover)
            log("MOVER-EXIT-6 for MOVE-LOST relay: " + " ".join(f"{t}->{o}" for t, o, _ in lost)); sys.exit(6)
        if "--once" in sys.argv:
            break
        if time.time() - t0 > CAP_S:
            log("MOVER-CAP re-arm"); sys.exit(5)
        time.sleep(PERIOD_S)
