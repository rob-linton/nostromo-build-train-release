import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "measure"))
import chat_loop_files as c


class T(unittest.TestCase):
    def test_adds_the_changes_own_and_drops_what_is_gone(self):
        files, gone = c.pick(["test/a_test.dart", "test/old_test.dart"], {"test/a_test.dart", "test/new_test.dart", "test/other_test.dart"},
                             ["test/new_test.dart", "test/helper.dart"])
        self.assertEqual(files, ["test/a_test.dart", "test/new_test.dart"])
        self.assertEqual(gone, ["test/old_test.dart"])

    def test_the_list_covers_the_three_folders_that_were_missed(self):
        l = open(os.path.join(os.path.dirname(c.__file__), "chat-loop-files.txt")).read().split()
        for d in ("test/chat/", "test/agent/", "test/artifacts/", "test/skills/"):
            self.assertTrue([x for x in l if x.startswith(d)], d)

    def test_which_change_touches_the_loop(self):
        self.assertTrue(c.touches(["chat/lib/features/chat/providers/agent_loop_controller.dart"]))
        self.assertTrue(c.touches(["docs/x.md", "chat/lib/features/agent/trust/a.dart"]))
        self.assertFalse(c.touches(["chat/lib/features/chat/widgets/chip.dart", "chat/test/agent/a_test.dart"]))

    def test_says_the_files_by_folder(self):
        self.assertEqual(c.folders(["test/chat/a_test.dart", "test/chat/routing/b_test.dart", "test/agent/c_test.dart", "test/d_test.dart"]),
                         "chat 2, agent 1, top 1")


if __name__ == "__main__":
    unittest.main()
