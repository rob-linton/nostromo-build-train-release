#!/bin/bash
# step2.sh [--at HH:MM:SS]: switch on the charge by kind (create rr/PICK-CHARGE-BY-KIND from the proposed table).
# Refuses unless: the live picker is the patched one; both hosts' 5-minute load is 85 or under (read from the v3 store, under
# 3 minutes old); no guarded lane-9 file changed in the last 600 s; the file does not exist yet. Writes the CHANGES line and
# reads back. Undo: rm /var/tmp/example-lane/rr/PICK-CHARGE-BY-KIND
set -u; HERE=$(cd "$(dirname "$0")" && pwd); RR=/var/tmp/example-lane/rr; S9=/var/tmp/lane-nine; F=$RR/PICK-CHARGE-BY-KIND
WANT=${STEP2_PICKER_SHA:-1d6b2d33be77}; say() { echo "$(date -u +%TZ) $*"; }
if [ "${1:-}" = --at ]; then t=$(date -u -d "today $2" +%s) || exit 2; say "step 2 waits for $2 UTC"; while [ "$(date +%s)" -lt "$t" ]; do sleep 5; done; fi
[ -e "$F" ] && { say "REFUSE: $F already exists"; exit 1; }
got=$(sha256sum "$RR/slotpick.sh" | cut -c1-12); [ "$got" = "$WANT" ] || { say "REFUSE: live slotpick.sh is $got, not the patched $WANT (step 1 not in)"; exit 1; }
loads=$(python3 - <<'PY'
import os, sqlite3, time
c = sqlite3.connect(f"file:{os.path.expanduser('~/train-v3/state.db')}?mode=ro", uri=True)
r = c.execute("select host, load5, updated_at, reachable from hosts order by host").fetchall()
ok = len(r) == 2 and all(x[3] == 1 and x[1] is not None and time.time() - x[2] < 180 and x[1] <= 85 for x in r)
print(("OK " if ok else "NO ") + " ".join(f"{x[0]}={x[1]}" for x in r))
PY
); case "$loads" in OK*) ;; *) say "REFUSE: host loads not both 85 or under and fresh: $loads"; exit 1;; esac
newest=$(stat -c %Z "$S9"/*.sh "$S9/autosign-l9.py" "$RR"/automerge*.sh 2>/dev/null | sort -n | tail -n 1)
[ $(( $(date +%s) - ${newest:-0} )) -ge 600 ] || { say "REFUSE: a lane-9 guarded file changed $(( $(date +%s) - newest )) s ago (need 600 s clear)"; exit 1; }
cp "$HERE/PICK-CHARGE-BY-KIND.proposed" "$F.new" && mv "$F.new" "$F" || { say "REFUSE: could not write $F"; exit 1; }
echo "$(date -u +%FT%TZ) v3 (session -54, operator's order 6 Dec; XO GO 03:0xZ, lane 6 review no HIGH) CHARGE BY KIND ON: rr/PICK-CHARGE-BY-KIND created (sha256 $(sha256sum "$F" | cut -c1-12)): a start reserves its row kind's measured load for 300 s instead of a flat 10 (cover and union 4, gated 9, clippy 15, full test-suite and everything else 10); self-reverts when a read host's load5 passes 96; gap, hold 90, TL-CAP, ordered picker untouched; loads at switch-on ${loads#OK }; undo: rm rr/PICK-CHARGE-BY-KIND" >> "$RR/CHANGES.md"
say "CHARGE-BY-KIND ON ${loads#OK } file sha256 $(sha256sum "$F" | cut -c1-12)"
sleep 150; say "read-back: file present=$([ -e "$F" ] && echo yes || echo NO-REVERTED); reverted copies: $(ls "$F".reverted-* 2>/dev/null | wc -l)"
grep -c ' CHARGE ' "$RR/slotpick-recent.txt" | sed 's/^/CHARGE lines in the ledger: /'; grep ' CHARGE ' "$RR/slotpick-recent.txt" | awk '{print $5}' | sort -n | uniq -c | tr '\n' ';'; echo
grep -E 'HOLD: PACE|CHARGE-REVERT' "$RR/slotpick-recent.txt" | tail -n 2 | cut -c1-220
