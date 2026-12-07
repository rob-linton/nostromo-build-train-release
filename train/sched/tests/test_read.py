#!/usr/bin/env python3
"""test_read.py: the engine's host read and its lean form (rr/SCHED-V3-READ, docs/HOST-READ.md).   python3 tests/test_read.py

What must hold:
  1. With the settings file absent, the command the engine sends each host is byte for byte the one the engine installed on
     7 Dec 2026 (2058f5f5c6ec) sent (fingerprints taken from that file), and its decision log line has no new field.
  2. `mode lean` with both of the call's cold penalties 0: no directory listing in the command; the same answer, exit
     code and ledger as the full read on the same host state, the pick line differing only in the count after each "/".
  3. `mode lean` with either cold penalty non-zero for the call: the command is the full one, and a cold slot is penalised.
  4. The two commands run against the same made-up home print the same lines except the count column and the PSI line; a
     cached load file is used by the lean command only when it is 15 s old or less.
  5. The pressure figures are logged and change no answer.
Everything runs in a temp folder through a stand-in for the ssh helper that runs the command with HOME set to a made-up
host folder and writes the command it was given to a file. Nothing live is read or written.
READ_TEST_ENGINE names another pick.py (the mutant runner uses it)."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import importlib.util

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.environ.get('READ_TEST_ENGINE') or os.path.join(HERE, '..', 'pick.py')
_spec = importlib.util.spec_from_file_location('pick_under_test', ENGINE)
pick = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pick)

# sha256 (first 24 hex) of the command the installed engine 2058f5f5c6ec composes for these slot lists, and of its
# command template; computed from ~/train-v3/sched/pick.py on 7 Dec 2026 07:57Z
INSTALLED = {'b c': 'c9fc54cae2941f4703c049d3', '9 4': 'e12c76420d056767d227048d', 'b': 'c20d8b1f64cef57a5bb4a00d',
             'a b c d e f g h i j k l m n o p q r s t u v w x': 'daa7fcc2e1f5e2ac62101665'}
INSTALLED_TEMPLATE = 'a328c41fdc5ce90dfc4769e758c9aa75e4aaa6323c719f0f967dc2e69aa6baf5'
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()

BH = '''#!/bin/bash
printf '%s\\t%s\\n' "$1" "$3" >> "$CMDS"
HOME=$FIX/$1 bash -c "$3"
'''


def rd(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ''


def wr(path, text):
    with open(path, 'w') as f:
        f.write(text)


class Fix(object):
    """a made-up pair of hosts: slots b, c on worker_a and 9, 4 on worker_b (the suites' layout)"""

    def __init__(self, deps=None, load5='20.0'):
        self.d = tempfile.mkdtemp(prefix='readtest.')
        for h, slots in (('worker_a', 'bc'), ('worker_b', '94')):
            os.makedirs(os.path.join(self.d, 'fix', h, 'locks'))
            os.makedirs(os.path.join(self.d, 'fix', h, 'review_lane', 'detached'))
            self.hostload(h, 'HOSTLOAD %s 96 2 %s' % (load5, load5))
            for x in slots:
                p = os.path.join(self.d, 'fix', h, 'review_lane-' + x, 'remote-target-l6', 'debug', 'deps')
                os.makedirs(p)
                for i in range((deps or {}).get(x, 0)):
                    wr(os.path.join(p, 'f%d' % i), '')
        with open(os.path.join(self.d, 'bh.sh'), 'w') as f:
            f.write(BH)
        self.cmds = os.path.join(self.d, 'cmds')

    def hostload(self, h, line, age=0):
        p = os.path.join(self.d, 'fix', h, '.slotpick-hostload')
        with open(p, 'w') as f:
            f.write(line + '\n')
        t = time.time() - age
        os.utime(p, (t, t))

    def fresh(self):
        for h in ('worker_a', 'worker_b'):
            p = os.path.join(self.d, 'fix', h, '.slotpick-hostload')
            os.utime(p, None)

    def env(self, extra=None):
        d = self.d
        e = {'PATH': os.environ['PATH'], 'HOME': d, 'SLOTPICK_BH': os.path.join(d, 'bh.sh'), 'FIX': os.path.join(d, 'fix'),
             'CMDS': self.cmds, 'SLOTPICK_LEDGER': os.path.join(d, 'ledger'), 'SLOTPICK_ORDERED_FLAG': os.path.join(d, 'PICKER-ORDERED'),
             'SLOTPICK_WAITERS': os.path.join(d, 'w.tsv'), 'SLOTPICK_CLASS_DIR': d, 'SLOTPICK_CLASS4_JSON': os.path.join(d, 'c4.json'),
             'SLOTPICK_PRIO_FILE': os.path.join(d, 'PRIO-PRS.txt'), 'SCHED_V3_DECISION_LOG': os.path.join(d, 'decisions.jsonl'),
             'SCHED_V3_SHADOW_LOG': os.path.join(d, 'shadow.jsonl'), 'SCHED_V3_DIR': d, 'SCHED_V3_PPID': str(os.getpid())}
        e.update(extra or {})
        return e

    def lean(self, text='mode lean\n'):
        with open(os.path.join(self.d, 'SCHED-V3-READ'), 'w') as f:
            f.write(text)

    def ask(self, args='b c 9 4', extra=None):
        """one call of the engine as the shim makes it -> (stdout, exit code, [(host, command)], new ledger text, last log line)"""
        if os.path.exists(self.cmds):
            os.unlink(self.cmds)
        led = self.env()['SLOTPICK_LEDGER']
        before = rd(led)
        self.fresh()
        p = subprocess.run([sys.executable, '-I', '-S', ENGINE] + args.split(), env=self.env(extra), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=120)
        cmds = [tuple(l.split('\t', 1)) for l in rd(self.cmds).split('\n') if l]
        after = rd(led)
        log = rd(self.env()['SCHED_V3_DECISION_LOG']).strip().split('\n')[-1]
        return p.stdout.strip(), p.returncode, cmds, after[len(before):], (json.loads(log) if log else {})


def norm(ledger):
    """a ledger with the per-slot counts after each "/" and every clock value taken out"""
    return re.sub(r'\b1[0-9]{9}\b', 'T', re.sub(r'(queue/deps .*)', lambda m: re.sub(r'/[0-9?]+', '/W', m.group(1)), ledger))


class Params(unittest.TestCase):
    def test_only_mode_lean_turns_it_on(self):
        for text, want in ((None, None), ('', None), ('mode lean\n', 'lean'), ('# why\n\nmode lean  # since 7 Dec\n', 'lean'),
                           ('mode full\n', None), ('lean\n', None), ('mode lean extra\n', None), ('mode\n', None),
                           ('mode on\nmode lean\n', None), ('MODE LEAN\n', None)):
            self.assertEqual(pick.read_params(text), want, repr(text))

    def test_cold_penalties_as_the_decision_reads_them(self):
        C = pick.cold_penalties
        self.assertEqual(C({}), ('0', '0'))
        self.assertEqual(C({'SLOTPICK_COLD_MIN': '', 'SLOTPICK_COLD_MIN_WORKER_B': ''}), ('0', '0'))      # ${VAR:-0}
        self.assertEqual(C({'SLOTPICK_COLD_MIN': '30'}), ('30', '0'))
        self.assertEqual(C({'SLOTPICK_COLD_MIN_WORKER_B': '12'}), ('0', '12'))
        self.assertEqual(C({'SLOTPICK_COLD_MIN': 'x'}), ('30', '0'))            # bash:65: a non-number reads as 30
        self.assertEqual(C({'SLOTPICK_COLD_MIN_WORKER_B': 'x'}), ('0', '0'))    # bash:66: and this one as 0

    def test_lean_only_when_the_file_says_so_and_both_penalties_are_zero(self):
        with tempfile.TemporaryDirectory() as d:
            L = lambda env: pick.read_is_lean(d, env)
            self.assertFalse(L({}))                                              # no file
            wr(os.path.join(d, 'SCHED-V3-READ'), 'mode lean\n')
            self.assertTrue(L({}))
            self.assertTrue(L({'SLOTPICK_COLD_MIN': '0', 'SLOTPICK_COLD_MIN_WORKER_B': '00'}))
            self.assertFalse(L({'SLOTPICK_COLD_MIN': '30'}))
            self.assertFalse(L({'SLOTPICK_COLD_MIN': '1'}))
            self.assertFalse(L({'SLOTPICK_COLD_MIN_WORKER_B': '1'}))
            self.assertFalse(L({'SLOTPICK_COLD_MIN': 'x'}))                      # reads as 30: the listing can matter
            wr(os.path.join(d, 'SCHED-V3-READ'), 'mode observe\n')
            self.assertFalse(L({}))


class Command(unittest.TestCase):
    def test_the_full_command_is_the_installed_engines(self):
        self.assertEqual(sha(pick.RCMD), INSTALLED_TEMPLATE)
        for slots, want in INSTALLED.items():
            self.assertEqual(sha(pick.RCMD % slots)[:24], want, slots)

    def test_the_lean_command_differs_in_three_places_and_no_other(self):
        full, lean = pick.RCMD, pick.RCMD_LEAN
        self.assertNotIn('ls ', lean)
        self.assertNotIn('wc -l', lean)
        self.assertIn('vmstat 1 2', lean)                                        # the iowait figure is still measured
        self.assertIn('-le 15 ]', lean)
        self.assertIn('echo PSI ', lean)
        back = (lean.replace('echo $x $c 0 $a', 'echo $x $c ' + pick._LS + ' $a')
                .replace(' && [ $(( $(date +%%s) - $(stat -c %%Y ~/.slotpick-hostload 2>/dev/null || echo 0) )) -le 15 ]', ''))
        back = re.sub(r"echo PSI .*?; echo SLOTPICK-READ-OK", "echo SLOTPICK-READ-OK", back)
        self.assertEqual(back, full)

    def run_cmd(self, fx, cmd, host='worker_a', slots='b c'):
        p = subprocess.run(['bash', '-c', cmd % slots], env={'PATH': os.environ['PATH'], 'HOME': os.path.join(fx.d, 'fix', host)},
                           capture_output=True, text=True, timeout=60)
        return p.stdout.strip().split('\n')

    def test_both_commands_print_the_same_lines_but_the_count_and_psi(self):
        fx = Fix(deps={'b': 7, 'c': 1200})
        wr(os.path.join(fx.d, 'fix', 'worker_a', 'locks', 'BUILD-VM-IN-USE-C.lock'), 'HOLDER {"since_utc":"2026-12-07T07:00:00Z"}\nWAITING {}\n')
        full, lean = self.run_cmd(fx, pick.RCMD), self.run_cmd(fx, pick.RCMD_LEAN)
        self.assertEqual(full[0].split()[:3], ['b', '0', '7'])
        self.assertEqual(full[1].split()[:3], ['c', '2', '1200'])
        self.assertEqual(lean[0].split()[:3], ['b', '0', '0'])
        self.assertEqual(lean[1].split()[:3], ['c', '2', '0'])
        self.assertEqual([l.split()[3] for l in full[:2]], [l.split()[3] for l in lean[:2]])       # the holder's age column
        self.assertEqual(full[2:], ['HOSTLOAD 20.0 96 2 20.0', 'TLCOUNT 0', 'SLOTPICK-READ-OK'])
        self.assertEqual(lean[2:4], ['HOSTLOAD 20.0 96 2 20.0', 'TLCOUNT 0'])
        self.assertTrue(lean[4].startswith('PSI'), lean)
        self.assertEqual(lean[5], 'SLOTPICK-READ-OK')
        self.assertEqual(len(lean), 6)

    def test_cached_load_file_age(self):
        fx = Fix()
        canned = 'HOSTLOAD 77.7 96 2 77.7'
        fx.hostload('worker_a', canned, age=12)
        self.assertIn(canned, self.run_cmd(fx, pick.RCMD_LEAN))                  # 12 s old: used
        fx.hostload('worker_a', canned, age=20)
        out = self.run_cmd(fx, pick.RCMD_LEAN)
        self.assertNotIn(canned, out)                                            # 20 s old: not used; the figures are computed
        hl = [l for l in out if l.startswith('HOSTLOAD ')]
        self.assertEqual(len(hl), 1)
        self.assertEqual(len(hl[0].split()), 5)
        self.assertIn(canned, self.run_cmd(fx, pick.RCMD))                       # the full command takes it at any age, as today
        os.unlink(os.path.join(fx.d, 'fix', 'worker_a', '.slotpick-hostload'))
        self.assertEqual(len([l for l in self.run_cmd(fx, pick.RCMD_LEAN) if l.startswith('HOSTLOAD ')]), 1)   # no file: computed


class EndToEnd(unittest.TestCase):
    """through the engine as the shim runs it, the stand-in helper recording the command for each host"""

    def test_absent_file_sends_the_installed_command_and_logs_no_new_field(self):
        fx = Fix()
        out, rc, cmds, led, log = fx.ask()
        self.assertEqual(rc, 0, (out, led))
        self.assertEqual([h for h, _ in cmds], ['worker_a', 'worker_b'])
        self.assertEqual(sha(cmds[0][1])[:24], INSTALLED['b c'])
        self.assertEqual(sha(cmds[1][1])[:24], INSTALLED['9 4'])
        self.assertNotIn('read', log)
        self.assertNotIn('psi', log)

    def test_lean_with_zero_penalties_equals_the_full_read(self):
        deps = {'b': 0, 'c': 1500, '9': 3, '4': 2000}
        for args in ('b c 9 4', 'b c', '9 4', 'c 4'):
            a, b = Fix(deps=deps), Fix(deps=deps)        # a fresh pair each time: a start paces the next call
            b.lean()
            ra, rb = a.ask(args), b.ask(args)
            self.assertEqual(ra[1], 0, ra)
            self.assertIn(ra[0], args.split())
            self.assertEqual((ra[0], ra[1]), (rb[0], rb[1]), args)
            self.assertEqual(norm(ra[3]), norm(rb[3]), args)
            self.assertIn('queue/deps', ra[3])
            if 'c' in args.split():
                self.assertIn('/1500', ra[3])            # the full read's pick line carries the real count
                self.assertNotIn('/1500', rb[3])
            for h, cmd in rb[2]:
                self.assertNotIn('ls ', cmd, h)
                self.assertNotIn('wc -l', cmd, h)
                self.assertIn('echo PSI ', cmd, h)
            for h, cmd in ra[2]:
                self.assertIn(pick._LS, cmd, h)
        self.assertEqual(rb[4].get('read'), 'lean')
        self.assertEqual(sorted(rb[4].get('psi') or {}), sorted({h for h, _ in rb[2]}))
        self.assertNotIn('read', ra[4])
        self.assertRegex(rb[3], r'queue/deps [^\n]*=\d+/0\b')                    # the lean pick line carries 0 for the count

    def test_a_non_zero_penalty_keeps_the_listing_and_penalises_the_cold_slot(self):
        deps = {'b': 0, 'c': 1500}
        for var, args, cold, warm in (('SLOTPICK_COLD_MIN', 'b c', 'b', 'c'),):
            full, lean = Fix(deps=deps), Fix(deps=deps)
            lean.lean()
            ra, rb = full.ask(args, {var: '30'}), lean.ask(args, {var: '30'})
            self.assertEqual((ra[0], ra[1]), (warm, 0), ra)                     # the cold slot b is penalised: c wins
            self.assertEqual((rb[0], rb[1], norm(rb[3])), (ra[0], ra[1], norm(ra[3])))
            self.assertIn('/1500', rb[3])                                        # the count is the real one: the listing was done
            for h, cmd in rb[2]:
                self.assertEqual(sha(cmd)[:24], INSTALLED[args], h)             # the full command, listing included
            self.assertNotIn('read', rb[4])
            zero = Fix(deps=deps)
            zero.lean()
            self.assertEqual(zero.ask(args)[0], cold)                           # and with the penalty 0 the first slot wins, lean or not
            self.assertEqual(Fix(deps=deps).ask(args)[0], cold)
        full, lean = Fix(deps={'9': 0, '4': 1500}), Fix(deps={'9': 0, '4': 1500})
        lean.lean()
        ra, rb = full.ask('9 4', {'SLOTPICK_COLD_MIN_WORKER_B': '30'}), lean.ask('9 4', {'SLOTPICK_COLD_MIN_WORKER_B': '30'})
        self.assertEqual((ra[0], rb[0]), ('4', '4'))
        self.assertEqual(sha(rb[2][0][1])[:24], INSTALLED['9 4'])
        # a penalty set for ONE host keeps the listing on BOTH (one rule for the call)
        both = Fix(deps={'b': 0, 'c': 0, '9': 0, '4': 0})
        both.lean()
        cmds = both.ask('b c 9 4', {'SLOTPICK_COLD_MIN_WORKER_B': '5'})[2]
        self.assertEqual([sha(c)[:24] for _, c in cmds], [INSTALLED['b c'], INSTALLED['9 4']])

    def test_the_pressure_line_changes_no_answer(self):
        """the same host state answered with the kernel's real figures and with made-up ones: same answer"""
        fx = Fix(deps={'b': 0, 'c': 0})
        fx.lean()
        r1 = fx.ask('b c')
        os.makedirs(os.path.join(fx.d, 'bin'))
        with open(os.path.join(fx.d, 'bin', 'sed'), 'w') as f:      # a stand-in sed: the PSI line reads 99.99 99.99 99.99
            f.write('#!/bin/bash\ncase "$*" in *pressure/cpu*) echo "99.99 99.99";; *pressure/io*) echo "99.99";; *) exec /usr/bin/sed "$@";; esac\n')
        os.chmod(os.path.join(fx.d, 'bin', 'sed'), 0o755)
        fx2 = Fix(deps={'b': 0, 'c': 0})
        fx2.lean()
        os.makedirs(os.path.join(fx2.d, 'bin'))
        os.rename(os.path.join(fx.d, 'bin', 'sed'), os.path.join(fx2.d, 'bin', 'sed'))
        r2 = fx2.ask('b c', {'PATH': os.path.join(fx2.d, 'bin') + ':' + os.environ['PATH']})
        self.assertEqual((r1[0], r1[1], norm(r1[3])), (r2[0], r2[1], norm(r2[3])))
        self.assertEqual(r2[4]['psi']['worker_a'], [99.99, 99.99, 99.99])


if __name__ == '__main__':
    unittest.main()
