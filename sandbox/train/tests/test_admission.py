"""Exercise admission decisions with in-memory examples only."""

import importlib.util
from pathlib import Path
import re
import unittest


def load(relative):
    path = Path(__file__).resolve().parents[2] / relative
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bar = load("lanes/rr/merge_bar.py")
guests = load("train/lib/guests.py")
optional = load("train/bin/optional_looks.py")


class MergeFacts(unittest.TestCase):
    def test_closing_phrases(self):
        doc = {"title": "Fix: #1", "body": "prefix #2, CLOSES demo/widget#3",
               "commits": [{"messageHeadline": "must-fix #4"},
                           {"messageBody": "resolved https://issues.invalid/demo/widget/issues/5"}]}
        self.assertEqual(bar.closing_keywords(doc), [
            "Fix:_#1", "CLOSES_demo/widget#3", "must-fix_#4",
            "resolved_https://issues.invalid/demo/widget/issues/5"])

    def test_cancellation_grouping(self):
        old = {"workflowName": "one", "name": "test", "conclusion": "cancelled"}
        new = dict(old, conclusion="SUCCESS")
        other = dict(old, workflowName="two")
        self.assertEqual(bar.live_checks([old, new, other]), [new, other])
        self.assertEqual(bar.live_checks([old, old]), [old, old])

    def test_slashes_do_not_join_unrelated_checks(self):
        cancelled = {"workflowName": "A/B", "name": "test", "conclusion": "CANCELLED"}
        passed = {"workflowName": "A", "name": "B/test", "conclusion": "SUCCESS"}
        self.assertEqual(bar.live_checks([cancelled, passed]), [cancelled, passed])

    def test_output_and_deferral(self):
        output = {"context": "report", "state": "PENDING"}
        same_name = dict(output, workflowName="two")
        waiting = {"name": "slow", "status": "IN_PROGRESS"}
        failed = dict(waiting, status="COMPLETED", conclusion="FAILURE")
        all_checks = [output, same_name, waiting, failed]
        self.assertEqual(bar.live_checks(all_checks), all_checks)
        self.assertEqual(bar.live_checks(all_checks, output_context="report",
                                         deferred=re.compile("slow")), [same_name, failed])
        self.assertFalse(bar.done({"state": "EXPECTED"}))
        self.assertFalse(bar.done({"status": "COMPLETED"}))
        self.assertTrue(bar.done({"state": "ERROR"}))

    def test_report(self):
        doc = {"headRefOid": "sample", "state": "OPEN", "isDraft": False,
               "labels": [{"name": "review"}, {"name": "wait"}],
               "statusCheckRollup": [{"context": "test suite", "state": "PENDING"},
                                     {"name": "check", "conclusion": "NEUTRAL"},
                                     {"name": "docs", "conclusion": "SKIPPED"}]}
        self.assertEqual(bar.facts(doc, hold_labels={"wait"}), "sample False OPEN 3 test_suite wait -")
        self.assertEqual(bar.facts({}), "? None ? 0 - - -")


class Results(unittest.TestCase):
    def test_precedence(self):
        rows = [{"rc": 0, "key": "a", "cargo_blocked": True},
                {"rc": 0, "key": "b", "cargo_blocked": "1"},
                {"rc": 1, "key": "c", "tail": guests.CARGO_MARK},
                {"rc": "timeout", "key": "d", "cargo_blocked": 2},
                {"rc": False, "key": "e"}, {"rc": 2, "key": "f"}, None]
        known = {"c", "d"}
        classified = guests.classify(rows, known)
        expected = {"passed": 1, "passed_blocked": ["b"], "blocked": ["c"],
                    "main_red": ["d"], "not_run": ["e"], "failed": ["f"], "unread": 1}
        self.assertEqual(guests.arm_keys(classified), expected)
        self.assertEqual(guests.arm_keys(rows, known), expected)
        self.assertIsNone(guests.classify(None))

    def test_freshness(self):
        status = guests.arm_state
        self.assertEqual(status(None, 1), "none")
        self.assertEqual(status({}, 1), "unknown")
        self.assertEqual(status({"ok": True, "head": "AB", "when": 1}, 2, "abcd"), "here")
        self.assertEqual(status({"ok": True, "head": "cd", "when": 3}, 2, "abcd"), "earlier")
        self.assertEqual(status({"ok": True, "when": 2}, 2), "earlier")
        self.assertEqual(status({"ok": True, "when": 3}, 2), "here")
        self.assertEqual(status({"ok": True}, None), "undated")

    def test_comparison(self):
        self.assertEqual(optional.judge([], "error"), ("unavailable", []))
        self.assertEqual(optional.judge(None, []), ("clean", []))
        self.assertEqual(optional.judge(None, ["a"]), ("no_baseline", ["a"]))
        self.assertEqual(optional.judge(["a"], ["a"]), ("baseline", ["a"]))
        self.assertEqual(optional.judge(["a"], ["b", "a", "c"]), ("new", ["b", "c"]))


if __name__ == "__main__":
    unittest.main()
