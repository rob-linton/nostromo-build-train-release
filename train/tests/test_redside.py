"""redside.py on real titles of 27 Dec 2026 and on a small repository."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure"))
import redside  # noqa: E402

T = "backend/crates/sample_project-api/tests/pr_x_tests.rs"
S = "backend/crates/sample_project-api/src/a.rs"


class Judge(unittest.TestCase):
    def test_titles_that_say_so(self):
        for t in ("RED SIDE, never push", "test only, NOT FOR GITHUB: the tests on the code before", "test(search): the tests alone, on main's code",
                  "test(chat): RED, the line of a file asked about is not sent"):
            self.assertTrue(redside.judge(t, [S]), t)

    def test_test_files_only(self):
        self.assertTrue(redside.judge("test(api): a new password ends the access", [T, "frontend/test/a_test.dart", "scripts/test-frontdoor.py"]))

    def test_a_cure_is_no_red_side(self):
        self.assertFalse(redside.judge("fix(main): three red tests: a lake table's name", [S, T]))
        self.assertFalse(redside.judge("fix(auth): required only once", [S]))
        self.assertFalse(redside.judge("Merge main 1d55d582", []))


class Repo(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="redside-")
        g = lambda *a: subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()
        g("init", "-q", "-b", "main"); open(self.d + "/a", "w").write("1"); g("add", "a"); g("commit", "-qm", "base")
        g("checkout", "-qb", "x"); os.makedirs(self.d + "/tests"); open(self.d + "/tests/n.rs", "w").write("1"); g("add", "tests"); g("commit", "-qm", "test: new one")
        self.sha = g("rev-parse", "HEAD")

    def ask(self, sha=None, **k):
        return redside.is_red_side(sha or self.sha, repo=self.d, main="main", pages=self.d + "/*.md", **k)

    def test_on_top_of_a_change_only_when_a_page_names_it(self):
        g = lambda *a: subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()
        open(self.d + "/a", "w").write("2"); g("commit", "-qam", "fix: a"); open(self.d + "/tests/n.rs", "w").write("2"); g("commit", "-qam", "test: more"); h = g("rev-parse", "HEAD")
        self.assertFalse(self.ask(h))
        open(self.d + "/page.md", "w").write("**Red side** (the tests alone):\n`%s`" % h); redside.named_red.cache_clear()
        self.assertTrue(self.ask(h)); self.assertFalse(self.ask(h, pr=5)); self.assertFalse(self.ask(g("rev-parse", "HEAD^")))

    def test_no_pull_request(self):
        self.assertTrue(self.ask())

    def test_the_head_of_a_pull_request_is_a_real_failure(self):
        self.assertFalse(self.ask(pr_heads=[self.sha])); self.assertFalse(self.ask(pr=21343))

    def test_unreadable_commit_is_a_real_failure(self):
        self.assertFalse(self.ask("f" * 40))


if __name__ == "__main__":
    unittest.main()
