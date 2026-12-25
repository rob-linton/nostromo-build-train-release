import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure")); import signed_on_hold as s


class T(unittest.TestCase):
    def test_the_last_verdict_counts(self):
        r = "== 2026-12-25T20:00:00Z round 1 ready: 1\n#90003 cccccccc base=main SIGN\n== 2026-12-25T21:00:00Z round 2 ready: 1\n#90001 aaaaaaaa base=main SIGN SIGNED QUEUED\n#90002 bbbbbbbb base=main SIGN SIGNED\n== 2026-12-25T22:00:00Z round 3 ready: 1\n#90002 bbbbbbbb base=main REFUSE\n"
        self.assertEqual(s.signed(r), {20001: "aaaaaaaa"})
    def test_who_a_hold_names(self):
        j = lambda t, h="e41349c7", m=(): s.judge(20142, h, t, set(m))[0]
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): 44 BLOCKER; the observer's name if L9 says (a)"), "OBSERVER")
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): NAMED (observer 05:41 through the XO); rows"), "TEXT")
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): waits for the XO's word and its row."), "XO")
        self.assertEqual(j("HOLD #90142 at e41349c7 (t, L6): ONLY after #90020, L9's line", m=(20020,)), "ORDER #90020=merged")
        self.assertEqual(j("HOLD #90142 at 5886f827 (t, L6): RED; L11 sends a new head", h="8be16c60"), "STALE-HEAD TEXT".split()[0])


if __name__ == "__main__": unittest.main()
