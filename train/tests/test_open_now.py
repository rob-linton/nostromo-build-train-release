import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure"))
import open_now as o

LIST = "# lists\nintro\n\n## Rules\n- one\n\n| L5 | long row; JOB |\n"
JOBS = "".join(f"{k}\tjob of {k}\n" for k in o.LANES)


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.l = os.path.join(self.d, "L.md"); self.j = os.path.join(self.d, "j.tsv")
        open(self.l, "w").write(LIST); open(self.j, "w").write(JOBS)

    def run_(self, *x):
        return o.main(["--jobs", self.j, "--list", self.l, *x])

    def test_written_once_and_the_rest_unchanged(self):
        self.assertEqual(self.run_(), 0)
        open(self.j, "w").write(JOBS.replace("job of L5", "new job")); self.assertEqual(self.run_(), 0)
        s = open(self.l).read()
        self.assertEqual(s.count("## OPEN NOW"), 1); self.assertIn("| L5: | new job |", s); self.assertNotIn("job of L5\n", s)
        i, j = s.index("## OPEN NOW"), s.index("## Rules")
        self.assertEqual(s[:i] + s[j:], LIST)

    def test_refused_and_nothing_written(self):
        for bad in (JOBS.replace("L7\tjob of L7\n", ""), JOBS + "L7\tagain\n", JOBS.replace("job of L7", "a | b")):
            open(self.j, "w").write(bad); self.assertEqual(self.run_(), 2); self.assertEqual(open(self.l).read(), LIST)
        open(self.j, "w").write(JOBS); open(self.l, "w").write("no rules line\n")
        self.assertEqual(self.run_(), 2); self.assertEqual(open(self.l).read(), "no rules line\n")

    def test_a_line_for_everybody_stays_and_goes(self):
        open(self.j, "w").write("ALL\tno build under 140 GB\n" + JOBS); self.assertEqual(self.run_(), 0); self.assertEqual(self.run_(), 0)
        s = open(self.l).read(); self.assertEqual(s.count("**For everybody: no build under 140 GB**"), 1)
        self.assertLess(s.index("For everybody"), s.index("| Lane | Open now |")); self.assertEqual(s.count("| L5: |"), 1)
        open(self.j, "w").write(JOBS); self.assertEqual(self.run_(), 0); self.assertNotIn("For everybody", open(self.l).read())
        open(self.j, "w").write("ALL\ta | b\n" + JOBS); self.assertEqual(self.run_(), 2)

    def test_dry_writes_nothing(self):
        self.assertEqual(self.run_("--dry"), 0); self.assertEqual(open(self.l).read(), LIST)


if __name__ == "__main__":
    unittest.main()
