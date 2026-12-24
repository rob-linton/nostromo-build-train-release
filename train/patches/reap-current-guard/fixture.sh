#!/bin/bash
# fixture.sh [script]: the guard of reap-pgid.sh, on made-up heads and rows. No host is reached: REAP_SH is a stub that prints STOPPED-PGID.
S=${1:-$(dirname "$0")/reap-pgid.sh.after}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; f=0; n=0
now=$(date +%s); printf '# written %s x n=2\n111\t%s\n222\t%s\n' "$now" aaaaaaaa11111111111111111111111111111111 bbbbbbbb11111111111111111111111111111111 > "$T/h"
sed "1s/$now/$((now-900))/" "$T/h" > "$T/old"
python3 - "$T/db" "$now" <<'P'
import sqlite3,sys
c=sqlite3.connect(sys.argv[1]); n=int(sys.argv[2]); c.execute("create table rows(tag,host,started_at,state)")
for t,a,s in (("x1-aaaaaaaa-2",3600,"running"),("x2-aaaaaaaa-2b",600,"running"),("x3-cccccccc-3",3600,"running"),("x4-bbbbbbbb-4",None,"queued"),("x5-aaaaaaaa-5",None,"running"),("x7-aaaaaaaa-7",1799,"running"),("x8-aaaaaaaa-8",1861,"running")):
    c.execute("insert into rows values(?,?,?,?)",(t,"worker_b",None if a is None else n-a,s))
c.commit()
P
printf '#!/bin/bash\ncat >/dev/null; echo STOPPED-PGID stub\n' > "$T/stub"; chmod +x "$T/stub"
t() { local want=$1 name=$2 tag=$3 word=$4; shift 4; n=$((n+1)); out=$(env REAP_SH="$T/stub" REAP_PRHEADS="$T/h" REAP_DB="$T/db" "$@" bash "$S" worker_b "$tag" "$word" 2>&1); rc=$?
  case "$want" in STOP) [ $rc = 0 ] && [[ "$out" == *STOPPED-PGID* ]];; REFUSE) [ $rc = 1 ] && [[ "$out" == REFUSE* && "$out" != *STOPPED* ]];; NOTE) [ $rc = 0 ] && [[ "$out" == NOTE*STOPPED-PGID* ]];; esac && echo "ok   $name" || { echo "FAIL $name: rc=$rc $out"; f=$((f+1)); }; }
t REFUSE "60 min at a current head, a hand word (the 10:01Z stops)" x1-aaaaaaaa-2 xo-heavy-rows-only-for-final-heads
t REFUSE "the row's own head given as the new head" x1-aaaaaaaa-2 aaaaaaaa
t NOTE "the same, on purpose" x1-aaaaaaaa-2 word REAP_CURRENT_OK="xo: superseded design"
t STOP "10 min at a current head" x2-aaaaaaaa-2b word
t STOP "just under 30 min" x7-aaaaaaaa-7 word
t REFUSE "31 min" x8-aaaaaaaa-8 word
t STOP "60 min at a head no open PR has" x3-cccccccc-3 word
t STOP "the reaper: a new head, heads list one step behind" x1-aaaaaaaa-2 dddddddd
t STOP "a hand word that ends in the new head" x1-aaaaaaaa-2 head-replaced-dddddddd
t STOP "the reaper: PR merged" x1-aaaaaaaa-2 merged
t STOP "queued, not started" x4-bbbbbbbb-4 word
t REFUSE "current head, age unreadable" x5-aaaaaaaa-5 word
t REFUSE "current head, row not in the store" x6-aaaaaaaa-6 word
t NOTE "heads list 15 min old: stop goes on" x1-aaaaaaaa-2 word REAP_PRHEADS="$T/old"
t NOTE "heads list missing: stop goes on" x1-aaaaaaaa-2 word REAP_PRHEADS="$T/none"
echo "$((n-f)) passed, $f failed"; [ $f = 0 ]
