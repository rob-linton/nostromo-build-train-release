import importlib.util
import os
import unittest

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure", "vm_load.py")
spec = importlib.util.spec_from_file_location("vm_load", P)
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)


class T(unittest.TestCase):
    def test_a_full_answer(self):
        s = V.line("node_a", "192.0.2.43", V.parse("cpus 12 53 23\nbusy 93 100 3.3\nload 34.0 65.9\npsi 26.7\ndisk 191 61\n"))
        self.assertIn("12 cpus, 53 GB (23 used) | busy 93% (peak 100%) steal 3.3%", s)
        self.assertIn("191 GB free, 61% used", s)

    def test_no_answer_is_not_read(self):
        self.assertIn("NOT READ", V.line("node_b", "192.0.2.138", V.parse("")))

    def test_no_sar_shows_question_marks(self):
        self.assertIn("busy ?% (peak ?%)", V.line("x", None, V.parse("cpus 8 19 4\npsi 1.0\ndisk 5 80\n")))

    def test_this_machine_answers(self):
        self.assertIn("cpus", V.read(None, 1))


if __name__ == "__main__":
    unittest.main()
