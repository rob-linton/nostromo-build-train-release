#!/usr/bin/env python3
"""wc_unlisted_sample.py [n]: is the signer's ready list leaving out a commit the signer itself would call due?

The record of rr/wholecrate-due.py cannot show that: a commit the round judged and did not list is never asked (the
observer, 7 Dec). This asks the signer DIRECTLY about n (default 10) commits picked at random from "judged and not on
the list" in the live list, and writes one line each to ~/train-v3/wholecrate-unlisted-sample.jsonl. It uses its own
record files, never the live record. Cost: n direct questions (3 to 5 GitHub GraphQL points and 6 to 10 s each).

A DUE answer for an unlisted commit is not yet a fault: the commit may have become ready after the round read its logs.
So each DUE is kept as "pending" and judged on the next run against the list written by a LATER round:
  listed there                      -> "timing" (the next round listed it: the list was only a round behind)
  not listed, and still DUE direct  -> "FAULT" (the list leaves out a commit the signer calls due)
  not listed, no longer due         -> "passed" (something changed in between)
Prints a summary line. Exit 1 when any FAULT is on file, else 0. Read-only on the train.
"""
import json
import os
import random
import subprocess
import sys
import time

BASE = os.path.expanduser(os.environ.get('WC_SAMPLE_DIR', '~/train-v3'))
OUT = os.path.join(BASE, 'wholecrate-unlisted-sample.jsonl')
READY = os.environ.get('WHOLECRATE_READY', '/var/tmp/lane-nine/wholecrate-ready.json')
DUE = os.environ.get('WC_DUE', '/var/tmp/example-lane/rr/wholecrate-due.py')


def ask(pr, head):
    """one direct question (the list is bypassed), with this tool's own record files. -> (word, key, why, seconds)"""
    env = dict(os.environ, WHOLECRATE_READY='-', WHOLECRATE_CACHE='0',
               WHOLECRATE_RECORD=os.path.join(BASE, 'wholecrate-sample-record.jsonl'),
               WHOLECRATE_STATE=os.path.join(BASE, 'wholecrate-sample-state.json'),
               WHOLECRATE_CALLS=os.path.join(BASE, 'wholecrate-sample-calls.jsonl'))
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, '-B', DUE, str(pr), head], capture_output=True, text=True, timeout=150, env=env)
        line = (r.stdout.strip().splitlines() or [''])[-1]
    except subprocess.TimeoutExpired:
        return 'NO-LOOK', None, 'timed out after 150 s', time.time() - t0
    f = line.split(' ', 3)
    word = f[2] if len(f) > 2 else 'NO-LOOK'
    rest = f[3] if len(f) > 3 else ''
    key = rest.split(' ', 1)[0][4:] if rest.startswith('key=') else None
    why = rest.split(' why=', 1)[1] if ' why=' in rest else rest
    return word, (None if key in (None, '-') else key), why[:240], time.time() - t0


def judge_pending(prev, lst, asker):
    """prev: earlier sample lines; lst: the live list now. Pure but for asker(pr, head). -> new verdict lines."""
    done = {(l['pr'], l['head']) for l in prev if l.get('verdict')}
    out = []
    for l in prev:
        k = (l.get('pr'), l.get('head'))
        if l.get('a') != 'DUE' or l.get('verdict') or k in done or lst['t'] <= l.get('list_t', 0):
            continue                                   # not pending, already judged, or no later round yet
        done.add(k)
        kf = '%s %s' % k
        if kf in lst['ready']:
            v, why = 'timing', 'listed by a later round (%d s after the sampled list)' % (lst['t'] - l['list_t'])
        elif kf not in lst['judged']:
            v, why = 'passed', 'no longer judged at that head by the later round (the head moved or the change closed)'
        else:
            word, _, w, _ = asker(l['pr'], l['head'])
            v, why = ('FAULT', 'not listed by a later round and still DUE when asked directly: ' + w) if word == 'DUE' else ('passed', 'no longer due: ' + w)
        out.append({'t': int(time.time()), 'pr': l['pr'], 'head': l['head'], 'verdict': v, 'why': why[:240], 'sampled_at': l['t'], 'list_t': lst['t']})
    return out


def main(argv):
    n = int(argv[1]) if len(argv) > 1 else 10
    os.makedirs(BASE, exist_ok=True)          # before any question: the due script writes its own files here
    try:
        lst = json.load(open(READY))
        assert isinstance(lst['judged'], list) and isinstance(lst['ready'], dict) and time.time() - lst['t'] < 3600
    except Exception as e:      # noqa: BLE001
        print('UNLISTED-SAMPLE: the live list is missing, unreadable or over an hour old (%s): nothing asked' % e)
        return 2
    prev = []
    try:
        prev = [json.loads(x) for x in open(OUT) if x.strip().startswith('{')]
    except OSError:
        pass
    lines = judge_pending(prev, lst, ask)
    un = [x for x in lst['judged'] if x not in lst['ready']]
    random.shuffle(un)
    for kf in un[:n]:
        pr, head = kf.split(' ', 1)
        word, key, why, secs = ask(pr, head)
        lines.append({'t': int(time.time()), 'pr': pr, 'head': head, 'a': word, 'key': key, 'why': why, 's': round(secs, 1),
                      'list_t': lst['t'], 'list_t_collect': lst.get('t_collect'), 'in_early': '%s %s' % (pr, head) in (lst.get('early') or {})})
    with open(OUT, 'a') as fh:
        for l in lines:
            fh.write(json.dumps(l) + '\n')
    allv = prev + lines
    asked = [l for l in allv if l.get('a')]
    verd = {}
    for l in allv:
        if l.get('verdict'):
            verd[l['verdict']] = verd.get(l['verdict'], 0) + 1
    by = {}
    for l in asked:
        by[l['a']] = by.get(l['a'], 0) + 1
    pending = sum(1 for l in asked if l['a'] == 'DUE') - sum(verd.values())
    print('UNLISTED-SAMPLE: asked %d this run (%s); on file %d asked: %s; DUE answers judged against a later round: %s; still pending %d'
          % (len(lines) - sum(1 for l in lines if l.get('verdict')), ', '.join('%s %s' % (l['pr'], l['a']) for l in lines if l.get('a')),
             len(asked), by, verd or 'none', max(0, pending)))
    return 1 if verd.get('FAULT') else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
