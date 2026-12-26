import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure")); import signed_on_hold as s


class T(unittest.TestCase):
    def test_the_last_verdict_counts(self):
        r = "== 2026-12-25T18:00:00Z round 1 ready: 1\n#90003 cccccccc base=main SIGN\n== 2026-12-25T19:00:00Z round 1 ready: 0\n== 2026-12-25T20:00:00Z round 1 ready: 0\n== 2026-12-25T21:00:00Z round 2 ready: 1\n#90001 aaaaaaaa base=main SIGN SIGNED QUEUED\n#90002 bbbbbbbb base=main SIGN SIGNED\n== 2026-12-25T22:00:00Z round 3 ready: 1\n#90002 bbbbbbbb base=main REFUSE\n"
        self.assertEqual(s.signed(r), {20001: "aaaaaaaa"})
    def test_who_a_hold_names(self):
        j = lambda t, h="e41349c7", m=(): s.judge(20142, h, t, set(m))[0]
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): 44 BLOCKER; the observer's name if L9 says (a)"), "OBSERVER")
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): NAMED (observer 05:41 through the XO); rows"), "MET")
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): waits for the XO's word and its row."), "XO")
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): ONLY after #90020, L9's line", m=(20020,)), "ORDER #90020=merged MET")
        self.assertEqual(j("HOLD #90142 at 5886f827 (t, L6): RED; L11 sends a new head", h="8be16c60"), "STALE-HEAD TEXT".split()[0])

    def test_met_only_when_nothing_else_is_asked(self):
        j = lambda t, h="e41349c7", m=(): s.judge(20142, h, "HOLD #90142 at e41349c7 (2026-12-26T00:57:27Z, L6" + t, set(m))[0]
        for t in ("): named, name carries (one test line, XO 11:5x); its one file first, then its whole row; L9's line. reader: L9",
                  "): INTERNAL, name carries (no product line moved, XO 11:5x); L13's test red on main and green here; L9's line. reader: L9",
                  "): order: none; the name carries from 34e619a8 (observer 12:47, through the XO); one import line joined by hand; off when its row is green. reader: L9",
                  "): waits for L9's line at this head and its green row (no name owed, XO 12:07). reader: L9"): self.assertEqual(j(t), "MET", t)
        self.assertEqual(j("): words YES (observer 06:28). ONLY after #90020, L9's line. reader: L9", m=(20020,)), "ORDER #90020=merged MET")
        self.assertEqual(j("): words YES (observer 06:28). ONLY after #90020, L9's line. reader: L9"), "ORDER #90020=open")
        for t in ("): landing order by migration number: #89709, then #90142 (221530). reader: L9", "): contained in the family head #90571 (93474d3b), closed after its landing. reader: L9",
                  "): L4's cure of the red storage_router test on top, then a reader's line and the row there.", "): NOT named and must not land as it is; a new head comes. reader: L9",
                  "): ONLY after #90020; the count of the chain; L9's line, green rows. reader: L9", "): L5. Behind the 27th. Waits: L9 line, rows. reader: L9",
                  "): HIGH (L4, a copy continued after a restart): nothing lands here before L1's new id. reader: L9", "): #90020 is lifted; this one follows it.",
                  "): waits for L9's line (and the Captain's word on q99); green rows", "): green rows (L14 counts the 84,000 again first)", "): named 16:40; green rows (the red side must be shown red first)",
                  "): named; green rows (after #90020 (XO 12:07))", "): named; green rows (", "): off when its row and red side are green. reader: L9"):
            self.assertNotIn("MET", j(t, m=(20020, 89709, 20571)), t)
        self.assertNotIn("MET", j("): named; its green row; L9's line. reader: L9", h="79790802")); self.assertNotIn("MET", s.judge(20142, "e41349c7", "", set())[0])
    def test_a_finished_change_on_a_label_is_read_and_others_are_not(self):
        p = lambda **k: dict({"headRefOid": "ab" * 20, "isDraft": False, "labels": [{"name": "hold"}]}, **k); v = ["1\t" + "ab" * 20 + "\tCLEAN\tt"]
        self.assertTrue(s.ready(p(), v, ["ended", "notrun"]))
        self.assertFalse(s.ready(p(labels=[]), v, ["ended"])); self.assertFalse(s.ready(p(isDraft=True), v, ["ended"]))
        self.assertFalse(s.ready(p(), [], ["ended"])); self.assertFalse(s.ready(p(), v + ["1\t" + "ab" * 20 + "\tHIGH\tt"], ["ended"]))
        self.assertFalse(s.ready(p(), v, ["ended", "running"])); self.assertFalse(s.ready(p(), v, ["notrun"]))
    def test_the_reasons_come_from_the_last_round_without_the_notes(self):
        r = "== 2026-12-26T01:00:00Z round 1 ready: 1\n#90001 aaaaaaaa base=main REFUSE\n   T: x\n== 2026-12-26T02:00:00Z round 2 ready: 1\n#90001 aaaaaaaa base=main REFUSE\n   A: no arm result at head aaaaaaaa\n   OWN-T: chat tested\nGRADE-TIME #90001 5s\n#90002 bbbbbbbb base=main SIGN\n"
        self.assertEqual(s.refused(r), {20001: ("aaaaaaaa", ["A: no arm result at head aaaaaaaa"]), 20002: ("bbbbbbbb", [])})
    def test_the_descriptions_own_condition_is_shown(self):
        self.assertEqual(s.condition("x\n**On hold for:** #90500 on main first: its sentence is true only then.\ny"), "On hold for: #90500 on main first: its sentence is true only then.")
        self.assertIn("Rust rows", s.condition("**On hold until its Rust rows are green.**")); self.assertEqual(s.condition("the hold of a held file\nwaits for no one"), ""); self.assertEqual(s.condition(None), "")
    def test_only_the_missing_arm_counts(self):
        self.assertTrue(s.only_the_arm(["A: no arm result at head ab"])); self.assertFalse(s.only_the_arm([]))
        self.assertFalse(s.only_the_arm(["A: no arm result at head ab", "P: GENPAGES: x"]))


if __name__ == "__main__": unittest.main()
