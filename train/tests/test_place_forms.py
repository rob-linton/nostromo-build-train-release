#!/usr/bin/env python3
"""Tests for the placement measure tools: place_two_forms.classify/after/report (strict redirect against the third
form) and v3ctl.place_counts (a hold counts for the rule only at the head of the queue). Pure: built records, no store."""
import importlib.util
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import v3ctl  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P2 = load("place_two_forms", os.path.join(HERE, "..", "bin", "measure", "place_two_forms.py"))
PICK = load("pick", os.path.join(HERE, "..", "sched", "pick.py"))
T0 = 1796700000


def hostv(pl, adm=True, recent=0, load5=60.0, over=False):
    return {"pl": pl, "parity_cand": adm, "recent": recent, "over_hold": over, "load1": pl, "load5": load5, "cand": True}


def start(t, host, i1, i2=None, cls=2, my=10.0, age=200):
    hosts = {"worker_a": i1}
    if i2 is not None:
        hosts["worker_b"] = i2
    return {"t": t, "host": host, "cls": cls, "hint": "row%d" % t, "age": age,
            "pl": {"margin": 5.0, "mingap": 15, "my": my, "hosts": hosts}}


def one(c):
    out = P2.classify(PICK, [c], T0)
    assert len(out) == 1
    return out[0]


class Classify(unittest.TestCase):
    def test_strict_moves_only_when_both_hosts_were_admissible_and_the_picker_took_the_busier(self):
        c = one(start(T0, "worker_a", hostv(76), hostv(60)))
        self.assertEqual((c["strict"], c["third"], c["adm"]), ("worker_b", None, 2))

    def test_within_the_margin_nothing_moves(self):
        c = one(start(T0, "worker_a", hostv(64), hostv(60)))
        self.assertEqual((c["strict"], c["third"]), (None, None))
        c = one(start(T0, "worker_a", hostv(65), hostv(60)))               # exactly the margin: not over it
        self.assertEqual((c["strict"], c["third"]), (None, None))

    def test_the_picker_already_took_the_lighter(self):
        c = one(start(T0, "worker_b", hostv(76), hostv(60)))
        self.assertEqual((c["strict"], c["third"]), (None, None))

    def test_lighter_host_inside_its_gap_is_the_third_form_never_strict(self):
        c = one(start(T0, "worker_a", hostv(76), hostv(60, adm=False)))     # last start over 15 s ago, inside the picker's gap
        self.assertEqual((c["strict"], c["third"], c["adm"]), (None, "worker_b", 1))

    def test_inside_the_rules_own_15_s_spacing_even_the_third_form_does_not_move(self):
        c = one(start(T0, "worker_a", hostv(76), hostv(60, adm=False, recent=1)))
        self.assertEqual((c["strict"], c["third"]), (None, None))

    def test_lighter_host_inside_its_gap_with_no_room_under_the_target_does_not_move(self):
        c = one(start(T0, "worker_a", hostv(88), hostv(75, adm=False)))     # 75 + 10 is over 80
        self.assertEqual((c["strict"], c["third"]), (None, None))

    def test_strict_can_move_where_the_rule_as_built_would_hold(self):
        c = one(start(T0, "worker_a", hostv(88), hostv(75)))                # both admissible; the rule as built has no room
        self.assertEqual((c["strict"], c["third"], c["built"]), ("worker_b", None, "HOLD"))

    def test_started_on_a_host_the_flag_calls_not_admissible_is_never_a_strict_move(self):
        c = one(start(T0, "worker_a", hostv(76, adm=False), hostv(60)))     # a fallback start: strict needs BOTH admissible
        self.assertEqual((c["strict"], c["third"], c["adm"]), (None, "worker_b", 1))

    def test_one_host_on_offer_never_moves(self):
        c = one(start(T0, "worker_a", hostv(88)))
        self.assertEqual((c["strict"], c["third"], c["offered"], c["adm"]), (None, None, 1, 1))

    def test_starts_before_since_and_starts_without_the_rules_view_are_left_out(self):
        a, b = start(T0 - 5, "worker_a", hostv(76), hostv(60)), start(T0 + 5, "worker_a", hostv(76), hostv(60))
        b["pl"] = None
        self.assertEqual(P2.classify(PICK, [a, b], T0), [])


def samples(points):
    s = {}
    for h, t, l1, psi in points:
        a = s.setdefault(h, ([], [], []))
        a[0].append(t); a[1].append(l1); a[2].append(psi)
    return s


class After(unittest.TestCase):
    def test_reads_only_the_five_minutes_after_and_only_that_host(self):
        s = samples([("worker_a", T0 - 10, 150, 50), ("worker_a", T0, 140, 40), ("worker_a", T0 + 30, 70, 1), ("worker_a", T0 + 200, 99, 3),
                     ("worker_a", T0 + 300, 80, 12), ("worker_a", T0 + 301, 130, 30), ("worker_b", T0 + 60, 120, 20)])
        self.assertEqual(P2.after(s, "worker_a", T0), (99, 12, 3))

    def test_fewer_than_three_samples_is_no_reading(self):
        s = samples([("worker_a", T0 + 30, 70, 1), ("worker_a", T0 + 200, 99, 3)])
        self.assertIsNone(P2.after(s, "worker_a", T0))
        self.assertIsNone(P2.after(samples([]) or {"worker_a": ([], [], [])}, "worker_a", T0))


class Report(unittest.TestCase):
    def test_counts_and_the_count_check_line(self):
        starts = [start(T0 + 10, "worker_a", hostv(76), hostv(60)),                         # strict
                  start(T0 + 20, "worker_a", hostv(76), hostv(60, adm=False)),              # third form
                  start(T0 + 30, "worker_a", hostv(88), hostv(75)),                         # strict; the rule as built holds
                  start(T0 + 40, "worker_b", hostv(76, adm=False), hostv(60)),              # one admissible, already the lighter
                  start(T0 + 50, "worker_a", hostv(50))]                                    # one host on offer
        text = "\n".join(P2.report(PICK, starts, samples([]) or {"worker_a": ([], [], []), "worker_b": ([], [], [])}, T0, T0 + 100))
        self.assertIn("in 3 of 5 starts (60%) only ONE host was admissible", text)
        self.assertIn("| starts moved | 2 of 5 (40%) | 1 more (20%), 3 in all |", text)
        self.assertIn("the rule as built moves 2 = 1 of the strict moves + the 1 third-form moves; the other 1 strict moves", text)
        self.assertIn("1 (20% of all starts) offered the rule one host at all", text)


def call(t, hint, real, i1, i2, ahead):
    return (t, hint, real, {"margin": 5.0, "mingap": 15, "my": 10.0, "hosts": {"worker_a": i1, "worker_b": i2}}, ahead)


class PlaceCounts(unittest.TestCase):
    """8 Dec 2026: `v3ctl.py place` read 11,503 "rule starts where the picker held"; 228 of them were head rows."""

    def test_a_hold_counts_only_at_the_head_and_once_a_launch(self):
        free, full = hostv(40), hostv(95)
        calls = [call(T0 + 1, "head row", "HOLD", free, full, 0), call(T0 + 2, "head row", "HOLD", free, full, 0),
                 call(T0 + 3, "behind", "HOLD", free, full, 4), call(T0 + 4, "behind", "HOLD", free, full, 2),
                 call(T0 + 5, "old line", "HOLD", free, full, None),
                 call(T0 + 6, "both", "HOLD", full, full, 0),
                 call(T0 + 7, "started", "worker_a", free, full, 3)]
        c = v3ctl.place_counts(PICK, calls, 80.0)
        self.assertEqual((sorted(c["gained"]), c["gained_polls"], c["behind"], c["unknown"], c["bothhold"], c["same"]),
                         (["head row"], 2, 2, 1, 1, 1))
        self.assertEqual(sorted(c["would_start"]), ["head row", "started"], "a row behind the head is not a launch the rule would have started")

    def test_starts_are_judged_as_before(self):
        calls = [call(T0 + 1, "a", "worker_a", hostv(76), hostv(60), 0), call(T0 + 2, "b", "worker_b", hostv(76), hostv(60), 0),
                 call(T0 + 3, "c", "worker_a", hostv(75), hostv(75), 0)]
        c = v3ctl.place_counts(PICK, calls, 80.0)
        self.assertEqual((c["other"], c["same"], c["lost"]), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
