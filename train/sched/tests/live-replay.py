#!/usr/bin/env python3
"""live-replay.py: the bash picker against the engine on COPIES of the live control files, ledger and waiter file,
with stub hosts.

  python3 live-replay.py [--n 200] [--seed 1] [--rr /var/tmp/example-lane/rr] [--bash <picker>] [--work DIR]

The live folder is only READ: its control files (PICK-CHARGE-BY-KIND, PICK-GAP, PICK-LOAD-WEIGHT, TL-CAP, LOAD-HOLD,
PRIO-PRS.txt, SLOT-EXCLUSIVE, SLOTPICK-AVOID*, PICKER-ORDERED, the class files and the ready-PR cache), the ledger
(slotpick-recent.txt) and the waiter file (slotpick-waiters.tsv) are copied once into a temp dir. Each scenario then
takes that copy, adds random stub hosts (diff-test.py's generator: slot locks and loads), a hint and sometimes a waiter
id taken from the copied waiter file, and runs both pickers on identical copies with the clock pinned to the time of
the copy (or 30, 130 or 400 s later). Variations: the copied waiter file as it is, or the caller alone in the queue, or
the ordered picker off; the copied SLOTPICK-AVOID kept or removed. Compared as in diff-test.py: stdout, exit code,
stderr, and every file afterwards. Normalisations: diff-test.py's one (bash's own error reports), and one on the INPUT:
every pid in the copied waiter file is replaced by a process of this test (see below), the same for both pickers.
No picker is ever pointed at a live path: every path variable is set into the scenario's own directory, and the
stub helper stands in for the build hosts."""
import argparse
import importlib.util
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('difftest', os.path.join(HERE, 'diff-test.py'))
dt = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(dt)

CONTROL = ['PICK-CHARGE-BY-KIND', 'PICK-GAP', 'PICK-LOAD-WEIGHT', 'TL-CAP', 'LOAD-HOLD', 'PRIO-PRS.txt', 'SLOT-EXCLUSIVE', 'SLOTPICK-AVOID',
           'SLOTPICK-AVOID-DB', 'SLOTPICK-PAUSE', 'SLOTPICK-I3-DBCAP', 'PICKER-ORDERED', 'class-release.txt', 'class-members.txt', 'class-onething.txt']


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)   # a shortened option is refused: --ref once ran as --ref-engine (7 Dec)
    ap.add_argument('--n', type=int, default=200)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--rr', default='/var/tmp/example-lane/rr')
    ap.add_argument('--bash', default='/var/tmp/lane_six/stage-union0/slotpick.sh.new')
    ap.add_argument('--work', default=None)
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix='sched-live.')
    os.makedirs(work, exist_ok=True)
    bindir = os.path.join(work, 'bin')
    dt.w(os.path.join(bindir, 'date'), dt.DATE)
    os.chmod(os.path.join(bindir, 'date'), 0o755)
    # ---- one read-only copy of the live state ---------------------------------------------------------------------
    live = os.path.join(work, 'live-copy')
    shutil.rmtree(live, ignore_errors=True)
    os.makedirs(live)
    now = int(time.time())
    copied = []
    for name in CONTROL:
        src = os.path.join(a.rr, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(live, name))
            copied.append(name)
    if os.path.isdir(os.path.join(a.rr, 'SLOTPICK-AVOID-DB.d')):
        shutil.copytree(os.path.join(a.rr, 'SLOTPICK-AVOID-DB.d'), os.path.join(live, 'SLOTPICK-AVOID-DB.d'))
        copied.append('SLOTPICK-AVOID-DB.d/ (%d files)' % len(os.listdir(os.path.join(live, 'SLOTPICK-AVOID-DB.d'))))
    for src, dst in (('slotpick-recent.txt', 'ledger'), ('slotpick-waiters.tsv', 'w.tsv'), ('class-ready-prs.json', 'c4.json')):
        if os.path.isfile(os.path.join(a.rr, src)):
            shutil.copy2(os.path.join(a.rr, src), os.path.join(live, dst))
            copied.append(src)
    hints, ids = [], []
    try:
        for ln in open(os.path.join(live, 'w.tsv'), errors='replace').read().split('\n'):
            f = ln.split('\t')
            if len(f) >= 7:
                ids.append(f[0])
                hints.append(f[6])
    except OSError:
        pass
    nled = len(open(os.path.join(live, 'ledger'), errors='replace').read().split('\n')) - 1 if os.path.exists(os.path.join(live, 'ledger')) else 0
    print('copied from %s at %d: %s' % (a.rr, now, ', '.join(copied)))
    print('ledger lines: %d; waiter lines: %d; distinct hints: %d' % (nled, len(ids), len(set(hints))))
    sleeper = subprocess.Popen(['sleep', '100000'])
    # The copied waiter file names the pids of live launchers. One that exits between the bash run and the engine run of
    # a scenario is pruned by one picker and not the other (seen: 2 of 150 scenarios before this was added). So every pid
    # in the COPY is replaced by a process of this test that outlives it. It is the same input for both pickers.
    wp = os.path.join(live, 'w.tsv')
    if os.path.exists(wp):
        rows = []
        for ln in open(wp, errors='surrogateescape').read().split('\n'):
            f = ln.split('\t')
            if len(f) >= 5:
                f[4] = str(sleeper.pid)
            rows.append('\t'.join(f))
        open(wp, 'w', errors='surrogateescape').write('\n'.join(rows))
    same = diff = dropped = 0
    stats = {}
    try:
        for i in range(a.n):
            r = random.Random(a.seed * 7919 + i)
            base = os.path.join(work, 's%05d' % i)
            shutil.rmtree(base, ignore_errors=True)
            st = os.path.join(base, 'state')
            os.makedirs(st)
            args, env, _ = dt.gen(r, st, now, sleeper.pid, os.getpid())
            for name in os.listdir(st):                              # keep only the stub hosts of the generated state
                if name not in ('fix', 'bh.sh'):
                    p = os.path.join(st, name)
                    shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            for name in os.listdir(live):
                src = os.path.join(live, name)
                shutil.copytree(src, os.path.join(st, name)) if os.path.isdir(src) else shutil.copy2(src, os.path.join(st, name))
            keep = {k: v for k, v in env.items() if k in ('SLOTPICK_HOLD_OK', 'SLOTPICK_DB', 'SLOTPICK_HEAVY', 'SLOTPICK_KIND', 'SLOTPICK_FASTPOLL_OK',
                                                          'SLOTPICK_HOLD_FALLBACK')}
            if hints and r.random() < 0.85:
                k = r.randrange(len(hints))
                keep['SLOTPICK_TAGHINT'] = hints[k]
                if r.random() < 0.6:
                    keep['SLOTPICK_WAITER_ID'] = ids[k]
            elif 'SLOTPICK_TAGHINT' in env:
                keep['SLOTPICK_TAGHINT'] = env['SLOTPICK_TAGHINT']
            if r.random() < 0.5:
                args = []
            # variations on the copy: the caller alone in the queue (so that it can be the head and pick), the ordered
            # picker off, and the clock moved on past the start gap and the charge window
            mode = r.choice(['live', 'live', 'alone', 'alone', 'unordered'])
            if mode != 'live' and os.path.exists(os.path.join(st, 'w.tsv')):
                os.remove(os.path.join(st, 'w.tsv'))
            if mode == 'unordered' and os.path.exists(os.path.join(st, 'PICKER-ORDERED')):
                os.remove(os.path.join(st, 'PICKER-ORDERED'))
            if r.random() < 0.3 and os.path.exists(os.path.join(st, 'SLOTPICK-AVOID')):
                os.remove(os.path.join(st, 'SLOTPICK-AVOID'))
            tnow = now + r.choice([0, 0, 30, 130, 400])
            res = {}
            for side, script in (('bash', a.bash), ('v3', dt.SHIM)):
                d = os.path.join(base, side)
                shutil.copytree(st, d, symlinks=True)
                for name in ('c4.json',):                            # copytree keeps mtimes (copy2); nothing to do
                    pass
                shutil.copy(script, os.path.join(d, 'slotpick.sh'))
                out, err, rc = dt.run(d, args, keep, tnow, bindir)
                if side == 'bash':
                    kept = []
                    for ln in err.split(b'\n'):
                        if b'slotpick.sh: line ' in ln and not ln.startswith(b'slotpick: '):
                            dropped += 1
                        else:
                            kept.append(ln)
                    err = b'\n'.join(kept)
                res[side] = (out, rc, err, dt.snapshot(d))
            b, v = res['bash'], res['v3']
            key = 'rc=%d %s' % (b[1], 'slot' if b[1] == 0 and b[0].strip() else (b[0].decode().strip() or 'none'))
            stats[key] = stats.get(key, 0) + 1
            if b == v:
                same += 1
            else:
                diff += 1
                what = []
                if b[0] != v[0] or b[1] != v[1]:
                    what.append('answer %r rc %d vs %r rc %d' % (b[0], b[1], v[0], v[1]))
                if b[2] != v[2]:
                    bl, vl = b[2].split(b'\n'), v[2].split(b'\n')
                    for j in range(max(len(bl), len(vl))):
                        x = bl[j] if j < len(bl) else b'<none>'
                        y = vl[j] if j < len(vl) else b'<none>'
                        if x != y:
                            what.append('stderr line %d:\n      bash: %s\n      v3:   %s' % (j + 1, x.decode('utf-8', 'replace')[:300], y.decode('utf-8', 'replace')[:300]))
                            break
                for name in sorted(set(b[3]) | set(v[3])):
                    if b[3].get(name) != v[3].get(name):
                        what.append('file %s differs' % name)
                print('DIVERGE scenario %d args=%r env=%r\n   %s' % (i, args, keep, '\n   '.join(what)))
            shutil.rmtree(base, ignore_errors=True)
    finally:
        sleeper.kill()
    print('outcomes of the bash picker: %s' % ', '.join('%s: %d' % kv for kv in sorted(stats.items())))
    print('bash error-report lines dropped from the comparison: %d' % dropped)
    print('LIVE-REPLAY seed=%d scenarios=%d equal=%d diverging=%d' % (a.seed, same + diff, same, diff))
    if not a.work:
        shutil.rmtree(work, ignore_errors=True)
    sys.exit(0 if diff == 0 and same > 0 else 1)


if __name__ == '__main__':
    main()
