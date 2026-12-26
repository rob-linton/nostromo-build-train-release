"""python3 test_fgm_next.py [signer file]: the missing-rows entry of a held change outlives the rounds it is not in (lane 9's case, 26 Dec 2026)."""
import ast, os, sys, unittest
F = sys.argv.pop(1) if len(sys.argv) > 1 else "/var/tmp/lane-nine/autosign-l9.py"
S = open(F).read(); ns = {}
for n in ast.parse(S).body:
    if (isinstance(n, ast.FunctionDef) and n.name == "fgm_next") or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "FGM_KEEP_S"):
        exec(compile(ast.Module([n], []), F, "exec"), ns)
f = ns.get("fgm_next"); T0 = 1000000; M = [{"crate": "c"}]


class T(unittest.TestCase):
    def test_lane_9s_case(self):
        a = f({}, {1: dict(head="h", fgmissing=M), 2: dict(head="x")}, T0); self.assertEqual(a["1"]["missing"], M)
        b = f(a, {2: dict(head="x")}, T0 + 400); c = f(b, {2: dict(head="x")}, T0 + 800)          # two rounds without it
        d = f(c, {1: dict(head="h", skipped="UNCHANGED"), 2: dict(head="x")}, T0 + 1200)          # the third round skips it
        self.assertEqual((d["1"]["head"], d["1"]["missing"]), ("h", M))
    def test_a_judged_change_without_a_gap_loses_it(self): self.assertEqual(f({"1": dict(head="h", missing=M)}, {1: dict(head="h")}, T0), {})
    def test_a_skipped_change_at_a_new_head_loses_it(self): self.assertEqual(f({"1": dict(head="h", missing=M)}, {1: dict(head="i", skipped="CONFLICTING")}, T0), {})
    def test_it_ends_after_a_day(self): self.assertEqual(f({"1": dict(head="h", missing=M, seen=T0)}, {}, T0 + 86400), {})
    def test_a_file_of_the_old_form_is_read(self): self.assertIn("1", f({"1": dict(head="h", missing=M), "_written": "2026"}, {}, T0)); self.assertNotIn("_written", f({"_written": "2026"}, {}, T0))
    def test_the_round_uses_it(self): self.assertEqual(S.count("new = fgm_next(old, res, time.time())"), 1)


if __name__ == "__main__": unittest.main()
