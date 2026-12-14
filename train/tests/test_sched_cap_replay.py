#!/usr/bin/env python3
"""Tests for train/bin/measure/sched_cap_replay.py on a made-up hour (14 Dec 2026)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'measure'))
import sched_cap_replay as R
fails = 0
def check(name, ok):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name); fails += 0 if ok else 1
t0, t1 = 0, 7200
# 4 real slots all hour: 6 scheduled rows of 1 h asked at 0, 4 PR rows of 10 min asked at 60 s
rs = [dict(stem=f'crsched{i}', ask=0, st=0 if i < 4 else 3600, end=3600 if i < 4 else 7200, cens=False, sched=True, pr=None) for i in range(6)]
rs += [dict(stem=f'l6one1660{i}', ask=60, st=3600, end=4200, cens=False, sched=False, pr=16600 + i) for i in range(2)]
rs += [dict(stem='filler', ask=3000, st=4200, end=7200, cens=False, sched=False, pr=None) for _ in range(2)]
g, use, _ = R.replay(rs, t0, t1, 'cap', 2)
check('cap 2: never more than 2 scheduled rows at once', max(use) <= 2)
pr = [g[i] for i, r in enumerate(rs) if r['pr']]
check('cap 2: the PR rows start at their first ask step, not behind the hour-long scheduled rows', all(x <= 90 for x in pr))
g, use, _ = R.replay(rs, t0, t1, 'waitN', 0)
check('waitN 0: no scheduled row starts while a PR row waits', all(not (rs[i]['sched'] and t >= 60 and any(rs[j]['pr'] and g.get(j, 1e9) > t for j in range(len(rs)))) for i, t in g.items()))
g, use, _ = R.replay(rs, t0, t1, 'fifo', 0)
check('fifo: the PR rows wait behind the scheduled rows asked first', min(g[i] for i, r in enumerate(rs) if r['pr']) >= 3600)
check('the scheduled stems are recognised', all(R.SCHED.match(s) for s in ('crsched', 'crschedgg2d4f', 'crapischedi', 'crlintit', 'gatedcrschedv')) and not R.SCHED.match('cover86638one'))
import tempfile
d = tempfile.mkdtemp(prefix='scr-'); f = os.path.join(d, 'answers.log')
open(f, 'w').write('100 crschedggca56-e862d793 64bb626499dfbf83b376a82cac5c86af2681ea4c WAIT-UNLOCKED:\n'
                   '160 crschedggca56-e862d793 64bb626499dfbf83b376a82cac5c86af2681ea4c 2\n')
check('a scheduled row asking as <stem>-<sha8> is matched to its store stem', R.episodes(f, 0, 1000) == [('crschedggca56', 100, 160)])
g, use, _ = R.replay_starts(rs, t0, t1, 'fifo', 0)
check('start-cadence model: only the real start instants are given out', set(g.values()) <= {r['st'] for r in rs if r['st'] is not None})
g8, _, _ = R.replay_starts(rs, t0, t1, 'cap', 2)
check('start-cadence model, cap 2: a PR row gets an earlier start than under fifo', min(g8[i] for i, r in enumerate(rs) if r['pr']) <= min(g[i] for i, r in enumerate(rs) if r['pr']))
rc = [dict(stem=f'l6one1661{i}', ask=0, st=100 * (i + 1), end=9000, cens=False, sched=False, pr=16610 + i, crit=i < 3) for i in range(6)]
gc, _, _ = R.replay_starts(rc, 0, 7200, 'fifo', 0)
seq = [rc[i]['crit'] for i in sorted(gc, key=gc.get)]
check('class-1 rows go first but alternate with the ordinary head (the picker\'s OCRITR)', seq[:4] == [True, False, True, False])
print('SCHED-CAP-REPLAY-TEST: ' + ('PASS' if not fails else f'FAIL ({fails})'))
sys.exit(1 if fails else 0)
