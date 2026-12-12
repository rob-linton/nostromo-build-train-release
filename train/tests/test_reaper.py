#!/usr/bin/env python3
"""Rule tests for the reaper's decide(): every keep/wait/unknown rule and each way a row is superseded.
Run: python3 train/tests/test_reaper.py   (exit 1 on any FAIL)"""
import os
import subprocess
import sys
import tempfile

os.environ["TRAIN_V3_STATE"] = tempfile.mkdtemp(prefix="train-v3-test-")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import reaper as R      # noqa: E402
import trainlib as T    # noqa: E402

NOW = 1_800_000_000
OLD = "a" * 40
NEW = "b" * 40
OTHER = "c" * 40
fails = 0


def ok(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


def row(tag, state="running", sha=OLD, started=NOW - 600, pr=15000):
    p = T.parse_tag(tag)
    return {"tag": tag, "stem": p["stem"], "sha8": p["sha8"], "kind": p["kind"], "pr": pr, "sha": sha, "state": state,
            "host": "worker_a", "started_at": started if state == "running" else None, "queued_at": started}


def facts(state="OPEN", head=NEW, seen=(OLD, NEW), moved=NOW - 1000, twins=(), pinned=(), open_heads=None, protect=(), closed_seen=None, same=False):
    return {"same_tree": (lambda a, b: same),      # False: the row's commit and the head differ in content (the ordinary case)
            "changes": {15000: {"pr": 15000, "head": head, "state": state, "closed_seen": closed_seen}},
            "heads_seen": {15000: set(seen)}, "moved_at": {(15000, head): moved},
            "open_heads": set(open_heads if open_heads is not None else ([head] if state == "OPEN" else [])),
            "pinned": set(pinned), "protect": set(protect), "rows_by_pr": {15000: list(twins)}, "p90": {}}


r = row("cover15000g1a2b-aaaaaaaa-q")
ok("replaced head that was seen as the head -> end", R.decide(r, facts(), NOW)[0] == "end")
ok("row at the current head -> keep", R.decide(row("cover15000g1a2b-bbbbbbbb-q", sha=NEW), facts(), NOW)[0] == "keep")
ok("commit never seen as a head and no twin -> unknown (a deliberate proof at an ancestor)",
   R.decide(r, facts(seen=(NEW,)), NOW)[0] == "unknown")
tw = row("cover15000g1a2b-bbbbbbbb-w", sha=NEW)
ok("never seen as a head but the same gate runs at the current head (twin) -> end",
   R.decide(r, facts(seen=(NEW,), twins=[tw]), NOW)[0] == "end")
ok("a twin with a different stem does not count", R.decide(r, facts(seen=(NEW,), twins=[row("cover15000g9999-bbbbbbbb-w", sha=NEW)]), NOW)[0] == "unknown")
# L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): a replaced head of an OPEN change is ended at once (no grace, no minimum age)
ok("head moved 60 s ago -> end at once (replaced-head grace 0)", R.decide(r, facts(moved=NOW - 60), NOW)[0] == "end")
ok("row 30 s old at a replaced head -> end at once (replaced-head minimum age 0)", R.decide(row("cover15000g1a2b-aaaaaaaa-q", started=NOW - 30), facts(), NOW)[0] == "end")
ok("MERGED change, row 30 s old -> wait (MIN_AGE_S still applies to merged/closed)", R.decide(row("cover15000g1a2b-aaaaaaaa-q", started=NOW - 30), facts(state="MERGED", head=OTHER, closed_seen=NOW - 900), NOW)[0] == "wait")
ok("commit pinned in a merge queue -> keep", R.decide(r, facts(pinned=[OLD]), NOW)[0] == "keep")
ok("commit is another open change's head -> keep", R.decide(r, facts(open_heads=[NEW, OLD]), NOW)[0] == "keep")
ok("pp-protect tag -> keep", R.decide(r, facts(protect=[r["tag"]]), NOW)[0] == "keep")
for t in ("l9unionc15000-aaaaaaaa-2", "l9uniontip15000-aaaaaaaa-2", "l9union15000-aaaaaaaa-s", "l6-union15000b-aaaaaaaa-q",
          "syncmo15000-aaaaaaaa-q", "l3smo15000-aaaaaaaa-q", "crall-aaaaaaaa-q", "gatedr36-aaaaaaaa-q", "cut37-x-aaaaaaaa-q",
          "l1sl3-aaaaaaaa-q", "l6vbc-aaaaaaaa-q", "rc36-aaaaaaaa-c", "pre-15000-aaaaaaaa-c", "l4so15000-aaaaaaaa-q",
          "cut33pplinks-aaaaaaaa-q", "simc11-15000-console-aaaaaaaa-q", "intppchat-aaaaaaaa-q"):
    ok(f"never-list tag {t} -> keep", R.decide(row(t), facts(), NOW)[0] == "keep")
# a re-parent with identical content (8 Dec 2026, #86004): the same tree is not superseded; an unread tree does nothing
v = R.decide(r, facts(same=True), NOW)
ok("replaced head whose commit has the SAME tree as the current head -> keep, and it says why", v[0] == "keep" and v[1] == R.SAME_TREE and v[2].get("same_tree") is True)
v = R.decide(r, facts(same=None), NOW)
ok("replaced head, a tree that could not be read -> unknown (nothing done this round)", v[0] == "unknown" and v[1] == R.TREE_UNREAD)
ok("replaced head with a DIFFERENT tree -> end, exactly as before", R.decide(r, facts(same=False), NOW)[:2] == ("end", "replaced head"))
ok("same tree, and the same gate already launched at the current head (twin) -> still keep", R.decide(r, facts(same=True, twins=[tw]), NOW)[0] == "keep")
ok("same tree, lane row at a replaced head -> keep", R.decide(row("l3g92x15000-aaaaaaaa-q"), dict(facts(same=True), left_at={(15000, OLD): NOW - 900}), NOW)[0] in ("keep",))
ok("a MERGED change's row is ended whatever its tree", R.decide(r, facts(state="MERGED", closed_seen=NOW - 1000, same=True), NOW)[0] == "end")
ok("a CLOSED change's row is ended even when no tree can be read", R.decide(r, facts(state="CLOSED", closed_seen=NOW - 1000, same=None), NOW)[0] == "end")
ok("the tree is not asked for a row at the current head", R.decide(row("cover15000g1a2b-bbbbbbbb-q", sha=NEW), dict(facts(), same_tree=lambda a, b: 1 / 0), NOW)[0] == "keep")
ok("same tree with the head move still inside the grace -> keep, not wait (it would be kept after the grace too)", R.decide(r, facts(moved=NOW - 60, same=True), NOW)[0] == "keep")
ok("facts without the tree reader (an old caller) -> unknown, never an end on a guess", R.decide(r, {k: v_ for k, v_ in facts().items() if k != "same_tree"}, NOW)[0] == "unknown")
d = tempfile.mkdtemp()
subprocess.run("cd %s && git init -q a && cd a && git config user.email t@t && git config user.name t && echo 1 > f && git add f && git commit -qm one && git commit -q --allow-empty -m two && echo 2 > f && git commit -qam three" % d, shell=True, check=True)
shas = subprocess.run(["git", "-C", d + "/a", "log", "--format=%H", "--reverse"], capture_output=True, text=True).stdout.split()
R.CLONES = [d + "/nowhere", d + "/a"]; R._tree_cache.clear()
ok("real git: a commit and its empty child have the same tree", R.same_tree(shas[0], shas[1]) is True)
ok("real git: a commit that changes a file has a different tree", R.same_tree(shas[1], shas[2]) is False)
ok("real git: a commit that is not on this box cannot be told", R.same_tree(shas[0], "f" * 40) is None and R.same_tree("", shas[0]) is None)
ok("real git: short ids work as the store keeps them", R.same_tree(shas[0][:8], shas[1]) is True)
# "unknown" must not become "never": a row unread for ten minutes is reported, once
st, rep = R.tree_unread_track({}, ["a", "b"], NOW)
ok("first round unread: remembered, nothing reported", st == {"a": [NOW, False], "b": [NOW, False]} and rep == [])
st, rep = R.tree_unread_track(st, ["a", "b"], NOW + 599)
ok("599 s unread: not yet", rep == [])
st, rep = R.tree_unread_track(st, ["a"], NOW + 600)
ok("600 s unread: reported with its seconds; a row read again drops out", rep == [("a", 600)] and st == {"a": [NOW, True]})
st, rep = R.tree_unread_track(st, ["a", "b"], NOW + 1300)
ok("reported once only; a row that comes back starts afresh", rep == [] and st == {"a": [NOW, True], "b": [NOW + 1300, False]})
ok("nothing unread: the state empties", R.tree_unread_track(st, [], NOW + 1400) == ({}, []))
ok("no known change -> unknown", R.decide(row("cover15000g1a2b-aaaaaaaa-q", pr=None), facts(), NOW)[0] == "unknown")
ok("unknown change number -> unknown", R.decide(row("cover84999g1a2b-aaaaaaaa-q", pr=84999), facts(), NOW)[0] == "unknown")
ok("change MERGED -> end", R.decide(r, facts(state="MERGED", head=OTHER, closed_seen=NOW - 900), NOW)[0] == "end")
ok("change CLOSED -> end", R.decide(r, facts(state="CLOSED", head=OLD[:0] or OTHER, closed_seen=NOW - 900), NOW)[0] == "end")
ok("change ended inside the grace -> wait", R.decide(r, facts(state="MERGED", head=OTHER, closed_seen=NOW - 30), NOW)[0] == "wait")
ok("merged at the row's own commit -> keep (current head rule comes first)", R.decide(r, facts(state="MERGED", head=OLD, closed_seen=NOW - 900), NOW)[0] == "keep")
long_run = row("cover15000g1a2b-aaaaaaaa-q", started=NOW - 21 * 60)
ok("running past 85% of its kind's usual length -> end (NEAR_DONE off: a replaced head is void however far it got)", R.decide(long_run, facts(), NOW)[0] == "end")
R.NEAR_DONE = 0.85
ok("NEAR_DONE set back to 0.85 by env -> keep, as before", R.decide(long_run, facts(), NOW)[0] == "keep")
R.NEAR_DONE = 0.0
ok("a queued row is never 'nearly done' -> end", R.decide(row("cover15000g1a2b-aaaaaaaa-q", state="queued", started=NOW - 3 * 3600), facts(), NOW)[0] == "end")
ok("queued row: sha unknown but the 8-hex matches one seen head -> end",
   R.decide(row("cover15000g1a2b-aaaaaaaa-q", state="queued", sha=None), facts(), NOW)[0] == "end")
fl = facts(); fl["left_at"] = {(15000, OLD): NOW - 300}
ok("lane row launched BEFORE its commit stopped being the head -> end", R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 600), fl, NOW)[0] == "end")
ok("tests-lane row launched before the move -> end", R.decide(row("tl15000-aaaaaaaa-o", started=NOW - 600), fl, NOW)[0] == "end")
v = R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 200), fl, NOW)
ok("lane row launched AFTER the head moved (a red reproduction at the old commit) -> keep, listed as left", v[0] == "keep" and v[1] == R.LANE_LEFT)
ok("lane row, move time not on record -> keep", R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 600), facts(), NOW)[0] == "keep")
ok("a cover row launched after the head moved is still superseded (the train launched it) -> end", R.decide(row("cover15000g1a2b-aaaaaaaa-q", started=NOW - 200), fl, NOW)[0] == "end")
fm = facts(state="MERGED", head=OTHER, closed_seen=NOW - 900)
ok("lane row for a merged change, launched before the merge -> end", R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 1200), fm, NOW)[0] == "end")
ok("lane row launched after the merge -> keep", R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 600), fm, NOW)[0] == "keep")
fh = facts(seen=(NEW,)); fh["heads8"] = {15000: {"aaaaaaaa"}}
ok("head known only from the signer's log (8-hex) -> end", R.decide(r, fh, NOW)[0] == "end")
fh["heads8"] = {85001: {"aaaaaaaa"}}
ok("the signer saw that 8-hex on a different change -> unknown", R.decide(r, fh, NOW)[0] == "unknown")
fc = facts(seen=(NEW,)); fc["contains"] = lambda h, s8: False
ok("cover row, head history unknown, commit does not contain the current head -> end", R.decide(r, fc, NOW)[0] == "end")
fc["contains"] = lambda h, s8: True
ok("cover row whose commit contains the current head (test head) -> keep", R.decide(r, fc, NOW)[0] == "keep")
fc["contains"] = lambda h, s8: None
ok("cover row, containment cannot be told -> unknown", R.decide(r, fc, NOW)[0] == "unknown")
fc["contains"] = lambda h, s8: False
ok("a lane row gets no by-construction credit -> unknown", R.decide(row("l1hr15000-aaaaaaaa-w"), fc, NOW)[0] == "unknown")
nf = os.path.join(T.STATE, "REAPER-NEVER"); os.makedirs(T.STATE, exist_ok=True)
open(nf, "w").write("# fixture\ntag:^l5gs13\nsha:aaaaaaaa\npr:85001\ntag:([bad\nnonsense line\n")
nv = R.load_never(nf)
ok("REAPER-NEVER: a bad regex and a nonsense line are ignored, the rest load", len(nv["tag"]) == 1 and nv["sha"] == ["aaaaaaaa"] and nv["pr"] == {85001})
fn = facts(); fn["never"] = nv
ok("REAPER-NEVER sha: a row at a named commit -> keep", R.decide(r, fn, NOW)[0] == "keep")
fn["never"] = R.load_never("/nonexistent")
ok("REAPER-NEVER absent: nothing extra is protected -> end", R.decide(r, fn, NOW)[0] == "end")
fn["never"] = {"tag": nv["tag"], "sha": [], "pr": set()}
ok("REAPER-NEVER tag: l5gs13lab row -> keep", R.decide(row("l5gs13lab-aaaaaaaa-q"), fn, NOW)[0] == "keep")
ok("REAPER-NEVER tag does not catch other rows -> end", R.decide(r, fn, NOW)[0] == "end")
fn["never"] = {"tag": [], "sha": [], "pr": {15000}}
ok("REAPER-NEVER pr: every row of a named change -> keep", R.decide(r, fn, NOW)[0] == "keep")
# L6 12 Dec (Captain 08:09Z (a) / optimiser (A)): never-list additions and the allowlist that replaces the lane-left rule
fa = facts(); fa["left_at"] = {(15000, OLD): NOW - 300}
fa["allow"] = [__import__("re").compile("^l6tb"), __import__("re").compile("fk$")]
ok("allowlist loaded: lane row launched after the move, stem not listed -> end", R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 200), fa, NOW)[0] == "end")
ok("allowlist loaded: lane row move time unknown, not listed -> end", R.decide(row("l3t15000-aaaaaaaa-w", started=NOW - 600), dict(fa, left_at={}), NOW)[0] == "end")
ok("allowlist loaded: a red-before stem on the list -> keep (left)", R.decide(row("l6tb15000-aaaaaaaa-w", started=NOW - 200), fa, NOW)[:2] == ("keep", R.LANE_LEFT))
ok("gatedw row is by construction (launched at the head) -> end even with the old lane rule", R.decide(row("gatedw15000-aaaaaaaa-w", started=NOW - 200), fl, NOW)[0] == "end")
for t_ in ("l9vs15000-aaaaaaaa-q", "l9tl15000-aaaaaaaa-q", "l9rdd-aaaaaaaa-q"):
    ok(f"l9 base-tip row {t_} -> keep (never list)", R.decide(row(t_), facts(), NOW)[0] == "keep")
# v2 (observer condition (a)): the class-release entries now live in REAPER-NEVER as pr:<N> and tag:^<stem>
nf2 = os.path.join(T.STATE, "REAPER-NEVER2"); open(nf2, "w").write("pr:85000  # class-release.txt: member\ntag:^l6msd  # class-release.txt: pre-cut\n")
fr = facts(); fr["never"] = R.load_never(nf2)
ok("REAPER-NEVER pr line copied from class-release -> keep", R.decide(r, fr, NOW)[0] == "keep")
fr["never"] = {"tag": fr["never"]["tag"], "sha": [], "pr": set()}
ok("REAPER-NEVER tag:^<stem> copied from class-release -> keep", R.decide(row("l6msd85001-aaaaaaaa-q"), fr, NOW)[0] == "keep")
ok("REAPER-NEVER tag:^<stem> does not catch another stem -> end", R.decide(row("l6msx15000-aaaaaaaa-q", started=NOW - 600), dict(fr, left_at={(15000, OLD): NOW - 300}, allow=[]), NOW)[0] == "end")
ok("the reaper no longer reads rr/class-release.txt", not hasattr(R, "load_release"))
ok("allowlist unreadable -> None (old lane rule)", R.load_allow("/nonexistent/x") is None)
ok("waiter_pr: #PR in the hint", R.waiter_pr("queue-X-gaterow.sh " + OLD + " cover15000one scripts/x.sh #85000") == (15000, None))
ok("waiter_pr: from a cover tag", R.waiter_pr("x " + OLD + " cover85001g1a2b scripts/x.sh")[0] == 85001)
R.RULE = "twin"
ok("rule twin: a replaced head with no twin -> unknown", R.decide(r, facts(), NOW)[0] == "unknown")
ok("rule twin: with a twin -> end", R.decide(r, facts(twins=[tw]), NOW)[0] == "end")
R.RULE = "head"

# modes: a mode file that is unreadable or odd means dry; REAPER-OFF wins
os.makedirs(T.STATE, exist_ok=True)
ok("no mode file -> dry", R.mode(False) == "dry")
open(os.path.join(T.STATE, "REAPER-MODE"), "w").write("all\n")
ok("mode file 'all' -> all", R.mode(False) == "all")
ok("--dry-run beats the mode file", R.mode(True) == "dry")
open(os.path.join(T.STATE, "REAPER-MODE"), "w").write("everything\n")
ok("unknown mode word -> dry", R.mode(False) == "dry")
open(os.path.join(T.STATE, "REAPER-OFF"), "w").write("x")
ok("REAPER-OFF -> off", R.mode(False) == "off")

# gather fails closed on a stale change list
c = T.db()
ok("gather with no change list -> None (no action)", R.gather(c)[0] is None)
T.kv_set(c, "changes.ok", "1"); T.kv_set(c, "changes.last", T.now() - 3600); c.commit()
ok("gather with a stale change list -> None", R.gather(c)[0] is None)

print("FAILS", fails)
sys.exit(1 if fails else 0)
