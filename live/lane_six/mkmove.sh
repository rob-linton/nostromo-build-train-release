#!/bin/bash
# L6 25 Dec: mkmove.sh <sha40> <stem> [keep]: the squeezed move row (two cases, 24 runs, 6 at a time on 4 processors); keep = failed runs leave folder, database and output in ~/review_lane/keep/l4-move/<stem>-<round>-<k>
H=$1; S=$2; s8=${H:0:8}; KP=${3:-}; F=/tmp/lane_six/s-$S-$s8.txt; [ -e $F ] && { echo EXISTS; exit 1; }
cat > /tmp/lane_six/mv-$S.sh <<X
D=\$HOME/review_lane/raw/named; mkdir -p \$D; K=\$HOME/review_lane/keep/l4-move; T="cargo test -p sample_project-api --features cluster-mode --test api_cluster_0"; \$T --no-run > \$D/$s8-$S-build.out 2>&1 || { tail -n 20 \$D/$s8-$S-build.out; exit 101; }
cat > \$D/$s8-$S-one.sh <<'Y'
t=\$1; shift; if [ "$KP" = keep ]; then export L6_KEEP_ROOT=1 TMPDIR=\$t; mkdir -p \$t; fi
timeout 1500 taskset -c 8-11 "\$@"; r=\$?
if [ "$KP" = keep ]; then if [ \$r = 0 ]; then rm -rf "\$t"; else pg_dump "\$DATABASE_URL" > \$t/database.sql 2> \$t/pg_dump.err; echo "KEPT \$t"; fi; fi; exit \$r
Y
bad=0; m=pr_2026_12_25_library_move_keeps_parts_tests
for round in 1 2 3 4; do P=; for k in 1 2 3 4 5 6; do ( ../scripts/test-lane.sh bash \$D/$s8-$S-one.sh \$K/$S-\$round-\$k \$T -- \$m::a_round_that_loses_its_lock_stops \$m::every_save_in_one_request_goes_on_during_a_move --test-threads=1 --nocapture > \$D/$s8-$S-\$round-\$k.out 2>&1; r=\$?; [ "$KP" = keep ] && [ \$r != 0 ] && cp \$D/$s8-$S-\$round-\$k.out \$K/$S-\$round-\$k/output.txt; exit \$r ) & P="\$P \$!"; done; for p in \$P; do wait \$p || bad=\$((bad+1)); done; echo "round \$round bad so far \$bad load \$(cut -d' ' -f1 /proc/loadavg)"; done
grep -hE "^test result" \$D/$s8-$S-[1-4]-*.out | cut -d';' -f1-2 | sort | uniq -c; grep -hE -A3 "panicked at" \$D/$s8-$S-[1-4]-*.out | cut -c1-300 | head -n 40; [ "$KP" = keep ] && { du -sh \$K/$S-* ; ls \$K; }; [ \$bad = 0 ]
X
bash -n /tmp/lane_six/mv-$S.sh || exit 1; echo "T:l4-move-two-cases-24-runs-slow|( echo $(base64 -w0 /tmp/lane_six/mv-$S.sh) | base64 -d > /tmp/$S-\$\$.sh; bash /tmp/$S-\$\$.sh )" > $F; wc -c $F
