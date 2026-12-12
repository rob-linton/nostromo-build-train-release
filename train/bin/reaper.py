#!/usr/bin/env python3
"""reaper.py: end rows that test a commit their change has left behind (WP5).

The signer reads only rows at a change's CURRENT head (lane 9, 6 Dec: "a row at an old head cannot change a verdict"),
so a row at a replaced head, or for a change that merged or closed, spends a slot on a result nobody can use. Today
only queued cover and gate rows are cancelled; a started row runs to its end. The white paper measured 45.7% of
sampled slot-hours on commits later replaced.

It never launches or moves anything. It ends a row with the fleet's own tools:
  queued  -> rr/ec2-cancel-queued.sh <tag>             (refuses a row that already started)
  running -> rr/ec2-stop-started.sh <tag> <reason>     (TERM, 180 s grace; log stamped NOT-RUN stopped-superseded:
                                                         void, never red; refuses pp-protect rows)

Mode is the content of <STATE>/REAPER-MODE: "dry" (default: decide and record, end nothing), "queued" (cancel queued
rows only) or "all". <STATE>/REAPER-OFF present = do nothing at all. Changing mode needs no restart.

A row is superseded only when ALL hold:
  1. its tag family is not on the never list (unions, proofs, cut rows, sync checks, solo measurements, pp-protect);
  2. its change is known and the row's commit is not the change's current head, not pinned in a merge queue, and not
     the current head of any other open change;
  3. evidence that the result is dead: the change is MERGED or CLOSED; or the row's commit was seen as that change's
     head and has been replaced (rule "head"); or a row with the same stem exists at the current head, i.e. the fleet
     already re-ran this gate (rule "twin"). REAPER_RULE=twin requires the twin; REAPER_RULE=head accepts either.
  4. the head move is older than GRACE_S, the row is not within its last stretch, and a fresh read of the change from
     GitHub, made just before acting, agrees.
Any read that fails (GitHub, the store, a host) means: do nothing this round.

usage: reaper.py [--once] [--dry-run]     (--dry-run forces dry mode whatever the mode file says)
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T   # noqa: E402

ROUND = int(os.environ.get("TRAIN_REAPER_ROUND", "60"))
GRACE_S = int(os.environ.get("TRAIN_REAPER_GRACE_S", "180"))          # wait this long after a head move
MIN_AGE_S = int(os.environ.get("TRAIN_REAPER_MIN_AGE_S", "90"))       # never act on a row younger than this
MAX_ACTS = int(os.environ.get("TRAIN_REAPER_MAX_ACTS", "6"))          # rows ended per round, at most
# L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): 0 = off. The signer reads only current-head rows, so a row at a replaced head is void
# however far it got; 72 h of the store had 18 rows / 6.7 row-hours kept by the old 0.85 after their head moved.
NEAR_DONE = float(os.environ.get("TRAIN_REAPER_NEAR_DONE", "0"))      # leave a row past this share of its kind's p90 run (0 = never)
# L6 12 Dec (observer YES ~09:00Z to points 1-5; the 6 Dec red-reproduction exemption withdrawn; v2: never-list from REAPER-NEVER only).
# L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): a replaced head of an OPEN change is ended AT ONCE (the confirm() GitHub read just
# before acting is the guard). The 180 s grace plus the 60 s round held every such row 188-305 s after the move (72 h: 124 rows ended,
# median 213 s late). GRACE_S and MIN_AGE_S still apply to MERGED/CLOSED changes.
REPLACED_GRACE_S = int(os.environ.get("TRAIN_REAPER_REPLACED_GRACE_S", "0"))
REPLACED_MIN_AGE_S = int(os.environ.get("TRAIN_REAPER_REPLACED_MIN_AGE_S", "0"))
MAX_WAITER_ACTS = int(os.environ.get("TRAIN_REAPER_MAX_WAITER_ACTS", "10"))   # local slot waiters cancelled per round, at most
RULE = os.environ.get("TRAIN_REAPER_RULE", "head")
STALE_FACTS_S = 300
# usual 90th-percentile run in minutes by kind (white paper table 8); the store's own history replaces these when it has 30 rows
P90_MIN = {"cover": 22, "gate": 22, "gated": 38, "lane": 40, "vector": 88, "tests-lane": 149, "other": 63, "sim": 40}

NEVER = re.compile(
    r"^(l9|l6-union|syncmo|l\d+smo|cr[a-z0-9]|gatedr\d|cut\d|l1sl|l6vbc|rc\d|pre-|intpp|c\d+dry|l\d+so\d|sim)")
NEVER_KINDS = {"union", "release", "sim"}
LANE_LEFT = "lane row launched after its commit stopped being the head, or the move time is not on record: left"
# L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): gatedw/gatedx/gatednx/gatedwb rows (queue-X-gated-nx.sh) are launched at the head too;
# the old "^(cover|gatefsc|gatecfsc|gate|gated)\d" missed them, so they fell to the lane rule and were "left".
BY_CONSTRUCTION = re.compile(r"^(cover|gate[a-z]{0,4})\d")
CLONES = [os.path.expanduser(p) for p in ("~/src/sample_project6", "~/src/sample_project")]
_contains_cache = {}


def contains(head, sha8):
    """Does the commit named by sha8 contain <head>? True / False / None (cannot tell). Read-only git in the fleet's clones."""
    key = (head, sha8)
    if key in _contains_cache:
        return _contains_cache[key]
    ans = None
    for g in CLONES:
        rc, out, _ = T.run(["git", "-C", g, "rev-parse", "--verify", "-q", sha8 + "^{commit}"], timeout=20)
        if rc != 0 or not out.strip():
            continue
        rc2, _, _ = T.run(["git", "-C", g, "cat-file", "-e", head + "^{commit}"], timeout=20)
        if rc2 != 0:
            continue
        rc3, _, _ = T.run(["git", "-C", g, "merge-base", "--is-ancestor", head, out.strip()], timeout=30)
        if rc3 in (0, 1):
            ans = rc3 == 0
            break
    if ans is not None:
        _contains_cache[key] = ans
    return ans


_tree_cache = {}
SAME_TREE = ("row's commit has the same tree as the change's current head (a re-parent with identical content): left to "
             "finish; its result reaches the new head only through carry lines")
TREE_UNREAD = "the tree of the row's commit or of the current head could not be read on this box: nothing done this round"


def same_tree(a, b):
    """Do the commits a and b have the same tree? True / False / None (cannot tell). The tree ids are read from git in
    the fleet's clones on this box, never from a message or a label. 8 Dec 2026: #86004's head was re-parented onto an
    identical tree and two rows still running at the old head were ended four minutes later, against the XO's order to
    let them finish. A same-tree row left running earns credit at the new head only through carry lines: "not
    superseded" here means "let it finish", nothing more."""
    def tree(x):
        if not x:
            return None
        if x in _tree_cache:
            return _tree_cache[x]
        for g in CLONES:
            rc, out, _ = T.run(["git", "-C", g, "rev-parse", "--verify", "-q", x + "^{tree}"], timeout=20)
            if rc == 0 and re.fullmatch(r"[0-9a-f]{40}", out.strip()):
                _tree_cache[x] = out.strip()
                return out.strip()
        return None
    ta, tb = tree(a), tree(b)
    if ta is None or tb is None:
        return None
    return ta == tb


TREE_UNREAD_REPORT_S = 600


def tree_unread_track(state, tags, now):
    """Pure. "Unknown" must not become "never" (the observer, 8 Dec 2026): a row whose tree could not be read is left a
    round, which is right while the new head is not yet on this box; a row left so round after round is a replaced row
    running to its end unseen. state: {tag: [first seen unread, reported?]}; tags: the rows unread THIS round.
    -> (new state, [(tag, seconds unread)] to report now: each row once, when it has been unread TREE_UNREAD_REPORT_S).
    A row that is read again, or gone, drops out and would start afresh."""
    new, report = {}, []
    for t in tags:
        first, said = state.get(t, [now, False])
        if not said and now - first >= TREE_UNREAD_REPORT_S:
            report.append((t, now - first))
            said = True
        new[t] = [first, said]
    return new, report


def load_never(path=None):
    """<STATE>/REAPER-NEVER: rows the fleet has named as never to be ended, whatever their commit. One rule a line:
    tag:<regex on the row tag>, sha:<hex prefix of the row's commit>, pr:<change number>. '#' starts a comment.
    An unreadable or malformed line is ignored with no effect on the others."""
    out = {"tag": [], "sha": [], "pr": set()}
    try:
        lines = open(path or os.path.join(T.STATE, "REAPER-NEVER")).read().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.split("#", 1)[0].strip()
        k, _, v = line.partition(":")
        v = v.strip()
        try:
            if k == "tag" and v:
                out["tag"].append(re.compile(v))
            elif k == "sha" and re.fullmatch(r"[0-9a-f]{7,40}", v):
                out["sha"].append(v)
            elif k == "pr" and v.isdigit():
                out["pr"].add(int(v))
        except re.error:
            pass
    return out


def load_allow(path=None):
    """rr/headgate-allow.txt (L6 12 Dec (Captain 08:09Z (a) / optimiser (A))): the stems (one regex a line, '#' comments) the fleet has
    named as rows that run at a commit that is not the head on purpose (diagnostics, red-before). Since rr/headgate.sh (12 Dec) refuses
    any other launch at a non-head commit, this list replaces the old "lane row launched after the move" rule. Unreadable = None
    (the old rule applies)."""
    try:
        lines = open(path or os.path.join(T.RR, "headgate-allow.txt")).read().splitlines()
    except OSError:
        return None
    out = []
    for line in lines:
        v = re.split(r"\s#", line, 1)[0].strip()
        if v and not v.startswith("#"):
            try:
                out.append(re.compile(v))
            except re.error:
                pass
    return out


def never_reason(row, protect, named=None):
    if row["tag"] in protect:
        return "pp-protect.txt"
    if named:
        if row["pr"] in named["pr"]:
            return "REAPER-NEVER names this change"
        if any(rx.search(row["tag"]) for rx in named["tag"]):
            return "REAPER-NEVER names this tag"
        full = row.get("sha") or ""
        if any(full.startswith(x) or row["sha8"].startswith(x[:8]) and len(x) >= 8 for x in named["sha"]):
            return "REAPER-NEVER names this commit"
    if NEVER.match(row["stem"]) or row["kind"] in NEVER_KINDS:
        return "never-list family"
    if re.search(r"pp[a-z]*$", row["stem"]):
        return "release proof"
    return None


def decide(row, f, now):
    """row: dict from the rows table. f: facts (see gather). -> (verdict, why, evidence)
    verdict: 'end' (superseded: cancel or stop), 'keep', 'wait', 'unknown'."""
    ev = {}
    nr = never_reason(row, f["protect"], f.get("never"))
    if nr:
        return "keep", nr, ev
    if row["pr"] is None or row["pr"] not in f["changes"]:
        return "unknown", "no known change for this row", ev
    ch = f["changes"][row["pr"]]
    heads_seen = f["heads_seen"].get(row["pr"], set())
    sha = row["sha"]
    if not sha:
        cands = {h for h in heads_seen | {ch["head"]} if h and h.startswith(row["sha8"])}
        sha = cands.pop() if len(cands) == 1 else None
    ev.update(pr=row["pr"], row_sha=(sha or row["sha8"]), head=ch["head"], change_state=ch["state"])
    if ch["head"] and ch["head"].startswith(row["sha8"]):
        return "keep", "row is at the change's current head", ev
    if any(h.startswith(row["sha8"]) for h in f["pinned"]):
        return "keep", "commit is pinned in a merge queue", ev
    if any(h.startswith(row["sha8"]) for h in f["open_heads"]):
        return "keep", "commit is the current head of another open change", ev
    twin = any(t["stem"] == row["stem"] and t["tag"] != row["tag"] and ch["head"] and ch["head"].startswith(t["sha8"])
               for t in f["rows_by_pr"].get(row["pr"], []))
    # a head the signer graded was a head: its timer log gives the history from before this service started
    was_head = (bool(sha) and sha in heads_seen) or row["sha8"] in f.get("heads8", {}).get(row["pr"], ())
    if not was_head and not twin and BY_CONSTRUCTION.match(row["stem"]):
        # cover, gate and gated rows are launched at the change's head (lane 6), except a test head built ON the head
        # (the mover's built_on rule): the row is at a former head only if its commit does not contain the current head.
        inside = f.get("contains", lambda h, s: None)(ch["head"], row["sha8"])
        ev.update(contains_head=inside)
        if inside is True:
            return "keep", "row's commit contains the change's current head (a test head built on it)", ev
        was_head = inside is False
    ev.update(twin=twin, was_head=was_head)
    age = now - (row["started_at"] or row["queued_at"] or now)
    if age < (REPLACED_MIN_AGE_S if ch["state"] == "OPEN" else MIN_AGE_S):   # L6 12 Dec (Captain 08:09Z (a) / optimiser (A))
        return "wait", f"row is {age} s old", ev
    def lane_left():
        # Observer, 6 Dec: a lane launches rows by hand at a commit that is not the head ON PURPOSE (a red reproduction
        # before a fix, one side of a bracket). Rows the train launches itself (cover, gate, gated) are superseded whenever
        # they started; a lane's row is ended only if it was launched BEFORE its commit stopped being the head (or before
        # the change merged or closed). Launched after, or the time of the move is not on record: left alone, listed as left.
        if BY_CONSTRUCTION.match(row["stem"]):
            return False
        # L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): with rr/headgate.sh refusing every launch at a non-head commit, a lane row at
        # a replaced head is left only when its stem is on rr/headgate-allow.txt (72 h: 8 rows / 7.0 row-hours were "left" by the old
        # rule). No allowlist read (None) = the old rule below.
        allow = f.get("allow")
        if allow is not None:
            hit = next((rx.pattern for rx in allow if rx.search(row["stem"])), None)
            ev.update(allowlist=hit)
            return hit is not None
        launched = row.get("launched_at") or row.get("queued_at") or row.get("started_at")
        left = (ch["closed_seen"] if ch["state"] in ("MERGED", "CLOSED") else f.get("left_at", {}).get((row["pr"], sha)))
        ev.update(launched_at=launched, head_left_at=left)
        return left is None or launched is None or launched >= left
    if ch["state"] in ("MERGED", "CLOSED"):
        if now - (ch["closed_seen"] or now) < GRACE_S:
            return "wait", "change ended less than the grace ago", ev
        if lane_left():
            return "keep", LANE_LEFT, ev
        return "end", f"change is {ch['state']}", ev
    if not twin and not (was_head and RULE == "head"):
        return "unknown", ("commit never seen as this change's head and no twin at the current head" if not was_head
                           else "replaced head but no twin yet (rule twin)"), ev
    if lane_left():
        return "keep", LANE_LEFT, ev
    # an OPEN change whose head moved: the row's commit against the current head, by tree (a merged or closed change's
    # rows are ended above whatever their tree). A read that fails means do nothing this round, as every other read.
    same = f.get("same_tree", lambda x, y: None)(sha or row["sha8"], ch["head"])
    ev.update(same_tree=same)
    if same is True:
        return "keep", SAME_TREE, ev
    if same is None:
        return "unknown", TREE_UNREAD, ev
    moved = f["moved_at"].get((row["pr"], ch["head"]))
    if moved is not None and now - moved < REPLACED_GRACE_S:   # L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): 0 = at once
        return "wait", "head moved less than the grace ago", ev
    if row["state"] == "running" and row["started_at"]:
        p90 = f["p90"].get(row["kind"], P90_MIN.get(row["kind"], 60) * 60)
        ev.update(elapsed=now - row["started_at"], kind_p90=p90)
        if NEAR_DONE > 0 and now - row["started_at"] > NEAR_DONE * p90:
            return "keep", "running past its kind's usual length: left to finish", ev
    return "end", ("replaced head, same gate already launched at the current head" if twin else "replaced head"), ev


def gather(c):
    """Facts for one round, or None with a reason when anything needed is missing or stale (fail closed)."""
    now = T.now()
    if T.kv_get(c, "changes.ok") != "1" or now - int(T.kv_get(c, "changes.last", "0")) > STALE_FACTS_S:
        return None, "the change list from GitHub is stale or failed"
    f = {"changes": {}, "heads_seen": {}, "moved_at": {}, "open_heads": set(), "pinned": set(), "protect": set(),
         "rows_by_pr": {}, "p90": {}, "left_at": {}}
    for r in c.execute("SELECT * FROM changes"):
        f["changes"][r["pr"]] = dict(r)
        f["heads_seen"].setdefault(r["pr"], set()).add(r["head"])
        if r["state"] == "OPEN":
            f["open_heads"].add(r["head"])
    for r in c.execute("SELECT pr, old_head, new_head, seen_at FROM head_moves"):
        f["heads_seen"].setdefault(r["pr"], set()).update((r["old_head"], r["new_head"]))
        f["moved_at"][(r["pr"], r["new_head"])] = r["seen_at"]
        f["left_at"][(r["pr"], r["old_head"])] = r["seen_at"]
    for q in ("automerge-queue.txt", "automerge-queue-int.txt"):
        try:
            for line in open(os.path.join(T.RR, q)):
                p = line.split()
                if len(p) >= 2 and p[0].isdigit() and len(p[1]) == 40:
                    f["pinned"].add(p[1])
        except OSError:
            return None, f"cannot read {q}"
    try:
        f["protect"] = {l.strip() for l in open(os.path.join(T.RR, "pp-protect.txt")) if l.strip()}
    except OSError:
        f["protect"] = set()
    live = []
    for r in c.execute("SELECT * FROM rows WHERE state IN ('queued','running') OR updated_at > ?", (now - 6 * 3600,)):
        d = dict(r)
        if d["pr"] is not None:
            f["rows_by_pr"].setdefault(d["pr"], []).append(d)
        if d["state"] in ("queued", "running"):
            live.append(d)
    for host in T.HOSTS:
        h = c.execute("SELECT reachable, updated_at FROM hosts WHERE host=?", (host,)).fetchone()
        if h is None or now - (h["updated_at"] or 0) > STALE_FACTS_S:
            live = [r for r in live if r["host"] != host]      # no fresh read of this host: its rows are left alone
    for r in c.execute("SELECT kind, secs FROM rows WHERE state='ended' AND secs IS NOT NULL AND ended_at > ?", (now - 72 * 3600,)):
        f["p90"].setdefault(r["kind"], []).append(r["secs"])
    f["p90"] = {k: sorted(v)[int(0.9 * (len(v) - 1))] for k, v in f["p90"].items() if len(v) >= 30}
    f["heads8"] = {}
    try:
        for r in c.execute("SELECT pr, head8 FROM heads8"):
            f["heads8"].setdefault(r["pr"], set()).add(r["head8"])
    except Exception:   # noqa: BLE001  (table not there yet)
        pass
    f["live"] = live
    # L6 12 Dec (observer YES ~09:00Z, condition (a)): the release-cut members, the main-red fix and the cut-path rows are lines of
    # <STATE>/REAPER-NEVER (copied there from rr/class-release.txt, which is being retired); the reaper reads no other list for them.
    f["never"] = load_never()
    f["allow"] = load_allow()
    f["contains"] = contains
    f["same_tree"] = same_tree
    return f, None


SIGNER_LOG = os.path.join(T.STAGE89, "autosign-timer.log")
HEAD_LINE = re.compile(rb"^#(\d{4,5}) ([0-9a-f]{8}) ")


def learn_signer_heads(c, backfill_bytes=40_000_000):
    """Every '#<PR> <head8> <verdict>' line in the signer's timer log names a commit that was that change's head.
    Read incrementally (offset in kv); the first pass reads the last backfill_bytes of the log."""
    c.execute("CREATE TABLE IF NOT EXISTS heads8 (pr INTEGER, head8 TEXT, PRIMARY KEY (pr, head8))")
    try:
        size = os.path.getsize(SIGNER_LOG)
    except OSError:
        return
    off = int(T.kv_get(c, "reaper.signer_log_off", "-1"))
    if off < 0 or off > size:
        off = max(0, size - backfill_bytes)
    if off == size:
        return
    with open(SIGNER_LOG, "rb") as fh:
        fh.seek(off)
        data = fh.read(64_000_000)
    nl = data.rfind(b"\n")
    if nl < 0:
        return
    pairs = {(int(m.group(1)), m.group(2).decode()) for m in (HEAD_LINE.match(l) for l in data[:nl].split(b"\n")) if m}
    c.executemany("INSERT OR IGNORE INTO heads8 (pr, head8) VALUES (?,?)", sorted(pairs))
    T.kv_set(c, "reaper.signer_log_off", off + nl + 1)
    c.commit()


def confirm(pr, ev):
    """A fresh read of the change, just before acting. True only if it still supports ending the row."""
    rc, out, _ = T.run(["gh", "pr", "view", str(pr), "-R", T.REPO_SLUG, "--json", "state,headRefOid"], timeout=60)
    if rc != 0:
        return False, "GitHub read failed"
    try:
        d = json.loads(out)
    except ValueError:
        return False, "GitHub answer unreadable"
    if d.get("state") in ("MERGED", "CLOSED"):
        return True, d["state"]
    if d.get("state") == "OPEN" and d.get("headRefOid") and not d["headRefOid"].startswith(ev["row_sha"][:8]) \
            and d["headRefOid"] == ev["head"]:
        return True, "head confirmed " + d["headRefOid"][:8]
    return False, f"GitHub now says state={d.get('state')} head={str(d.get('headRefOid'))[:8]}"


def end_row(row, ev):
    reason = "superseded-by-" + (ev.get("head") or "none")[:8] if ev.get("change_state") == "OPEN" else "change-" + str(ev.get("change_state")).lower()
    if row["state"] == "queued":
        rc, out, err = T.run(["bash", os.path.join(T.RR, "ec2-cancel-queued.sh"), row["tag"]], timeout=150,
                             env=dict(os.environ, L6_CANCEL_REASON=reason))
        tool = "cancel"
    else:
        rc, out, err = T.run(["bash", os.path.join(T.RR, "ec2-stop-started.sh"), row["tag"], reason], timeout=330)
        tool = "stop"
    last = ((out or "") + (err or "")).strip().splitlines()[-1:] or [""]
    ok = (tool == "cancel" and "TERMed" in last[0]) or (tool == "stop" and last[0].startswith("STOPPED"))
    # L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): when the fleet tool finds no process of the shape it expects (an orphaned queue
    # record: 161 "REFUSE: 0 queue candidates" for one row, l4sgr16225-e8667e4c-v, 11-12 Dec; or no single timeout group), the row is
    # stopped the fleet's pgroup way: rr/reap-pgid.sh TERMs the literal process group of `bash <tag>.sh` on the host, reads it back,
    # and appends the NOT-RUN and "DETACHED-END rc=143 ... (reaper: head replaced by <new8>)" lines if absent, so the mover and the
    # signer never read RUNNING. Any other refusal (already started / ended / protected) is final, as before.
    if not ok and re.search(r"\b0 queue candidates|\b0 timeout candidates|not its own group leader", last[0]) and row.get("host"):
        new8 = (ev.get("head") or "none")[:8] if ev.get("change_state") == "OPEN" else str(ev.get("change_state")).lower()
        rc, out, err = T.run(["bash", os.path.join(T.RR, "reap-pgid.sh"), row["host"], row["tag"], new8], timeout=330)
        last = ((out or "") + (err or "")).strip().splitlines()[-1:] or [""]
        tool += "+pgid"
        ok = last[0].startswith(("STOPPED-PGID", "GONE-STAMPED"))
    return ok, tool, rc, last[0][:200]


WAITER_SHA = re.compile(r"\b([0-9a-f]{40})\b")


def waiter_pr(hint):
    """The PR a slot waiter's hint names: "#<PR>", else a cover/gated<PR> or a lane stem's last 5 digits on any word."""
    m = re.search(r"#(\d{4,6})\b", hint)
    if m:
        return int(m.group(1)), None
    for w in hint.split():
        m = re.match(r"^(cover|gated)(nx)?(\d{4,6})", w) or re.fullmatch(r"[a-z][a-z0-9]*?(\d{5})[a-z]*", w)
        if m:
            return int(m.group(m.lastindex)), w
    return None, None


def read_waiters(path=None):
    """rr/slotpick-waiters.tsv: id class enq seen pid lastwait hint (tab-separated, the ordered picker's list). -> [dict]."""
    out = []
    try:
        lines = open(path or os.path.join(T.RR, "slotpick-waiters.tsv"), errors="replace").read().splitlines()
    except OSError:
        return out
    for line in lines:
        c = line.split("\t")
        if len(c) < 7 or not c[4].isdigit():
            continue
        hint = c[6] or c[0].split("|", 1)[0]
        m = WAITER_SHA.search(hint)
        if not m:
            continue   # a hint with no commit (lp.sh's "<tag> #<PR>"): lp_postpick re-checks that head after its pick
        pr, word = waiter_pr(hint)
        words = [w for w in hint.split() if w != m.group(1)]
        tag = next((w for w in words if re.fullmatch(r"[a-z][a-z0-9_]*\d{4,6}[a-z0-9_]*", w)), word or "")
        out.append({"pid": int(c[4]), "sha": m.group(1), "pr": pr, "tag": tag, "hint": hint})
    return out


def kill_waiter(pid, sha):
    """TERM one local slot waiter by its literal pid (and its own slotpick.sh children), only when /proc shows that pid's command
    line still carries the row's commit (a reused pid is never touched). Read back for 5 s. -> (ok, said)."""
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return False, "gone before the stop"
    if sha not in cmd:
        return False, f"pid {pid} no longer runs this row ({cmd[:80]})"
    kids = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                st = open(f"/proc/{d}/stat").read().rsplit(")", 1)[1].split()
                if int(st[1]) == pid and b"slotpick.sh" in open(f"/proc/{d}/cmdline", "rb").read():
                    kids.append(int(d))
            except (OSError, IndexError, ValueError):
                pass
    for k in [pid] + kids:
        try:
            os.kill(k, 15)
        except OSError:
            pass
    for _ in range(50):
        if not any(os.path.exists(f"/proc/{k}") for k in [pid] + kids):
            return True, f"TERMed waiter pid {pid}" + (f" and slotpick {kids}" if kids else "")
        time.sleep(0.1)
    return False, f"pid {pid} still alive 5 s after TERM"


def reap_waiters(c, f, m, now, told):
    """L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): a LOCAL slot waiter (rr/slotpick-waiters.tsv) whose hint names a commit of an
    OPEN change that is no longer its head (rule "head": that commit was seen as the change's head), or a MERGED/CLOSED change, is
    cancelled at once by killing its listed pick pid, after the same confirm() GitHub read. One NOT-LAUNCHED placement line is written
    first (why=head-moved), so the launcher's res() finds it and writes no "error" line. Never-list rows are left. 72 h: 11 rows /
    7.1 row-hours were launched after their head moved, from a wait like this."""
    out, acts = [], 0
    for w in read_waiters():
        if w["pr"] is None or w["pr"] not in f["changes"]:
            continue
        ch = f["changes"][w["pr"]]
        row = {"tag": w["tag"] or f"waiter{w['pr']}", "stem": (w["tag"] or "").split("-")[0], "kind": "waiter", "pr": w["pr"],
               "sha": w["sha"], "sha8": w["sha"][:8]}
        if never_reason(row, f["protect"], f.get("never")) or ch["head"] == w["sha"]:
            continue
        if w["sha"] in f["pinned"] or w["sha"] in f["open_heads"]:
            continue
        closed = ch["state"] in ("MERGED", "CLOSED")
        was_head = w["sha"] in f["heads_seen"].get(w["pr"], set()) or w["sha"][:8] in f.get("heads8", {}).get(w["pr"], ())
        if not closed and not was_head:
            continue
        allow = f.get("allow") or []
        if any(rx.search(row["stem"]) for rx in allow):
            continue
        key = f"waiter:{w['pid']}:{w['sha'][:8]}"
        ev = dict(pr=w["pr"], row_sha=w["sha"], head=ch["head"], change_state=ch["state"], pid=w["pid"], hint=w["hint"][:160])
        if not (m == "all" or m == "queued"):
            if told.get(key) != "would":
                T.emit(c, "reaper.would_cancel_waiter", row["tag"], mode=m, **ev)
                told[key] = "would"
            continue
        if acts >= MAX_WAITER_ACTS:
            break
        ok, how = confirm(w["pr"], ev)
        if not ok:
            if told.get(key) != "unconfirmed":
                T.emit(c, "reaper.waiter_unconfirmed", row["tag"], detail=how, **ev)
                told[key] = "unconfirmed"
            continue
        new8 = (ch["head"] or "")[:8] if not closed else ch["state"].lower()
        line = (f"{T.iso(now)} NOT-LAUNCHED {row['tag']}-{w['sha'][:8]} pr={w['pr']} head={w['sha'][:8]} why=head-moved :: "
                f"reaper: head replaced by {new8}; slot waiter pid {w['pid']} cancelled before its pick")
        try:
            fd = os.open(os.path.join(T.RR, "placements.log"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o664)
            try:
                os.write(fd, (line[:4000] + "\n").encode())
            finally:
                os.close(fd)
        except OSError:
            pass
        done, said = kill_waiter(w["pid"], w["sha"])
        acts += 1
        T.emit(c, "reaper.waiter_cancelled" if done else "reaper.waiter_refused", row["tag"], said=said, confirmed=how, **ev)
        told[key] = "cancelled" if done else "refused"
        out.append(("waiter-cancelled" if done else "waiter-refused", row["tag"], said))
        c.commit()
    return out


def mode(force_dry):
    if os.path.exists(os.path.join(T.STATE, "REAPER-OFF")):
        return "off"
    if force_dry:
        return "dry"
    try:
        m = open(os.path.join(T.STATE, "REAPER-MODE")).read().strip().lower()
    except OSError:
        m = "dry"
    return m if m in ("dry", "queued", "all") else "dry"


def one_round(c, force_dry=False):
    m = mode(force_dry)
    T.kv_set(c, "reaper.heartbeat", T.now())
    T.kv_set(c, "reaper.mode", m)
    c.commit()
    if m == "off":
        return []
    try:
        learn_signer_heads(c)
    except Exception as e:   # noqa: BLE001  (history is a help, never a requirement)
        T.kv_set(c, "reaper.signer_heads_error", f"{type(e).__name__}: {e}")
    f, why = gather(c)
    if f is None:
        T.kv_set(c, "reaper.last", f"no action: {why}")
        c.commit()
        return []
    now = T.now()
    told = json.loads(T.kv_get(c, "reaper.told", "{}"))       # tag -> verdict already recorded, so each row is logged once
    told = {t: v for t, v in told.items() if t.startswith("waiter:") or any(r["tag"] == t for r in f["live"])}
    out, acts, unread, unread_ev = [], 0, [], {}
    for row in sorted(f["live"], key=lambda r: r["started_at"] or r["queued_at"] or 0):
        verdict, why, ev = decide(row, f, now)
        if verdict == "keep" and why == LANE_LEFT and told.get(row["tag"]) != "left":
            T.emit(c, "reaper.left", row["tag"], why=why, row_state=row["state"], host=row["host"], **ev)
            told[row["tag"]] = "left"
        # A row that is NOT at its change's current head and is not being ended: say why, once per row and reason, so
        # "why did this row run on after its head moved?" is answered from the record (6 Dec: three rows ran 21 to 51
        # minutes after the move and nothing said which rule kept them).
        if (verdict in ("keep", "unknown") and why != LANE_LEFT and ev.get("head") and row.get("sha8")
                and not str(ev["head"]).startswith(row["sha8"]) and told.get(row["tag"]) != "kept:" + why):
            T.emit(c, "reaper.kept", row["tag"], verdict=verdict, why=why, row_state=row["state"], host=row["host"], **ev)
            told[row["tag"]] = "kept:" + why
        if verdict == "unknown" and why == TREE_UNREAD:
            unread.append(row["tag"])
            unread_ev[row["tag"]] = dict(ev, row_state=row["state"], host=row["host"])
        if verdict != "end":
            continue
        elapsed = now - (row["started_at"] or now) if row["state"] == "running" else 0
        base = dict(ev)
        base.update(row_state=row["state"], host=row["host"], row_kind=row["kind"], why=why, elapsed=elapsed)
        act = m == "all" or (m == "queued" and row["state"] == "queued")
        if not act:
            if told.get(row["tag"]) != "would":
                T.emit(c, "reaper.would_end", row["tag"], mode=m, **base)
                told[row["tag"]] = "would"
            out.append(("would", row["tag"], why))
            continue
        if acts >= MAX_ACTS:
            break
        ok, how = confirm(row["pr"], ev)
        if not ok:
            if told.get(row["tag"]) != "unconfirmed":
                T.emit(c, "reaper.unconfirmed", row["tag"], detail=how, **base)
                told[row["tag"]] = "unconfirmed"
            continue
        done, tool, rc, last = end_row(row, ev)
        acts += 1
        T.emit(c, "reaper.ended" if done else "reaper.refused", row["tag"], tool=tool, rc=rc, tool_said=last, confirmed=how, **base)
        told[row["tag"]] = "ended" if done else "refused"
        out.append(("ended" if done else "refused", row["tag"], last))
        c.commit()
    try:   # L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): local slot waiters at a replaced head
        out += reap_waiters(c, f, m, now, told)
    except Exception as e:   # noqa: BLE001  (a waiter read never stops the row reaping above)
        T.emit(c, "reaper.error", "waiters", err=f"{type(e).__name__}: {e}")
    if len(told) > 2000:
        told = dict(list(told.items())[-2000:])
    try:
        ust = json.loads(T.kv_get(c, "reaper.tree_unread", "{}"))
    except ValueError:
        ust = {}
    ust, rep = tree_unread_track(ust, unread, now)
    for tag, secs in rep:
        T.emit(c, "reaper.tree_unread_long", tag, seconds=secs, why=TREE_UNREAD, **unread_ev.get(tag, {}))
        print(f"reaper: TREE-UNREAD-LONG {tag}: its tree or its change's current head's tree has not been readable on this box for {secs} s; "
              f"a replaced row may be running on unseen", flush=True)
    T.kv_set(c, "reaper.tree_unread", json.dumps(ust))
    if unread:
        T.kv_set(c, "reaper.tree_unread_rounds", int(T.kv_get(c, "reaper.tree_unread_rounds", "0") or 0) + len(unread))
    T.kv_set(c, "reaper.told", json.dumps(told))
    T.kv_set(c, "reaper.last", f"mode {m}: {len(f['live'])} live rows, {len(out)} superseded, {acts} acted on"
             + (f", {len(unread)} with a tree unread this round" if unread else ""))
    c.commit()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    c = T.db()
    print(f"reaper: rule={RULE} grace={GRACE_S}s near_done={NEAR_DONE} state={T.STATE}", flush=True)
    while True:
        t0 = time.time()
        try:
            res = one_round(c, a.dry_run)
            for r in res:
                print(" ".join(str(x) for x in r), flush=True)
        except Exception as e:   # noqa: BLE001
            try:
                c.rollback()
                T.emit(c, "reaper.error", "round", err=f"{type(e).__name__}: {e}")
                c.commit()
            except Exception:   # noqa: BLE001
                pass
            print(f"REAPER-ERROR {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        if a.once:
            return 0
        time.sleep(max(5, ROUND - (time.time() - t0)))


if __name__ == "__main__":
    sys.exit(main())
