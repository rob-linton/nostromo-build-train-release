#!/bin/bash
# sched-api4h.sh (installs as /var/tmp/example-lane/rr/lintcut/sched-api4h.sh). Optimiser draft for L6, 13 Dec 2026.
# CAPTAIN, /blockers 13 Dec 04:49Z: "Every 4 hours": the API suite runs on main 6 times a day. The twice-daily whole run
# (sched-wholesuite-v2.sh, 00:00 and 12:00 UTC) already covers two of them; this script is the other four (04, 08, 16, 20 UTC,
# l6-sched-api4h.timer). Reason given to him: four breaks reached main on 12 Dec and were found up to 12 hours later or by chance.
#
# What it does: ONE row at main's tip, the same row as sched-wholesuite-v2.sh's crapisched line (queue-X-cut33pp.sh: api-full,
# sampleci-nx, sampleci-inference-serial, sampleci-doc), under its own tag crapi4h so the twice-daily grade never mixes them. Nothing else:
# no lint, no gates, no variants, no integration rows.
# It launches nothing when (first match): main's tip already has an API row that ENDED with T:api-full rc 0 (any crapi* tag:
# crapisched, crapir<NN>, crapi4h); an API row at that tip is still queued or running; the build host's free disk is under
# API4H_MIN_FREE_GB (1500): the API suite writes about 450 GB until the test fold lands. Each skip is one log line.
# After the row ends it writes one result line to state/api4h-runs.log and, when a step is red or the row never ended, one
# OWNER line to state/owners.log (the file the twice-daily grade writes), owner XO, so a red has a name within one tick.
#
# Env: L6_SCHED_GO (required, the Captain's YES string); API4H_DRY=1 prints the decision and the tag and launches nothing, picks
# no slot and writes no file; API4H_DB (state.db, read-only); API4H_MIN_FREE_GB; API4H_PICK_TRIES (120 x 30 s = 1 h);
# API4H_GRADE_WAIT_S (10800). Exit: 0 launched or skipped, 2 could not read main's tip, 3 no GO, 4 no slot in the wait.
set -u; [ -n "${L6_SCHED_GO:-}" ] || { echo "API4H-NOGO: needs the Captain's YES string in L6_SCHED_GO"; exit 3; }
C=${API4H_GIT:-/home/reviewer/src/sample_project6}; RR=${API4H_RR:-/var/tmp/example-lane/rr}; ST=$RR/lintcut/state; DRY=${API4H_DRY:-0}
DB=${API4H_DB:-$HOME/train-v3/state.db}; MINF=${API4H_MIN_FREE_GB:-1500}; TAG=crapi4h
cd "$RR" || { echo "API4H-ERROR no $RR"; exit 2; }
S=${API4H_SHA:-$(git -C "$C" ls-remote origin refs/heads/main | cut -f1)}; [[ "$S" =~ ^[0-9a-f]{40}$ ]] || { echo "API4H-ERROR no main tip"; exit 2; }
if [ "$DRY" != 1 ]; then git -C "$C" cat-file -e "$S^{commit}" 2>/dev/null || timeout 120 git -C "$C" fetch -q origin "$S"; git -C "$C" cat-file -e "$S^{commit}" || { echo "API4H-ERROR $S not a commit"; exit 2; }; fi
# decide: prints "RUN <note>" or "SKIP <reason>". An unreadable store runs (the row's own guards still apply); it never skips silently.
api4h_decide() { python3 -I - "$DB" "$1" "$MINF" <<'PY'
import json, sqlite3, sys
db, sha, minf = sys.argv[1], sys.argv[2], float(sys.argv[3])
try:
    c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
    rows = c.execute("select tag, state, steps from rows where sha = ? and tag like 'crapi%'", (sha,)).fetchall()
    for tag, state, steps in rows:
        if state in ('queued', 'waiting', 'running'): print(f'SKIP running {tag}'); sys.exit(0)
    for tag, state, steps in rows:
        try: st = json.loads(steps or '[]')
        except ValueError: st = []
        # L6 13 Dec (XO YES, serial tail; install-first, observer reviews after; L6 decision Q1): green = T:api-full rc 0 AND every
        # T:api-full-serial-tail step of that row rc 0 (queue-X-cut33pp.sh adds it when rr/serial-tail-tests.txt lists tests). A row
        # with no tail step is judged as before. In plain English: a red serial tail means the sha is not green, so the next fire runs.
        sv = [s for s in st if isinstance(s, list) and len(s) > 1]
        if state == 'ended' and any(s[1] == 'T:api-full' and s[0] == 0 for s in sv) and all(s[0] == 0 for s in sv if s[1] == 'T:api-full-serial-tail'): print(f'SKIP green {tag}'); sys.exit(0)
    free = None
    for (d,) in c.execute("select data from events where kind = 'host.sample' order by t desc limit 5"):
        try: free = json.loads(d).get('disk_free_gb')
        except ValueError: continue
        if isinstance(free, (int, float)): break
    if isinstance(free, (int, float)) and free < minf: print(f'SKIP disk {free:.0f} GB free is under {minf:.0f}'); sys.exit(0)
    red = [t for t, s, _ in rows if s == 'ended']
    print('RUN ' + (f'disk {free:.0f} GB free' if isinstance(free, (int, float)) else 'disk unknown') + (f'; earlier API row at this tip not green: {",".join(red)}' if red else ''))
except Exception as e:
    print(f'RUN store unreadable ({type(e).__name__})')
PY
}
d=$(api4h_decide "$S"); now=$(date -u +%FT%TZ)
case "$d" in
  SKIP*) echo "$now API4H-SKIP main ${S:0:8} ${d#SKIP }"; exit 0;;
  RUN*)  echo "$now API4H-RUN main ${S:0:8} ${d#RUN } (Captain YES $L6_SCHED_GO)";;
  *)     echo "$now API4H-RUN main ${S:0:8} decision unreadable: running";;
esac
[ "$DRY" = 1 ] && { echo "API4H-DRY would pick a tests-lane slot (slotpick.sh, hint \"$TAG-${S:0:8} $S\") and launch: L6_PPTAG=$TAG L6_SLOT=<slot> bash queue-X-cut33pp.sh $S -> row $TAG-${S:0:8}-<slot>; then wait for its end and write state/api4h-runs.log (+ state/owners.log when red). Nothing launched."; exit 0; }
# Optimiser spec 13 Dec 2026 (observer YES), staged by L6: SCHEDULED API SUITES ONE AT A TIME. Before the slot pick the row asks
# rr/lintcut/api-one.sh, which blocks while another api-full row runs on worker_b or a higher scheduled suite waits (crapi4h >
# crapisched > crapischedi > cra5int) and lets it go after 45 min anyway. crapi4h heads that queue.
# A pick that fails releases the admission. In plain English: the 4-hourly main suite never piles onto another API run.
API1=${API_ONE_SH:-$RR/lintcut/api-one.sh}; bash "$API1" "$TAG" "$S" || echo "$(date -u +%FT%TZ) API-ONE-ERROR $TAG ${S:0:8}: helper failed; launching anyway"
# the slot pick and the launch: the same call as sched-wholesuite-v2.sh's pickrun for crapisched, without the twin-slot files
s=; for i in $(seq 1 "${API4H_PICK_TRIES:-120}"); do
  s=$(SLOTPICK_KIND=tests-lane SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="$TAG-${S:0:8} $S" bash slotpick.sh </dev/null 2>/dev/null)
  [ -n "$s" ] && [ "$s" != HOLD ] && break; s=; sleep 30; done
[ -n "$s" ] || { echo "$(date -u +%FT%TZ) API4H-NO-PICK main ${S:0:8}: no tests-lane slot in the wait; nothing launched"; echo "$(date -u +%FT%TZ) OWNER L6 main ${S:0:8}: $TAG NOT-RUN (no slot picked; 4-hourly API run, Captain 13 Dec)" >> "$ST/owners.log"; bash "$API1" --release "$TAG" "$S" >/dev/null 2>&1; exit 4; }
echo "$(date -u +%TZ) PICK $TAG $s"
L6_SLOT=$s L6_PPTAG=$TAG bash queue-X-cut33pp.sh "$S" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|NOFULL|CAPTAIN-NO-WHOLECRATE|FOLD-TX' | cut -c1-200
echo "$(date -u +%FT%TZ) L6 launched $TAG-${S:0:8}-$s (4-hourly API suite at main; Captain YES $L6_SCHED_GO)" >> CHANGES
# the grade: wait for the row to end, then one result line; a red or a row that never ended gets an OWNER line
api4h_grade() { python3 -I - "$DB" "$1" "$2" "${API4H_GRADE_WAIT_S:-10800}" <<'PY'
import json, sqlite3, sys, time
db, sha, tagp, wait = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]); end = time.time() + wait; last = 'no record'
while time.time() < end:
    try:
        c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
        r = c.execute("select tag, state, steps, secs from rows where sha = ? and tag like ? order by launched_at desc limit 1", (sha, tagp + '-%')).fetchone(); c.close()
    except Exception as e: r = None; last = f'store unreadable ({type(e).__name__})'
    if r:
        tag, state, steps, secs = r; last = f'{tag} {state}'
        if state in ('ended', 'notrun'):
            try: st = [s for s in json.loads(steps or '[]') if isinstance(s, list) and len(s) > 1]
            except ValueError: st = []
            bad = [f'{s[1]} rc={s[0]}' for s in st if s[0] != 0]
            if state == 'ended' and st and not bad and any(s[1] == 'T:api-full' for s in st): print(f'GREEN {tag} steps={len(st)} secs={secs}')
            else: print(f'RED {tag} ' + ('; '.join(bad) if bad else f'{state}, {len(st)} step(s), no T:api-full rc 0'))
            sys.exit(0)
    time.sleep(60)
print(f'RED {tagp} did not end in {wait:.0f} s ({last})')
PY
}
g=$(api4h_grade "$S" "$TAG-${S:0:8}"); now=$(date -u +%FT%TZ)
echo "$now API4H-RESULT main ${S:0:8} $g"
case "$g" in GREEN*) ;; *) echo "$now OWNER XO main ${S:0:8}: $TAG ${g} (4-hourly API run, Captain 13 Dec; logs on the build host: ~/review_lane/detached/$TAG-${S:0:8}-$s.log and ~/review_lane/raw/cut33pp/)" >> "$ST/owners.log";; esac
exit 0
