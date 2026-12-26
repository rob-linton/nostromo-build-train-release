#!/usr/bin/env python3
"""slot_empties.py: strips and whole emptyings are counted apart, and a row is put under what last happened to its slot."""
import json, os, sys, tempfile, unittest
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure"))
import slot_empties as s  # noqa: E402


class T(unittest.TestCase):
    def test_counts_and_rows(self):
        P = "/home/builduser/review_lane-2w/remote-target-l6"
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            for a, r, ts, ev in (("clean-target", "deleted", "01:00", {}), ("strip-target", "deleted", "02:00", {"locked_ms": 900}), ("strip-target", "skipped", "03:00", {}), ("clean-target", "deleted", "03:00", {})):
                f.write(json.dumps({"action": a, "result": r, "ts": f"2026-12-26T{ts}:00Z", "path": P if ts != "03:00" or r == "skipped" else P.replace("l6-2w", "l6-2x"), "free_before": 1, "free_after": 5, "evidence": {"host": ev}}) + "\n")
        ev, freed, ms, no = s.events(f.name, 0); os.unlink(f.name)
        self.assertEqual({k: len(v) for k, v in freed.items()}, {"emptied whole": 2, "stripped": 1}); self.assertEqual(ms, [900]); self.assertEqual(dict(no), {"stripped: skipped": 1})
        t1, t2 = (x[0] for x in ev["2w"]); api = json.dumps([[0, "T:sample_project-api-named"]])
        D = s.after([("2w", t1 - 60, t1 - 30, api), ("2w", t1 + 60, t1 + 660, api), ("2w", t2 + 60, t2 + 360, api), ("2w", t2 + 400, t2 + 500, api), ("2w", t2 + 600, t2 + 700, api)], ev, 0)
        self.assertEqual({k[1]: len(v) for k, v in D.items()}, {"warm": 2, "1st or 2nd after emptied whole": 1, "1st or 2nd after stripped": 2})


if __name__ == "__main__":
    unittest.main()
