"""poll-latency.py <from UTC> <to UTC>: read-only, from the engine's decision log. Between one row start and the next: was the
row with nobody ahead of it REFUSED (pace, cap, load), or did it simply not ask for a while and then start on its first ask?
The second is the queue's own rhythm: a waiting row asks about once a minute. Prints the share of the time between starts
that was 'nobody asked', and the start rate if the next rows had asked within 5 s plus one decision (what the next-rows
rule, rr/SCHED-V3-NEXT, does when on). An estimate: it assumes the pace rules would have answered those earlier asks as
they answered the real first ask."""
import calendar, collections, json, os, sys, time
ts = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))
t0, t1 = ts(sys.argv[1]), ts(sys.argv[2]); dec = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); start = max(0, fh.tell() - 300 * 1024 * 1024); fh.seek(start)
    if start: fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if t0 <= r.get('t', 0) < t1: dec.append(r)
st = lambda r: r.get('rc') == 0 and r.get('host') and (r.get('out') or '') not in ('', 'HOLD', 'HOLD-FASTPOLL', 'PAUSED')
starts = [r for r in dec if st(r)]
ms = sorted((r.get('ms') or 0) for r in dec); dms = ms[len(ms) // 2] / 1000.0 if ms else 4.0
waiting = [r.get('waiters_behind') or 0 for r in starts]
idle = refused = 0.0; n_first = n_ref = 0; new_total = 0.0
for a, b in zip(starts, starts[1:]):
    heads = [r for r in dec if a['t'] < r['t'] <= b['t'] and r.get('waiters_ahead') == 0]
    gap = b['t'] - a['t']
    if not heads: new_total += gap; continue
    first = heads[0]['t'] - a['t']                 # nobody with a clear path asked until then
    rest = gap - first                             # from that ask to the start: refusals (pace, cap) and re-asks
    idle += first; refused += rest
    if len(heads) == 1: n_first += 1
    else: n_ref += 1
    new_total += min(first, 5 + dms) + rest
span = (t1 - t0) / 60.0; tot = starts[-1]['t'] - starts[0]['t'] if len(starts) > 1 else 0
print('%s to %s: %d starts in %.0f min = %.1f a minute; rows waiting behind at each start: median %d' % (sys.argv[1][11:], sys.argv[2][11:], len(starts), span, len(starts) / span, sorted(waiting)[len(waiting) // 2] if waiting else 0))
print('  the row with a clear path started on its FIRST ask in %d gaps and was refused first in %d' % (n_first, n_ref))
print('  time between starts: %.0f%% was "no row with a clear path had asked yet", %.0f%% was refusals and re-asks (a decision takes %.1f s)' % (100 * idle / max(1, tot), 100 * refused / max(1, tot), dms))
print('  if the next rows had asked within 5 s and one decision: about %.1f starts a minute (an estimate; the pace rules then bind sooner)' % ((len(starts) - 1) / max(1e-9, new_total / 60.0)))
