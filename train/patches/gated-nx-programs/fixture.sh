#!/bin/bash
# fixture.sh <queue-X-gated-nx.sh> [<gated-nx-progs.sed>]: what the row prints for a nextest log. Launches nothing: python3 is a shim that records the command.
set -u; F=$(readlink -f "$1"); [ -z "${2:-}" ] || export L6_GATED_PROGS_SED=$(readlink -f "$2"); T=$(mktemp -d /tmp/gnx.XXXX); trap 'rm -rf "$T"' EXIT; mkdir $T/bin; p=0; f=0
ck() { if [ "$2" = "$3" ]; then p=$((p+1)); echo "PASS $1"; else f=$((f+1)); echo "FAIL $1 (want $2, got ${3:0:200})"; fi; }
printf '#!/bin/bash\n[[ "$*" == *remote-run* ]] && printf "%%s" "${@: -1}" > %s/cmd\nexit 0\n' $T > $T/bin/python3; chmod +x $T/bin/python3; cd $T
{ echo '    Starting 40 tests across 3 binaries'; for i in $(seq 20); do printf '        PASS [   0.5%02ds] (%3d/40) sampleci-mcp a::t%d\n' $i $i $i; done; printf '        PASS [   0.601s] ( 21/40) sampleci-mcp::early_file only_one\n'; for i in $(seq 22 40); do printf '        PASS [   1.2%02ds] (%3d/40) sampleci-mcp::late_file t%d\n' $i $i $i; done; echo '     Summary [  9.8s] 40 tests run: 40 passed, 0 skipped'; } > $T/nx
{ echo '     Running tests/x.rs (target/debug/deps/x-1)'; echo 'test a ... ok'; echo 'test result: ok. 1 passed; 0 failed'; } > $T/cargo
row() { ( PATH=$T/bin:$PATH; . /var/tmp/example-lane/rr/slotm-q.sh; P="$P|Summary \\["; eval "$(grep -m1 '^eval "$(declare -f q' "$F")"; q tag-x 0000000000000000000000000000000000000000 'T:demo|true' > /dev/null ); sed -n '/^grep -E .^RAMPG-CAP/,$p' $T/cmd | sed "s#/tmp/l6o\.\$\\\$#$1#g; s#rm -f [^;]*;##; s/^/r=0; /" > $T/out.sh; bash $T/out.sh 2>&1; }
o=$(row $T/nx); ck "every program of a nextest step shows" "sampleci-mcp sampleci-mcp::early_file sampleci-mcp::late_file" "$(awk '/^ *PASS \[/ {print $(NF-1)}' <<< "$o" | sort -u | xargs)"
ck "... a file that ran one early test included" 1 "$(grep -c 'early_file only_one' <<< "$o")"
ck "... the summary and the result line are kept" "yes 1" "$(grep -q 'Summary \[' <<< "$o" && echo yes) $(grep -c '^== rc=0 T:demo' <<< "$o")"
o=$(row $T/cargo); ck "a plain cargo step prints no extra line" 0 "$(grep -c 'PASS' <<< "$o")"; ck "... and keeps its own" 1 "$(grep -c '== rc=0 T:demo' <<< "$o")"
cp $T/cmd $T/new; L='eval "$(declare -f q | sed '"'"'s/head -n 40/head -n 6000/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 12/'"'"')"; L6_NEED=80; L6_CAP=260'
printf '%s\n' "$L" > $T/livel; ( F=$T/livel; row $T/cargo > /dev/null ); ck "the command differs from today's only by that awk" 0 "$(diff <(sed "s# awk '/^ \*PASS[^;]*;##" $T/new) $T/cmd | wc -l)"
echo "RESULT $p passed, $f failed"; [ $f = 0 ]
