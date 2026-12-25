import json, os, sqlite3, subprocess, sys, tempfile, time, unittest
from pathlib import Path
H = Path(__file__).with_name("slotfree.py")


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = Path(self.t.name); (self.d / "launch").mkdir()
        c = sqlite3.connect(self.d / "s.db"); c.execute("create table rows(tag,host,slot,state)")
        c.executemany("insert into rows values(?,?,?,?)", [("a-7", "worker_b", "7", "running"), ("b-9", "worker_b", "9", "queued"), ("c-2e", "worker_b", "2e", "ended")]); c.commit()
        self.now = int(time.time())
        self.led(f"7 {self.now-900}\n")

    def tearDown(self): self.t.cleanup()

    def led(self, extra): (self.d / "slotpick-recent.txt").write_text(extra + f"# {self.now} 7 (score 0 min) [load5] of queue/deps 7=1/500 9=1/900 8=0/700 2e=0/800 2o=0/0 [none]\n")

    def run_(self, s, **e):
        r = subprocess.run([sys.executable, "-B", str(H), s], capture_output=True, text=True, env={**os.environ, "SLOTFREE_RR": str(self.d), "SLOTFREE_DB": str(self.d / "s.db"), **e})
        return r.stdout.strip(), r.stderr

    def test_free_slot_is_kept(self): self.assertEqual(self.run_("8"), ("8", ""))

    def test_taken_slot_moves_to_the_warmest_free(self):
        o, e = self.run_("7"); self.assertEqual(o, "2e"); self.assertIn("a-7", e)

    def test_two_at_once_get_two_slots(self): self.assertEqual([self.run_("7")[0] for _ in range(4)], ["2e", "8", "2o", "7"])

    def test_a_pick_just_now_and_a_fresh_launch_count(self):
        self.led(f"2e {self.now-20}\n"); (self.d / "launch" / "x.json").write_text(json.dumps({"slot": "8", "tag": "x-8"}))
        self.assertEqual(self.run_("7")[0], "2o")

    def test_a_withdrawn_pick_does_not_count(self):
        self.led(f"2e {self.now-20}\n# {self.now-10} UNPICK 2e {self.now-20} refused\n"); self.assertEqual(self.run_("7")[0], "2e")

    def test_no_database_keeps_the_slot(self): self.assertEqual(self.run_("7", SLOTFREE_DB="/nonexistent/x.db")[0], "7")

    def test_a_slot_the_picker_saw_held_comes_last(self):
        c = sqlite3.connect(self.d / "s.db"); c.execute("delete from rows where slot='9'"); c.commit()      # held by a job without a row
        self.assertEqual([self.run_("7")[0] for _ in range(4)], ["2e", "8", "2o", "9"])

    def test_the_warmest_three_are_left_to_the_picker_when_many_are_free(self):
        w = " ".join(f"f{i}=0/{900-i}" for i in range(8))
        (self.d / "slotpick-recent.txt").write_text(f"# {self.now} 7 (score 0 min) [load5] of queue/deps 7=1/500 {w} [none]\n")
        self.assertEqual([self.run_("7")[0] for _ in range(2)], ["f3", "f0"])      # 8 free: the fourth; 7 free: the warmest again

    def test_keep_switch(self): self.assertEqual(self.run_("7", L6_SLOT_KEEP="1")[0], "7")


if __name__ == "__main__": unittest.main()
