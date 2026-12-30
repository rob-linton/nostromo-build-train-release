"""Synthetic scheduler snapshots. No clock, host or scheduler access is required."""

from copy import deepcopy
import unittest

from train.lib.schedstate import overloaded, over_not_own, stalled


NOW = 2_000


def state(**changes):
    return dict({"mode": "active", "on_since": NOW - 600, "load_hold": 40}, **changes)


def sample(host="alpha", load5=20, age=180, **changes):
    return dict({"host": host, "load5": load5, "updated_at": NOW - age, "reachable": True}, **changes)


class SchedulerChecks(unittest.TestCase):
    def test_all_checks_require_an_active_scheduler(self):
        for s in ({}, state(mode="idle"), state(on_since=None), state(on_since=0)):
            with self.subTest(s=s):
                self.assertIsNone(stalled(s, [sample()], 5, NOW))
                self.assertIsNone(overloaded(s, [sample(load5=50)], NOW, cores=32))
                self.assertIsNone(over_not_own(s, [sample(load5=50)], NOW, {}, cores=32))

    def test_missing_unreachable_and_stale_samples(self):
        for changes in ({"reachable": False}, {"load5": None}, {"updated_at": None}, {"age": 181}):
            with self.subTest(changes=changes):
                h = sample(**changes)
                high = sample(**dict({"load5": 50}, **changes))
                self.assertIsNone(stalled(state(), [h], 5, NOW))
                self.assertIsNone(overloaded(state(), [high], NOW, cores=32))
                self.assertIsNone(over_not_own(state(), [high], NOW, {}, cores=32))

    def test_stall_includes_exact_thresholds(self):
        reason = stalled(state(last_pick=NOW - 600), [sample()], 5, NOW)
        self.assertIn("10 min", reason)
        self.assertIn("5 jobs", reason)
        self.assertIn("alpha", reason)
        self.assertIsNone(stalled(state(), [sample(load5=20.01)], 5, NOW))

    def test_activation_and_last_dispatch_both_limit_idle_time(self):
        self.assertIsNone(stalled(state(on_since=NOW - 599, last_pick=1), [sample()], 5, NOW))
        self.assertIsNone(stalled(state(last_pick=NOW - 599), [sample()], 5, NOW))
        self.assertIn("10 min", stalled(state(last_pick=1), [sample()], 5, NOW))

    def test_requires_queue_evidence_and_room(self):
        for waiting in (None, 0, 4):
            self.assertIsNone(stalled(state(), [sample()], waiting, NOW))
        self.assertIsNone(stalled(state(), [], 5, NOW))
        hosts = [sample("alpha"), sample("beta", 0), sample("gamma", 1)]
        self.assertIn("beta", stalled(state(), hosts, 5, NOW))

    def test_overload_is_strict_and_has_no_stall_grace_period(self):
        s = state(on_since=NOW - 1)
        self.assertIsNone(overloaded(s, [sample(load5=32)], NOW, cores=32))
        self.assertIsNone(over_not_own(s, [sample(load5=32)], NOW, {}, cores=32))
        self.assertIn("32.01", overloaded(s, [sample(load5=32.01)], NOW, cores=32))

    def test_unknown_counts_differ_from_known_zero(self):
        hosts = [sample(load5=37)]
        self.assertIn("alpha", overloaded(state(), hosts, NOW, cores=32, starts=None))
        self.assertIsNone(over_not_own(state(), hosts, NOW, None, cores=32))
        for starts in ({}, {"beta": 10}, {"alpha": 2}):
            self.assertIsNone(overloaded(state(), hosts, NOW, cores=32, starts=starts))
            self.assertIn("alpha", over_not_own(state(), hosts, NOW, starts, cores=32))

    def test_each_check_selects_the_highest_load_after_filtering(self):
        hosts = [sample("alpha", 48), sample("beta", 44), sample("gamma", 40), sample("delta", 39)]
        starts = {"alpha": 2, "beta": 3, "gamma": 4}
        s = state()
        before = deepcopy((s, hosts, starts))
        self.assertIn("beta", overloaded(s, hosts, NOW, cores=32, starts=starts))
        self.assertIn("alpha", over_not_own(s, hosts, NOW, starts, cores=32))
        self.assertIsNone(over_not_own(s, hosts[1:3], NOW, starts, cores=32))
        self.assertEqual((s, hosts, starts), before)

    def test_caller_supplies_the_counts_for_the_requested_window(self):
        options = dict(cores=32, fresh_s=10, starts={"alpha": 1}, own_min=1, own_s=90)
        self.assertIn("90 seconds", overloaded(state(), [sample(load5=35, age=10)], NOW, **options))
        self.assertIsNone(overloaded(state(), [sample(load5=35, age=11)], NOW, **options))
        self.assertIsNone(over_not_own(state(), [sample(load5=35, age=10)], NOW, **options))


if __name__ == "__main__":
    unittest.main()
