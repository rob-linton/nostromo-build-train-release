#!/usr/bin/env python3
"""wc_main_sample.py [max]: can a MAIN-based commit that is close to ready be looked at by a direct question right now?

Asked for by the observer through the XO (7 Dec): the signer's direct question refuses to run two helper scripts that
write, so before lane 9's "hr3" every main-based commit that needed them answered could-not-look; with hr3 the round's
results are reused, but only while main's tip is the one the round graded against. This counts it: it asks the signer
DIRECTLY (the list bypassed, its own record files) about every main-based commit in the live list's "early" table (arm
green, nothing red: the commits a confirm would soon be asked about), up to [max] (default 12), and writes one line each
to ~/train-v3/wholecrate-main-sample.jsonl: the answer, whether the helpers were reused, whether a writer was needed,
the list's time, and main's tip at the question against the tip the list's round saw (from the reuse note when present).
Prints one summary line. Read-only on the train; about 2 to 5 GitHub GraphQL points a question.
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

BASE = os.path.expanduser(os.environ.get('WC_SAMPLE_DIR', '~/train-v3'))
OUT = os.path.join(BASE, 'wholecrate-main-sample.jsonl')
READY = os.environ.get('WHOLECRATE_READY', '/var/tmp/lane-nine/wholecrate-ready.json')
DUE = os.environ.get('WC_DUE', '/var/tmp/example-lane/rr/wholecrate-due.py')
CLONE = os.environ.get('WC_MAIN_CLONE', '/home/reviewer/src/sample_project6')


def classify(line):
    """one line of rr/wholecrate-due.py -> (word, reused, writer_needed, base tip named in the reuse note or None). Pure."""
    f = line.split(' ', 3)
    word = f[2] if len(f) > 2 else 'NO-LOOK'
    m = re.search(r'reused from the round \(same head, base tip unchanged\).*?base tip ([0-9a-f]{7,40})', line)
    return word, 'reused from the round' in line, 'a writer was needed' in line, (m.group(1) if m else None)


def main(argv):
    mx = int(argv[1]) if len(argv) > 1 else 12
    os.makedirs(BASE, exist_ok=True)
    try:
        lst = json.load(open(READY))
        early = lst.get('early') or {}
        assert isinstance(early, dict) and time.time() - lst['t'] < 3600
    except Exception as e:   # noqa: BLE001
        print('MAIN-SAMPLE: the live list is missing, unreadable, over an hour old or has no early table (%s): nothing asked' % e)
        return 2
    c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser(os.environ.get('TRAIN_STATE_DB', '~/train-v3/state.db')), uri=True)
    base = {str(pr): b for pr, b in c.execute("select pr, base from changes")}
    todo = sorted(k for k in early if base.get(k.split()[0]) == 'main')[:mx]
    tip = subprocess.run(['git', '-C', CLONE, 'ls-remote', 'origin', 'refs/heads/main'], capture_output=True, text=True, timeout=60).stdout.split('\t')[0][:8] or None
    env = dict(os.environ, WHOLECRATE_READY='-', WHOLECRATE_CACHE='0', WHOLECRATE_RECORD=os.path.join(BASE, 'wholecrate-sample-record.jsonl'),
               WHOLECRATE_STATE=os.path.join(BASE, 'wholecrate-sample-state.json'), WHOLECRATE_CALLS=os.path.join(BASE, 'wholecrate-sample-calls.jsonl'))
    tally = {'DUE': 0, 'NOT-DUE': 0, 'NO-LOOK': 0}
    reused = writer = 0
    with open(OUT, 'a') as fh:
        for kf in todo:
            pr, head = kf.split(' ', 1)
            t0 = time.time()
            try:
                line = (subprocess.run([sys.executable, '-B', DUE, pr, head], capture_output=True, text=True, timeout=150, env=env).stdout.strip().splitlines() or [''])[-1]
            except subprocess.TimeoutExpired:
                line = '%s %s NO-LOOK key=- class=- why=timed out' % (pr, head)
            word, ru, wn, rtip = classify(line)
            tally[word] = tally.get(word, 0) + 1
            reused += ru
            writer += wn
            fh.write(json.dumps({'t': int(t0), 'pr': pr, 'head': head, 'a': word, 'reused': ru, 'writer_needed': wn, 'list_t': lst['t'],
                                 'list_signer': lst.get('signer'), 'main_tip': tip, 'round_base_tip': rtip, 's': round(time.time() - t0, 1),
                                 'why': line.split(' why=', 1)[1][:200] if ' why=' in line else ''}) + '\n')
    print('MAIN-SAMPLE: %d main-based commit(s) in the early table of the list written %s by %s; asked %d directly with main at %s: %s; helpers reused from the round in %d; could not look because a writer was needed in %d'
          % (sum(1 for k in early if base.get(k.split()[0]) == 'main'), time.strftime('%H:%M:%SZ', time.gmtime(lst['t'])), lst.get('signer'), len(todo), tip, tally, reused, writer))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
