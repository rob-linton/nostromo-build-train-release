"""Regression checks for the isolated virtual build queue."""
import unittest

from train.scenario import Change, evaluate, scenario


class Scenario(unittest.TestCase):
    def setUp(self):
        self.events = list(scenario())

    def events_of(self, kind, name=None):
        return [e for e in self.events if e["event"] == kind and (name is None or e["change"] == name)]

    def test_dispatch_obeys_spacing_and_capacity(self):
        self.assertEqual([e["second"] for e in self.events_of("hold")], [10, 25])
        for worker in ("worker-a", "worker-b"):
            times = [e["second"] for e in self.events_of("dispatch") if e["host"] == worker]
            self.assertEqual(times, [0, 15, 30])

    def test_retry_on_transient_failure(self):
        first, second = self.events_of("result", "alpha")
        self.assertEqual((first["decision"], first["comparison"], first["failures"]),
                         ("blocked", "new", ["integration"]))
        self.assertEqual(second["decision"], "would_merge")

    def test_old_success_cannot_approve_new_revision(self):
        old, new = self.events_of("result", "beta")
        self.assertEqual((old["built"], old["current"], old["decision"]), ("b1", "b2", "stale"))
        self.assertEqual((new["built"], new["current"], new["decision"]), ("b2", "b2", "would_merge"))

    def test_persistent_failure_stops_after_one_retry(self):
        self.assertEqual(len(self.events_of("retry", "gamma")), 1)
        decisions = [e["decision"] for e in self.events_of("result", "gamma")]
        self.assertEqual(decisions, ["blocked", "blocked"])

    def test_missing_or_duplicate_checks_cannot_pass(self):
        change = Change("sample", "d1")
        check = {"key": "compile", "rc": 0}
        for rows in (None, [], [check], [check, check], [check, None]):
            with self.subTest(rows=rows):
                self.assertNotEqual(evaluate(change, "d1", rows)["decision"], "would_merge")

    def test_reports_must_match_the_full_synthetic_id(self):
        checks = [{"key": key, "rc": 0} for key in ("compile", "integration")]
        self.assertEqual(evaluate(Change("sample", "d12"), "d1", checks)["decision"], "stale")

    def test_no_leaked_state_across_runs(self):
        self.assertEqual(self.events, list(scenario()))
