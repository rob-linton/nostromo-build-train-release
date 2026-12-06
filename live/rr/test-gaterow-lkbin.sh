#!/bin/bash
# test-gaterow-lkbin.sh [launcher] (L6 5 Dec 20:2xZ, XO: no root; LAKEKEEPER_BIN route). queue-X-gaterow.sh's step text, built
# in a temp copy with q() replaced by a printer (no slotpick, no ssh, nothing launched), then each step is RUN locally in a fake
# repo whose gate stub prints the LAKEKEEPER_BIN it sees. Arms:
#   1 with ~/review_lane/tools/lakekeeper-0.13.8 executable: the gate sees LAKEKEEPER_BIN=<that path>, and L6-LAKEKEEPER-BIN prints
#   2 without the file: the gate sees no LAKEKEEPER_BIN, and nothing extra prints
#   3 the file exists but is not executable: as 2
#   4 the caller already set LAKEKEEPER_BIN: it is kept
#   5 the step text is the live launcher's plus the one inserted guard, nothing else changed
#   control: the live launcher fails arm 1
set -u; L=${1:-$(cd "$(dirname "$0")" && pwd)/queue-X-gaterow.sh.new}; LIVE=${GATEROW_REF:-/var/tmp/example-lane/rr/queue-X-gaterow.sh}
T=$(mktemp -d /tmp/l6-glk.XXXX); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:240})"; fi; }
printf 'P=DETACHED; q() { shift 2; printf "%%s\\n" "$@" > "$OUT"; echo "DETACHED-LAUNCH rc=0 tag=dry"; }\n' > $T/slotzz-q.sh
mk() { sed -e "s|^set -u; cd /var/tmp/example-lane/rr$|set -u; cd $T|" -e 's|^\. /var/tmp/example-lane/rr/slotdefault.sh.*|: slotdefault removed|' "$1" > "$2"
  grep -qE 'slotpick|^\. /var/tmp/example-lane/rr/slot|cd /var/tmp/example-lane/rr$' "$2" && { echo "REFUSE: $2 still reaches a live slot"; exit 3; }; }
cp /var/tmp/example-lane/rr/l6-gateev.snip $T/ 2>/dev/null
mk "$L" $T/new.sh; mk "$LIVE" $T/live.sh
H=$(git -C /home/reviewer/src/sample_project6 rev-parse origin/main); G="scripts/test-lakekeeper-warehouse-heal.sh"
gen() { OUT=$T/$1 L6_SLOT=zz bash $T/$2 $H dryt "$G" > /dev/null 2>&1; sed -n '1s/^T:[^|]*|//p' $T/$1; }
new=$(gen o.new new.sh); live=$(gen o.live live.sh)
# fake repo: backend/ is the step cwd; the gate stub prints what it sees
mkdir -p $T/repo/backend $T/repo/scripts $T/h1/review_lane/tools $T/h2 $T/h3/review_lane/tools
printf '#!/bin/bash\necho "GATE-SAW LAKEKEEPER_BIN=${LAKEKEEPER_BIN:-unset}"\n' > $T/repo/scripts/test-lakekeeper-warehouse-heal.sh
printf '#!/bin/sh\necho lakekeeper 0.13.8\n' > $T/h1/review_lane/tools/lakekeeper-0.13.8; chmod 0555 $T/h1/review_lane/tools/lakekeeper-0.13.8
printf 'x\n' > $T/h3/review_lane/tools/lakekeeper-0.13.8; chmod 0444 $T/h3/review_lane/tools/lakekeeper-0.13.8
runstep() { (cd $T/repo/backend && env -u LAKEKEEPER_BIN HOME=$2 ${3:+LAKEKEEPER_BIN=$3} bash -c "$1" 2>&1); }
o1=$(runstep "$new" $T/h1); o2=$(runstep "$new" $T/h2); o3=$(runstep "$new" $T/h3); o4=$(runstep "$new" $T/h1 /opt/caller/lk); c1=$(runstep "$live" $T/h1)
chk "sanity: one step generated"                    '*test-lakekeeper-warehouse-heal*' "$new"
chk "1 file present: the gate sees the path"         "*GATE-SAW LAKEKEEPER_BIN=$T/h1/review_lane/tools/lakekeeper-0.13.8*" "$o1"
chk "1 file present: L6-LAKEKEEPER-BIN line"         "*L6-LAKEKEEPER-BIN $T/h1/review_lane/tools/lakekeeper-0.13.8*" "$o1"
chk "2 no file: the gate sees unset"                 '*GATE-SAW LAKEKEEPER_BIN=unset*' "$o2"
chk "2 no file: no L6-LAKEKEEPER-BIN line"           '0' "$(grep -c L6-LAKEKEEPER-BIN <<< "$o2")"
chk "3 not executable: the gate sees unset"          '*GATE-SAW LAKEKEEPER_BIN=unset*' "$o3"
chk "4 caller's own value kept"                      '*GATE-SAW LAKEKEEPER_BIN=/opt/caller/lk*' "$o4"
chk "4 caller's value: no L6 line"                   '0' "$(grep -c L6-LAKEKEEPER-BIN <<< "$o4")"
g=$(sed -n '/^  l6lk="/{s/^  l6lk="//;s/"$//;p}' "$L" | sed 's/\\"/"/g; s/\\\$/$/g')
chk "5 step text = live + the guard only"            'same' "$([ "${new/"$g"/}" = "$live" ] && echo same || echo differ)"
chk "5 row-log filter keeps the L6 line"             '1' "$(grep -c '|^L6-LAKEKEEPER-BIN"' "$L")"
chk "control: the live launcher fails arm 1"         '*GATE-SAW LAKEKEEPER_BIN=unset*' "$c1"
echo "RESULT $pass passed, $fail failed ($L)"; [ $fail = 0 ]
