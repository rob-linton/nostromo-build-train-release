"""dup-checks.py [days]: read-only, from the v3 store. The observer's question of 9 Dec: which checks does a change pay for
twice (at its head, and again in the union on the tree that lands), what share of row CPU do the per-head copies take, how
often is the per-head copy red, and how often is the union red on a check whose per-head copy was green.
CPU is the store's last cumulative CPU reading per row (row_cpu_last); rows without one are counted and left out of shares.
A step result of 143 or -15 (a deliberate stop) is NOT-RUN, never red."""
import sqlite3, os, sys, time, json, collections
days = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True, timeout=30)
now = time.time(); t0 = now - days * 86400
THREE = ('T:check-integration-targets-compile', 'T:check-consumer-workspaces-compile', 'T:check-consumer-workspaces-test')
STOP = (143, -15, 137, -9)
cpu = dict(c.execute("select tag, cpu_s from row_cpu_last"))
rows = []
for tag, kind, pr, sha8, st, en, state, rc, steps, secs in c.execute("select tag, kind, pr, sha8, started_at, ended_at, state, rc, steps, secs from rows where started_at > ?", (t0,)):
    try: sj = [s for s in (json.loads(steps) if steps else []) if isinstance(s, list) and len(s) == 2]
    except ValueError: sj = []
    rows.append(dict(tag=tag, kind=kind, pr=pr, sha8=sha8, st=st, en=en, state=state, rc=rc, steps=sj, wall=(en or now) - st, cpu=cpu.get(tag)))
have = [r for r in rows if r['cpu'] is not None]
tot_cpu = sum(r['cpu'] for r in have); tot_wall = sum(r['wall'] for r in rows)
print('window: last %.0f days; %d rows started, %d with a CPU reading (%.0f%% of row wall time)' % (days, len(rows), len(have), 100 * sum(r['wall'] for r in have) / tot_wall))
print('all row CPU with a reading: %.0f core-hours; by kind: %s' % (tot_cpu / 3600, ', '.join('%s %.0f' % (k, v / 3600) for k, v in sorted(collections.Counter({k: sum(r['cpu'] for r in have if r['kind'] == k) for k in set(r['kind'] for r in have)}).items(), key=lambda x: -x[1]))))
def names(r): return [s[1] for s in r['steps']]
head = [r for r in rows if r['kind'] in ('lane', 'cover', 'other', 'gated') and any(n in THREE for n in names(r))]
pure = [r for r in head if all(n in THREE for n in names(r))]
print('\nPER-HEAD rows that ran one of the three checks: %d; of them %d ran ONLY those checks (so their CPU is all the check\'s), %d ran other steps too' % (len(head), len(pure), len(head) - len(pure)))
for chk in THREE:
    v = [r for r in pure if names(r) == [chk]]; vc = [r for r in v if r['cpu'] is not None]
    print('  %-38s rows %4d | CPU %6.0f core-hours = %4.1f%% of all row CPU | median %4.0f core-min, wall median %4.0f s' % (chk[2:], len(v), sum(r['cpu'] for r in vc) / 3600, 100 * sum(r['cpu'] for r in vc) / tot_cpu, sorted(r['cpu'] for r in vc)[len(vc) // 2] / 60 if vc else 0, sorted(r['wall'] for r in v)[len(v) // 2] if v else 0))
pc = sum(r['cpu'] for r in pure if r['cpu'] is not None); hc = sum(r['cpu'] for r in head if r['cpu'] is not None)
print('  the three, per-head, rows that ran only them: %.0f core-hours = %.1f%% of all row CPU (%.1f%% of row wall time); with the mixed rows: %.0f core-hours = %.1f%%' % (pc / 3600, 100 * pc / tot_cpu, 100 * sum(r['wall'] for r in pure) / tot_wall, hc / 3600, 100 * hc / tot_cpu))
un = [r for r in rows if r['kind'] == 'union']; un3 = [r for r in un if any(n in THREE for n in names(r))]
uc = sum(r['cpu'] for r in un3 if r['cpu'] is not None)
print('UNION rows: %d; %d ran the three; those rows: %.0f core-hours = %.1f%% of all row CPU (they run other union steps too)' % (len(un), len(un3), uc / 3600, 100 * uc / tot_cpu))
# results per (pr, head, check) at the head
res = collections.defaultdict(list)
for r in head:
    for rc, n in r['steps']:
        if n in THREE: res[(r['pr'], r['sha8'], n)].append((r['st'], rc, r['tag']))
red_keys = {k: v for k, v in res.items() if any(rc != 0 and rc not in STOP for _, rc, _ in v)}
print('\nPER-HEAD RED: (change, head, check) triples run: %d; with a red result: %d (%.1f%%)' % (len(res), len(red_keys), 100.0 * len(red_keys) / max(1, len(res))))
same_green = [k for k, v in red_keys.items() if any(rc == 0 for _, rc, _ in v)]
print('  of the red ones: %d ALSO have a green at the SAME head (a re-run passed: the red was not the change), %d never green at that head' % (len(same_green), len(red_keys) - len(same_green)))
by = collections.Counter(k[2][2:] for k in red_keys); print('  red by check:', dict(by))
prs_red = sorted(set(k[0] for k in red_keys if k not in same_green and k[0]))
print('  changes with a per-head red never green at that head: %d: %s' % (len(prs_red), ' '.join('#%s' % p for p in prs_red[:30])))
for k in sorted(red_keys, key=lambda k: min(t for t, _, _ in red_keys[k]))[-12:]:
    v = sorted(red_keys[k]); print('     #%s %s %-34s %s' % (k[0], k[1], k[2][2:], ' '.join('%s rc=%s' % (time.strftime('%d %H:%MZ', time.gmtime(t)), rc) for t, rc, _ in v)))
# union red on one of the three
print('\nUNION RED on one of the three:')
ured = []
for r in un3:
    for rc, n in r['steps']:
        if n in THREE and rc != 0 and rc not in STOP: ured.append((r, n, rc))
print('  union rows with a red result on one of the three: %d of %d' % (len(set(x[0]['tag'] for x in ured)), len(un3)))
after_green = 0
for r, n, rc in sorted(ured, key=lambda x: x[0]['st']):
    prior = [(t, prc, tag) for (pr, sha, chk), v in res.items() if pr == r['pr'] and chk == n for t, prc, tag in v if t < r['st']]
    g = [p for p in prior if p[1] == 0]; after_green += 1 if g else 0
    print('    %s #%s %-34s rc=%s at %s | per-head runs of it for that change before: %d, green %d%s' % (r['tag'][:30], r['pr'], n[2:], rc, time.strftime('%d %H:%MZ', time.gmtime(r['st'])), len(prior), len(g), '  <- UNION RED AFTER A PER-HEAD GREEN' if g else ''))
print('  union red on one of the three AFTER a per-head green of the same check for the lead change: %d' % after_green)
# the same check green more than once at the same head
print('\nSAME CHECK GREEN MORE THAN ONCE AT THE SAME HEAD (all per-head checks, rows with one step only, kinds lane/cover/gated/other):')
g = collections.defaultdict(list)
for r in rows:
    if r['kind'] in ('lane', 'cover', 'gated', 'other') and len(r['steps']) == 1 and r['steps'][0][0] == 0 and r['pr'] and r['sha8']: g[(r['pr'], r['sha8'], r['steps'][0][1])].append(r)
rep = collections.Counter(); repc = collections.Counter(); kinds = collections.Counter()
for k, v in g.items():
    if len(v) < 2: continue
    v.sort(key=lambda r: r['st']); rep[k[2]] += len(v) - 1; repc[k[2]] += sum(r['cpu'] or 0 for r in v[1:]); kinds[' then '.join(sorted(set(r['kind'] for r in v)))] += 1
print('  repeat green runs: %d, costing %.0f core-hours = %.1f%% of all row CPU; kinds involved: %s' % (sum(rep.values()), sum(repc.values()) / 3600, 100 * sum(repc.values()) / tot_cpu, dict(kinds)))
for n, x in sorted(repc.items(), key=lambda x: -x[1])[:10]: print('    %-44s repeats %4d | %5.0f core-hours' % (n[2:46], rep[n], x / 3600))
# union steps and what they are
print('\nUNION steps over the window (count), for the "other checks run twice" question:')
us = collections.Counter(n for r in un for n in names(r)); hs = collections.Counter(n for r in rows if r['kind'] != 'union' for n in names(r))
for n, x in us.most_common(25): print('    %-56s union %4d | same name per-head %4d' % (n[2:58], x, hs.get(n, 0)))
