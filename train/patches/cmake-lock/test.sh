#!/bin/bash
# test.sh <wrapper> : on the build machine, in its own scratch folder. Real crate, a COPY of its source. Installs nothing.
set -u; W=$(readlink -f "$1"); S=/home/builduser/opt-cmake-scratch; mkdir $S || exit 9; trap 'cd /; rm -rf -- /home/builduser/opt-cmake-scratch' EXIT
SRC=$(ls -d ~/.cargo/registry/src/*/aws-lc-fips-sys-0.14.1 | head -1); C=$S/reg/aws-lc-fips-sys-0.14.1; mkdir -p $S/reg $S/bin $S/lk; cp -a "$SRC" $S/reg/ ; cp "$W" $S/bin/cmake; chmod 755 $S/bin/cmake
export L6_CMAKE_LOCKDIR=$S/lk; OK=0; BAD=0
say(){ if [ "$2" = "$3" ]; then OK=$((OK+1)); echo "ok   $1: $3"; else BAD=$((BAD+1)); echo "FAIL $1: wanted $2, got $3"; fi; }
conf(){ # conf <cmake> <builddir>
  mkdir -p $2; ( cd $2 && CMAKE_PREFIX_PATH="" LC_ALL=C "$1" "$C" -B "$2" -DBUILD_SHARED_LIBS=0 -DBORINGSSL_PREFIX=aws_lc_fips_0_14_1_ -DBORINGSSL_PREFIX_HEADERS=$C/generated-include -DBUILD_TESTING=OFF -DBUILD_TOOL=OFF -DENABLE_SOURCE_MODIFICATION=OFF -DBUILD_LIBSSL=OFF -DFIPS=1 -DOPENSSL_SMALL=OFF -DMY_ASSEMBLER_IS_TOO_OLD_FOR_512AVX=OFF -DCMAKE_C_STANDARD=11 -DCMAKE_INSTALL_PREFIX=$2/inst "-DCMAKE_C_FLAGS= -ffunction-sections -fdata-sections -fPIC -m64 -w" -DCMAKE_C_COMPILER=/usr/bin/cc "-DCMAKE_CXX_FLAGS= -ffunction-sections -fdata-sections -fPIC -m64 -w" -DCMAKE_CXX_COMPILER=/usr/bin/c++ "-DCMAKE_ASM_FLAGS= -ffunction-sections -fdata-sections -fPIC -m64 -w" -DCMAKE_ASM_COMPILER=/usr/bin/cc -DCMAKE_BUILD_TYPE=Debug --no-warn-unused-cli ) >$2.out 2>$2.err; echo $? >$2.rc; }
rounds(){ # rounds <cmake> <side by side> <rounds> -> "failed configures / rounds with a failure"
  local f=0 r=0 i j x; for i in $(seq $3); do x=0; for j in $(seq $2); do conf $1 $S/b$j & done; wait
    for j in $(seq $2); do [ "$(cat $S/b$j.rc)" = 0 ] || { f=$((f+1)); x=1; grep -h -A1 'CMake Error' $S/b$j.err >>$S/errs; }; rm -rf $S/b$j; done; r=$((r+x)); done; echo "$f $r"; }
now(){ date +%s%N; }; med(){ sort -n | awk '{a[NR]=$1} END{print a[int((NR+1)/2)]}'; }
R=/usr/bin/cmake; M=$S/bin/cmake
# 1 the cost to a build that is alone; and the same words, the same tree
for i in 1 2 3 4 5 6 7; do for k in R M; do a=$(now); conf ${!k} $S/one; b=$(now); echo $(((b-a)/1000000)) >>$S/t$k; if [ $i = 1 ]; then rm -rf $S/keep$k; cp -a $S/one $S/keep$k; cp $S/one.out $S/$k.out; cp $S/one.err $S/$k.err; fi; rm -rf $S/one; done; done
echo "alone: real cmake $(med <$S/tR) ms, with the lock $(med <$S/tM) ms (median of 7)"
for k in R M; do for i in $(seq 40); do a=$(now); ${!k} --version >/dev/null; b=$(now); echo $(((b-a)/1000)); done | med >$S/v$k; done; echo "cmake --version: real $(cat $S/vR) us, with the wrapper $(cat $S/vM) us"
printf '#!/bin/sh\nexit 0\n' >$S/bin/nop; chmod 755 $S/bin/nop; for i in $(seq 40); do a=$(now); L6_CMAKE_REAL=$S/bin/nop $M $C; b=$(now); echo $(((b-a)/1000)); done | med | sed 's/.*/the wrapper and the lock alone: & us/'
say "same stdout" "$(sed -E 's/\([0-9.]+s\)//' $S/R.out | cksum)" "$(sed -E 's/\([0-9.]+s\)//' $S/M.out | cksum)"; say "same stderr" "$(cksum <$S/R.err)" "$(cksum <$S/M.err)"
sums(){ ( cd $1; find . -type f ! -name CMakeConfigureLog.yaml ! -name '*.bin' ! -name '*.out' | sort | while read -r f; do printf '%s %s\n' "$(grep -av 'Generated on: ' "$f" | sort | cksum)" "$f"; done ); }
conf $R $S/one; mv $S/one $S/keepR2; sums $S/keepR >$S/s1; sums $S/keepR2 >$S/s2; sums $S/keepM >$S/s3; echo "files compared: $(wc -l <$S/s1); real against real: $(diff $S/s1 $S/s2 | grep -c '^<') differ (control)"
say "same content in every file, lines sorted, time stamp left out" "$(diff $S/s1 $S/s2 | sed -n 's/^< .* //p')" "$(diff $S/s1 $S/s3 | sed -n 's/^< .* //p')"; say "same compiled probes, by name" "" "$(diff <(cd $S/keepR; find . | sort) <(cd $S/keepM; find . | sort) | head -3)"
say "CMAKE_COMMAND is the real one" /usr/bin/cmake "$(sed -n 's/^CMAKE_COMMAND:INTERNAL=//p' $S/keepM/CMakeCache.txt)"
# 2 side by side
a=$(rounds $R 2 ${N2:-20}); echo "WITHOUT, 2 at once, ${N2:-20} rounds: failed configures, rounds = $a"; b=$(rounds $R 8 ${N8:-5}); echo "WITHOUT, 8 at once, ${N8:-5} rounds: $b"; sort $S/errs 2>/dev/null | uniq -c | head -4
[ "${a% *}" != 0 ] && x=yes || x=no; say "the fault shows without the lock, 2 at once" yes $x
say "WITH, 2 at once, ${N2:-20} rounds" "0 0" "$(rounds $M 2 ${N2:-20})"; say "WITH, 8 at once, ${N8:-5} rounds" "0 0" "$(rounds $M 8 ${N8:-5})"
say "no wait gave up in them" no "$([ -e $S/lk/gave-up.log ] && echo yes || echo no)"
# 3 a holder that does not let go (it ends by itself after 25 s; the wrapper is told to wait 3)
L=$(ls $S/lk/*.lock | head -1); flock $L sleep 25 & sleep 0.5; a=$(now); L6_CMAKE_WAIT=3 conf $M $S/st; b=$(now); say "a stuck holder: the configure ends well" 0 "$(cat $S/st.rc)"; t=$(((b-a)/1000000)); [ $t -ge 3000 ] && [ $t -lt 20000 ] && x=yes || x=no; say "it waited its 3 s first ($t ms)" yes $x
say "one line in gave-up.log" 1 "$(wc -l <$S/lk/gave-up.log)"; say "nothing of it in the output" 0 "$(cat $S/st.out $S/st.err | grep -c 'without the lock')"
a=$(now); $M --version >/dev/null; mkdir -p $S/o/aws-lc-sys-0.44.0; L6_CMAKE_REAL=$S/bin/nop $M $S/o/aws-lc-sys-0.44.0; L6_CMAKE_REAL=$S/bin/nop $M --build $S/x; b=$(now); [ $(((b-a)/1000000)) -lt 1000 ] && x=yes || x=no; say "others do not wait for it" yes $x
flock -n $L true && x=no || x=yes; say "(the holder still had it all that time)" yes $x; wait
# 4 a holder ended by SIGKILL (timeout ends its own child); a helper left behind
timeout -s KILL 1 python3 -c "import fcntl,time;f=open('$L','a');fcntl.flock(f,2);time.sleep(60)"; a=$(now); L6_CMAKE_REAL=$S/bin/nop L6_CMAKE_WAIT=20 $M $C; b=$(now); [ $(((b-a)/1000000)) -lt 2000 ] && x=yes || x=no; say "a killed holder frees the lock" yes $x
printf '#!/bin/sh\nsleep 8 >/dev/null 2>&1 &\nexit 0\n' >$S/bin/leaves; chmod 755 $S/bin/leaves; L6_CMAKE_REAL=$S/bin/leaves $M $C; a=$(now); L6_CMAKE_REAL=$S/bin/nop L6_CMAKE_WAIT=20 $M $C; b=$(now); [ $(((b-a)/1000000)) -lt 2000 ] && x=yes || x=no; say "a helper left behind does not keep it" yes $x
# 5 no lock folder; the end code; the words given
: >$S/file; L6_CMAKE_LOCKDIR=$S/file/x conf $M $S/nl; say "no lock folder: runs all the same" 0 "$(cat $S/nl.rc)"
printf '#!/bin/sh\nfor a; do echo "[$a]"; done\nexit 37\n' >$S/bin/e37; chmod 755 $S/bin/e37; o=$(L6_CMAKE_REAL=$S/bin/e37 $M $C "-DX= a  b" '' '*'); say "the end code is cmake's" 37 $?; say "every word arrives as given" "[$C]
[-DX= a  b]
[]
[*]" "$o"
echo "RESULT ok $OK fail $BAD  $(date -u +%FT%TZ) load $(cut -d' ' -f1 /proc/loadavg)"; [ $BAD = 0 ]
