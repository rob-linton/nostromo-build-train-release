#!/usr/bin/env python3
"""shadow-handed.py: the shadow, handed the waiter list AS THE PICKER SAW IT, against the two same-second cases of 6 to 7 Dec.
The shadow run is driven directly (the engine with SCHED_V3_DRY=1 and the values the picker's hand-over lines export), so
the state "after the bash decision" can be set exactly. Both ways for each case: with the copies handed over the engine
agrees with the bash answer; without them (the picker of 6 Dec) it gives the answer that was recorded as a difference.

Case 1, 16:59:10Z: two launches enqueued in the same second; the picked caller's enqueue time rebuilt one second late.
Case 2, 17:32:13Z: a waiter that arrived later in the pick's own second and sorts first by id.
Also: the copies are removed once read; stale copies are swept; with no ordered list nothing is handed and nothing breaks."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.environ.get('SCHED_V3_ENGINE') or os.path.join(os.path.dirname(HERE), 'pick.py')
ME, OTHER = 'l3c85920 #85920|1193608', 'l3cl85849 #85849|3567501'
LATE = 'gated85446e #85446|3188588'
HOST = 'b 0 0 -1\nc 1 0 -1\nHOSTLOAD 20.0 96 2 20.0\nTLCOUNT 0\nSLOTPICK-READ-OK'


def wline(wid, cls, enq, seen, pid, hint):
    return '\t'.join((wid, str(cls), str(enq), str(seen), str(pid), '0', hint))


class Shadow(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='shadow-handed.')
        self.addCleanup(lambda: __import__('shutil').rmtree(self.d, ignore_errors=True))
        open(os.path.join(self.d, 'PICKER-ORDERED'), 'w').close()
        open(os.path.join(self.d, 'class-members.txt'), 'w').write('85920\n85849\n85446\n')
        self.pid = str(os.getpid())          # a live pid for the waiters (the old path checks /proc)
        self.now = int(time.time())

    def shadow(self, pre, post, live, upsert_t, b_now, headw, handed=True, extra=None):
        d = self.d
        owf = os.path.join(d, 'w.tsv')
        open(owf, 'w').write(live)
        open(os.path.join(d, 'ledger'), 'w').write('b %d\n' % b_now)          # the bash picker's own pick line
        env = {'PATH': os.environ['PATH'], 'HOME': d, 'SCHED_V3_DRY': '1', 'SCHED_V3_HOSTREADS': '1', 'SCHED_V3_DIR': d,
               'SCHED_V3_HOSTREAD_worker_a': HOST, 'SCHED_V3_HOSTREAD_worker_b': '', 'SCHED_V3_PPID': self.pid,
               'SCHED_V3_BASH_OUT': 'b', 'SCHED_V3_BASH_RC': '0', 'SCHED_V3_BASH_NOW': str(b_now), 'SCHED_V3_BASH_LAST': 'b %d' % b_now,
               'SCHED_V3_BASH_LOADS': ' worker_a=20.0', 'SCHED_V3_BASH_HEADW': str(headw), 'SCHED_V3_SHADOW_LOG': os.path.join(d, 'shadow.jsonl'),
               'SLOTPICK_LEDGER': os.path.join(d, 'ledger'), 'SLOTPICK_WAITERS': owf, 'SLOTPICK_ORDERED_FLAG': os.path.join(d, 'PICKER-ORDERED'),
               'SLOTPICK_CLASS_DIR': d, 'SLOTPICK_CLASS4_JSON': os.path.join(d, 'c4.json'), 'SLOTPICK_PRIO_FILE': os.path.join(d, 'PRIO-PRS.txt'),
               'SLOTPICK_TAGHINT': 'l3c85920 #85920', 'SLOTPICK_WAITER_ID': ME, 'SLOTPICK_WAITER_PID': self.pid, 'SLOTPICK_HOLD_OK': '1',
               'SLOTPICK_HOST_GAP_S': '0', 'SLOTPICK_PICK_CHARGE': '0', 'SLOTPICK_HEAVY_SLOTS': ' ', 'SLOTPICK_HEAVY_OK': ' '}
        if handed:
            open(owf + '.v3pre.777', 'w').write(pre)
            open(owf + '.v3post.777', 'w').write(post)
            env.update(SCHED_V3_BASH_UPSERT_T=str(upsert_t), SCHED_V3_BASH_WPRE=owf + '.v3pre.777', SCHED_V3_BASH_WPOST=owf + '.v3post.777')
        env.update(extra or {})
        subprocess.run([sys.executable, '-I', '-S', ENGINE, 'b', 'c'], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        lines = open(os.path.join(d, 'shadow.jsonl')).read().splitlines()
        return json.loads(lines[-1])

    def test_case_1_a_same_second_tie(self):
        E = self.now - 117
        mine, other = wline(ME, 2, E, self.now - 30, self.pid, 'l3c85920 #85920'), wline(OTHER, 2, E, self.now - 1, self.pid, 'l3cl85849 #85849')
        pre = mine + '\n' + other + '\n'                       # the list before the picker's update: both lines, same second
        post = other + '\n' + wline(ME, 2, E, self.now - 1, self.pid, 'l3c85920 #85920') + '\n'
        live = other + '\n'                                    # after the pick the picker dropped the caller's line
        # the picker's update ran at now-1 (head wait 116) and its `now` was read a second later
        r = self.shadow(pre, post, live, upsert_t=self.now - 1, b_now=self.now, headw=116)
        self.assertEqual((r['same'], r['v3']['out'], r['enq_handed'], r['upsert_same']), (True, 'b', True, True), r)
        r = self.shadow(pre, post, live, upsert_t=self.now - 1, b_now=self.now, headw=116, handed=False)
        self.assertEqual((r['same'], r['v3']['rc'], r['enq_handed']), (False, 4, False), r)          # the difference of 16:59:10Z
        self.assertIn('WAIT: head is l3cl85849 #85849', r['v3']['reason'])

    def test_case_2_a_waiter_that_arrived_later_in_the_same_second(self):
        E = self.now                                           # the caller had lost its place and re-entered in this very second
        pre = ''                                               # nobody else was listed when the picker updated its list
        post = wline(ME, 2, E, E, self.pid, 'l3c85920 #85920') + '\n'
        live = wline(LATE, 2, E, E, self.pid, 'gated85446e #85446') + '\n'      # arrived after the decision, same second, sorts first
        r = self.shadow(pre, post, live, upsert_t=E, b_now=E, headw=0)
        self.assertEqual((r['same'], r['v3']['out'], r['upsert_same']), (True, 'b', True), r)
        r = self.shadow(pre, post, live, upsert_t=E, b_now=E, headw=0, handed=False)
        self.assertEqual((r['same'], r['v3']['rc']), (False, 4), r)                                   # the difference of 17:32:13Z
        self.assertIn('WAIT: head is gated85446e #85446', r['v3']['reason'])

    def test_a_dead_waiter_is_dead_as_the_picker_saw_it(self):
        E = self.now - 300
        gone = wline(OTHER, 2, E - 50, self.now - 5, '999999999', 'l3cl85849 #85849')     # ahead of the caller, its process gone
        mine = wline(ME, 2, E, self.now - 5, self.pid, 'l3c85920 #85920')
        pre = gone + '\n' + mine + '\n'
        post = wline(ME, 2, E, self.now, self.pid, 'l3c85920 #85920') + '\n'              # the picker pruned it
        r = self.shadow(pre, post, '', upsert_t=self.now, b_now=self.now, headw=300)
        self.assertEqual((r['same'], r['upsert_same']), (True, True), r)
        post_kept = gone + '\n' + wline(ME, 2, E, self.now, self.pid, 'l3c85920 #85920') + '\n'      # had the picker kept it, the caller is second
        r = self.shadow(pre, post_kept, '', upsert_t=self.now, b_now=self.now, headw=300)
        self.assertEqual((r['same'], r['v3']['rc']), (False, 4), r)

    def test_the_copies_are_removed_and_stale_ones_swept(self):
        owf = os.path.join(self.d, 'w.tsv')
        old = owf + '.v3pre.123'
        open(old, 'w').write('x\n'); os.utime(old, (time.time() - 700, time.time() - 700))
        fresh = owf + '.v3post.124'
        open(fresh, 'w').write('x\n')
        self.shadow('', wline(ME, 2, self.now, self.now, self.pid, 'h') + '\n', '', upsert_t=self.now, b_now=self.now, headw=0)
        left = sorted(n for n in os.listdir(self.d) if '.v3p' in n)
        self.assertEqual(left, ['w.tsv.v3post.124'])           # this call's two copies and the 700 s old one are gone; a fresh one stays

    def test_copies_outside_the_waiter_file_s_own_names_are_not_read(self):
        E = self.now
        r = self.shadow('', wline(ME, 2, E, E, self.pid, 'h') + '\n', wline(LATE, 2, E, E, self.pid, 'gated85446e #85446') + '\n', upsert_t=E, b_now=E, headw=0,
                        extra={'SCHED_V3_BASH_WPRE': '/etc/hostname', 'SCHED_V3_BASH_WPOST': '/etc/hostname'})
        self.assertEqual(r['enq_handed'], False)               # a path that is not <waiter file>.v3pre.<pid> is ignored: the old path runs
        self.assertTrue(os.path.exists('/etc/hostname'))


if __name__ == '__main__':
    unittest.main(warnings='ignore')
