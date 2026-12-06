#!/usr/bin/env python3
"""prio_move.py (L6 3 Dec, XO 04:0x AEDT, the Captain's observer direction: Program A ahead of B): move a WAITING prio row
off a slot bound to a long holder, to a slot queue (either host) that has no union or prio waiter and whose holder is
nearest its end. Called by slot-mover.py once per round. LOG-ONLY unless rr/PRIO-MOVE-LIVE exists.

Rules (each one a log reason when it holds a row back):
- Only WAITING rows with lane "prio" are candidates. A HOLDER is never a candidate, and the launch record matched to the
  waiter must also read QUEUED from its whole detached log (poll_states), so a row that started is never touched.
- The waiter is matched to its launch record by (slot, sha). No record, or more than one QUEUED record for that pair:
  no move (ambiguous).
- Target: a known slot on an up host (slotpick's host_of map, parsed from slotpick.sh), not in rr/SLOT-EXCLUSIVE, not on a
  host in SLOTPICK-AVOID (or SLOTPICK-AVOID-DB for a DB row), not a pinned slot (l = vec, m = milvus), no union or prio
  waiter, a holder at least HOLDER_MIN_AGE (10 min) old or no holder and no waiter at all. A heavy row goes only to a
  HEAVY or HEAVY_OK slot (slotpick's lists).
- A row whose gates pin it (vector-security, milvus, an explicit L6_SLOT in its record env) never moves.
- Expected minutes left: holder kind estimate minus minutes run (cover/gate 45, union 45, gated 60, whole-backend or
  unknown 120). The row's wait where it is = its holder's minutes left + the estimates of the union/prio waiters ahead of
  it. The target's wait = its holder's minutes left (+ COLD_MIN when the target's target dir is cold and the source's warm).
  A move needs a gain of at least MIN_GAIN minutes. A target whose holder has run past its estimate is never chosen.
- One prio row per target per pass; the longest-waiting prio rows choose first.
"""
import json, os, re, time
from datetime import datetime, timezone

RR = "/var/tmp/example-lane/rr"
HOLDER_MIN_AGE_MIN = 10
MIN_GAIN_MIN = 15
REPEAT_GAIN_MIN = 30   # XO 3 Dec anti-churn: a row already moved once moves again only for this much
OVERDUE_LEFT_MIN = 15  # a holder past its estimate still counts this many minutes left
COLD_MIN = 20           # estimate of a cold-target rebuild penalty (minutes); logged on every move it changes
WARM_DEPS = 3000        # a target dir with at least this many deps files counts as warm
PINNED_SLOTS = {"l": "vec pin", "m": "milvus pin"}
EST = {"union": 45, "cover": 45, "gated": 60, "whole": 120}


def parse_host_of(slotpick_text):
    """slotpick.sh's host_of(): {slot: host} from its case arms (worker_c refuses there, so it is left out)."""
    m = re.search(r"host_of\(\)\s*\{\s*case \$1 in (.*?)esac", slotpick_text, re.S)
    out = {}
    if not m: return out
    for pats, host in re.findall(r"([0-9a-z|\[\]-]+)\)\s*echo (interim[12]);;", m.group(1)):
        for p in pats.split("|"):
            if re.fullmatch(r"[0-9a-z]+", p): out[p] = host
    return out


def parse_list(slotpick_text, name):
    m = re.search(rf"^{name}=\(\$\{{[A-Z_]+:-([^}}]*)\}}\)", slotpick_text, re.M)
    return m.group(1).split() if m else []


def parse_locks(text):
    """One host's lock read ("SLOT <x> <deps>", then HOLDER/WAITING lines; "NOW <epoch>") -> ({slot: {...}}, now)."""
    slots, cur, now = {}, None, None
    for line in text.splitlines():
        if line.startswith("SLOT "):
            p = line.split()
            cur = p[1]; slots[cur] = {"holder": None, "waiting": [], "deps": int(p[2]) if len(p) > 2 and p[2].isdigit() else 0}
        elif line.startswith("NOW "):
            now = int(line.split()[1])
        elif cur and (line.startswith("HOLDER ") or line.startswith("WAITING ")):
            kind, _, js = line.partition(" ")
            try: d = json.loads(js)
            except ValueError: continue
            if kind == "HOLDER": slots[cur]["holder"] = d
            else: slots[cur]["waiting"].append(d)
    return slots, now


def parse_load(text):
    """(load5, cores) from a lock read's "LOAD <load5> <nproc>" line, or None (unreadable: fail open)."""
    m = re.search(r"^LOAD ([0-9.]+) ([0-9]+)\s*$", text, re.M)
    return (float(m.group(1)), int(m.group(2))) if m and int(m.group(2)) > 0 else None


def _epoch(s):
    try: return int(datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    except (TypeError, ValueError): return None


def _sha(entry):
    p = (entry or {}).get("purpose", "")
    m = re.search(r"\b([0-9a-f]{40})\b", p)
    return m.group(1) if m else ""


def kind_of(rec, lane=""):
    if lane == "union": return "union"
    if not rec: return "whole"
    tag, sc = rec.get("tag", ""), os.path.basename(rec.get("script", "") or "")
    args = str(rec.get("args", ""))
    if sc == "queue-X-l9union.sh" or tag.startswith("l9union"): return "union"
    # L6 3 Dec (10-move read): a full-surface lane run (not its --self-test), the tests lane and the vec suites are
    # whole-backend runs, whatever their tag prefix (gatefslrel15304 ran 2.5 h and was taken for a 45-min gate row).
    if re.search(r"full-surface-classification-lane\.sh(?!\+--self-test)|check-tests-lane|vector-security-suites", args): return "whole"
    if re.match(r"(cover|gate|gatefsc|bt|retfix)", tag) or sc == "queue-X-gaterow.sh": return "cover"
    if tag.startswith("gated"): return "gated"
    return "whole"


def pinned(rec):
    blob = " ".join(str(rec.get(k, "")) for k in ("script", "args"))
    if re.search(r"vector-security|milvus", blob): return "vec/milvus gates pin it"
    if re.search(r"(^|\s)L6_SLOT=", str(rec.get("env", ""))): return "its record pins L6_SLOT"
    return ""


def plan(slots, recs, states, now, host_of, heavy=(), heavy_ok=(), exclusive=(), avoid=(), avoid_db=(), up=lambda s: True, load=None):
    """Pure planner: -> [(verdict, tag, src, dst, why)], verdict PROPOSE or KEEP. Never proposes a HOLDER or a row whose
    record does not read QUEUED."""
    by_slot_sha = {}
    for r in recs:
        by_slot_sha.setdefault((r.get("slot"), r.get("sha")), []).append(r)
    rec_by_holder = {}
    for x, s in slots.items():
        h = s.get("holder")
        if h:
            m = [r for r in by_slot_sha.get((x, _sha(h)), [])]
            rec_by_holder[x] = m[-1] if m else None

    def left(x):
        """Minutes until slot x's holder ends (>= 0), or None when the holder is younger than HOLDER_MIN_AGE."""
        h = slots[x].get("holder")
        if not h: return 0
        st = _epoch(h.get("since_utc"))
        age = (now - st) // 60 if st else 0
        if age < HOLDER_MIN_AGE_MIN: return None
        # A holder past its kind's estimate is overrunning, and how long it still takes is unknown: it counts as many minutes
        # again as it has overrun so far, at least OVERDUE_LEFT_MIN (10-move read: a floor alone made every overrunning
        # holder look about to end, so they won every target choice).
        est = EST[kind_of(rec_by_holder.get(x), h.get("lane", ""))]
        return est - age if age < est else max(OVERDUE_LEFT_MIN, age - est)

    def overrun(x):
        """True when slot x's holder has run past its kind's estimate (its end is then unknown: never a target)."""
        h = slots[x].get("holder")
        if not h: return False
        st = _epoch(h.get("since_utc"))
        return bool(st) and (now - st) // 60 >= EST[kind_of(rec_by_holder.get(x), h.get("lane", ""))]

    cands = []
    for x, s in slots.items():
        for i, w in enumerate(s["waiting"]):
            if w.get("lane") == "prio":
                cands.append((_epoch(w.get("since_utc")) or now, x, i, w))
    cands.sort()
    taken, out = set(), []
    for since, x, i, w in cands:
        sha = _sha(w)
        ms = [r for r in by_slot_sha.get((x, sha), []) if states.get(r["tag"]) == "QUEUED"]
        if len(ms) != 1:
            out.append(("KEEP", f"{x}:{sha[:8]}", x, "", f"{len(ms)} QUEUED launch records match slot {x} sha {sha[:8]}: no move")); continue
        rec = ms[0]; tag = rec["tag"]
        pin = pinned(rec)
        if pin: out.append(("KEEP", tag, x, "", pin)); continue
        lx = left(x)
        ahead = sum(EST["union"] if a.get("lane") == "union" else EST["cover"] for a in s_wait_ahead(slots[x]["waiting"], i))
        here = (lx if lx is not None else EST[kind_of(rec_by_holder.get(x), (slots[x].get("holder") or {}).get("lane", ""))]) + ahead
        hv = rec.get("heavy", "0") == "1"
        whole_row = kind_of(rec) == "whole"
        hot = {h for h, v in (load or {}).items() if v and v[0] > v[1]}   # XO 04:17: 5-min load above the core count
        best = None
        for y, t in slots.items():
            if y == x or y in taken: continue
            why = None
            if y not in host_of: why = "unknown slot"
            elif y in PINNED_SLOTS: why = PINNED_SLOTS[y]
            elif y in exclusive: why = "SLOT-EXCLUSIVE"
            elif host_of[y] in avoid or host_of[y] in avoid_db: why = "host avoided"
            elif not up(y): why = "host stopped"
            elif hv and y not in heavy and y not in heavy_ok: why = "not a heavy slot"
            elif any(a.get("lane") in ("union", "prio") for a in t["waiting"]): why = "has a union or prio waiter"
            elif not t.get("holder") and t["waiting"]: why = "no holder but waiters (in hand-over)"
            elif whole_row and host_of[y] in hot: why = "host over its cores: no whole-backend row moves there"
            if why: continue
            ly = left(y)
            if ly is None: continue
            if overrun(y): continue   # read 2: an overrunning holder's end cannot be predicted (k: release FSC 161 min in)
            cold = COLD_MIN if (slots[x].get("deps", 0) >= WARM_DEPS and t.get("deps", 0) < WARM_DEPS) else 0
            cost = ly + cold
            # an over-core host loses a tie (same minutes): the 0.5 never outweighs a whole minute
            rank = cost + (0.5 if host_of[y] in hot else 0)
            if best is None or rank < best[0]: best = (rank, y, ly, cold)
        if best is None:
            out.append(("KEEP", tag, x, "", f"no target queue (wait here ~{here} min)")); continue
        rank, y, ly, cold = best; cost = ly + cold
        gain = here - cost
        detail = (f"waited {(now - since) // 60} min; here ~{here} min (holder left {lx}, ahead {ahead}); {y} holder left ~{ly} min"
                  + (f" + cold target {cold} min (deps {slots[x].get('deps', 0)} -> {slots[y].get('deps', 0)})" if cold else "")
                  + f"; gain ~{gain} min")
        need = REPEAT_GAIN_MIN if int(rec.get("moves", 0) or 0) >= 1 else MIN_GAIN_MIN
        if gain < need:
            out.append(("KEEP", tag, x, y, detail + f" < {need}" + (" (moved before)" if need == REPEAT_GAIN_MIN else ""))); continue
        taken.add(y)
        out.append(("PROPOSE", tag, x, y, detail))
    return out


def s_wait_ahead(waiting, i):
    """The union and prio waiters ahead of waiter i (they go first; tier-other waiters behind a prio row do not)."""
    return [a for a in waiting[:i] if a.get("lane") in ("union", "prio")]


def read_rr_lists():
    def lines(p):
        try: return [l.split()[0] for l in open(p) if l.strip() and not l.startswith("#")]
        except OSError: return []
    import glob
    ad = lines(f"{RR}/SLOTPICK-AVOID-DB")
    for f in glob.glob(f"{RR}/SLOTPICK-AVOID-DB.d/*"): ad += lines(f)
    return set(lines(f"{RR}/SLOT-EXCLUSIVE")), set(lines(f"{RR}/SLOTPICK-AVOID")), set(ad)


LOCK_READ = ('cd ~/locks 2>/dev/null || exit 0; for f in BUILD-VM-IN-USE-*.lock; do [ -e "$f" ] || continue; '
             'x=${f#BUILD-VM-IN-USE-}; x=${x%.lock}; x=${x,,}; '
             'echo "SLOT $x $(ls ~/review_lane-$x/remote-target-l6/debug/deps 2>/dev/null | wc -l)"; '
             'grep -aE "^(HOLDER|WAITING)" "$f"; done; echo "NOW $(date +%s)"; '
             'echo "LOAD $(cut -d" " -f2 /proc/loadavg) $(nproc)"; echo LOCKREAD-OK\n')


def self_test():
    bad = 0
    def ok(name, cond):
        nonlocal bad
        print(("PASS " if cond else "FAIL ") + name); bad += (not cond)
    sp = open(f"{RR}/slotpick.sh").read()
    ho = parse_host_of(sp)
    ok("host_of parsed from slotpick.sh: 22 worker_a + 24 worker_b slots, no worker_c",
       sum(v == "worker_a" for v in ho.values()) == 22 and sum(v == "worker_b" for v in ho.values()) == 24 and "3a" not in ho)
    ok("HEAVY and HEAVY_OK parsed", "2c" in parse_list(sp, "HEAVY") and "j" in parse_list(sp, "HEAVY_OK"))
    now = 1_800_000_000
    def iso(mins_ago): return datetime.fromtimestamp(now - mins_ago * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    S = lambda n: f"{n:040x}"
    def ent(lane, sha, mins): return {"lane": lane, "purpose": f"remote-run {S(sha)}", "since_utc": iso(mins)}
    listing = "\n".join([
        "SLOT b 9000",
        "HOLDER " + json.dumps(ent("train-owner", 1, 20)),           # whole-backend, 20 min in: ~100 left
        "WAITING " + json.dumps(ent("prio", 2, 50)),                  # the prio row
        "WAITING " + json.dumps(ent("train-owner", 3, 40)),
        "SLOT h 9000",
        "HOLDER " + json.dumps(ent("train-owner", 4, 40)),            # cover, 40 min in: ~5 left
        "WAITING " + json.dumps(ent("train-owner", 5, 30)),           # tier other: allowed
        "SLOT k 9000",
        "HOLDER " + json.dumps(ent("train-owner", 6, 5)),             # holder 5 min old: never a target
        "SLOT q 9000",
        "HOLDER " + json.dumps(ent("train-owner", 7, 44)),
        "WAITING " + json.dumps(ent("union", 8, 3)),                  # union waiter: never a target
        "SLOT l 9000",                                                # vec pin, empty: never a target
        "SLOT c 9000",
        "HOLDER " + json.dumps(ent("prio", 9, 30)),                   # a RUNNING prio row (holder): never moved
        "NOW %d" % now])
    slots, n2 = parse_locks(listing)
    ok("parse_locks: 6 slots, NOW read", len(slots) == 6 and n2 == now and slots["b"]["waiting"][0]["lane"] == "prio")
    recs = [dict(tag="tlX-aaaa-b", slot="b", sha=S(1), script="/x/queue-X-t.sh", args="", env="", heavy="0"),
            dict(tag="cover1g1-bbbb-b", slot="b", sha=S(2), script="/x/queue-X-gaterow.sh", args="h scripts/x.sh", env="", heavy="0"),
            dict(tag="cover2-cccc-h", slot="h", sha=S(4), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0"),
            dict(tag="cover9-dddd-c", slot="c", sha=S(9), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0")]
    states = {"cover1g1-bbbb-b": "QUEUED", "cover9-dddd-c": "STARTED", "tlX-aaaa-b": "STARTED", "cover2-cccc-h": "STARTED"}
    hm = {"b": "worker_a", "h": "worker_a", "k": "worker_a", "q": "worker_a", "l": "worker_b", "c": "worker_a"}
    p = plan(slots, recs, states, now, hm)
    props = [(t, s, d) for v, t, s, d, _ in p if v == "PROPOSE"]
    ok("the prio row on b (behind a 20-min whole-backend holder) moves to h (cover holder ~5 min left)", props == [("cover1g1-bbbb-b", "b", "h")])
    ok("never a target: k (holder 5 min old), q (union waiter), l (vec pin)", all(d not in ("k", "q", "l") for _, _, d in props))
    ok("the running prio HOLDER on c is never proposed", all(t != "cover9-dddd-c" for t, _, _ in props) and not any(s == "c" for _, s, _ in props))
    p2 = plan(slots, recs, dict(states, **{"cover1g1-bbbb-b": "STARTED"}), now, hm)
    ok("a prio waiter whose record reads STARTED is never proposed (KEEP, 0 QUEUED records)", not any(v == "PROPOSE" for v, *_ in p2))
    p3 = plan(slots, [dict(r, args="scripts/check-vector-security-suites.sh") if r["slot"] == "b" else r for r in recs], states, now, hm)
    ok("a vec/milvus row is pinned (KEEP)", not any(v == "PROPOSE" for v, *_ in p3) and any("pin" in w for *_, w in p3))
    p4 = plan(slots, [dict(r, heavy="1") for r in recs], states, now, hm, heavy=("b",), heavy_ok=())
    ok("a heavy row goes only to a heavy slot (h is not: KEEP)", not any(v == "PROPOSE" for v, *_ in p4))
    slots_cold = json.loads(json.dumps(slots)); slots_cold["h"]["deps"] = 10; slots_cold["c"]["deps"] = 10
    p5 = plan(slots_cold, recs, states, now, hm)
    ok("a cold target adds COLD_MIN and the line says so", any("cold target" in w for *_, w in p5))
    two = parse_locks(listing.replace("SLOT h 9000", "SLOT h 9000").replace(
        '"lane": "train-owner", "purpose": "remote-run %s"' % S(3), '"lane": "prio", "purpose": "remote-run %s"' % S(3)))[0]
    recs2 = recs + [dict(tag="cover3-eeee-b", slot="b", sha=S(3), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0")]
    p6 = plan(two, recs2, dict(states, **{"cover3-eeee-b": "QUEUED"}), now, hm)
    dsts = [d for v, t, s, d, _ in p6 if v == "PROPOSE"]
    ok("two prio rows, one free target: only one is proposed to h", dsts.count("h") == 1)
    # One scenario per guard, where the forbidden choice would be the BEST one (so a mutant that drops the guard proposes it).
    def solo(target_lines, trecs, tstates):
        lst = "\n".join(["SLOT b 9000", "HOLDER " + json.dumps(ent("train-owner", 1, 20)), "WAITING " + json.dumps(ent("prio", 2, 50))]
                         + target_lines + ["NOW %d" % now])
        sl = parse_locks(lst)[0]
        return [(v, t, d) for v, t, s_, d, _ in plan(sl, recs[:2] + trecs, dict(states, **tstates), now, dict(hm, z="worker_b"))
                if v == "PROPOSE"]
    zc = [dict(tag="coverz-ffff-z", slot="z", sha=S(20), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0")]
    ok("guard: a target whose holder is 5 min old is never chosen (best by minutes otherwise)",
       solo(["SLOT z 9000", "HOLDER " + json.dumps(ent("train-owner", 20, 5))], zc, {"coverz-ffff-z": "STARTED"}) == [])
    ok("guard: a target with a union waiter is never chosen (best by minutes otherwise)",
       solo(["SLOT z 9000", "HOLDER " + json.dumps(ent("train-owner", 20, 44)), "WAITING " + json.dumps(ent("union", 21, 2))], zc,
            {"coverz-ffff-z": "STARTED"}) == [])
    ok("control: the same target with neither is chosen", solo(["SLOT z 9000", "HOLDER " + json.dumps(ent("train-owner", 20, 44))], zc,
            {"coverz-ffff-z": "STARTED"}) == [("PROPOSE", "cover1g1-bbbb-b", "z")])
    # A RUNNING row is never moved, even when a stale state poll says QUEUED: holders are not candidates at all.
    # The holder is a whole-backend prio row 20 min in (~100 min left) and h frees in ~5: moving it would "gain" 95 min.
    hl = parse_locks("\n".join(["SLOT c 9000", "HOLDER " + json.dumps(ent("prio", 30, 20)), "SLOT h 9000",
                                 "HOLDER " + json.dumps(ent("train-owner", 4, 40)), "NOW %d" % now]))[0]
    hr = [dict(tag="tlrun-abab-c", slot="c", sha=S(30), script="/x/queue-X-t.sh", args="", env="", heavy="0"), recs[2]]
    p7 = plan(hl, hr, {"tlrun-abab-c": "QUEUED", "cover2-cccc-h": "STARTED"}, now, hm)
    ok("a running prio HOLDER whose record reads QUEUED (stale poll) is never proposed, even with a 95-min gain",
       not any(v == "PROPOSE" for v, *_ in p7))
    # 10-move read fixes: a release full-surface run is whole-backend; an overrunning holder is not "about to end"
    ok("kind: a full-surface lane run is whole, its --self-test is a gate row",
       kind_of({"tag": "gatefslrel15304-06816cd7-k", "args": "h p scripts/full-surface-classification-lane.sh+--release"}) == "whole"
       and kind_of({"tag": "gatefslst-9a2071c1-2c", "args": "h p scripts/full-surface-classification-lane.sh+--self-test"}) == "cover")
    ov = parse_locks("\n".join(["SLOT b 9000", "HOLDER " + json.dumps(ent("train-owner", 1, 20)), "WAITING " + json.dumps(ent("prio", 2, 50)),
                                 "SLOT y 9000", "HOLDER " + json.dumps(ent("train-owner", 40, 150)),       # gate row 150 min in: 105 over
                                 "SLOT w 9000", "HOLDER " + json.dumps(ent("train-owner", 41, 30)),        # gate row 30 min in: 15 left
                                 "NOW %d" % now]))[0]
    ovr = recs[:2] + [dict(tag="g40-0040-y", slot="y", sha=S(40), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0"),
                      dict(tag="g41-0041-w", slot="w", sha=S(41), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0")]
    pov = plan(ov, ovr, dict(states, **{"g40-0040-y": "STARTED", "g41-0041-w": "STARTED"}), now, dict(hm, y="worker_a", w="worker_b"))
    ok("an overrunning holder (105 min over) is never a target; one 15 min from its end is",
       [(t, d) for v, t, s_, d, _ in pov if v == "PROPOSE"] == [("cover1g1-bbbb-b", "w")])
    ovo = parse_locks("\n".join(["SLOT b 9000", "HOLDER " + json.dumps(ent("train-owner", 1, 20)), "WAITING " + json.dumps(ent("prio", 2, 50)),
                                  "SLOT y 9000", "HOLDER " + json.dumps(ent("train-owner", 40, 50)), "NOW %d" % now]))[0]
    ok("an overrunning holder is never a target, even as the only one (gate row 50 min in, estimate 45)",
       not any(v == "PROPOSE" for v, *_ in plan(ovo, ovr, dict(states, **{"g40-0040-y": "STARTED"}), now, dict(hm, y="worker_a"))))
    # Source side: a holder 60 min past its estimate counts 60 more (not the 15 floor), so the row behind it moves.
    srco = parse_locks("\n".join(["SLOT b 9000", "HOLDER " + json.dumps(ent("train-owner", 1, 180)), "WAITING " + json.dumps(ent("prio", 2, 50)),
                                   "SLOT w 9000", "HOLDER " + json.dumps(ent("train-owner", 41, 30)), "NOW %d" % now]))[0]
    ok("a row behind a holder 60 min over its estimate moves (gain ~45), it is not taken for 15 min from its end",
       [(t, d) for v, t, s_, d, _ in plan(srco, ovr, dict(states, **{"g41-0041-w": "STARTED"}), now, dict(hm, w="worker_b")) if v == "PROPOSE"]
       == [("cover1g1-bbbb-b", "w")])
    # XO 04:17: host load. Two equal targets, h on a hot host (worker_a), w on a cool one (worker_b).
    eq = parse_locks("\n".join(["SLOT b 9000", "HOLDER " + json.dumps(ent("train-owner", 1, 20)), "WAITING " + json.dumps(ent("prio", 2, 50)),
                                 "SLOT h 9000", "HOLDER " + json.dumps(ent("train-owner", 41, 30)),
                                 "SLOT w 9000", "HOLDER " + json.dumps(ent("train-owner", 42, 30)), "NOW %d" % now]))[0]
    eqr = recs[:2] + [dict(tag="g41-0041-h", slot="h", sha=S(41), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0"),
                      dict(tag="g42-0042-w", slot="w", sha=S(42), script="/x/queue-X-gaterow.sh", args="", env="", heavy="0")]
    eqs = dict(states, **{"g41-0041-h": "STARTED", "g42-0042-w": "STARTED"})
    hmw = dict(hm, w="worker_b")
    def dst(ld, rr=eqr): return [d for v, t, s_, d, _ in plan(eq, rr, eqs, now, hmw, load=ld) if v == "PROPOSE"]
    hotld = {"worker_a": (117.0, 96), "worker_b": (60.0, 96)}
    ok("load: an over-core host loses a tie (h hot, w cool -> w)", dst(hotld) == ["w"])
    ok("load: with the load unreadable the choice is as before (fail open: first equal target)", dst(None) == dst({}) and len(dst(None)) == 1)
    wr = [dict(r, args="scripts/check-tests-lane.sh") if r["tag"] == "cover1g1-bbbb-b" else r for r in eqr]
    ok("load: a whole-backend row never moves to an over-core host (only h free -> no move)",
       [d for v, t, s_, d, _ in plan({k: eq[k] for k in ("b", "h")}, wr, eqs, now, hmw, load=hotld) if v == "PROPOSE"] == [])
    ok("load: a gate row may still go to an over-core host when it is the only target",
       [d for v, t, s_, d, _ in plan({k: eq[k] for k in ("b", "h")}, eqr, eqs, now, hmw, load=hotld) if v == "PROPOSE"] == ["h"])
    ok("parse_load: reads LOAD, None when absent", parse_load("NOW 1\nLOAD 117.20 96\nLOCKREAD-OK") == (117.2, 96) and parse_load("NOW 1") is None)
    # XO 3 Dec anti-churn: a row moved once needs a 30-min gain to move again
    mv1 = [dict(r, moves=1) if r["tag"] == "cover1g1-bbbb-b" else r for r in ovr]
    ok("anti-churn: a once-moved row still moves for a 45-min gain", [d for v, t, s_, d, _ in plan(srco, mv1, dict(states, **{"g41-0041-w": "STARTED"}), now, dict(hm, w="worker_b")) if v == "PROPOSE"] == ["w"])
    small = parse_locks("\n".join(["SLOT b 9000", "HOLDER " + json.dumps(ent("train-owner", 1, 85)), "WAITING " + json.dumps(ent("prio", 2, 50)),
                                    "SLOT w 9000", "HOLDER " + json.dumps(ent("train-owner", 41, 30)), "NOW %d" % now]))[0]   # here 25, w 15... gain 20: fresh moves (>=15), once-moved stays (<30)
    gsm = lambda rr: [d for v, t, s_, d, _ in plan(small, rr, dict(states, **{"g41-0041-w": "STARTED"}), now, dict(hm, w="worker_b")) if v == "PROPOSE"]
    ok("anti-churn: a 20-ish-min gain moves a fresh row but not a once-moved one", gsm(ovr) == ["w"] and gsm(mv1) == [])
    # mutant guards: a planner that also offers holders, or skips the QUEUED check, must fail the two safety tests
    print("PRIO-MOVE-TEST " + ("PASS" if bad == 0 else f"FAIL ({bad})")); return 1 if bad else 0


if __name__ == "__main__":
    import sys
    if "--self-test" in sys.argv: sys.exit(self_test())
