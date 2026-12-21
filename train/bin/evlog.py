#!/usr/bin/env python3
"""evlog.py: the build train's event log and state store (WP2). Reads only; changes nothing on the live train.

Each round (60 s) it runs every collector. A collector that fails is logged as a collector.error event and the others
still run. Collectors live in train/lib/collect_*.py and expose collect(c, ctx). The core collectors are here:

  rows     one ssh per build host: rowscan.py (train/host) reports every row that changed; rows table + row.* events
  launch   rr/launch/<tag>.json records: launched_at and the launcher script for a row
  changes  open pull requests from GitHub (every CHANGES_EVERY s): head, base, draft, labels; change.* events
  hosts    load, disk, running and queued rows per host

usage: evlog.py [--once] [--no-github] [--no-hosts]
"""
import argparse
import glob
import importlib.util
import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROWSCAN = os.path.join(HERE, "..", "host", "rowscan.py")
CHANGES_EVERY = int(os.environ.get("TRAIN_CHANGES_EVERY", "120"))
ROUND = int(os.environ.get("TRAIN_EVLOG_ROUND", "60"))


def collect_rows(c, ctx):
    """Pull row states from each build host and fold them into the rows table."""
    if ctx.get("no_hosts"):
        return
    src = open(ROWSCAN).read()
    # one CPU-time sample per running row per round (rowscan's cpu_s / procs), for the watchdog's HUNG-ROW rule
    c.execute("CREATE TABLE IF NOT EXISTS row_cpu (tag TEXT, t INTEGER, cpu_s REAL, procs INTEGER)")
    c.execute("CREATE INDEX IF NOT EXISTS row_cpu_tag_t ON row_cpu(tag, t)")
    # the LAST reading of every row, kept after the row ends (row_cpu itself is pruned to running rows): a row's total
    # CPU time to within one round, for the census's CPU table (a slot-hour of one kind of row is not another's load)
    c.execute("CREATE TABLE IF NOT EXISTS row_cpu_last (tag TEXT PRIMARY KEY, t INTEGER, cpu_s REAL, procs INTEGER)")
    for host in T.HOSTS:
        # 12 Dec 2026: worker_a was stopped for good, and this ssh timed out against it every round (60 host.unreachable
        # events an hour). A host with lane 9's flag STAGE89/HOST-STOPPED-<host> is not reached; one host.stopped event says
        # so when the flag appears, and the scan starts again by itself when the flag goes.
        stopped = T.host_stopped(host)
        if stopped != (T.kv_get(c, f"rowscan.stopped.{host}", "0") == "1"):
            T.kv_set(c, f"rowscan.stopped.{host}", "1" if stopped else "0")
            T.emit(c, "host.stopped" if stopped else "host.restarted", host,
                   flag=os.path.join(T.STAGE89, f"HOST-STOPPED-{host}"))
            c.commit()
        if stopped:
            continue
        since = int(T.kv_get(c, f"rowscan.since.{host}", "0"))
        t0 = T.now()
        script = ("mkdir -p ~/train-v3 && cat > ~/train-v3/rowscan.py <<'TRAIN_V3_PY_EOF'\n" + src +
                  f"\nTRAIN_V3_PY_EOF\npython3 ~/train-v3/rowscan.py {max(0, since - 120)}\n")
        rc, out, err = T.ssh_host(host, script, timeout=150)
        if rc != 0:
            c.execute("INSERT INTO hosts (host, reachable, updated_at) VALUES (?,0,?) ON CONFLICT(host) DO UPDATE SET "
                      "reachable=0, updated_at=excluded.updated_at", (host, T.now()))
            T.emit(c, "host.unreachable", host, rc=rc, err=err.strip()[-200:])
            c.commit()   # never hold the write lock across the next host's ssh
            continue
        running = queued = 0
        trees = {}   # what each running row's live processes are (rowscan's `tree`), kept only for the current round
        for line in out.splitlines():
            if not line.startswith("{"):
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if "HOST" in r:
                c.execute("INSERT INTO hosts (host, reachable, load1, load5, load15, running, queued, disk_free_gb, updated_at) "
                          "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(host) DO UPDATE SET reachable=1, load1=excluded.load1, "
                          "load5=excluded.load5, load15=excluded.load15, running=excluded.running, queued=excluded.queued, "
                          "disk_free_gb=excluded.disk_free_gb, updated_at=excluded.updated_at",
                          (host, 1, r.get("load1"), r.get("load5"), r.get("load15"), running, queued, r.get("disk_free_gb"), T.now()))
                if isinstance(r.get("cores"), int) and r["cores"] > 0:   # the host's own count, for the page and the scorecard
                    T.kv_set(c, f"host.cores.{host}", r["cores"])
                T.emit(c, "host.sample", host, load1=r.get("load1"), load5=r.get("load5"), running=running, queued=queued,
                       disk_free_gb=r.get("disk_free_gb"))
                if "env_names" in r or "env_error" in r:   # rowscan's row-environment report, for the watchdog's ROW-ENV rule:
                    # names only, plus the values of the launcher's own settings (rowscan sends no other value)
                    T.kv_set(c, f"rowenv.{host}", json.dumps({
                        "t": T.now(), "names": r.get("env_names"), "values": r.get("env_values") or {},
                        "by_file": r.get("env_by_file") or {}, "path_nonstd": r.get("env_path_nonstd"),
                        "rows_path_nonstd": r.get("env_rows_path_nonstd"),
                        "rows_sampled": r.get("env_rows_sampled"), "rows_seen": r.get("env_rows_seen"),
                        "partial": bool(r.get("env_partial")), "error": r.get("env_error")}, sort_keys=True))
                continue
            if "tag" not in r:
                continue
            if r.get("state") == "running":
                running += 1
                if isinstance(r.get("cpu_s"), (int, float)) and not isinstance(r["cpu_s"], bool):   # absent from an older rowscan
                    c.execute("INSERT INTO row_cpu (tag, t, cpu_s, procs) VALUES (?,?,?,?)",
                              (r["tag"], T.now(), float(r["cpu_s"]), r.get("procs") if isinstance(r.get("procs"), int) else None))
                    # the figure can drop when a process ends unwaited: keep the largest seen, with its time
                    c.execute("INSERT INTO row_cpu_last (tag, t, cpu_s, procs) VALUES (?,?,?,?) ON CONFLICT(tag) DO UPDATE SET "
                              "t=excluded.t, cpu_s=max(cpu_s, excluded.cpu_s), procs=excluded.procs",
                              (r["tag"], T.now(), float(r["cpu_s"]), r.get("procs") if isinstance(r.get("procs"), int) else None))
                    if isinstance(r.get("tree"), str):
                        trees[r["tag"]] = {"tree": r["tree"][:300], "own_s": r.get("own_s")}
            elif r.get("state") == "queued":
                queued += 1
            fold_row(c, host, r)
        T.kv_set(c, f"rowscan.since.{host}", t0)
        T.kv_set(c, f"rowtree.{host}", json.dumps(trees, sort_keys=True))
        c.commit()
    # once a round: drop samples older than 6 hours and those of rows that are no longer running
    c.execute("DELETE FROM row_cpu WHERE t < ? OR tag NOT IN (SELECT tag FROM rows WHERE state='running')", (T.now() - 6 * 3600,))
    c.commit()


def fold_row(c, host, r):
    tag = r["tag"]
    p = T.parse_tag(tag)
    if not p:
        return
    old = c.execute("SELECT * FROM rows WHERE tag=?", (tag,)).fetchone()
    state = r.get("state", "queued")
    sha = r.get("sha")
    steps = json.dumps(r.get("steps")) if r.get("steps") else None
    pr = p["pr_guess"]
    if pr is not None and not c.execute("SELECT 1 FROM changes WHERE pr=?", (pr,)).fetchone():
        # a number in the stem that is not a pull request we know stays as a guess; the reaper only acts on known ones
        pass
    vals = dict(tag=tag, host=host, slot=p["slot"], sha8=p["sha8"], sha=sha, stem=p["stem"], kind=p["kind"], pr=pr,
                queued_at=r.get("queued_at"), started_at=r.get("started_at"), ended_at=r.get("ended_at"), state=state,
                rc=r.get("rc"), notrun=r.get("notrun"), steps=steps, secs=r.get("secs") or r.get("stepsecs"),
                load_start=r.get("load_start"), load_end=r.get("load_end"), log_mtime=r.get("mtime"), updated_at=T.now())
    if old is None:
        c.execute("INSERT INTO rows (tag, host, slot, sha8, sha, stem, kind, pr, queued_at, started_at, ended_at, state, rc, "
                  "notrun, steps, secs, load_start, load_end, log_mtime, updated_at) VALUES (:tag,:host,:slot,:sha8,:sha,:stem,"
                  ":kind,:pr,:queued_at,:started_at,:ended_at,:state,:rc,:notrun,:steps,:secs,:load_start,:load_end,:log_mtime,"
                  ":updated_at)", vals)
        T.emit(c, "row.queued", tag, t=r.get("queued_at"), host=host, slot=p["slot"], row_kind=p["kind"], pr=pr, sha8=p["sha8"])
        old_state = "queued"
    else:
        old_state = old["state"]
        c.execute("UPDATE rows SET host=:host, sha=COALESCE(:sha, sha), started_at=COALESCE(:started_at, started_at), "
                  "ended_at=COALESCE(:ended_at, ended_at), state=:state, rc=:rc, notrun=:notrun, steps=COALESCE(:steps, steps), "
                  "secs=COALESCE(:secs, secs), load_start=COALESCE(:load_start, load_start), load_end=COALESCE(:load_end, load_end), "
                  "log_mtime=:log_mtime, updated_at=:updated_at WHERE tag=:tag", vals)
    order = {"queued": 0, "lost": 0, "running": 1, "ended": 2, "notrun": 2}
    if state != old_state or old is None:
        if state in ("running", "ended", "notrun") and order[old_state] < 1 and r.get("started_at"):
            T.emit(c, "row.started", tag, t=r.get("started_at"), host=host, slot=p["slot"], row_kind=p["kind"], pr=pr, sha=sha,
                   waited=(r["started_at"] - r["queued_at"]) if r.get("queued_at") else None)
        if state == "ended":
            reds = [s for s in (r.get("steps") or []) if s[0] != 0]
            T.emit(c, "row.ended", tag, t=r.get("ended_at"), host=host, row_kind=p["kind"], pr=pr, sha=sha, rc=r.get("rc"),
                   secs=r.get("secs") or r.get("stepsecs"), steps=len(r.get("steps") or []), red_steps=[s[1] for s in reds][:20],
                   load_end=r.get("load_end"))
        elif state == "notrun":
            T.emit(c, "row.notrun", tag, t=r.get("ended_at"), host=host, row_kind=p["kind"], pr=pr, sha=sha, why=r.get("notrun"),
                   started=bool(r.get("started_at")))


def collect_launch(c, ctx):
    """rr/launch/<tag>.json: when and how a row was launched (the queue-entry time the host cannot know)."""
    d = os.path.join(T.RR, "launch")
    last = float(T.kv_get(c, "launch.last_mtime", "0"))
    newest = last
    try:
        entries = [e for e in os.scandir(d) if e.name.endswith(".json") and not e.name.startswith(".")]
    except OSError:
        return
    for e in entries:
        try:
            m = e.stat().st_mtime
        except OSError:
            continue
        if m <= last:
            continue
        newest = max(newest, m)
        try:
            rec = json.load(open(e.path))
        except Exception:   # noqa: BLE001
            continue
        tag = rec.get("tag") or e.name[:-5]
        p = T.parse_tag(tag)
        if not p:
            continue
        row = c.execute("SELECT tag FROM rows WHERE tag=?", (tag,)).fetchone()
        if row is None and (rec.get("t") or 0) < T.now() - 6 * 3600:
            continue   # an old launch whose row the host scan no longer reports: not a queued row
        if row is None:
            c.execute("INSERT INTO rows (tag, host, slot, sha8, sha, stem, kind, pr, launched_at, queued_at, state, script, updated_at) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (tag, p["host"], p["slot"], p["sha8"], rec.get("sha"), p["stem"], p["kind"],
                                                           p["pr_guess"], rec.get("t"), rec.get("t"), "queued", rec.get("script"), T.now()))
            T.emit(c, "row.queued", tag, t=rec.get("t"), slot=p["slot"], row_kind=p["kind"], pr=p["pr_guess"], sha8=p["sha8"],
                   script=os.path.basename(rec.get("script") or ""))
        else:
            c.execute("UPDATE rows SET launched_at=?, script=?, sha=COALESCE(sha, ?) WHERE tag=?",
                      (rec.get("t"), rec.get("script"), rec.get("sha"), tag))
    T.kv_set(c, "launch.last_mtime", newest)
    # a launch record whose row never appeared on a host within 30 minutes was not queued (launch failed, host unreadable)
    for r in c.execute("SELECT tag FROM rows WHERE state='queued' AND log_mtime IS NULL AND launched_at < ?", (T.now() - 1800,)).fetchall():
        c.execute("UPDATE rows SET state='lost', updated_at=? WHERE tag=?", (T.now(), r["tag"]))
        T.emit(c, "row.lost", r["tag"], why="launch record with no row log on a host after 30 min")
    c.commit()


def collect_changes(c, ctx):
    """Open pull requests on both train branches. One paged GitHub query every CHANGES_EVERY seconds."""
    if ctx.get("no_github"):
        return
    if T.now() - int(T.kv_get(c, "changes.last", "0")) < CHANGES_EVERY:
        return
    rc, out, err = T.run(["gh", "pr", "list", "-R", T.REPO_SLUG, "--state", "open", "--limit", "600", "--json",
                          "number,headRefOid,baseRefName,isDraft,labels,author"], timeout=120)
    if rc != 0:
        T.emit(c, "collector.error", "changes", err=err.strip()[-200:])
        T.kv_set(c, "changes.ok", "0")
        return
    try:
        prs = json.loads(out)
    except ValueError:
        T.kv_set(c, "changes.ok", "0")
        return
    t = T.now()
    seen = set()
    for p in prs:
        n, head = p["number"], p["headRefOid"]
        labels = sorted(l["name"] for l in (p.get("labels") or []))
        seen.add(n)
        old = c.execute("SELECT * FROM changes WHERE pr=?", (n,)).fetchone()
        if old is None:
            c.execute("INSERT INTO changes (pr, head, base, draft, state, labels, author, head_since, first_seen, updated_at) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?)", (n, head, p["baseRefName"], int(p["isDraft"]), "OPEN", json.dumps(labels),
                                                       (p.get("author") or {}).get("login"), t, t, t))
            T.emit(c, "change.seen", n, head=head, base=p["baseRefName"], draft=p["isDraft"], labels=labels)
            continue
        if old["head"] != head:
            c.execute("INSERT INTO head_moves (pr, old_head, new_head, seen_at) VALUES (?,?,?,?)", (n, old["head"], head, t))
            T.emit(c, "change.head_moved", n, old=old["head"], new=head, base=p["baseRefName"])
        ol = set(json.loads(old["labels"] or "[]"))
        for l in sorted(set(labels) - ol):
            T.emit(c, "change.label_added", n, label=l, hold=("hold" in l.lower()))
        for l in sorted(ol - set(labels)):
            T.emit(c, "change.label_removed", n, label=l, hold=("hold" in l.lower()))
        if bool(old["draft"]) != bool(p["isDraft"]):
            T.emit(c, "change.draft", n, draft=p["isDraft"])
        c.execute("UPDATE changes SET head=?, base=?, draft=?, state='OPEN', labels=?, head_since=CASE WHEN head=? THEN head_since "
                  "ELSE ? END, updated_at=? WHERE pr=?", (head, p["baseRefName"], int(p["isDraft"]), json.dumps(labels), head, t, t, n))
    # changes that left the open list: read each one's end state once
    gone = [r["pr"] for r in c.execute("SELECT pr FROM changes WHERE state='OPEN'").fetchall() if r["pr"] not in seen]
    for n in gone[:40]:
        rc2, o2, _ = T.run(["gh", "pr", "view", str(n), "-R", T.REPO_SLUG, "--json", "state,mergeCommit,headRefOid,mergedAt,closedAt"],
                           timeout=60)
        if rc2 != 0:
            continue
        try:
            d = json.loads(o2)
        except ValueError:
            continue
        if d.get("state") in ("MERGED", "CLOSED"):
            mc = (d.get("mergeCommit") or {}).get("oid")
            c.execute("UPDATE changes SET state=?, closed_seen=?, merge_commit=?, head=?, updated_at=? WHERE pr=?",
                      (d["state"], t, mc, d.get("headRefOid"), t, n))
            T.emit(c, "change.merged" if d["state"] == "MERGED" else "change.closed", n, head=d.get("headRefOid"), merge_commit=mc,
                   at=d.get("mergedAt") or d.get("closedAt"))
    T.kv_set(c, "changes.last", t)
    T.kv_set(c, "changes.ok", "1")
    c.commit()


CORE = [("launch", collect_launch), ("changes", collect_changes), ("rows", collect_rows)]


def plugins():
    out = []
    for path in sorted(glob.glob(os.path.join(HERE, "..", "lib", "collect_*.py"))):
        name = os.path.basename(path)[len("collect_"):-3]
        try:
            spec = importlib.util.spec_from_file_location("collect_" + name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            out.append((name, mod.collect))
        except Exception as e:   # noqa: BLE001
            print(f"PLUGIN-LOAD-FAIL {name}: {type(e).__name__}: {e}", file=sys.stderr)
    return out


def one_round(c, ctx, cols):
    for name, fn in cols:
        t0 = time.time()
        try:
            fn(c, ctx)
            c.commit()
        except Exception as e:   # noqa: BLE001
            c.rollback()
            T.emit(c, "collector.error", name, err=f"{type(e).__name__}: {e}", where=traceback.format_exc().strip().splitlines()[-2][:160])
            c.commit()
        T.kv_set(c, f"collector.{name}.secs", round(time.time() - t0, 1))
    T.kv_set(c, "evlog.heartbeat", T.now())
    c.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--no-github", action="store_true")
    ap.add_argument("--no-hosts", action="store_true")
    a = ap.parse_args()
    c = T.db()
    ctx = {"no_github": a.no_github, "no_hosts": a.no_hosts}
    cols = CORE + plugins()
    print(f"evlog: collectors {[n for n, _ in cols]} state={T.STATE}", flush=True)
    while True:
        t0 = time.time()
        one_round(c, ctx, cols)
        if a.once:
            return 0
        time.sleep(max(5, ROUND - (time.time() - t0)))


if __name__ == "__main__":
    sys.exit(main())
