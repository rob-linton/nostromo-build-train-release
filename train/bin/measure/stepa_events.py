"""Wake-up watch for step A (read-only except its own excursion record). Ends, printing one line, on the first of:
 EXCURSION   a host's 1-minute load over 96 on the engine's readings for 30 s or longer (recorded in
             ~/train-v3/charge-excursions.jsonl; the observer's pre-agreed step counts these per hour)
 TIMED-ROW   any single reading over 96 on a host where a non-clippy row at the cut commit is running
 CLASS5      the first class 5 start after this watch began (unless --no-class5)
 CUT-ROW     a non-clippy row at the cut commit starts, or a new one joins the queue
 FILE-GONE   rr/PICK-CHARGE-BY-KIND is no longer there
usage: stepa-events.py [--no-class5] [--known tag,tag]"""
import json, os, sys, time, sqlite3, re
RR = '/var/tmp/example-lane/rr'; ST = os.path.expanduser('~/train-v3'); CUT = 'd242226b'; BAR = 96.0
say = lambda *a: print(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), *a, flush=True)
z = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))


def runs_over(readings, bar=BAR):
    """Pure. readings: [(t, load1)] in time order for one host -> [(start, end)] of each run of consecutive readings over the bar."""
    out, a, b = [], None, None
    for t, v in readings:
        if v > bar:
            a = t if a is None else a
            b = t
        elif a is not None:
            out.append((a, b)); a = None
    if a is not None:
        out.append((a, b))
    return out


def cut_rows(c):
    return [(tag, host, state) for tag, host, state in c.execute("select tag, host, state from rows where tag like ? and state in ('running','queued')", ('%' + CUT + '%',)) if 'clippy' not in tag]


def main():
    known = set(); want5 = '--no-class5' not in sys.argv
    if '--known' in sys.argv: known.update(sys.argv[sys.argv.index('--known') + 1].split(','))
    fl = open(ST + '/sched-decisions.jsonl', errors='replace'); fl.seek(0, 2)
    hist = {}; open_run = {}; t_start = time.time(); end = t_start + 6 * 3600; last_db = 0; cut = []
    say('watching: excursions over %.0f for 30 s, a reading over %.0f beside a cut-commit test row, %sa cut-commit test row starting or joining; known already: %s' % (BAR, BAR, 'the first class 5 start, ' if want5 else '', sorted(known) or 'none'))
    while time.time() < end:
        now = time.time()
        if not os.path.exists(RR + '/PICK-CHARGE-BY-KIND'):
            say('FILE-GONE: rr/PICK-CHARGE-BY-KIND is not there:', ' '.join(sorted(x for x in os.listdir(RR) if x.startswith('PICK-CHARGE-BY-KIND.withdrawn-2026120')))[-90:]); return
        if now - last_db >= 5:
            last_db = now
            try:
                c = sqlite3.connect('file:' + ST + '/state.db?mode=ro', uri=True, timeout=10); cut = cut_rows(c); c.close()
            except sqlite3.Error:
                pass
            new = [x for x in cut if x[2] == 'running' and not any(k and k in x[0] for k in known)]
            if new:
                say('CUT-ROW: a non-clippy row at the cut commit is running:', new); return
            try:
                for ln in open(RR + '/slotpick-waiters.tsv', errors='replace'):
                    if CUT in ln and 'clippy' not in ln:
                        key = ' '.join(ln.split()[:5])[:120]
                        if not any(k and k in ln for k in known):
                            say('CUT-ROW: a non-clippy row at the cut commit has joined the queue:', key, '| class', (ln.split('\t') + ['?', '?'])[1]); return
            except OSError:
                pass
        while True:
            pos = fl.tell(); l = fl.readline()
            if not l: break
            if not l.endswith('\n'): fl.seek(pos); break
            try: r = json.loads(l)
            except ValueError: continue
            t = r.get('t', now)
            if want5 and r.get('rc') == 0 and r.get('class') == 5:
                say('CLASS5: a class 5 row started at %s on %s: %s' % (z(t), r.get('host'), (r.get('hint') or '')[:90])); return
            for h, v in (((r.get('place') or {}).get('hosts')) or {}).items():
                l1 = v.get('load1')
                if not isinstance(l1, (int, float)): continue
                if l1 > BAR:
                    beside = [x[0] for x in cut if x[1] == h and x[2] == 'running']
                    if beside:
                        say('TIMED-ROW: 1-minute load %.1f on %s at %s while a cut-commit test row runs there: %s' % (l1, h, z(t), beside)); return
                    open_run.setdefault(h, [t, t, l1]); open_run[h][1] = t; open_run[h][2] = max(open_run[h][2], l1)
                elif h in open_run:
                    a, b, mx = open_run.pop(h)
                    if b - a >= 30:
                        rec = {'host': h, 'from': a, 'to': b, 'secs': b - a, 'max': mx}
                        with open(ST + '/charge-excursions.jsonl', 'a') as fh: fh.write(json.dumps(rec) + '\n')
                        say('EXCURSION: %s over %.0f from %s to %s (%d s), highest %.1f' % (h, BAR, z(a), z(b), b - a, mx)); return
        time.sleep(2)
    say('ended after its hours')


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        ok = (runs_over([(0, 90), (5, 97), (10, 98), (40, 97), (45, 95), (50, 99), (55, 80)]) == [(5, 40), (50, 50)] and runs_over([]) == [] and runs_over([(0, 96.0)]) == [] and runs_over([(0, 97), (9, 99)]) == [(0, 9)])
        print('selftest', 'pass' if ok else 'FAIL'); sys.exit(0 if ok else 1)
    main()
