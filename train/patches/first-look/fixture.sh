#!/usr/bin/env bash
# A314 fixture: order of the sweep. Usage: fixture.sh <auto-one.sh>. Own scratch folder, a stand-in gh, no guest_gate there: every look ends in a SKIP line, nothing is placed.
set -u; S=$(readlink -f "$1"); T=$(mktemp -d); mkdir -p $T/bin $T/rr/launch; bad=0
h() { printf "%s%037d" "$2" 0 | cut -c1-40 | sed "s/^/$1/" | cut -c1-40; }   # head: a hex letter first
line() { echo "$1 $2 main $(h $3 "$1") ${4:-MERGEABLE} BLOCKED"; }
L=$T/list; cat > $T/bin/gh <<X
#!/bin/sh
[ "\$1 \$2" = "pr list" ] && cat $L; exit 0
X
chmod +x $T/bin/gh
run() { PATH=$T/bin:$PATH AUTOONE_RR=$T/rr AUTOONE_LOG=$T/log AUTOONE_GIT=$T AUTOONE_ROWS=/nonexistent AUTOONE_DUPCHK=/nonexistent AUTOONE_SIGNER=/nonexistent "$@" timeout 60 bash "$S" --sweep > /dev/null 2> $T/err; }
order() { grep -aoE 'SKIP #[0-9]+' $T/log | tr -dc '0-9\n' | tr '\n' ' ' | sed 's/ $//'; }
ck() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: got [$2] want [$3]"; bad=1; fi; }
mark() { : > "$T/rr/launch/.autoone$3-$1-$(h $2 "$1" | cut -c1-8)"; }
{ line 909 false a; line 908 false a; line 907 true a; line 906 false a; line 905 false a; line 901 false a; } > $L
mark 909 a -skip; mark 906 a -skip; echo 905 > $T/rr/launch/.autoone-drafts.prev
run env; ck "READY first, then never looked at by number, then the looked-at ones newest first" "$(order)" "905 901 908 909 906"
ck "the seen file holds the five ready ones" "$(cut -d- -f1 $T/rr/launch/.autoone-firstseen | sort | tr '\n' ' ')" "901 905 906 908 909 "
# next sweep: 901 has a new version (first seen now), 905 and 908 lost their skip mark and were first seen long ago, 905 before 908
rm -f $T/log $T/rr/launch/.autoone-skip-90[58]-*; echo "907" > $T/rr/launch/.autoone-drafts.prev
sed -i -E 's/^(905-[0-9a-f]+) .*/\1 1000/; s/^(908-[0-9a-f]+) .*/\1 2000/' $T/rr/launch/.autoone-firstseen; sed -i "s/^901 .*/$(line 901 false b)/" $L
run env; ck "oldest first by the time it was seen" "$(order)" "905 908 901"
rm -f $T/log $T/rr/launch/.autoone-skip-* $T/rr/launch/.autoone-firstseen
run env AUTO_ONE_DRY=1; ck "a dry run writes no seen file" "$(ls $T/rr/launch/.autoone-firstseen 2>/dev/null)" ""
rm -f $T/log $T/rr/launch/.autoone-skip-*; mark 909 a -skip; rm -f $T/rr/launch/.autoone-drafts.prev
run env AUTOONE_FIRSTLOOK=0; ck "switched off: the old order" "$(order)" "909 908 906 905 901"
grep -aq 'different' $T/log && { echo "FAIL fell back"; bad=1; }; [ -s $T/err ] && { echo "stderr:"; head -5 $T/err; }
echo "scratch $T"; exit $bad
