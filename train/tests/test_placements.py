#!/usr/bin/env python3
"""Tests for the watchdog's reader of rr/placements.log (train/bin/measure/placements.py) and its two alerts in
train/bin/watchdog.py: ROW-NOT-LAUNCHED (a page) and PLACEMENTS-UNREAD (a warning), plus the count carried by
ROWS-DROPPED-AND-OWED. Run: python3 train/tests/test_placements.py
Everything is made-up log lines and store facts in memory or in a temp folder: the live train, the real state store
and the real rr/placements.log are never read or written. The numbered cases are the fourteen checks agreed with the
observer on 8 Dec 2026 (/var/tmp/train-v3-placements-text-20261208.md), with check 7 split into 7 and 7b by its ruling.
"""
import os
import shutil
import sys
import tempfile
import time
import traceback

TMP = tempfile.mkdtemp(prefix="wd-place-test-")
RR, STAGE89, LANE_SIX, STATE = (os.path.join(TMP, d) for d in ("rr", "stage89", "lane_six", "state"))
for d in (RR, os.path.join(STAGE89, "union"), LANE_SIX, STATE):
    os.makedirs(d)
os.environ.update(TRAIN_V3_STATE=STATE, TRAIN_RR=RR, TRAIN_STAGE89=STAGE89, TRAIN_LANE_SIX=LANE_SIX)
for k in [k for k in os.environ if k.startswith("TRAIN_WD_")]:
    del os.environ[k]

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "train", "bin"))
sys.path.insert(0, os.path.join(REPO, "train", "bin", "measure"))
sys.path.insert(0, os.path.join(REPO, "train", "lib"))
import watchdog as W      # noqa: E402
import placements as P    # noqa: E402

NOW = 1796520000
H = 3600


def ts(ago):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - ago))


def nl(ago, tag, pr, why, text="remote-run: the remote command is 162878 bytes, over the 131072 limit"):
    head = tag.rsplit("-", 1)[1]
    return f"{ts(ago)} NOT-LAUNCHED {tag} pr={pr} head={head} why={why} :: {text}"


def la(ago, tag, pr, host="192.0.2.157", slot="q"):
    return f"{ts(ago)} LAUNCHED {tag} {host} {slot} pr={pr} head={tag.rsplit('-', 1)[1]}"


OPEN = {"86004": ("OPEN", "11111111" + "0" * 32), "85553": ("OPEN", "22222222" + "0" * 32), "84954": ("OPEN", "33333333" + "0" * 32),
        "15900": ("OPEN", "44444444" + "0" * 32), "15700": ("MERGED", "55555555" + "0" * 32), "15800": ("OPEN", "99999999" + "0" * 32)}
REL = {"prs": {"86004"}, "tags": ["r38tools"]}


def judge(lines, changes=OPEN, launched=None, release=REL, bottoms=None, exempt=(), **kw):
    return P.judge(lines, NOW, changes, launched or {}, release, {84954: 16} if bottoms is None else bottoms, set(exempt), **kw)


def facts(lines, rows=(), held=(), drops=None, stacks=None, **kw):
    """Watchdog facts with the placements reading made from these lines."""
    st = {84954: 16} if stacks is None else stacks
    f = {"now": NOW, "placements": judge(lines, bottoms=st, **kw), "rows": list(rows), "stacks": st, "hold_file": set(),
         "held_changes": [{"pr": p} for p in held], "launcher_drops": drops}
    return f


def alerts(f):
    return sorted((a.id, a.severity) for r in (W.rule_row_not_launched, W.rule_placements_unread, W.rule_rows_dropped_and_owed, W.rule_row_launched_repeatedly) for a in r(f))


def msg(f, aid):
    for r in (W.rule_row_not_launched, W.rule_placements_unread, W.rule_rows_dropped_and_owed, W.rule_row_launched_repeatedly):
        for a in r(f):
            if a.id == aid:
                return a.message
    raise AssertionError(f"no alert {aid}: {alerts(f)}")


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def eq(got, want, what=""):
    assert got == want, f"{what}: got {got!r}, want {want!r}"


@case
def c01_refused_for_a_release_class_change_open_at_that_head_pages_with_the_line_verbatim():
    f = facts([nl(600, "l1x86004-11111111", "86004", "refused")])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")])
    m = msg(f, "ROW-NOT-LAUNCHED #86004")
    assert "remote-run: the remote command is 162878 bytes, over the 131072 limit" in m and "refused" in m and "l1x86004-11111111" in m, m
    assert "release class" in m and "10 min" in m, m


@case
def c02_a_later_launched_line_for_that_tag_and_head_closes_it():
    f = facts([nl(600, "l1x86004-11111111", "86004", "refused"), la(300, "l1x86004-11111111", "86004")])
    eq(alerts(f), [])
    # one line per ATTEMPT: refused twice, then one LAUNCHED closes both
    f = facts([nl(900, "l1x86004-11111111", "86004", "refused"), nl(600, "l1x86004-11111111", "86004", "no-pick"), la(300, "l1x86004-11111111", "86004")])
    eq(alerts(f), [])
    # a LAUNCHED line BEFORE the refusal does not close it, nor one for another head or another row
    f = facts([la(900, "l1x86004-11111111", "86004"), nl(600, "l1x86004-11111111", "86004", "refused"), la(300, "l1x86004-aaaaaaaa", "86004"), la(200, "l1y86004-11111111", "86004")])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")])


@case
def c03_the_store_showing_the_row_started_after_the_line_closes_it_without_a_launched_line():
    lines = [nl(600, "l1x86004-11111111", "86004", "refused")]
    eq(alerts(facts(lines, launched={"l1x86004-11111111": NOW - 500})), [], "started after the line")
    eq(alerts(facts(lines, launched={"l1x86004-11111111": NOW - 700})), [("ROW-NOT-LAUNCHED #86004", "page")], "started BEFORE the line: still owed")
    eq(alerts(facts(lines, launched={"l1x86004-aaaaaaaa": NOW - 500})), [("ROW-NOT-LAUNCHED #86004", "page")], "another head")


@case
def c04_no_pick_for_a_stack_bottom_pages():
    f = facts([nl(600, "l3cl84954-33333333", "84954", "no-pick", "SKIP #84954 l3cl84954: no pick")])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #84954", "page")])
    assert "16 open change(s) sit on it" in msg(f, "ROW-NOT-LAUNCHED #84954")


@case
def c05_error_for_a_change_on_an_exempt_line_pages():
    f = facts([nl(600, "l2t85553-22222222", "85553", "error", "launcher ended rc=143 with no placement line")], exempt={"85553"})
    eq(alerts(f), [("ROW-NOT-LAUNCHED #85553", "page")])
    assert "EXEMPT" in msg(f, "ROW-NOT-LAUNCHED #85553")


@case
def c06_refused_for_an_ordinary_open_change_is_counted_in_the_warning_and_does_not_page():
    f = facts([nl(1600, "l2t85553-22222222", "85553", "refused"), nl(1500, "l2u85553-22222222", "85553", "no-pick"), nl(1400, "l4t15900-44444444", "15900", "error")])
    eq(alerts(f), [("ROWS-DROPPED-AND-OWED", "warn")])
    m = msg(f, "ROWS-DROPPED-AND-OWED")
    assert "3 row(s) on 2 open change(s)" in m and "no-pick 1, refused 1, error 1" in m and "#85553" in m and "#85900" in m, m
    assert "rr/placements.log" in m, m
    # the change with nothing else running or waiting is named first
    f = facts([nl(1600, "l2t85553-22222222", "85553", "refused"), nl(1400, "l4t15900-44444444", "15900", "error")],
              rows=[{"pr": 85553, "state": "running", "tag": "x"}])
    m = msg(f, "ROWS-DROPPED-AND-OWED")
    assert m.index("#85900") < m.index("#85553"), m


@case
def c07_the_four_quiet_words_for_a_release_class_change_raise_nothing_and_are_counted():
    lines = [nl(600, "l1x86004-11111111", "86004", w, "x") for w in ("not-due", "duplicate", "head-moved", "nothing-to-run")]
    lines += [nl(500, "l4t15900-44444444", "15900", "not-due", "WCG NOT-DUE"), la(100, "l2z85553-22222222", "85553")]
    f = facts(lines)
    eq(alerts(f), [])
    line = W.placements_line(f)
    assert "1 launched" in line and "no-pick 0, refused 0, error 0 (owed)" in line, line
    assert "head-moved 1, not-due 2 (#85900, #86004), duplicate 1, nothing-to-run 1" in line, line


@case
def c07b_head_moved_and_not_due_on_a_release_row_at_a_fixed_commit_page():
    # the real case, 8 Dec 04:26:19Z: r38tools did not launch because its PR word failed the head re-check
    for w in ("head-moved", "not-due"):
        f = facts([nl(600, "r38tools-539d2645", "-", w, "SKIP #- r38tools: head now '', want 539d2645")])
        eq(alerts(f), [("ROW-NOT-LAUNCHED r38tools-539d2645", "page")], w)
        m = msg(f, "ROW-NOT-LAUNCHED r38tools-539d2645")
        assert w in m and "fixed commit" in m, m
    for w in ("duplicate", "nothing-to-run"):
        eq(alerts(facts([nl(600, "r38tools-539d2645", "-", w, "x")])), [], w)
    eq(alerts(facts([nl(600, "r38tools-539d2645", "-", "head-moved", "x"), la(300, "r38tools-539d2645", "-")])), [], "launched later")


@case
def c08_an_owed_line_whose_head_has_moved_or_whose_change_has_merged_raises_nothing():
    eq(alerts(facts([nl(600, "l1x86004-aaaaaaaa", "86004", "refused")])), [], "the change's head is 11111111 now")
    eq(alerts(facts([nl(600, "l2t15700-55555555", "15700", "refused")], release={"prs": {"15700"}, "tags": []})), [], "merged")
    ch = dict(OPEN)
    ch["86004"] = ("CLOSED", OPEN["86004"][1])
    eq(alerts(facts([nl(600, "l1x86004-11111111", "86004", "refused")], changes=ch)), [], "closed")


@case
def c09_a_row_with_no_change_pages_only_when_its_tag_is_on_a_release_tag_line():
    eq(alerts(facts([nl(600, "r38tools-539d2645", "-", "refused")])), [("ROW-NOT-LAUNCHED r38tools-539d2645", "page")])
    f = facts([nl(600, "adhoc-539d2645", "-", "refused")])
    eq(alerts(f), [], "no change and not a release row: nothing can close it, so it is counted only")
    assert "refused 1" in W.placements_line(f)
    eq(alerts(facts([nl(2000, "adhoc-539d2645", "-", "refused")])), [], "... and past the 15-min grace of the dropped-rows warning (16 Dec)")


@case
def c10_a_why_word_outside_the_seven_is_treated_as_error():
    f = facts([nl(600, "l1x86004-11111111", "86004", "confused")])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")])
    m = msg(f, "ROW-NOT-LAUNCHED #86004")
    assert "error" in m and "confused" in m, m
    assert "error 1 (owed)" in W.placements_line(f)


@case
def c11_a_line_that_cannot_be_read_is_counted_and_shown_and_the_others_are_still_read():
    f = facts(["garbage", nl(600, "l1x86004-11111111", "86004", "refused"), f"{ts(60)} NOT-LAUNCHED l1x86004-11111111 pr=86004 why=refused :: a line with no head", ""])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")])
    eq(f["placements"]["bad"], 2, "the empty line is not a line")
    assert "2 line(s) of rr/placements.log could not be read" in W.placements_line(f), W.placements_line(f)
    assert "2 line(s) of rr/placements.log could not be read" in msg(f, "ROW-NOT-LAUNCHED #86004")
    # 16 Dec (the observer): an unreadable line older than a day is no longer named on a page (the same 9 Dec lines were named
    # on every one); it is still counted for the status line and placements.py run by hand
    f = facts([f"{ts(2 * 86400)} NOT-LAUNCHED l1x86004-11111111 pr=86004 why=refused :: old, no head", nl(600, "l1x86004-11111111", "86004", "refused")])
    eq(f["placements"]["bad"], 1, "counted")
    assert "could not be read" not in msg(f, "ROW-NOT-LAUNCHED #86004"), msg(f, "ROW-NOT-LAUNCHED #86004")


@case
def c12_the_file_unreadable_is_a_warning_that_the_rule_is_blind_and_never_a_page():
    f = {"now": NOW, "placements": {"unread": "No such file or directory"}, "rows": [], "stacks": {}, "hold_file": set(), "held_changes": [], "launcher_drops": None}
    eq(alerts(f), [("PLACEMENTS-UNREAD", "warn")])
    assert "blind" in msg(f, "PLACEMENTS-UNREAD") and "No such file" in msg(f, "PLACEMENTS-UNREAD")
    assert "not read" in W.placements_line(f)
    # read through the real reader: a missing file, then a file nothing has written for a day while rows were started
    lines, why = P.read_lines(os.path.join(RR, "placements.log"), NOW)
    assert lines is None and why, (lines, why)
    f = facts([la(30 * H, "l2z85553-22222222", "85553")])
    f["placements"].update(last_write=NOW - 30 * H, store_rows_24h=412)
    eq(alerts(f), [("PLACEMENTS-UNREAD", "warn")])
    assert "412" in msg(f, "PLACEMENTS-UNREAD")
    f["placements"].update(store_rows_24h=0)
    eq(alerts(f), [], "nothing was started either: a quiet day")
    f["placements"].update(last_write=NOW - 60, store_rows_24h=412)
    eq(alerts(f), [])
    f = dict(f, placements=None)
    eq(alerts(f), [("PLACEMENTS-UNREAD", "warn")], "the reader itself did not run: blind, said")


@case
def c13_an_owed_line_stays_a_page_for_seven_days_and_is_counted_after_that():
    for ago, what in ((3 * H, "3 h"), (25 * H, "25 h"), (6 * 24 * H + 23 * H, "6 d 23 h")):
        f = facts([nl(ago, "l1x86004-11111111", "86004", "refused")])
        eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")], what)
    assert "25 h 00 min" in msg(facts([nl(25 * H, "l1x86004-11111111", "86004", "refused")]), "ROW-NOT-LAUNCHED #86004")
    f = facts([nl(8 * 24 * H, "l1x86004-11111111", "86004", "refused")])
    eq(alerts(f), [("ROWS-DROPPED-AND-OWED", "warn")], "8 days: outside the page's read, counted in the warning")
    assert "1 owed row(s) older than 7 days" in msg(f, "ROWS-DROPPED-AND-OWED"), msg(f, "ROWS-DROPPED-AND-OWED")
    # the counts line is two hours only
    line = W.placements_line(facts([nl(3 * H, "l1x86004-11111111", "86004", "refused"), nl(H, "l1y86004-11111111", "86004", "refused")]))
    assert "refused 1" in line and "2 row(s) not launched and still owed" in line, line


@case
def c14_two_changes_with_open_lines_are_two_pages_each_listing_only_its_own_rows():
    f = facts([nl(600, "l1x86004-11111111", "86004", "refused"), nl(500, "l1y86004-11111111", "86004", "error", "ERROR fail-closed"),
               nl(400, "l3cl84954-33333333", "84954", "no-pick", "SKIP #84954 l3cl84954: no pick")])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #84954", "page"), ("ROW-NOT-LAUNCHED #86004", "page")])
    a, b = msg(f, "ROW-NOT-LAUNCHED #86004"), msg(f, "ROW-NOT-LAUNCHED #84954")
    assert "l1x86004-11111111" in a and "l1y86004-11111111" in a and "84954" not in a, a
    assert "l3cl84954-33333333" in b and "86004" not in b, b


@case
def a_row_the_old_reader_already_counts_is_counted_once():
    # launchers still running write the old "SKIP ... no pick" lines; both readers run for a week, joined by tag
    old = {"distinct": 5, "changes": 2, "by_what": {}, "alive": 1, "launchers": 2, "moved": 0, "owed_rows": 1,
           "owed": [{"pr": "85553", "head": "22222222", "draft": False, "base": "main", "in_flight": False, "tags": ["l2t85553"], "first_t": NOW - 9 * H}]}
    f = facts([nl(1600, "l2t85553-22222222", "85553", "no-pick", "SKIP #85553 l2t85553: no pick"), nl(1500, "l2u85553-22222222", "85553", "refused")], drops=old)
    m = msg(f, "ROWS-DROPPED-AND-OWED")
    assert "1 row(s) on 1 open change(s)" in m and "refused 1" in m and "no-pick 0" in m, m      # the placements part: l2u only
    assert "1 test run(s) on 1 open change(s) were dropped by their launcher" in m, m               # the old part: l2t


@case
def the_old_warning_reads_exactly_as_before_when_the_log_has_nothing_owed():
    old = {"distinct": 5, "changes": 2, "by_what": {}, "alive": 1, "launchers": 2, "moved": 0, "owed_rows": 1,
           "owed": [{"pr": "85553", "head": "22222222", "draft": False, "base": "main", "in_flight": False, "tags": ["l2t85553"], "first_t": NOW - 9 * H}]}
    with_log = facts([la(100, "l2z85553-22222222", "85553")], drops=old)
    without = dict(with_log, placements=None)
    eq(W.rule_rows_dropped_and_owed(with_log), W.rule_rows_dropped_and_owed(without))


@case
def the_reader_follows_a_rotated_file_and_widens_its_read_until_it_reaches_the_window():
    p = os.path.join(RR, "placements.log")
    old = [nl(5 * 24 * H, "l1x86004-11111111", "86004", "refused")]
    filler = [la(4 * 24 * H - i, "l2z85553-22222222", "85553") for i in range(3000)]
    open(p + ".1", "w").write("\n".join(old + filler[:1500]) + "\n")
    open(p, "w").write("\n".join(filler[1500:] + [la(60, "l2z85553-22222222", "85553")]) + "\n")
    lines, why = P.read_lines(p, NOW, start=4096)
    assert why is None and lines[0] == old[0] and len(lines) == 3002, (why, len(lines or []))
    eq(alerts(facts(lines)), [("ROW-NOT-LAUNCHED #86004", "page")], "the owed line is in the rotated part")
    lines, _ = P.read_lines(p, NOW, start=4096, cap=8192)        # the cap stops the read: what was read is still whole lines
    assert 0 < len(lines) < 3002 and all(P.parse(x) for x in lines), len(lines)
    os.remove(p + ".1")
    os.remove(p)


@case
def the_class_files_are_read_as_lane_6_writes_them():
    open(os.path.join(RR, "class-release.txt"), "w").write("# class 1\n86004\ntag:r38tools   # the cut's tools row\n\n 15999 # x\n")
    open(os.path.join(RR, "HOLD-INTEGRATION"), "w").write("XO: integration held, EXEMPT 1 is not a line\nEXEMPT 86004\nEXEMPT 85553 \n EXEMPT 7\nEXEMPT x\n")
    eq(P.release_class(os.path.join(RR, "class-release.txt")), {"prs": {"86004", "15999"}, "tags": ["r38tools"]})
    eq(P.exempt_prs(os.path.join(RR, "HOLD-INTEGRATION")), {"86004"}, "the reader is grep -qxF 'EXEMPT <n>': the whole line, exactly")
    eq(P.release_class(os.path.join(RR, "absent")), {"prs": set(), "tags": []})
    eq(P.exempt_prs(os.path.join(RR, "absent")), set())


@case
def a_row_launched_again_and_again_inside_an_hour_warns_at_three_and_pages_at_six():
    # 8 Dec, the real lines: lane 9's union launcher took the placement line for a failed launch and launched again
    u = lambda ago, slot: la(ago, "l9unionc86012-ac8bd296", "-", host="198.51.100.15", slot=slot)
    eq(alerts(facts([u(1500, "1d"), u(1200, "q")])), [], "twice: a re-run, nothing")
    f = facts([u(1500, "1d"), u(1200, "q"), u(900, "2b")])
    eq(alerts(f), [("ROW-LAUNCHED-REPEATEDLY l9unionc86012-ac8bd296", "warn")])
    m = msg(f, "ROW-LAUNCHED-REPEATEDLY l9unionc86012-ac8bd296")
    assert "LAUNCHED 3 times in the last hour" in m and "first 25 min ago" in m and "last 15 min ago" in m, m
    f = facts([u(1500, "1d"), u(1200, "q"), u(900, "2b"), u(700, "b"), u(500, "1c"), u(400, "c"), u(60, "y")])
    eq(alerts(f), [("ROW-LAUNCHED-REPEATEDLY l9unionc86012-ac8bd296", "page")], "seven in 25 minutes, as on 8 Dec")
    # launches spread over more than an hour are not a loop; another commit of the same row is another row
    eq(alerts(facts([u(3 * H, "a"), u(2 * H, "b"), u(100, "c")])), [])
    eq(alerts(facts([u(900, "a"), u(600, "b"), la(300, "l9unionc86012-76628495", "-")])), [])
    # two rows looping are two alerts
    f = facts([la(900 - 10 * i, t, "-") for t in ("l9unionc86012-ac8bd296", "l9unionc86013-76628495") for i in range(3)])
    eq(alerts(f), [("ROW-LAUNCHED-REPEATEDLY l9unionc86012-ac8bd296", "warn"), ("ROW-LAUNCHED-REPEATEDLY l9unionc86013-76628495", "warn")])


@case
def a_placement_line_that_could_not_be_written_is_a_warning_that_the_log_has_a_hole():
    # lane 6, 8 Dec: a failed write of a placement line goes to rr/placements.log.fail and nowhere else
    p = os.path.join(RR, "placements.log")
    eq(P.write_fails(p + ".fail", NOW), None, "no such file: nothing to say")
    open(p + ".fail", "w").write("2026-12-06T12:00:00Z PLACEMENT-WRITE-FAIL tag=l1x86004-11111111 OSError: [Errno 28] No space left on device (launch unaffected)\n")
    os.utime(p + ".fail", (NOW - 600, NOW - 600))
    wf = P.write_fails(p + ".fail", NOW)
    eq((wf["n"], wf["recent"]), (1, True))
    f = facts([la(100, "l2z85553-22222222", "85553")])
    f["placements"].update(last_write=NOW - 60, store_rows_24h=10, write_fails=wf)
    eq(alerts(f), [("PLACEMENTS-UNREAD", "warn")])
    m = msg(f, "PLACEMENTS-UNREAD")
    assert "1 placement line(s) could not be written" in m and "No space left on device" in m and "10 min ago" in m, m
    os.utime(p + ".fail", (NOW - 2 * 86400, NOW - 2 * 86400))            # a day after its last write the warning has gone
    f["placements"]["write_fails"] = P.write_fails(p + ".fail", NOW)
    eq(alerts(f), [])
    open(p + ".fail", "w").close()                                       # an empty file is no failure
    os.utime(p + ".fail", (NOW - 60, NOW - 60))
    eq(P.write_fails(p + ".fail", NOW)["recent"], False)
    os.remove(p + ".fail")


@case
def a_ruled_line_withdraws_the_lines_written_before_it_for_that_row_and_commit():
    ru = lambda ago, tag, pr, why="XO 07:20Z 8 Dec (observer YES 18:14 AEDT): written in error by rows-1162, the row ran as l2fir86036": f"{ts(ago)} RULED {tag} pr={pr} head={tag.rsplit('-', 1)[1]} :: {why}"
    bad = nl(600, "gated86004-11111111", "86004", "error", "launcher ended with no placement line")
    eq(alerts(facts([bad])), [("ROW-NOT-LAUNCHED #86004", "page")], "a false line for a release-class change pages")
    f = facts([bad, ru(300, "gated86004-11111111", "86004")])
    eq(alerts(f), [], "withdrawn")
    # the page shows the withdrawal for a day with who, when and the very text it withdrew: as easy to audit as the line itself
    line = W.placements_line(f)
    assert "error 1 (owed)" in line and "none still owed" in line, line
    assert ('WITHDRAWN 5 min ago by a RULED line (XO 07:20Z 8 Dec (observer YES 18:14 AEDT): written in error by rows-1162, the row ran as l2fir86036): '
            'gated86004-11111111 pr=86004, 1 line(s): "why=error :: launcher ended with no placement line"') in line, line
    old = facts([nl(26 * H, "gated86004-11111111", "86004", "error", "x"), ru(25 * H, "gated86004-11111111", "86004")])
    eq(alerts(old), [], "still withdrawn after a day")
    assert "WITHDRAWN" not in W.placements_line(old), "shown for a day, not for ever"
    # it withdraws only what came BEFORE it: the same row refused again afterwards is owed again
    eq(alerts(facts([bad, ru(300, "gated86004-11111111", "86004"), nl(100, "gated86004-11111111", "86004", "refused")])), [("ROW-NOT-LAUNCHED #86004", "page")])
    # another row, or the same row at another commit, is not touched; a RULED line that withdrew nothing says so on the page
    f = facts([bad, ru(300, "l1x86004-11111111", "86004")])
    eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")])
    assert "it withdrew nothing" in W.placements_line(f), W.placements_line(f)
    eq(alerts(facts([bad, ru(300, "gated86004-aaaaaaaa", "86004")])), [("ROW-NOT-LAUNCHED #86004", "page")])
    # the reason must name who gave the word (the XO or the observer) and a time; otherwise the line is unreadable and withdraws nothing
    for why in ("", " ", "written in error", "XO said so", "at 07:20Z it was withdrawn", "lane 6 07:20Z: mine"):
        f = facts([bad, f"{ts(300)} RULED gated86004-11111111 pr=86004 head=11111111 ::" + (" " + why if why else "")])
        eq(alerts(f), [("ROW-NOT-LAUNCHED #86004", "page")], repr(why))
        # 16 Dec (the observer): a RULED line with a reason but no XO/observer word and time is read and counted apart
        # (ruled_void), not as unreadable; with no reason at all it is still unreadable
        eq((f["placements"]["bad"], f["placements"]["ruled_void"]), (1, 0) if not why.strip() else (0, 1), repr(why))
    for why in ("XO 07:20Z: in error", "observer 18:14 AEDT 8 Dec (delegated): in error", "Observer YES 7:05: x"):
        eq(alerts(facts([bad, ru(300, "gated86004-11111111", "86004", why)])), [], why)
    eq(P.parse(ru(300, "gated86004-11111111", "86004"))["kind"], "RULED")


@case
def a_row_launched_with_one_word_before_its_commit_closes_the_line():
    _keep, P.RETRY_S = P.RETRY_S, 0     # this case is about the launch that closes the line, not the picker-hold retry window
    try:
        _a_row_launched_with_one_word_before_its_commit_closes_the_line()
    finally:
        P.RETRY_S = _keep


def _a_row_launched_with_one_word_before_its_commit_closes_the_line():
    # 9 Dec 2026 03:53Z: three false PAGES on release rows. The front-end test launcher wrote, a second apart (the live lines,
    # times moved):  LAUNCHED l4mfgt-file-6bbee7f2 ... head=6bbee7f2   then   NOT-LAUNCHED l4mfgt-6bbee7f2 ... why=error ::
    # slotpick: PACE: ...  The row was running (store: l4mfgt-file-6bbee7f2-4). Seen before at 02:19Z as l3s2fe-analyze-de1a2985.
    rel = {"prs": set(), "tags": ["l4mfgt", "l4d1kfe", "l3s2fe"]}
    N = f"{ts(300)} NOT-LAUNCHED l4mfgt-6bbee7f2 pr=- head=6bbee7f2 why=error :: slotpick: PACE: worker_b(load5 78.38 + 2 pick(s) x 10 = 98.38 over hold 90)"
    L1 = f"{ts(301)} LAUNCHED l4mfgt-file-6bbee7f2 198.51.100.15 4 pr=- head=6bbee7f2"
    eq(alerts(facts([N], release=rel)), [("ROW-NOT-LAUNCHED l4mfgt-6bbee7f2", "page")], "the line alone is owed and pages")
    eq(alerts(facts([L1, N], release=rel)), [], "the live case: launched one second BEFORE the line, one word before the commit")
    eq(alerts(facts([N, L1.replace(ts(301), ts(300))], release=rel)), [], "the same second, the other order")
    eq(alerts(facts([N, L1.replace(ts(301), ts(100))], release=rel)), [], "launched later under the longer name")
    eq(alerts(facts([N, L1.replace("-file-", "-analyze-")], release=rel)), [], "another word (the 02:19Z form)")
    eq(alerts(facts([N], release=rel, launched={"l4mfgt-file-6bbee7f2": NOW - 301})), [], "the store alone shows it started a second before")
    # what must still page
    page = [("ROW-NOT-LAUNCHED l4mfgt-6bbee7f2", "page")]
    eq(alerts(facts([L1.replace(ts(301), ts(306)), N], release=rel)), page, "a launch SIX seconds before the line is an earlier launch")
    eq(alerts(facts([N], release=rel, launched={"l4mfgt-file-6bbee7f2": NOW - 306})), page)
    eq(alerts(facts([L1.replace("6bbee7f2", "aaaaaaaa"), N], release=rel)), page, "the longer name at ANOTHER commit")
    eq(alerts(facts([L1.replace("l4mfgt-file", "l4mfgx-file"), N], release=rel)), page, "another row's launch")
    eq(alerts(facts([L1.replace("l4mfgt-file", "l4mfgt-file-more"), N], release=rel)), page, "two words is not this form")
    eq(alerts(facts([L1.replace("l4mfgt-file", "xl4mfgt-file"), N], release=rel)), page, "a longer stem is another row")
    eq(alerts(facts([L1.replace("-file-", "-FILE-"), N], release=rel)), page, "the word is lower case, as the launcher writes it")
    P = W.placements_mod if hasattr(W, "placements_mod") else None
    import importlib.util as _iu
    sp = _iu.spec_from_file_location("pl", os.path.join(REPO, "train", "bin", "measure", "placements.py")); pl = _iu.module_from_spec(sp); sp.loader.exec_module(pl)
    eq(pl.word_form("l4mfgt", "6bbee7f2"), None, "a name that does not end in its commit has no such form")
    eq(pl.word_form("6bbee7f2", "6bbee7f2"), None)
    eq(pl.word_form("l4mfgt-6bbee7f2", ""), None)
    assert pl.word_form("l4.x-6bbee7f2", "6bbee7f2").match("l4.x-file-6bbee7f2") and not pl.word_form("l4.x-6bbee7f2", "6bbee7f2").match("l4ax-file-6bbee7f2"), "the stem is matched as text, not as a pattern"


@case
def a_row_launched_under_its_name_with_the_commit_twice_or_in_the_same_second_closes_the_line():
    _keep, P.RETRY_S = P.RETRY_S, 0     # this case is about the launch that closes the line, not the picker-hold retry window
    try:
        _a_row_launched_under_its_name_with_the_commit_twice_or_in_the_same_second_closes_the_line()
    finally:
        P.RETRY_S = _keep


def _a_row_launched_under_its_name_with_the_commit_twice_or_in_the_same_second_closes_the_line():
    # 9 Dec 2026 00:01:12Z, a false page one minute after this reader went live. Lane 4 named a row with its commit already in
    # the name; the launcher appends the commit, so the LAUNCHED line read l4ch86080-c3cab0d1-c3cab0d1 while the NOT-LAUNCHED
    # line for the same ask (a pace hold, then the retry launched) read l4ch86080-c3cab0d1, written in the SAME second and one
    # line AFTER the LAUNCHED line. The two lines below are the live ones, with the times moved.
    ch = {"86080": ("OPEN", "c3cab0d1" + "0" * 32)}
    rel = {"prs": set(), "tags": ["l4ch86080"]}
    L = f"{ts(300)} LAUNCHED l4ch86080-c3cab0d1-c3cab0d1 198.51.100.66 b pr=86080 head=c3cab0d1"
    N = (f"{ts(300)} NOT-LAUNCHED l4ch86080-c3cab0d1 pr=86080 head=c3cab0d1 why=error :: slotpick: HOLD: PACE: worker_a(load5 68.83 + 3 pick(s) "
         "charged 30.00 by kind = 98.83 over hold 90): no start anywhere (exit 4; retry next round)")
    eq(alerts(facts([N], changes=ch, release=rel)), [("ROW-NOT-LAUNCHED #86080", "page")], "the line alone is owed and pages")
    eq(alerts(facts([L, N], changes=ch, release=rel)), [], "the live order: launched line first, same second, commit twice in its name")
    eq(alerts(facts([N, L], changes=ch, release=rel)), [], "the other order")
    # the store alone, with no LAUNCHED line: the row's name there also carries the commit twice
    eq(alerts(facts([N], changes=ch, release=rel, launched={"l4ch86080-c3cab0d1-c3cab0d1": NOW - 300})), [], "the store shows it started that second")
    eq(alerts(facts([N], changes=ch, release=rel, launched={"l4ch86080-c3cab0d1-c3cab0d1": NOW - 301})), [("ROW-NOT-LAUNCHED #86080", "page")],
       "the store shows a start BEFORE the line: still owed")
    # what must still page: a launch a second BEFORE the line, under either name; the doubled name at ANOTHER commit; another row
    Lb = f"{ts(301)} LAUNCHED l4ch86080-c3cab0d1-c3cab0d1 198.51.100.66 b pr=86080 head=c3cab0d1"
    eq(alerts(facts([Lb, N], changes=ch, release=rel)), [("ROW-NOT-LAUNCHED #86080", "page")], "launched a second before the refusal: the refusal is a new one")
    Lo = f"{ts(200)} LAUNCHED l4ch86080-c3cab0d1-aaaaaaaa 198.51.100.66 b pr=86080 head=aaaaaaaa"
    eq(alerts(facts([N, Lo], changes=ch, release=rel)), [("ROW-NOT-LAUNCHED #86080", "page")], "the longer name at another commit is another row")
    Lx = f"{ts(200)} LAUNCHED l4chx86080-c3cab0d1-c3cab0d1 198.51.100.66 b pr=86080 head=c3cab0d1"
    eq(alerts(facts([N, Lx], changes=ch, release=rel)), [("ROW-NOT-LAUNCHED #86080", "page")], "another row's name")
    # the plain form in the same second, launched line first (the same race without the doubled name)
    eq(alerts(facts([la(600, "l1x86004-11111111", "86004"), nl(600, "l1x86004-11111111", "86004", "error")])), [], "same second, plain name")


@case
def the_status_page_and_the_rule_list_carry_the_new_rules():
    names = [r.__name__ for r, _, _ in W.RULES]
    assert "rule_row_not_launched" in names and "rule_placements_unread" in names, names
    eq([p for r, p, _ in W.RULES if r.__name__ == "rule_row_not_launched"], ["ROW-NOT-LAUNCHED "])
    assert "rule_row_launched_repeatedly" in names, names



@case
def a_picker_hold_written_as_error_is_a_retry_for_half_an_hour_then_owed():
    hold = "slotpick: HOLD: PACE: worker_a(load5 62.64 + 3 pick(s) x 10 = 92.64 over hold 90) worker_b(1 start(s) in the last 20s)"
    waitl = "slotpick: WAIT: head is l1tls86087 #86087 check-tests-lane|2927133 (class 1, waiting 3428s); you are l2ssoca -|1 (class 1), 35th"
    for text in (hold, waitl, "slotpick: LOAD-HOLD 90: load5 worker_a=93 worker_b=40; over: worker_a", "slotpick: PACE: worker_b(1 start(s) in the last 20s)",
                 "slotpick: WAIT-UNLOCKED: not near the head (rank 41); asked again in 60 s"):
        r = judge([nl(600, "l1x86004-11111111", "86004", "error", text)])
        assert r["open"] == [] and r["counts"].get("retry") == 1, (text[:40], r["open"], r["counts"])
    r = judge([nl(P.RETRY_S + 60, "l1x86004-11111111", "86004", "error", hold)])
    assert [o["tag"] for o in r["open"]] == ["l1x86004-11111111"] and r["open"][0]["why"] == "error", "past RETRY_S with no launch: owed again, as an error"
    # 10 Dec (the observer's ruling): the four-hour give-ups are re-placed by lane 6's re-placers: a retry for RETRY_S too
    giveups = (("no-pick", "pick gave up: no slot after the 480 tries (about 4 h)"),
               ("no-pick", "WAIT-EXPIRED l5x86004 11111111: pick waited 14400 s (wall clock) for a slot; re-placed at the current head by the re-placer"),
               ("error", "HELD-NOT-LAUNCHED queue-X-l1-rows.sh x : every host stayed over rr/LOAD-HOLD for 14400 s; nothing queued; relaunch it"),
               ("error", "NO LAUNCH LINE (HELD-NOT-LAUNCHED: PACE: worker_a(1 start(s) in the last 30s))"))
    for why, text in giveups:
        r = judge([nl(600, "l1x86004-11111111", "86004", why, text)])
        assert r["open"] == [] and r["counts"].get("retry") == 1, ("a give-up inside RETRY_S is a retry", why, text[:40], r["open"], r["counts"])
        r = judge([nl(P.RETRY_S + 60, "l1x86004-11111111", "86004", why, text)])
        assert [o["tag"] for o in r["open"]] == ["l1x86004-11111111"], ("not re-placed by RETRY_S: owed, it pages as before", text[:40])
    # re-placed in time: the row LAUNCHED again under the same name closes it, before or after RETRY_S
    for why, text in giveups:
        r = judge([nl(P.RETRY_S + 60, "l1x86004-11111111", "86004", why, text), la(P.RETRY_S - 60, "l1x86004-11111111", "86004")])
        assert r["open"] == [], ("re-placed and launched in time: quiet", text[:40], r["open"])
    # other no-pick texts are owed at once as before; a give-up text in another word (head-moved) keeps that word
    r = judge([nl(600, "l1x86004-11111111", "86004", "error", "remote-run failed; earlier: pick gave up: no slot after the 480 tries")])
    assert [o["tag"] for o in r["open"]] == ["l1x86004-11111111"], "a give-up text inside another error is not the give-up: owed at once"
    r = judge([nl(600, "l1x86004-11111111", "86004", "no-pick", "no slot: SLOTPICK-AVOID names every host")])
    assert [o["tag"] for o in r["open"]] == ["l1x86004-11111111"], "another no-pick text is owed at once"
    r = judge([nl(600, "l1x86004-11111111", "86004", "head-moved", "pick gave up: no slot after the 480 tries (about 4 h)")])
    assert r["open"] == [] and r["counts"].get("head-moved") == 1, "the head moved: quiet, as before, not a retry"
    r = judge([nl(600, "l1x86004-11111111", "86004", "error", "remote-run: the remote command is 162878 bytes")])
    assert [o["tag"] for o in r["open"]] == ["l1x86004-11111111"], "any other error text is owed at once, as before"
    r = judge([nl(600, "l1x86004-11111111", "86004", "error", "xslotpick: HOLD: PACE: y")])
    assert r["open"] != [], "only a text that STARTS with the picker's answer is a retry"


@case
def the_status_line_says_how_many_lines_are_a_retry():
    hold = "slotpick: HOLD: PACE: worker_a(load5 62.64 + 3 pick(s) x 10 = 92.64 over hold 90)"
    f = facts([nl(600, "l1x86004-11111111", "86004", "error", hold), nl(700, "l1y86004-11111111", "86004", "error", hold)])
    line = W.placements_line(f)
    assert "retry 2 (the picker's own hold or wait answer: not owed for 30 min)" in line and "error 0 (owed)" in line, line


@case
def a_change_signed_or_queued_at_that_head_owes_nothing_and_docs_only_is_not_an_error():
    ln = nl(600, "l1x86004-11111111", "86004", "error", "remote-run: the remote command is 162878 bytes")
    assert [o["tag"] for o in judge([ln])["open"]] == ["l1x86004-11111111"], "owed, as before"
    assert judge([ln], done={("86004", "11111111")})["open"] == [], "signed or queued at that head: nothing owed"
    assert [o["tag"] for o in judge([ln], done={("86004", "22222222")})["open"]] == ["l1x86004-11111111"], "signed at ANOTHER head: still owed"
    d = nl(600, "l1dg86004-11111111", "86004", "error", "DOCS-ONLY-NO-ROW 11111111 queue-X-gaterow.sh: DOCS-ONLY 11111111 base=main")
    r = judge([d])
    assert r["open"] == [] and r["counts"].get("nothing-to-run") == 1 and not r["counts"].get("error"), r



@case
def a_docs_only_refusal_closes_the_earlier_owed_lines_of_that_change_at_that_head():
    # #86069, 11 Dec 2026: two tl rows gave up waiting (owed), then the launcher refused the change as docs-only; the
    # watchdog paged ROW-NOT-LAUNCHED for rows that would never run.
    g1 = nl(9000, "l4tlg86004-11111111", "86004", "no-pick", "pick gave up: no slot after the 480 tries (about 4 h)")
    g2 = nl(5000, "l6tl86004z-11111111", "86004", "no-pick", "WAIT-EXPIRED l6tl86004z 11111111: pick waited 14400 s")
    d = nl(600, "l1dg86004-11111111", "86004", "error", "DOCS-ONLY-NO-ROW 11111111 queue-X-l1-rows-run.sh: DOCS-ONLY 11111111 base=main")
    assert sorted(o["tag"] for o in judge([g1, g2])["open"]) == ["l4tlg86004-11111111", "l6tl86004z-11111111"], "owed before the refusal"
    assert judge([g1, g2, d])["open"] == [], "a docs-only refusal at that head closes them"
    d2 = nl(600, "l1dg86004-22222222", "86004", "error", "DOCS-ONLY-NO-ROW 22222222 queue-X-l1-rows-run.sh: DOCS-ONLY 22222222 base=main")
    assert sorted(o["tag"] for o in judge([g1, g2, d2])["open"]) == ["l4tlg86004-11111111", "l6tl86004z-11111111"], "at another head: still owed"
    o = nl(600, "l1x85553-22222222", "85553", "error", "remote-run: the remote command is 162878 bytes")
    assert [x["tag"] for x in judge([g1, d, o])["open"]] == ["l1x85553-22222222"], "another change stays owed"


@case
def done_heads_reads_signed_and_queued_and_a_store_without_the_tables_gives_none():
    import sqlite3 as _sq
    d = os.path.join(TMP, "done-state"); os.makedirs(d, exist_ok=True)
    c = _sq.connect(os.path.join(d, "state.db"))
    c.execute("create table signer_last (pr integer, head text, verdict text)"); c.execute("create table queue (queue text, pr integer, head text)")
    c.execute("insert into signer_last values (86004, '3819fb0b4937', 'SIGN')"); c.execute("insert into signer_last values (16005, '95f297c40b56', 'REFUSE')")
    c.execute("insert into queue values ('main', 16006, 'e4f4e5693cd8')"); c.commit(); c.close()
    assert P.done_heads(d) == {("86004", "11111111"), ("16006", "33333333")}, P.done_heads(d)
    e = os.path.join(TMP, "empty-state"); os.makedirs(e, exist_ok=True)
    _sq.connect(os.path.join(e, "state.db")).close()
    assert P.done_heads(e) == set(), "no tables: nothing is done, so lines stay owed"

# ------------------------------------------------------------ 16 Dec 2026: re-placed under a new name (the observer)

D = "REFUSE-DRAFT l4kc86920 #86920 1bc05c1b: gate in a draft row (scripts/softhsm2-fixture.sh)"
CH20 = dict(OPEN, **{"86920": ("OPEN", "1bc05c1b" + "0" * 32)})


def _dropped(lines, waiting=(), rows=(), **kw):
    f = facts(lines, changes=CH20, rows=rows, waiting_prs=set(waiting), **kw)
    f["placements"]["waiting_prs"] = sorted(waiting)
    return [a for a in W.rule_rows_dropped_and_owed(f) if a.id == "ROWS-DROPPED-AND-OWED"]


@case
def d16_a_refusal_re_placed_under_a_new_name_at_the_same_head_is_answered():
    N = nl(2000, "l4kc86920-1bc05c1b", "86920", "draft-one", D)
    eq(len(_dropped([N, la(1900, "l4kd86920-1bc05c1b", "86920")])), 0, "re-placed as l4kd86920 and launched: nothing")
    eq(len(_dropped([N], waiting={"86920"})), 0, "re-placed and waiting at the picker: nothing")
    eq(len(_dropped([N], launched_pr={("86920", "1bc05c1b"): NOW - 1900})), 0, "the store shows a row of #86920 at that head placed after it")
    eq(len(_dropped([N], launched_pr={("86920", "1bc05c1b"): NOW - 2100})), 1, "a row placed BEFORE the refusal does not answer it")


@case
def d16_a_refusal_with_no_re_place_still_warns_after_the_grace():
    eq(len(_dropped([nl(600, "l4kc86920-1bc05c1b", "86920", "draft-one", D)])), 0, "inside the 15-min grace: nothing yet")
    a = _dropped([nl(2000, "l4kc86920-1bc05c1b", "86920", "draft-one", D)])
    eq(len(a), 1, "past the grace with nothing re-placed: warns")
    assert "#86920 (nothing else of it is running or waiting)" in a[0].message, a[0].message
    a = _dropped([nl(2000, "l4kc86920-1bc05c1b", "86920", "draft-one", D), la(1900, "l4kd86920-aaaaaaaa", "86920")])
    eq(len(a), 1, "a launch at ANOTHER head does not answer the refusal while 1bc05c1b is still the change's head")
    f = facts([nl(2000, "l4kc86920-1bc05c1b", "86920", "draft-one", D)], changes=dict(OPEN, **{"86920": ("OPEN", "aaaaaaaa" + "0" * 32)}))
    eq([x.id for x in W.rule_rows_dropped_and_owed(f)], [], "... and once the head has moved on, the old line is closed")


@case
def d16_nothing_else_running_or_waiting_is_computed_not_assumed():
    N2 = nl(2000, "l2t85553-22222222", "85553", "refused")
    eq(len(_dropped([N2], waiting={"85553"})), 0, "the change waits at the picker: answered, so not in the warning")
    a = _dropped([N2], rows=[{"pr": 85553, "state": "running", "tag": "x"}])
    assert a and "#85553: " in a[0].message and "(nothing else of it is running or waiting)" not in a[0].message, a
    a = _dropped([N2])
    assert a and "#85553 (nothing else of it is running or waiting)" in a[0].message, a


@case
def d16_a_ruled_line_with_a_minute_known_to_the_ten_is_read():
    ln = "2026-12-09T09:36:32Z RULED l2ssocr-3692f8fa pr=- head=3692f8fa :: L6 re-point (XO 09:3xZ ruling): superseded"
    assert P.parse(ln) and P.parse(ln)["kind"] == "RULED", P.parse(ln)
    assert P.parse("2026-12-09T09:36:32Z RULED l2x-3692f8fa pr=- head=3692f8fa :: XO said so") is None, "no clock time: still unreadable"
    assert P.parse("2026-12-09T09:36:32Z RULED l2x-3692f8fa pr=- head=3692f8fa :: at 09:36 by nobody") is None, "no XO or observer: still unreadable"


@case
def replaced_under_another_name_closes_once_launched():
    """20 Dec 2026: #87643's release-class row l1ai87643-024ded3a was put back as the PR-less l1ub-024ded3a (a REPLACED line)
    and launched, but ROW-NOT-LAUNCHED kept paging 70 minutes: the REPLACED line was not read."""
    bad = nl(3600, "l1ai86004-11111111", "86004", "error", "REFUSE-DRAFT l1ai86004 #86004 11111111: second row at this draft head")
    rp = f"{ts(2900)} REPLACED l1ai86004-11111111 (NOT-LAUNCHED draft-one: second row at a draft head) -> l1ub-11111111 PR-less lr, same step (L6, launcher 6631)"
    assert P.parse(rp)["kind"] == "REPLACED" and P.parse(rp)["text"] == "l1ub-11111111"
    eq(alerts(facts([bad])), [("ROW-NOT-LAUNCHED #86004", "page")])
    eq([a for a in alerts(facts([bad, rp])) if a[1] == "page"], [], "put back, not yet launched: not a page")
    eq(alerts(facts([bad, rp, la(2000, "l1ub-11111111", "-")])), [], "the new row launched: closed")
    eq([a for a in alerts(facts([rp, bad])) if a[1] == "page"], [("ROW-NOT-LAUNCHED #86004", "page")], "a REPLACED line BEFORE the refusal closes nothing")


def main():
    fails = 0
    for fn in CASES:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:   # noqa: BLE001
            fails += 1
            where = traceback.extract_tb(e.__traceback__)[-1]
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {str(e)[:300]} (line {where.lineno})")
    print(f"{len(CASES) - fails} passed, {fails} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
