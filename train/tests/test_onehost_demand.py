#!/usr/bin/env python3
"""Tests for v3ctl.one_host_demand: the one-host test's demand line (could one machine carry the work?), pure."""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import v3ctl  # noqa: E402

T0 = 1796601600          # on an hour boundary
H = 3600


def backlog(hours, n=50, every=60, t0=T0):
    return [(t0 + i * every, n) for i in range(int(hours * H / every))]


def starts(per_hour, hours, t0=T0):
    """per_hour: {host: n}: that many starts on each host in every hour, evenly spaced."""
    out = []
    for h in range(hours):
        for host, n in per_hour.items():
            out += [(t0 + h * H + int((i + 0.5) * H / n), host) for i in range(n)]
    return out


class Demand(unittest.TestCase):
    def test_demand_is_starts_an_hour_when_the_waiter_list_is_flat(self):
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), backlog(8), T0, T0 + 8 * H)
        self.assertAlmostEqual(d["demand"], 70.0)
        self.assertEqual((d["starts"], d["grow"]), (560, 0))

    def test_rows_that_arrived_and_still_wait_are_demand(self):
        bl = [(T0 + i * 60, 20 + i // 6) for i in range(480)]            # the list grows from 20 to 99 over the eight hours
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), bl, T0, T0 + 8 * H)
        self.assertEqual(d["grow"], 79)
        self.assertAlmostEqual(d["demand"], (560 + 79) / 8.0)

    def test_a_shrinking_list_lowers_it(self):
        bl = [(T0, 100)] + backlog(8, n=20)[1:]
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), bl, T0, T0 + 8 * H)
        self.assertAlmostEqual(d["demand"], (560 - 80) / 8.0)

    def test_starts_outside_the_window_are_not_counted(self):
        st = starts({"worker_a": 40}, 8) + [(T0 - 5, "worker_a"), (T0 + 8 * H + 5, "worker_a")]
        self.assertEqual(v3ctl.one_host_demand(st, backlog(8), T0, T0 + 8 * H)["starts"], 320)


class Capacity(unittest.TestCase):
    def test_the_median_of_one_hosts_starts_in_hours_with_a_backlog(self):
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), backlog(8), T0, T0 + 8 * H)
        self.assertEqual(d["hours"], 16)                 # eight hours, two hosts
        self.assertEqual(d["capacity"], 35.0)            # half the host-hours are 40, half 30

    def test_a_host_that_started_nothing_in_such_an_hour_counts_as_nought(self):
        d = v3ctl.one_host_demand(starts({"worker_a": 40}, 8), backlog(8), T0, T0 + 8 * H)
        self.assertEqual((d["hours"], d["capacity"]), (16, 20.0))

    def test_an_hour_whose_list_fell_under_ten_is_not_a_capacity_hour(self):
        bl = backlog(8)
        bl[125] = (bl[125][0], 9)                        # one sample of 9 in the third hour
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), bl, T0, T0 + 8 * H)
        self.assertEqual(d["hours"], 14)
        bl[125] = (bl[125][0], 10)                       # exactly ten still counts
        self.assertEqual(v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), bl, T0, T0 + 8 * H)["hours"], 16)

    def test_an_hour_with_too_few_samples_is_not_a_capacity_hour(self):
        bl = [x for x in backlog(8) if not (T0 + 2 * H <= x[0] < T0 + 3 * H and (x[0] // 60) % 3)]     # 20 samples in the third hour
        self.assertEqual(v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), bl, T0, T0 + 8 * H)["hours"], 14)

    def test_not_measured_with_under_six_host_hours_of_backlog(self):
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 2), backlog(2), T0, T0 + 2 * H)
        self.assertEqual((d["hours"], d["capacity"]), (4, None))
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 3), backlog(3), T0, T0 + 3 * H)
        self.assertEqual((d["hours"], d["capacity"]), (6, 35.0))

    def test_no_backlog_at_all_means_not_measured_and_the_demand_is_still_given(self):
        d = v3ctl.one_host_demand(starts({"worker_a": 12, "worker_b": 10}, 8), backlog(8, n=0), T0, T0 + 8 * H)
        self.assertEqual((d["hours"], d["capacity"]), (0, None))
        self.assertAlmostEqual(d["demand"], 22.0)

    def test_unread_samples_are_left_out(self):
        bl = backlog(8) + [(T0 + 100, None), (T0 + 200, None)]
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), bl, T0, T0 + 8 * H)
        self.assertEqual((d["hours"], d["grow"]), (16, 0))

    def test_a_window_that_does_not_start_on_the_hour_uses_whole_hours_only(self):
        d = v3ctl.one_host_demand(starts({"worker_a": 40, "worker_b": 30}, 8), backlog(8), T0 + 600, T0 + 8 * H)
        self.assertEqual(d["hours"], 14)                 # seven whole hours


if __name__ == "__main__":
    unittest.main(verbosity=0)
