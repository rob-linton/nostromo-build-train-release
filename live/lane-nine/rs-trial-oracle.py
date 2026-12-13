#!/usr/bin/env python3
"""rs-trial-oracle.py [--json]: the RS-TRIAL oracle (L9 13 Dec; observer conditions via the Optimiser). Read-only.

For every evaluated line of /var/tmp/lane-nine/rs-trial.jsonl, look up each WOULD-CARRY step's re-run at the new head in the train
store (~/train-v3/state.db rows: ended rows at sha == new whose steps hold that label). A would-carry step whose newest re-run
there is not rc 0 is a FALSE CARRY. Also reports the re-run steps, steps not yet re-run, and the signer's round-time median
since the trial installed against the 53 s baseline (rounds 178-217). Per-step seconds are not in the store: each step is given
its row's secs divided by the row's step count (an estimate; the row tag is listed so the Optimiser can use the store directly).
"""
import json, os, re, sqlite3, sys, statistics

TRIAL = os.environ.get('RS_TRIAL_FILE', '/var/tmp/lane-nine/rs-trial.jsonl')
STORE = os.path.expanduser('~/train-v3/state.db')
TIMER = '/var/tmp/lane-nine/autosign-timer.log'
INSTALLED_ROUND_AFTER = 217   # last round before the 05:04:19Z install
BASELINE_MEDIAN = 53


def rerun(c, sha, label):
    best = None
    for tag, steps, secs, ended in c.execute("select tag, steps, secs, ended_at from rows where sha=? and state='ended' order by ended_at", (sha,)):
        try:
            st = [s for s in json.loads(steps or '[]') if isinstance(s, list) and len(s) > 1]
        except ValueError:
            continue
        mine = [s for s in st if s[1] == label]
        if mine:
            rc = 0 if all(s[0] == 0 for s in mine) else next(s[0] for s in mine if s[0] != 0)
            best = dict(tag=tag, rc=rc, est_secs=int((secs or 0) / max(len(st), 1)))
    return best


def rounds_since():
    out = []
    try:
        with open(TIMER, errors='replace') as f:
            for l in f:
                m = re.match(r'^== round (\d+) done in (\d+) s', l)
                if m: out.append((int(m.group(1)), int(m.group(2))))
    except FileNotFoundError:
        return []
    # round numbers restart with the timer: keep the tail after the last round <= the install boundary
    idx = max((i for i, (n, _) in enumerate(out) if n == INSTALLED_ROUND_AFTER), default=None)
    return [s for _, s in out[idx + 1:]] if idx is not None else []


def main():
    lines = []
    try:
        with open(TRIAL) as f:
            lines = [json.loads(l) for l in f if l.strip()]
    except FileNotFoundError:
        pass
    c = sqlite3.connect(f'file:{STORE}?mode=ro', uri=True)
    ev = [l for l in lines if l.get('evaluated')]
    errs = [l for l in lines if 'error' in l]
    wc = rr = false = pending = 0; saved = 0; rows = []
    for l in ev:
        for lab, dec, rule in l['steps']:
            if dec != 'carry':
                rr += 1; continue
            wc += 1
            o = rerun(c, l['new'], lab)
            if o is None: pending += 1
            elif o['rc'] != 0: false += 1
            else: saved += o['est_secs']
            rows.append(dict(pr=l['pr'], old=l['old'][:8], new=l['new'][:8], label=lab, rule=rule, rerun=o))
    rs = rounds_since()
    rep = dict(lines=len(lines), evaluated=len(ev), not_evaluated=len(lines) - len(ev) - len(errs), errors=len(errs),
               would_carry=wc, rerun_steps=rr, false_carries=false, not_yet_rerun=pending,
               est_hours_saved=round(saved / 3600, 2), rounds_since=len(rs),
               round_median=statistics.median(rs) if rs else None, baseline_median=BASELINE_MEDIAN)
    if '--json' in sys.argv:
        print(json.dumps(dict(report=rep, steps=rows), indent=1)); return
    print('RS-TRIAL ' + ' '.join(f'{k}={v}' for k, v in rep.items()))
    for r_ in rows:
        o = r_['rerun']
        print(f"  #{r_['pr']} {r_['old']}->{r_['new']} {r_['label']}: " + ('NOT YET RE-RUN' if o is None else f"rc={o['rc']} {o['tag']} ~{o['est_secs']}s") + ('  FALSE-CARRY' if o and o['rc'] != 0 else ''))


if __name__ == '__main__':
    main()
