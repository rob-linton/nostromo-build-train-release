#!/bin/bash
# test-fill-drafts.sh: the FILL-DRAFTS choice (auto-one.sh --fill-drafts-list) on a fake rr/, a fake gh and a fake event store.
# Places nothing, reads nothing live. Run: bash test-fill-drafts.sh [auto-one.sh to test]
set -u
A=$(readlink -f "${1:-$(dirname "$0")/auto-one.sh}")
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/rr/launch" "$T/bin"
cat > "$T/bin/gh" <<'G'
#!/bin/bash
cat "$FAKE_GH_OUT"
G
chmod +x "$T/bin/gh"
H1=$(printf 'a%.0s' {1..40}); H2=$(printf 'b%.0s' {1..40}); H3=$(printf 'c%.0s' {1..40}); H4=$(printf 'd%.0s' {1..40}); H5=$(printf 'e%.0s' {1..40}); H6=$(printf 'f%.0s' {1..40})
printf '%s\n' "18001 main $H1 MERGEABLE CLEAN" "18002 main $H2 MERGEABLE CLEAN" "18003 PR/stacked $H3 MERGEABLE CLEAN" \
  "18004 integration/ExampleOrg-agents $H4 MERGEABLE CLEAN" "18005 main $H5 MERGEABLE CLEAN" "18006 main $H6 MERGEABLE CLEAN" > "$T/gh.out"
now=$(date +%s)
mkdb() { python3 - "$T/state.db" "$1" <<'P'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1]); c.execute('drop table if exists rows'); c.execute('create table rows (tag, host, state)')
for i in range(int(sys.argv[2])): c.execute("insert into rows values (?, 'worker_b', 'running')", ('r%d' % i,))
c.execute("insert into rows values ('x', 'worker_b', 'ended')"); c.commit()
P
}
seed() { echo "$H1 $((now - 1300))" > "$T/rr/launch/.autoone-fdseen-18001"     # still 1300 s: eligible
  echo "$H2 $((now - 600))" > "$T/rr/launch/.autoone-fdseen-18002"               # still 600 s: too fresh
  echo "$H3 $((now - 5000))" > "$T/rr/launch/.autoone-fdseen-18003"              # base not main/int
  echo "$H4 $((now - 5000))" > "$T/rr/launch/.autoone-fdseen-18004"              # eligible (integration)
  echo "$H1 $((now - 5000))" > "$T/rr/launch/.autoone-fdseen-18005"              # head moved since seen
  echo "$H6 $((now - 5000))" > "$T/rr/launch/.autoone-fdseen-18006"; : > "$T/rr/launch/.autoone-18006-${H6:0:8}"; }   # marker: placed once
run() { PATH="$T/bin:$PATH" FAKE_GH_OUT="$T/gh.out" AUTOONE_RR="$T/rr" AUTOONE_LOG="$T/log" AUTOONE_STATE_DB="$T/state.db" bash "$A" --fill-drafts-list 2>&1; }
ok=0; bad=0; chk() { if [ "$2" = "$3" ]; then ok=$((ok + 1)); echo "ok   $1"; else bad=$((bad + 1)); echo "FAIL $1"; echo "  want: $3"; echo "  got:  $2"; fi; }
echo "2i 2l 2n 2o 2d 2e 2f 2h 2m 2c 2g" > "$T/rr/SLOTS-RETIRED"   # 21 kept
: > "$T/rr/slotpick-waiters.tsv"; seed; mkdb 8
chk "switch absent: nothing" "$(run)" ""
touch "$T/rr/FILL-DRAFTS"
chk "13 free, no waiter: the two still drafts on main/int, nothing else" "$(run | sed 's/, head still.*//')" "FILL-DRAFTS would place #88001 aaaaaaaa (main)
FILL-DRAFTS would place #88004 dddddddd (integration/ExampleOrg-agents)"
printf 'hint|x\t5\t%s\t%s\t1\t0\th\n' "$now" "$now" > "$T/rr/slotpick-waiters.tsv"
chk "a launch waiting at the picker: nothing" "$(run)" "FILL-DRAFTS none: 1 launch(es) waiting at the picker"
printf 'hint|x\t5\t%s\t%s\t1\t0\th\n' "$((now - 900))" "$((now - 400))" > "$T/rr/slotpick-waiters.tsv"
chk "a waiter not seen for 400 s does not count" "$(run | wc -l | tr -d ' ')" "2"
: > "$T/rr/slotpick-waiters.tsv"; mkdb 17
chk "4 free = the reserve: nothing" "$(run)" "FILL-DRAFTS none: 4 free, reserve 4"
mkdb 16
chk "5 free: one draft only" "$(run | sed 's/, head still.*//')" "FILL-DRAFTS would place #88001 aaaaaaaa (main)"
mkdb 0
chk "21 free: at most AUTOONE_FD_MAX 1" "$(AUTOONE_FD_MAX=1 run | wc -l | tr -d ' ')" "1"
rm -f "$T/state.db"
chk "event store unreadable: nothing" "$(run)" ""
mkdb 8; rm -f "$T/rr/launch/.autoone-fdseen-"*
chk "first sight of every head (list mode writes nothing): nothing" "$(run)" ""
chk "list mode wrote no seen file" "$(ls -A "$T/rr/launch" | grep -c fdseen)" "0"
PATH="$T/bin:$PATH" FAKE_GH_OUT="$T/gh.out" AUTOONE_RR="$T/rr" AUTOONE_LOG="$T/log" AUTOONE_STATE_DB="$T/state.db" bash "$A" --fill-drafts > "$T/real.out" 2>&1; cat "$T/real.out" >&2
chk "a real pass on first sight records each main/int head and places nothing" "$(ls -A "$T/rr/launch" | grep -c fdseen) $(cat "$T/log" 2>/dev/null | awk '/FILL-DRAFTS #/ {n++} END {print n + 0}')" "5 0"
chk "one(): a FILL-DRAFTS row is never critical (static)" "$(grep -c 'AUTOONE_FILL_DRAFT:-0}" != 1 ] && cr=1' "$A") $(grep -c 'AUTOONE_FILL_DRAFT:-0}" != 1 ] && \[ -r "$RR/crit-prs.txt" \]' "$A")" "1 1"
echo "$ok ok, $bad failed"; [ "$bad" = 0 ]
