#!/usr/bin/env python3
"""guest-intake.py (L6 4 Dec, Program C C-A1). ONE pass; a timer runs it every 2 min. For every open PR by a listed guest:

  refused   the cheap refusals, before any machine time: draft, `hold`, not on main, fork (guest_gate.verdict), then
            conflicts with main or no tests-lane fix (rebase) (guest_gate.git_refusal). Nothing is launched.
  waiting   ready, but the caps (rr/GUEST-CAPS: inflight = guest changes armed at their current head and still open;
            rows = guest rows running) or the hosts are full: it waits its turn, oldest PR first.
  armed     its arm was launched at the current head (arm-guest.sh, the host's guest lock); autocover launches its covers,
            which slot_tier puts in the guest tier.
An unlisted author's PR gets only its `refused` verdict. A new head cancels the old head's QUEUED guest rows (a started row is never killed) and stops a not-yet-started arm.
Each PR's state goes to guest-state/verdict/<PR>.json (written on change) for L9's C-A2 comment; one log line per change
to guest-state/intake.log. GUEST_INTAKE_DRY=1 decides and logs but launches and cancels nothing (fixture).
"""
import fcntl, glob, json, os, re, subprocess, sys, time
import importlib.util as iu

HERE = os.path.dirname(os.path.abspath(__file__))
sp = iu.spec_from_file_location("guest_gate", os.path.join(HERE, "guest_gate.py")); gg = iu.module_from_spec(sp); sp.loader.exec_module(gg)
RR, ST, DRY = gg.RR, gg.ST, os.environ.get("GUEST_INTAKE_DRY") == "1"
FLEET_LOCKS = dict(x.split("=", 1) for x in os.environ.get(
    "GUEST_INTAKE_FLEET_LOCKS", "worker_a=/tmp/l6-arm_worker-par-i1 worker_b=/tmp/l6-arm_worker-par-i2").split())
GUEST_LOCK = dict(zip(("worker_a", "worker_b"), gg.GUEST_LOCKS))
now = time.strftime("%H:%M:%SZ", time.gmtime())
GRACE_S = int(os.environ.get("GUEST_INTAKE_GRACE_S", "1200"))   # arm (~5 min) + autocover pass (<= ~11 min) + margin
# L6 5 Dec (XO, DoD-C1 item 1 (c)): the signer's scripts-only T reasons name the gate rows a guest head still needs
# ("... needs a green gate row T:<label> at this head gate=<path>[+<arg>...] (...)"); the signer also lists those tokens,
# from its full reason list, as "gates" in its skip-cache entry, with the head it judged as "H" (L9, 5 Dec). The service
# launches them: only from an entry whose H is the PR's CURRENT head, only gaterow-allowlisted tokens, only gates with no
# launch record at this head yet.
SIGNER_CACHE = os.environ.get("GUEST_SIGNER_CACHE", "/var/tmp/lane-nine/skip-cache.json")
COVERSPLIT = os.environ.get("GUEST_COVERSPLIT", f"{RR}/queue-X-coversplit.sh")
GATE_TOK = re.compile(r"^(scripts|Documentation|deploy|docs|\.claude)/[A-Za-z0-9._/-]+\.(sh|py)(\+[A-Za-z0-9._=:,/-]+)*$")


def log(m):
    os.makedirs(ST, exist_ok=True)
    with open(f"{ST}/intake.log", "a") as f:
        f.write(f"{now} {m}\n")


def rows_at(pr, head):
    """L6 17 Dec (observer watchdog, #87203): every train row at this exact head (automatic l6one/cover/gated rows included,
    whatever their tag), read-only from the train's state.db, so the verdict shows what ran and how it ended."""
    try:
        import sqlite3
        c = sqlite3.connect("file:/home/reviewer/train-v3/state.db?mode=ro", uri=True, timeout=5)
        out = []
        for tag, st, rc, steps in c.execute("SELECT tag, state, rc, steps FROM rows WHERE pr = ? AND sha = ? ORDER BY launched_at", (int(pr), head)):
            try:
                stp = [[a, b] for a, b in json.loads(steps or "[]")]
            except (ValueError, TypeError):
                stp = []
            out.append({"tag": tag, "state": st, "rc": rc, "steps": stp})
        c.close()
        return out
    except Exception:
        return None


def put(pr, head, state, reason, **kw):
    r = rows_at(pr, head)
    if r is not None:
        kw.setdefault("rows", r)
    p = f"{ST}/verdict/{pr}.json"
    try:
        old = json.load(open(p))
    except (OSError, ValueError):
        old = {}
    new = {"pr": pr, "head": head, "state": state, "reason": reason, **kw}
    if {k: old.get(k) for k in new} != new:
        new["since_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        gg._write(p, json.dumps(new))
        log(f"#{pr} {head[:8]} {state}: {reason}")


def free(lock):
    try:
        with open(lock, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); fcntl.flock(f, fcntl.LOCK_UN)
        return True
    except BlockingIOError:
        return False


def open_by_any(path):
    """Read-only: does any process hold `path` open (a fleet arm holds its lock file open for the whole arm)? Never flocks."""
    for fd in glob.glob("/proc/[0-9]*/fd/*"):
        try:
            if os.readlink(fd) == path:
                return True
        except OSError:
            pass
    return False


# L6 12 Dec (optimiser YES 04:1xZ): worker_a was stopped for good (Captain 02:22Z; flag /var/tmp/lane-nine/HOST-STOPPED-worker_a,
# the signer's). A marker armed-<PR>-<h8> naming a stopped host is NOT armed (its arm reads NOT-RUN), so the head is armed
# again; host_for_guest never returns a stopped host (SLOTPICK-AVOID was already read); with no host left, the head waits and
# is logged, never sent to a stopped host. In plain English: a guest's arm on a switched-off machine does not count.
HOST_STOPPED_DIR = os.environ.get("GUEST_INTAKE_HOST_STOPPED_DIR", "/var/tmp/lane-nine")


def host_stopped(h):
    return bool(h) and os.path.exists(f"{HOST_STOPPED_DIR}/HOST-STOPPED-{h}")


def marker_live(path):
    try:
        h = open(path).read().split()
    except OSError:
        return False
    return not (h and host_stopped(h[0]))


# L6 12 Dec (guest-arm strand, #86298 9afd0b67 2 h 40 min): a marker older than STALE_S with no live arm unit and no
# "ARM <PR> head=<h8>" line in arm_worker/run-<PR>-par.log is NOT armed: it is logged, moved to rr/retired/ with a stamp, and
# the head is armed again. In plain English: a marker left by an arm that never ran no longer blocks the head.
HA = os.environ.get("GUEST_HA", "/var/tmp/example-lane/arm_worker")
STALE_S = 600


def marker_stale(n, h8, path):
    try:
        age = int(time.time() - os.path.getmtime(path))
    except OSError:
        return False
    if age <= STALE_S or unit_active(f"l6-guestarm-{n}-{h8}"):
        return False
    try:
        if re.search(rf"^({n} )?ARM {n} head={h8}", open(f"{HA}/run-{n}-par.log", errors="replace").read(), re.M):
            return False
    except OSError:
        pass
    dst = f"{RR}/retired/{os.path.basename(path)}.stale-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
    try:
        if DRY:
            dst = f"(DRY: not moved, would be {dst})"
        else:
            os.makedirs(f"{RR}/retired", exist_ok=True); os.replace(path, dst)
    except OSError as e:
        dst = f"(move failed: {type(e).__name__})"
    log(f"STALE-MARKER #{n} {h8} (age {age}s, no unit, no ARM line): not armed; marker -> {dst}")
    return True


def host_for_guest():
    """A host whose guest lock is free AND that has a free fleet arm lock (so no fleet arm is waiting there)."""
    try:
        avoid = open(f"{RR}/SLOTPICK-AVOID").read().split()
    except OSError:
        avoid = []
    for h in ("worker_a", "worker_b"):
        if h in avoid or host_stopped(h):
            continue
        if free(GUEST_LOCK[h]) and not all(open_by_any(f"{FLEET_LOCKS[h]}.{k}") for k in "abcd"):
            return h
    return None


def unit_active(unit):
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit], timeout=30).returncode == 0


def busy(n, head):
    """Amendment 5 (XO 4 Dec): an armed guest head counts against the in-flight cap only while it uses a machine: its arm
    unit is running, it was armed less than GRACE_S ago (the arm-to-covers gap: autocover launches the covers on its next
    pass), or one of its guest rows (rows.tsv at this head, launch record < 24 h) is queued or running (not ENDED).
    A head whose rows all ended, red or green, is not counted. Unreadable row states count as busy (fail closed)."""
    h8 = head[:8]
    if unit_active(f"l6-guestarm-{n}-{h8}"):
        return True
    try:
        if time.time() - os.path.getmtime(f"{ST}/armed-{n}-{h8}") < GRACE_S:
            return True
    except OSError:
        pass
    try:
        rows = [l.split("\t") for l in open(f"{ST}/rows.tsv") if l.strip()]
    except OSError:
        rows = []
    tags = [r[0] for r in rows if len(r) >= 3 and r[2] == str(n) and r[1][:8] == h8]
    tags = [t for t in dict.fromkeys(tags) if os.path.exists(f"{gg.LAUNCH}/{t}.json")
            and time.time() - os.path.getmtime(f"{gg.LAUNCH}/{t}.json") < 24 * 3600]
    if not tags:
        return False
    try:
        st = gg._row_states(tags)
    except Exception:
        return True
    return any(st.get(t) != "ENDED" for t in tags)


def cancel_old(pr, old8):
    rows = [l.split("\t") for l in open(f"{ST}/rows.tsv")] if os.path.exists(f"{ST}/rows.tsv") else []
    tags = [r[0] for r in rows if len(r) >= 3 and r[2] == str(pr) and r[1][:8] == old8]
    gg._write(f"{ST}/stop-{pr}-{old8}", "head moved\n")
    for t in tags:
        if DRY:
            log(f"#{pr} DRY would cancel queued {t}"); continue
        r = subprocess.run(["bash", f"{RR}/ec2-cancel-queued.sh", t], capture_output=True, text=True, timeout=180)
        log(f"#{pr} new head: cancel {t}: {(r.stdout + r.stderr).strip().splitlines()[-1:] or ['?']}")


def signer_gates(n, head):
    """Gate tokens the signer names for PR n ("gates" in its skip-cache entry), ONLY when that entry was computed at `head`
    (its "H"). None = the cache is unreadable; [] = nothing to launch (no entry, another head, no token, a bad token)."""
    try:
        c = json.load(open(SIGNER_CACHE)).get(str(n)) or {}
    except (OSError, ValueError):
        return None
    if c.get("H") != head:
        return []
    g = c.get("gates")
    if not isinstance(g, list):
        return []
    return list(dict.fromkeys(t for t in g if isinstance(t, str) and GATE_TOK.match(t) and ".." not in t))


# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): while rr/GATES34-SCHEDULED or rr/GATESC-SCHEDULED exists, rr/gates34.py drops the scheduled gates from a guest head's
# list (CUT3-KEEP.txt and own-suite edits keep them); each decision is one intake.log line. Both absent: the list is untouched and
# the helper is never loaded. Any helper error keeps the list (fail toward running).
def g34_filter(n, head, toks):
    if not toks or not (os.path.exists(os.environ.get('GATES34_SCHEDULED_FILE') or f'{RR}/GATES34-SCHEDULED')
                        or os.path.exists(os.environ.get('GATESC_SCHEDULED_FILE') or f'{RR}/GATESC-SCHEDULED')):
        return toks
    try:
        import importlib.machinery
        h = importlib.machinery.SourceFileLoader('gates34', os.environ.get('GATES34_HELPER') or f'{RR}/gates34.py').load_module()
        kept, logs = h.filter_tokens(n, head, None, toks)
    except Exception as e:
        log(f'#{n} {head[:8]} GATES34-ERROR {type(e).__name__}: every gate kept'); return toks
    for l in logs:
        log(f'#{n} {head[:8]} {l}')
    return kept


def launched(head, tok):
    """A launch record at this head whose args name the gate token (multi-gate args are shell-escaped: '\\ ' read as ' ')."""
    for f in glob.glob(f"{gg.LAUNCH}/*-{head[:8]}-*.json"):
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        if d.get("sha") == head and tok in d.get("args", "").replace("\\ ", " ").split():
            return True
    return False


# XO GO (b2), observer 17:21: the guest pick waits for a slot inside the pass instead of one try per pass. slotdefault.sh re-picks
# every 60 s and counts in 60 s steps, so a wait is a multiple of 60. ONE budget for the WHOLE intake pass (review H1: a budget per
# PR let three armed PRs wait 720 s and reach the unit's timeout 900, which kills a launch midway): gate_rows starts no coversplit
# call after GATE_ROWS_START_S of its own wall time (CLOCK counts the picks and launches too, review M1), and a call's gates wait
# at most half of what is left (hold_wait), so the last call ends well inside the pass. A gate not reached, or still HELD after its
# wait, is logged with its reason and retried on the next pass, as before.
HOLD_WAIT_GATE_S, GATE_ROWS_START_S = 120, 300
# Review H1 (gst2k): a wait is only what is left AFTER one no-wait try (TRY_RESERVE_S) for every armed PR still to come, so
# every PR gets a slot try each pass before any PR waits; the waits go to the first PRs only while the budget allows it.
TRY_RESERVE_S = 40
CLOCK = time.monotonic


def wait_split(n, left=GATE_ROWS_START_S):
    """(k, w): the FIRST k of a PR's n gates wait up to w s each for a slot (a multiple of 60, at most 120, k * w <= left / 2);
    the other n - k try once, in a second coversplit call. Observer 17:34: with one wait for all n gates, 3+ gates got 0 s, the
    one-try-per-pass case (b2) fixed. With the whole 300 s left: 1 gate -> (1, 120); 2 or more -> (2, 60)."""
    if n <= 0 or left <= 0:
        return 0, 0
    b = int(left // 2)
    for k in (min(n, 2), 1):
        w = min(HOLD_WAIT_GATE_S, b // k // 60 * 60)
        if w > 0:
            return k, w
    return 0, 0


def hold_wait(n, left=GATE_ROWS_START_S):
    """The wait the first gate of n gets (wait_split's w); kept for the stubs and logs."""
    return wait_split(n, left)[1]


def gate_rows(armed):
    """(c) For each ARMED guest head: launch, in the guest tier (slot_tier/row_gate put the row there and enforce the guest rows
    cap), one coversplit row per signer-named gate that has no launch record at this head. One 300 s budget per pass ((b2)):
    every PR gets one try (TRY_RESERVE_S reserved for each PR still to come); what is left lets the first k <= 2 gates of a PR
    wait (wait_split; the rest try once in a second coversplit call). A row still HELD, or CAP, is logged with its reason and
    retried on the next pass. Every step prints its GATE-CMD line
    (L6_GATEROW_CMDLINE=1) for the signer's credit. A fleet PR never reaches here (main() takes only non-fleet authors)."""
    t0 = CLOCK(); work = []
    for x in armed:
        n, head = x["number"], x["headRefOid"]
        toks = signer_gates(n, head)
        if toks is None:
            return log(f"gate rows: signer cache {SIGNER_CACHE} unreadable: no gate row this pass")
        # L6 12 Dec (Captain #3/#4 via optimiser: GATES34): the signer-named gates (its NOT-RUN reasons) pass the scheduled-gates filter, as autocover's do.
        toks = g34_filter(n, head, toks)
        todo = [t for t in toks if not launched(head, t)]
        if todo:
            work.append((n, head, todo))
    for j, (n, head, todo) in enumerate(work):
        left = GATE_ROWS_START_S - (CLOCK() - t0)
        wait_left = left - TRY_RESERVE_S * (len(work) - j - 1)
        if left <= 0:
            log(f"#{n} {head[:8]} gate rows: pass budget ({GATE_ROWS_START_S} s) spent; {' '.join(todo)} retry next pass"); continue
        if DRY:
            log(f"#{n} {head[:8]} DRY would launch gate rows: {' '.join(todo)}"); continue
        k, w = wait_split(len(todo), wait_left)
        parts = [(todo[:k], w), (todo[k:], 0)] if k else [(todo, 0)]
        for i, (grp, gw) in enumerate(parts):
            if not grp:
                continue
            if i and GATE_ROWS_START_S - (CLOCK() - t0) <= 0:
                log(f"#{n} {head[:8]} gate rows: pass budget ({GATE_ROWS_START_S} s) spent; {' '.join(grp)} retry next pass"); break
            env = {e: v for e, v in os.environ.items() if e != "L6_SLOT"}
            env.update(SLOTPICK_HOLD_WAIT_S=str(gw), L6_GATEROW_CMDLINE="1")
            try:
                r = subprocess.run(["bash", COVERSPLIT, str(n), head, " ".join(grp), f"gst{n}"], capture_output=True, text=True,
                                   timeout=600, env=env)
                out = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith("COVERSPLIT ")] or ["no COVERSPLIT line"]
            except subprocess.TimeoutExpired:
                out = ["coversplit timed out (600 s); unlaunched gates retry next pass"]
            for l in out:
                log(f"#{n} {head[:8]} gate row: {l[:400]}")   # review L1: 220 cut the hold reason


def main():
    fleet = gg._logins("FLEET-LOGINS")   # every non-fleet author gets a verdict file (an unlisted one: refused, nothing runs)
    if not fleet:
        return log("INTAKE-STOP rr/FLEET-LOGINS unreadable or empty: no guest is armed or lifted until it is fixed")
    prs = sorted((x for x in gg.snapshot(fresh=True) if x["author"]["login"] not in fleet), key=lambda x: x["number"])
    caps = gg.caps(); ready = []
    for x in prs:
        n, head = x["number"], x["headRefOid"]
        hp = f"{ST}/head-{n}"
        last = open(hp).read().strip() if os.path.exists(hp) else ""
        if last and last != head:
            cancel_old(n, last[:8])
        if last != head:
            gg._write(hp, head + "\n")
        k, why = gg.verdict(x)
        if k != "GUEST":
            put(n, head, "refused", why); continue
        why = gg.git_refusal(n, head)
        if why:
            put(n, head, "refused", why); continue
        ready.append(x)
    armed = [x for x in ready if marker_live(f"{ST}/armed-{x['number']}-{x['headRefOid'][:8]}")
             and not marker_stale(x["number"], x["headRefOid"][:8], f"{ST}/armed-{x['number']}-{x['headRefOid'][:8]}")]
    for x in armed:
        put(x["number"], x["headRefOid"], "armed", "arm launched at this head; covers follow in the guest tier")
    gate_rows(armed)
    inflight = sum(1 for x in armed if busy(x["number"], x["headRefOid"]))   # Amendment 5: a finished head uses no machine
    try:
        rows = gg.guest_rows_running()
    except Exception as e:   # cannot count guest rows: arm nothing this pass (fail closed)
        rows = caps["rows"]; log(f"rows running unreadable ({type(e).__name__}: {e}): no guest armed this pass")
    pos = 0
    for x in ready:
        n, head = x["number"], x["headRefOid"]
        if x in armed:
            continue
        pos += 1
        if inflight >= caps["inflight"] or rows >= caps["rows"]:
            put(n, head, "waiting", f"guest caps full (in flight {inflight}/{caps['inflight']}, rows {rows}/{caps['rows']})", queue_pos=pos)
            continue
        h = host_for_guest()
        if not h:
            put(n, head, "waiting", "no host has a free guest arm lock beside a free fleet arm lock", queue_pos=pos); continue
        if DRY:
            log(f"#{n} {head[:8]} DRY would arm on {h}")
        else:   # L6 12 Dec: autoarm's form. The marker goes down BEFORE the start (a busy lock exits 4 in milliseconds, so a
            # marker written after the start would land after the unit's rm); the unit removes it on rc 4, a failed start here.
            mk = f"{ST}/armed-{n}-{head[:8]}"; gg._write(mk, f"{h}\n")
            try:
                subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit=l6-guestarm-{n}-{head[:8]}",
                                "bash", "-c", 'bash "$0" "$1" "$2" "$3"; rc=$?; [ $rc = 4 ] && rm -f -- "$4"; exit $rc',
                                f"{HERE}/arm-guest.sh", h, str(n), head, mk], timeout=60, check=True)
            except Exception:
                if os.path.exists(mk):
                    os.remove(mk)
                log(f"#{n} {head[:8]} GUEST-ARM-START-FAIL on {h}: marker removed"); raise
        if DRY:
            gg._write(f"{ST}/armed-{n}-{head[:8]}", f"{h}\n")
        put(n, head, "armed", f"arm launched on {h}; covers follow in the guest tier")
        inflight += 1; rows += 1


XO_HOLD_RE = re.compile(r"^\s*held by XO\b", re.I)


def xo_held(p):
    """L6 5 Dec (XO GO (b), observer): a held fleet PR whose train-hold carries an XO-hold comment (a PR comment whose FIRST
    line starts "held by XO", e.g. #85423 "held by XO: merges after kit #1421 ...") is not a hand lift due now, so it does not
    stop the guest lift. Any gh error reads as NOT XO-held (fails closed: the hand-lift-first stop stays)."""
    try:
        r = subprocess.run(["gh", "api", "--paginate", f"repos/ExampleOrg/sample_project/issues/{p}/comments", "-q", '.[].body | split("\\n")[0]'],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and any(XO_HOLD_RE.match(l) for l in r.stdout.splitlines())


def auto_lift(snap, caps):
    """C-A1 (XO HIGH): train-hold is lifted automatically for a guest PR, one per merge, in queue order. Only when (a) no guest
    PR is already lifted and unmerged in the main queue, (b) every queue line ahead of it is unheld (a held fleet PR ahead
    keeps its hand lift and goes first: the fleet's order is never changed), (c) it is a GUEST verdict now and (d) the guest
    caps are not 0 (release window). It keeps its place (lift.sh after the PR ahead of it, or front)."""
    q = os.environ.get("GUEST_LIFT_Q", f"{RR}/automerge-queue.txt")
    try:
        order = [l.split()[0] for l in open(q) if l.strip() and not l.lstrip().startswith("#")]
    except OSError:
        return
    by = {str(x["number"]): x for x in snap}
    guests = gg._logins("GUESTS")
    held = lambda p: "train-hold" in {l.get("name") for l in (by.get(p) or {}).get("labels") or []}
    # L8 5 Dec (close (2)): a fleet PR whose head branch a guest pushed is a guest change too (gg.verdict reads the push record)
    isg = lambda p: (by.get(p) or {}).get("author", {}).get("login") in guests or (p in by and gg.verdict(by[p])[0] == "GUEST")
    up = [p for p in order if isg(p) and not held(p)]
    if up:
        return log(f"lift: guest #{up[0]} is lifted and not merged yet; the next guest lift waits for its merge")
    for i, p in enumerate(order):
        if p not in by:
            return log(f"lift: queue line #{p} is not an open PR in the snapshot; no guest lift this pass")
        if not held(p):
            continue
        if not isg(p):   # a held fleet PR is next: its hand lift comes first (L6 5 Dec, XO MINOR: say so, never silent)
            if xo_held(p):   # ... unless an XO hold keeps it held on purpose (XO GO (b) 5 Dec): skip it, look further
                log(f"lift: held fleet PR #{p} carries an XO hold comment; not a hand lift due now, looking past it")
                continue
            return log(f"lift: held fleet PR #{p} is next in queue; its hand lift comes first, no guest lift this pass")
        k, why = gg.verdict(by[p])
        if k != "GUEST" or caps["inflight"] == 0:
            return log(f"lift: guest #{p} next in queue but not lifted ({why if k != 'GUEST' else 'guest caps are 0'})")
        after = order[i - 1] if i else "front"
        if DRY:
            return log(f"lift: DRY would lift guest #{p} after {after}")
        r = subprocess.run(["bash", os.environ.get("GUEST_LIFT", f"{RR}/lift.sh"), p, after], capture_output=True, text=True, timeout=120)
        return log(f"lift: guest #{p} after {after} rc={r.returncode}: {' | '.join((r.stdout + r.stderr).strip().splitlines())[:300]}")


if __name__ == "__main__":
    os.makedirs(ST, exist_ok=True)
    with open(f"{ST}/.intake.lock", "a") as lk:
        try:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("another intake pass is running")
        main()
        if gg._logins("FLEET-LOGINS"):
            auto_lift(gg.snapshot(), gg.caps())
