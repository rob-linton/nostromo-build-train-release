#!/usr/bin/env python3
"""shadow_reasons.py [from-epoch]: the shadow log compares the ANSWER of each call (exit code and the slot printed); it
does not compare the reason text. This reads the reason the engine gave on each compared hold against the lines the bash
picker itself wrote to its ledger in those seconds (the 20-second ledger copies in ~/train-v3/ledger-arch plus the live
ledger). Read-only.

What can and cannot be found:
  PACE    the picker writes its line under the lock, the shadow runs straight after: the engine's exact text is looked
          for within 2 s before the shadow's line (and 1 s after, for a clock tick).
  TL-CAP  the picker writes the line BEFORE it waits for the ledger lock (slotpick.sh, the TL-CAP block), so the line can
          be up to SLOTPICK_LOCK_WAIT (90 s) older than the shadow's: looked for within 95 s before.
  WAIT    the line names its caller, but the picker writes one at most once per waiter per log interval (ord_wait): a
          call with no line of its own has nothing to compare.
A hold line does not name its caller, so "found" for PACE and TL-CAP means the bash picker wrote that exact text (hosts,
counts, loads, picks) in that window, not that this call wrote it.
Default from-epoch: the installed pair's first handed call (v3ctl.shadow_condition)."""
import collections
import glob
import gzip
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'lib'))
import trainlib as T   # noqa: E402
import v3ctl           # noqa: E402

LINE = re.compile(r'# ([0-9]{10}) ((?:HOLD|WAIT): .*)')


def main():
    log = os.environ.get('SCHED_V3_SHADOW_LOG', os.path.join(T.STATE, 'sched-shadow.jsonl'))
    arch = os.environ.get('TRAIN_LEDGER_ARCH', os.path.join(T.STATE, 'ledger-arch'))
    live = os.environ.get('TRAIN_PICK_LEDGER', os.path.join(T.RR, 'slotpick-recent.txt'))
    rows = []
    for line in open(log, errors='replace'):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    now = int(time.time())
    if len(sys.argv) > 1:
        t0 = int(sys.argv[1])
        rows = [r for r in rows if (r.get('t') or 0) >= t0]
    else:
        t0, rows, _ = v3ctl.shadow_condition(rows, v3ctl.pair_installed(), now)
    led, copies = collections.defaultdict(set), 0
    files = [f for f in glob.glob(os.path.join(arch, 'led-*.gz')) if os.path.getmtime(f) >= t0 - 120]
    for f in sorted(files, key=os.path.getmtime) + [live]:
        try:
            text = gzip.open(f, 'rt', errors='replace').read() if f.endswith('.gz') else open(f, errors='replace').read()
        except (OSError, EOFError):
            continue
        copies += 1
        for ln in text.split('\n'):
            m = LINE.match(ln)
            if m and int(m.group(1)) >= t0 - 120:
                led[int(m.group(1))].add(m.group(2))
    f = lambda x: time.strftime('%H:%M:%SZ', time.gmtime(x))
    print(f"{len(rows)} compared calls from {f(t0)} to {f(rows[-1]['t']) if rows else '-'}; {copies} ledger copies read (the last is the live ledger)")
    res, notfound, unexplained = collections.Counter(), [], []
    for r in rows:
        b, v = r.get('bash') or {}, r.get('v3') or {}
        if not r.get('same', True):
            res['ANSWER DIFFERENT'] += 1
            continue
        if b.get('rc') != 4:
            res['pick or other answer, the same on both sides (no reason line)'] += 1
            continue
        vr = v.get('reason') or ''
        kind = 'WAIT' if vr.startswith('WAIT') else (re.match(r'HOLD: ([A-Z-]+)', vr) or [None, '?'])[1]
        back = 95 if kind == 'TL-CAP' else 2
        hit = [r['t'] - e for e in range(r['t'] - back, r['t'] + 2) if any(x.startswith(vr) for x in led.get(e, ()))]
        if hit:
            res[f"{kind}: the engine's exact text is a line the bash picker wrote within {back} s"] += 1
        elif kind == 'WAIT':
            # no line of this call's own. Is it the log interval (a WAIT line naming this caller in the 60 s before)?
            me = (re.search(r'; you are (.*) \(class ', vr) or [None, None])[1]
            mark = '; you are %s (class ' % me
            recent = me and any(mark in x for e in range(r['t'] - 62, r['t'] + 2) for x in led.get(e, ()))
            if recent:
                res['WAIT: no line for this call; the bash picker had written this caller a WAIT line in the 60 s before (its log interval): nothing to compare'] += 1
            else:
                res['WAIT: no line for this call and none for this caller in the 60 s before: UNEXPLAINED'] += 1
                unexplained.append(r)
        else:
            res[f'{kind}: NOT FOUND'] += 1
            notfound.append(r)
    for k, n in sorted(res.items()):
        print(f'{n:6d}  {k}')
    for r in notfound[:20]:
        print(f"  NOT FOUND {f(r['t'])} hint '{(r.get('hint') or '')[:50]}' engine: {(r['v3'].get('reason') or '')[:150]}")
    for r in unexplained[:12]:
        print(f"  UNEXPLAINED {f(r['t'])} hint '{(r.get('hint') or '')[:50]}' bash logged: {((r.get('bash') or {}).get('reason') or '(none)')[:70]} | engine: {(r['v3'].get('reason') or '')[:130]}")
    return 1 if notfound or res['ANSWER DIFFERENT'] else 0


if __name__ == '__main__':
    sys.exit(main())
