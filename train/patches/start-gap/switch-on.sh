#!/bin/bash
# switch-on.sh <PICK-LOAD-WEIGHT|PICK-GAP> [--max-load N]: create one of the picker's control files from its .proposed copy.
# Refuses unless: the live picker is the patched one (sha below); both hosts' 5-minute load is fresh and at or under N
# (default 85; use 80 for PICK-GAP); no lane-9 guarded file changed in the last 600 s; lane 9's LAYER-NOT-BEFORE is at
# least 8 minutes ahead; the file does not exist yet. Writes the CHANGES line and reads back after 150 s. Undo: rm the file.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); RR=/var/tmp/example-lane/rr; S9=/var/tmp/lane-nine
N=${1:?PICK-LOAD-WEIGHT or PICK-GAP}; MAX=85; [ "${2:-}" = --max-load ] && MAX=${3:?load}
case "$N" in PICK-LOAD-WEIGHT|PICK-GAP) ;; *) echo "unknown control file $N"; exit 2;; esac
F=$RR/$N; WANT=${SWITCH_PICKER_SHA:-5d64a1c282f7}; say() { echo "$(date -u +%TZ) $*"; }
[ -e "$F" ] && { say "REFUSE: $F already exists"; exit 1; }
got=$(sha256sum "$RR/slotpick.sh" | cut -c1-12); [ "$got" = "$WANT" ] || { say "REFUSE: live slotpick.sh is $got, not the patched $WANT"; exit 1; }
loads=$(MAX=$MAX python3 - <<'PY'
import os, sqlite3, time
c = sqlite3.connect(f"file:{os.path.expanduser('~/train-v3/state.db')}?mode=ro", uri=True)
r = c.execute("select host, load5, updated_at, reachable from hosts order by host").fetchall()
ok = len(r) == 2 and all(x[3] == 1 and x[1] is not None and time.time() - x[2] < 180 and x[1] <= float(os.environ["MAX"]) for x in r)
print(("OK " if ok else "NO ") + " ".join(f"{x[0]}={x[1]}" for x in r))
PY
); case "$loads" in OK*) ;; *) say "REFUSE: host loads not both $MAX or under and fresh: $loads"; exit 1;; esac
newest=$(stat -c %Z "$S9"/*.sh "$S9/autosign-l9.py" "$RR"/automerge*.sh 2>/dev/null | sort -n | tail -n 1)
[ $(( $(date +%s) - ${newest:-0} )) -ge 600 ] || { say "REFUSE: a lane-9 guarded file changed $(( $(date +%s) - newest )) s ago (need 600 s clear)"; exit 1; }
lnb=$(tr -dc 0-9 < "$S9/after-cut/LAYER-NOT-BEFORE" 2>/dev/null); [ "${lnb:-0}" -ge $(( $(date +%s) + 480 )) ] || { say "REFUSE: lane 9's LAYER-NOT-BEFORE ($(date -u -d @${lnb:-0} +%TZ)) is not 8 minutes ahead: send lane 9 the minute first"; exit 1; }
cp "$HERE/$N.proposed" "$F.new" && mv "$F.new" "$F" || { say "REFUSE: could not write $F"; exit 1; }
what=$(grep -v '^#' "$F" | tr '\n' ';' | sed 's/;$//')
echo "$(date -u +%FT%TZ) v3 (session -54, operator's order 6 Dec; XO GO, lane 6 review no HIGH; build-train patch start-gap) $N ON: rr/$N created ($what); loads at switch-on ${loads#OK }; absent = the behaviour before; undo: rm rr/$N" >> "$RR/CHANGES.md"
say "$N ON ($what) ${loads#OK }"
sleep 150; say "read-back: file present=$([ -e "$F" ] && echo yes || echo NO-SET-ASIDE); set-aside copies: $(ls "$F".reverted-* 2>/dev/null | wc -l)"
grep -E 'LOAD-WEIGHT|GAP-REVERT|in the last 45s' "$RR/slotpick-recent.txt" | tail -n 3 | cut -c1-200
awk '$1 !~ /^#/ && $2 > systime() - 150' "$RR/slotpick-recent.txt" | wc -l | sed 's/^/picks in the last 150 s: /'
