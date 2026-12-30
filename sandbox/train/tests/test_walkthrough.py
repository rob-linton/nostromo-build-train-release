"""Keep the README's reproducible cases in step with the decision functions."""
import unittest

from train.__main__ import report


class Walkthrough(unittest.TestCase):
    def test_placement_and_floor(self):
        observe, active, hold, floor = report()["placement_alternatives"]
        self.assertEqual(observe["policy_choice"], active["host"])
        self.assertEqual(observe["host"], "worker-b")
        self.assertEqual(active["host"], "worker-a")
        self.assertEqual((hold["result"], hold["rc"]), ("HOLD", 4))
        self.assertEqual((floor["class"], floor["waiters_ahead"], floor["result"]), (5, 1, "9"))

    def test_independent_evidence(self):
        case = report()
        self.assertIn("10 min with 5 jobs waiting", case["queue_warning"])
        self.assertEqual(case["previous_result"], "earlier")
        self.assertEqual(case["failure_comparison"], ("new", ["integration"]))
        self.assertEqual(case["merge_facts"], "ab1200 False OPEN 2 integration - -")
