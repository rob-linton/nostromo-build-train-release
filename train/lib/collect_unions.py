"""collect_unions: every union status transition, union launches and chain rebuilds (WP2). Reads only.

Status files: lane-nine/union/<40-hex tree>, first line '<STATUS> [<tag>] ...' with STATUS one of PENDING, PASS,
PASS-BATCH, FAIL, HOLD, CANCELLED, WAITING. A relaunch overwrites the file, which is why the old record lost the outcome
of about a quarter of launches: this collector records each first line it sees before the next one replaces it.
Each round it lists the folder (os.scandir), takes the 40-hex names whose mtime is newer than the newest it has
processed (kv unions.max_mtime) and reads only those files' first line (400 characters at most).

Logs tailed (formats: lane-nine/union-chain.sh, union-prune-loop.sh):
  union/chain-main.log, union/chain.log   'HH:MM:SSZ LAUNCH #<PR> k=<K> chained tree <tree40> sim <sim8> on <tip8>: <result>'
                                          'HH:MM:SSZ LAUNCH #<PR> k=<K> BATCH tree <tree40> (<why>) sim <sim8>: <result>'
                                          <result> is 'UNION-TREE <tree> TAG <tag>' when a row was launched
  union/prune-loop.log                    'CHAIN members=<N> launched=<M>' (integration) and '[main] CHAIN members=...';
                                          the line has no time of its own: it takes the time of the dated line before it
                                          (the start of that chain pass)

Events
  union.status   subject tree; status, tag, pr, line, prev (the status word it replaced); t = the file's mtime
  union.launch   subject PR; tree, k, batch, ok, tag, result, branch; source='chain-log'
  chain.rebuilt  subject branch ('main' | 'integration'); members, launched, why, prs (the chain file's PRs when the file
                 is at least as new as the pass; not on backfill)
"""
import os
import re

import trainlib as T
import tailer

UNION_DIR = os.environ.get("TRAIN_UNION_DIR", T.UNION)
CHAIN_LOGS = (("main", os.path.join(UNION_DIR, "chain-main.log"), "unions.chain-main"),
              ("integration", os.path.join(UNION_DIR, "chain.log"), "unions.chain-int"))
PRUNE_LOG = os.path.join(UNION_DIR, "prune-loop.log")
CHAIN_FILES = {"main": os.path.join(UNION_DIR, "chain-main.txt"), "integration": os.path.join(UNION_DIR, "chain-integration.txt")}
BACKFILL_LINES = int(os.environ.get("TRAIN_UNION_BACKFILL_LINES", "2000"))

TREE = re.compile(r"^[0-9a-f]{40}$")
STATUSES = ("PENDING", "PASS-BATCH", "PASS", "FAIL", "HOLD", "CANCELLED", "WAITING")
TAG_PR = re.compile(r"^l9union[a-z]*(\d{3,6})-")
FOR_PR = re.compile(r"\b(?:for=#|label=)(\d{3,6})\b")     # 'PASS nothing-to-compile ... for=#<PR>', 'WAITING ... label=<PR>'
LAUNCH = re.compile(r"^\d\d:\d\d:\d\dZ LAUNCH #(?P<pr>\d+)(?: k=(?P<k>\d+))? (?P<batch>BATCH |chained )?tree (?P<tree>[0-9a-f]{8,40})"
                    r".*? sim (?P<sim>[0-9a-f]*)(?: on (?P<tip>[0-9a-f]+))?: (?P<result>.*)$")
LAUNCH_OK = re.compile(r"^UNION-TREE (?P<tree>[0-9a-f]{40}) TAG (?P<tag>\S+)")
CHAIN = re.compile(r"^(?P<main>\[main\] )?CHAIN members=(?P<members>\d+) launched=(?P<launched>\d+)")


def parse_status(line):
    """A status file's first line -> (status word, tag or None, pr or None). An unknown first word is kept as the status."""
    w = line.split()
    if not w:
        return None, None, None
    status = w[0] if w[0] in STATUSES else w[0][:24]
    tag = w[1] if len(w) > 1 and w[1].startswith("l9union") else None
    pr = None
    m = TAG_PR.match(tag) if tag else None
    if m:
        pr = int(m.group(1))
    else:
        m = FOR_PR.search(line)
        if m:
            pr = int(m.group(1))
    return status, tag, pr


def _statuses(c, now):
    try:
        last = float(T.kv_get(c, "unions.max_mtime", "0") or 0)
    except ValueError:
        last = 0.0
    first = last == 0.0
    newest = last
    try:
        entries = list(os.scandir(UNION_DIR))
    except OSError:
        return
    todo = []
    for e in entries:
        if not TREE.match(e.name):
            continue
        try:
            m = e.stat().st_mtime
        except OSError:
            continue
        if m > last:
            todo.append((m, e.name, e.path))
    unread = None                        # the oldest file that could not be read this round: next round starts before it
    for m, tree, path in sorted(todo):
        try:
            with open(path, "r", errors="replace") as f:
                line = f.read(400).split("\n", 1)[0].strip()
        except FileNotFoundError:
            continue
        except OSError:
            line = ""
        if not line:                     # unreadable, or truncated and not yet written: read it again next round
            unread = m if unread is None else unread
            continue
        newest = max(newest, m)
        status, tag, pr = parse_status(line)
        old = c.execute("SELECT status, line FROM unions WHERE tree=?", (tree,)).fetchone()
        if old is not None and old["line"] == line:
            continue
        t = min(int(m), now)
        c.execute("INSERT INTO unions (tree, status, line, updated_at) VALUES (?,?,?,?) ON CONFLICT(tree) DO UPDATE SET "
                  "status=excluded.status, line=excluded.line, updated_at=excluded.updated_at", (tree, status, line, t))
        T.emit(c, "union.status", tree, t=t, status=status, tag=tag, pr=pr, line=line[:400],
               prev=(old["status"] if old is not None else None), **({"backfill": True} if first else {}))
    if unread is not None:
        newest = max(last, min(newest, unread - 0.001))
    if newest > last:
        T.kv_set(c, "unions.max_mtime", repr(newest))


def _launches(c, now):
    for branch, path, key in CHAIN_LOGS:
        lines, backfill, _ = tailer.tail_lines(c, key, path, BACKFILL_LINES)
        if not lines:
            continue
        times = tailer.date_batch([tailer.sec_of_day(l) for l in lines], now)
        for line, t in zip(lines, times):
            m = LAUNCH.match(line)
            if not m or t is None:
                continue
            ok = LAUNCH_OK.match(m.group("result"))
            tree = ok.group("tree") if ok else m.group("tree")
            T.emit(c, "union.launch", int(m.group("pr")), t=t, tree=tree, k=int(m.group("k")) if m.group("k") else None,
                   batch=(m.group("batch") or "").strip() == "BATCH", ok=bool(ok), tag=ok.group("tag") if ok else None,
                   sim=m.group("sim") or None, result=m.group("result")[:160], branch=branch, source="chain-log", **({"backfill": True} if backfill else {}))


def _chain_prs(branch, t):
    path = CHAIN_FILES[branch]
    try:
        if os.stat(path).st_mtime < t:
            return None
        with open(path, "r", errors="replace") as f:
            return [int(l.split()[0]) for l in f.read(1 << 18).splitlines() if l.split() and l.split()[0].isdigit()]
    except (OSError, ValueError):
        return None


def _chains(c, now):
    lines, backfill, _ = tailer.tail_lines(c, "unions.prune-loop", PRUNE_LOG, BACKFILL_LINES)
    if not lines:
        return
    times = tailer.date_batch([tailer.sec_of_day(l) for l in lines], now)
    why = ""
    for line, t in zip(lines, times):
        if tailer.sec_of_day(line) is not None:
            why = line[10:170]
            continue
        m = CHAIN.match(line)
        if not m or t is None:
            continue
        branch = "main" if m.group("main") else "integration"
        extra = {"backfill": True} if backfill else {}
        if not backfill:
            prs = _chain_prs(branch, t)
            if prs is not None:
                extra["prs"] = prs
        T.emit(c, "chain.rebuilt", branch, t=t, members=int(m.group("members")), launched=int(m.group("launched")), why=why,
               **extra)


def collect(c, ctx):
    now = tailer.clock(ctx)
    _statuses(c, now)
    _launches(c, now)
    _chains(c, now)
