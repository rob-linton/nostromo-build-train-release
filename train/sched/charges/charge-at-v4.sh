#!/bin/bash
# charge-at-v4.sh <HH:MM:SS UTC> '<who gave the minute>': put rr/PICK-CHARGE-BY-KIND in from CHARGE_SRC (8 Dec: the measured-cores file). Was: byte for byte the file the picker set
# aside at 03:19:34Z on 7 Dec (sha256 f7d9f1884ccc..., 2,076 bytes), at the XO's minute, as its own measured step.
# Checks 30 s before; any failed check: nothing is written. Prints the 30-minute "before" tables, writes the file (copy to a
# temp name in rr, then a no-overwrite rename), one CHANGES line, then read-backs at 1, 5, 15 and 30 minutes and the tables.
# Undo: rm rr/PICK-CHARGE-BY-KIND (the flat charge of 10 a start applies again). The withdraw figures are the tripwire's
# (charge-tripwire-v4.py, the run-based bar of 8 Dec); this script refuses to write unless that watch's heartbeat is fresh.
# v4 (8 Dec): the engine is 6081b9107176; the source is the repo's copy of the file that was in on 7 Dec; read-backs at 1, 5,
# 15, 30 and 60 minutes with starts an hour against the hour before, each host's share of readings under 48, and the runs over 96.
set -u; AT=${1:?HH:MM:SS}; WHO=${2:?who}; BT=/home/reviewer/src/build-train; RR=/var/tmp/example-lane/rr
F=$RR/PICK-CHARGE-BY-KIND; SRC=${CHARGE_SRC:-$BT/train/sched/charges/PICK-CHARGE-BY-KIND.v3a-20261207}; E=$HOME/train-v3/evidence-charge-v4; WANT=${CHARGE_WANT:-60db9fe3b546}; WSIZE=${CHARGE_SIZE:-1890}; ENG=6081b9107176; mkdir -p $E; LMAX=${CHARGE_LOAD_MAX:-80}
tgt=$(date -u -d "today $AT" +%s) || exit 2; now=$(date -u +%s); { [ $((tgt - now)) -gt 5400 ] || [ $((now - tgt)) -gt 120 ]; } && { echo "REFUSE: $AT is more than 90 minutes ahead or 2 minutes past"; exit 2; }
while [ "$(date -u +%s)" -lt $((tgt - 30)) ]; do sleep 1; done
echo "== $(date -u +%FT%TZ) checks before the minute ($AT, $WHO)"
[ "$(sha256sum $SRC | cut -c1-12)" = $WANT ] && [ "$(stat -c %s $SRC)" = "$WSIZE" ] || { echo "ABORT: the source file is not $WANT / $WSIZE bytes"; exit 1; }
[ ! -e $F ] || { echo "ABORT: rr/PICK-CHARGE-BY-KIND already exists"; exit 1; }
[ "$(sha256sum ~/train-v3/sched/pick.py | cut -c1-12)" = $ENG ] || { echo "ABORT: the pinned engine is not $ENG"; exit 1; }
[ "$(cut -c1-12 $RR/SCHED-V3-ON 2>/dev/null)" = $ENG ] || { echo "ABORT: rr/SCHED-V3-ON does not name $ENG (the engine is not deciding)"; exit 1; }
[ ! -e $RR/sched-v3-fallback.log ] || { echo "ABORT: a fallback log exists"; exit 1; }
ls $RR | /usr/bin/grep -q '^SCHED-V3-ON\.tripped' && { echo "ABORT: a tripped flag exists"; exit 1; }
[ "$(systemctl --user is-active train-sched-guard)" = active ] || { echo "ABORT: the guard is not active"; exit 1; }
[ "$(systemctl --user is-active train-watchdog)" = active ] || { echo "ABORT: the watchdog is not active"; exit 1; }
beat=$(cut -d' ' -f1 ~/train-v3/charge-tripwire.beat 2>/dev/null); [ -n "$beat" ] && [ $(( $(date +%s) - beat )) -le 15 ] || { echo "ABORT: the withdraw tripwire's heartbeat is missing or over 15 s old"; exit 1; }
chg=; for f in $RR/PICK-GAP $RR/PICK-LOAD-WEIGHT $RR/LOAD-HOLD $RR/TL-CAP $RR/SLOT-EXCLUSIVE $RR/PICKER-ORDERED $RR/SCHED-V3-ON $RR/SCHED-V3-HEAD $RR/SCHED-V3-READ $RR/SCHED-V3-PLACE $RR/SCHED-V3-FLOOR $RR/WHOLECRATE-WHEN-READY $RR/WHOLECRATE-GATEROW $RR/slotpick.sh $RR/queue-X-gaterow.sh $RR/autocover.sh $RR/tlhold-int.sh /tmp/lane_six/lp.sh /tmp/lane_six/tlplace/tlplace.sh; do
  [ -e "$f" ] || continue; if [ "$(stat -c %Y "$f")" -gt $((tgt - 900)) ]; then chg="$chg ${f##*/}($(date -u -d @$(stat -c %Y "$f") +%TZ))"; fi; done
[ -z "$chg" ] || { echo "ABORT: changed in the last 15 minutes:$chg : this step must be 15 minutes clear of any other decision-changing step"; exit 1; }
note=; for f in $RR/class-release.txt $RR/class-members.txt $RR/class-onething.txt $RR/PRIO-PRS.txt; do [ -e "$f" ] || continue; if [ "$(stat -c %Y "$f")" -gt $((tgt - 900)) ]; then note="$note ${f##*/}($(date -u -d @$(stat -c %Y "$f") +%TZ))"; fi; done
[ -z "$note" ] || echo "NOTE (not a refusal): class or priority files written in the last 15 minutes:$note : read the diff and say so with the figures"
l5=$(python3 - <<'PY'
import json, os, time
last = {}
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - 200000))
    for l in fh.read().decode('utf-8', 'replace').split('\n')[1:]:
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('t', 0) >= time.time() - 60:
            for h, v in (r.get('loads') or {}).items(): last[h] = v
print(' '.join('%s=%s' % kv for kv in sorted(last.items())), 'MAX=%s' % (max(last.values()) if len(last) == 2 else 'unread'))
PY
)
echo "5-minute loads in the engine's last minute of decisions: $l5"
mx=${l5##*MAX=}; [ "$mx" != unread ] && awk -v m="$mx" -v x="$LMAX" 'BEGIN{exit !(m < x)}' || { echo "ABORT: a host's 5-minute load is $LMAX or more, or was not read (within 10 of the withdraw figure): $l5"; exit 1; }
while [ "$(date -u +%s)" -lt "$tgt" ]; do sleep 0.2; done
tmp=$RR/.PICK-CHARGE-BY-KIND.tmp-$$; cp -p $SRC $tmp && touch $tmp && [ "$(sha256sum $tmp | cut -c1-12)" = $WANT ] || { echo "ABORT: the temp copy is not $WANT"; rm -f $tmp; exit 1; }
[ ! -e $F ] && mv -n $tmp $F; [ ! -e $tmp ] || { echo "ABORT: the rename did not happen (the file appeared meanwhile?)"; rm -f $tmp; exit 1; }
T=$(date -u +%FT%TZ); t0=$(date +%s)
echo "$T v3 (session -54) PICK-CHARGE-BY-KIND IN ($WHO; observer YES 13:31 AEDT 8 Dec, the same file as 7 Dec re-read by it; run-based bar, watch charge-tripwire-v4.py): rr/PICK-CHARGE-BY-KIND written from ${SRC##*/} (sha256 $(sha256sum $F | cut -c1-12), $(stat -c %s $F) bytes, no revert-over line). A start reserves its kind's points for 300 s instead of the flat 10: charges from measured cores (light gate rows, test lanes and seven light covers 4; unions 6; lane g3x 7; whole-crate, full-suite, gated, clippy and compile lanes, the integration-targets compile cover and every unlisted kind 10). Load hold 90, the full-suite cap of 5 and the start gap are unchanged. Taken out by this session's watch if a host's 5-minute load reaches 80, or its 1-minute load is over 96 on two samples in a row, or a class 1 row ends red. Undo: rm rr/PICK-CHARGE-BY-KIND." >> $RR/CHANGES.md
echo "== CHARGE BY KIND BACK $T: sha256 $(sha256sum $F | cut -c1-16) $(stat -c %s $F) bytes; mtime $(date -u -d @$(stat -c %Y $F) +%FT%TZ)"; tail -n 1 $RR/CHANGES.md | cut -c1-200
echo "== BEFORE: the 30 minutes to the minute"; { python3 -B $BT/train/bin/measure/yield_trial.py $((tgt - 1800)) $((tgt - 900)) $((tgt - 900)) $tgt | cut -c1-200; python3 -B $BT/train/bin/measure/charge_whatif.py $((tgt - 1800)) $tgt; } 2>&1 | tee $E/charge-trial-before.txt
view() { python3 - "$t0" <<'PY'
import json, os, sys, time, collections, re
t0 = int(sys.argv[1]); rows = []
for l in open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), errors='replace'):
    try: r = json.loads(l)
    except ValueError: continue
    if r.get('t', 0) >= t0: rows.append(r)
f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
if not rows: print('  NO decision since the minute'); sys.exit(0)
rc = collections.Counter(r.get('rc') for r in rows); mins = max(0.1, (rows[-1]['t'] - t0) / 60.0); picks = [r for r in rows if r.get('rc') == 0]
print('  %d decisions to %s (%.0f a minute); exit codes %s; starts %d (%.2f a minute) by host %s' % (len(rows), f(rows[-1]['t']), len(rows) / mins, dict(rc), len(picks), len(picks) / mins, dict(collections.Counter(r.get('host') for r in picks))))
chg = collections.Counter()
for l in open('/var/tmp/example-lane/rr/slotpick-recent.txt', errors='replace'):
    p = l.split()
    if len(p) >= 5 and p[0] == '#' and p[2] == 'CHARGE' and p[1].isdigit() and int(p[1]) >= t0: chg[p[4]] += 1
print('  CHARGE lines in the ledger since the minute, by points: %s' % (dict(chg) or 'NONE YET'))
by = 'by kind'; n_kind = sum(1 for r in rows if by in (r.get('reason') or '') or by in (r.get('pace') or ''))
print('  refusals whose text says "charged ... by kind": %d; flat-charge texts ("pick(s) x 10"): %d' % (n_kind, sum(1 for r in rows if 'pick(s) x 10' in (r.get('pace') or ''))))
l5 = collections.defaultdict(list); ps = collections.defaultdict(list); res = collections.defaultdict(list)
for r in rows:
    for h, v in (r.get('loads') or {}).items(): l5[h].append(v)
    for h, v in (r.get('charged') or {}).items(): res[h].append(v)
    for h, x in (r.get('psi') or {}).items():
        if x and len(x) > 1 and x[1] is not None: ps[h].append(x[1])
print('  starts an hour since the minute: %.0f' % (len(picks) * 60.0 / mins))
for h in sorted(l5):
    a = sorted(l5[h]); p = sorted(ps[h]) or [0]; q = sorted(res[h]) or [0]
    print('  %s: share of readings with the 5-minute load under 48: %.0f%%' % (h, 100.0 * sum(1 for x in a if x < 48) / len(a)))
    print('  %s: 5-minute load median %.1f, highest %.1f (the watch: at or over 85 for 3 minutes running); CPU pressure 60 s median %.1f%%, highest %.1f%%; points reserved median %.0f, highest %.0f' % (h, a[len(a)//2], a[-1], p[len(p)//2], p[-1], q[len(q)//2], q[-1]))
other = [(f(r['t']), r.get('rc'), (r.get('reason') or '')[:90]) for r in rows if r.get('rc') not in (0, 4)]
if other: print('  OTHER EXIT CODES:', other[:5])
PY
}
state() { echo "  rr: $(ls $RR | /usr/bin/grep -E '^SCHED-V3|fallback|^PICK-CHARGE-BY-KIND' | tr '\n' ' ')"; echo "  guard: $(systemctl --user is-active train-sched-guard); tripwire: $(cat ~/train-v3/charge-tripwire.beat 2>/dev/null) (now $(date +%s)); $(sed -n 6p ~/train-v3/STATUS.md)"; tail -n 2 ~/train-v3/load-spikes.log | cut -c1-200 | sed 's/^/  /'; }
runs() { echo "  runs over 96 since the minute (the watch's file):"; python3 - "$t0" <<'PY'
import json, os, sys, calendar, time
t0 = int(sys.argv[1]); n = 0
try:
    for l in open(os.path.expanduser('~/train-v3/charge-runs.jsonl')):
        try: r = json.loads(l)
        except ValueError: continue
        if calendar.timegm(time.strptime(r['end'], '%Y-%m-%dT%H:%M:%SZ')) >= t0:
            n += 1; print('    %s %s to %s: %d s, peak %.1f | %s' % (r['host'], r['start'][11:], r['end'][11:], r['seconds'], r['peak'], (r.get('sampler') or '')[-110:]))
except OSError: pass
print('    none' if not n else '    %d run(s)' % n)
PY
}
before() { python3 - "$tgt" <<'PY'
import json, os, sys, collections
tgt = int(sys.argv[1]); n = 0; l5 = collections.defaultdict(list)
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - (64 << 20))); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if tgt - 3600 <= r.get('t', 0) < tgt:
            n += r.get('rc') == 0
            for h, v in (r.get('loads') or {}).items(): l5[h].append(v)
print('  the hour before the minute: %d starts an hour; share of readings under 48: %s' % (n, ', '.join('%s %.0f%%' % (h, 100.0 * sum(1 for x in a if x < 48) / len(a)) for h, a in sorted(l5.items()))))
PY
}
sleep 60; echo "== $(date -u +%FT%TZ) one minute on"; view; state
sleep 240; echo "== $(date -u +%FT%TZ) five minutes on"; view; state
sleep 600; echo "== $(date -u +%FT%TZ) fifteen minutes on"; view; before; runs; state
sleep 900; echo "== $(date -u +%FT%TZ) thirty minutes on"; view; before; runs; state
{ python3 -B $BT/train/bin/measure/charge_whatif.py $t0 $((t0 + 1800)); } 2>&1 | tee $E/charge-trial-30min.txt
sleep 1800; echo "== $(date -u +%FT%TZ) sixty minutes on"; view; before; runs; state
