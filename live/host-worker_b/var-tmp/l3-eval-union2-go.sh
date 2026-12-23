#!/usr/bin/env bash
# L3: UNION eval (XO 23 Dec): main b3a23ae9 + #88810 b7dce3fe + #88626 21525706 + #88762 3963e5ac + #88790 e718b140 (with #88780), tree d1e744aa, 8 h cap.
# the same rig as L6's 22 Dec runs (worker_b, L6's #88285 artifacts, REHEARSAL-44 tarball), cores 32-47, nice 10.
# Waits (up to 3 h) until cores 32-47 average at least 50% idle over two 30 s samples, so it never competes with a link.
D=/var/tmp/l3-eval-union2; A=/var/tmp/l6-eval18285
cd $D/src || exit 9
export PATH=$HOME/flutter/bin:$PATH
idle() { a=$(grep -E "^cpu(3[2-9]|4[0-7]) " /proc/stat); sleep 30; b=$(grep -E "^cpu(3[2-9]|4[0-7]) " /proc/stat)
  paste <(echo "$a") <(echo "$b") | awk '{n=NF/2;t1=0;t2=0;for(i=2;i<=n;i++)t1+=$i;for(i=n+2;i<=NF;i++)t2+=$i;s+=100*($(n+5)-$5)/(t2-t1)}END{printf "%d", s/NR}'; }
# Never two evals in one band: wait (up to 4 h) for my own earlier eval on these cores to end first.
for i in $(seq 1 240); do systemctl --user is-active -q l3-eval-union.service || break; sleep 60; done
ok=0; end=$(( $(date +%s) + 10800 ))
while [ $(date +%s) -lt $end ]; do v=$(idle); echo "$(date -u +%T) idle32-47=$v%"; if [ "$v" -ge 50 ]; then ok=$((ok+1)); else ok=0; fi; [ $ok -ge 2 ] && break; done
[ $ok -ge 2 ] || { echo "REMOTE-RUN END rc=75 reason=cores-never-free end=$(date -u +%FT%TZ)"; exit 75; }
date -u +%FT%TZ > $D/started
nice -n 10 timeout 28800 bash scripts/routing-eval-shipped-engine.sh --llama-server $A/stage/sampleci-llm/llama-server --source-tarball $HOME/REHEARSAL-44/in/llama.cpp-b10736.tar.gz --gguf $A/Llama-3.2-3B-Instruct-Q4_K_M.gguf --cores 32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47 --port 18410 --work $D/work --out $D/2026-12-23-llama-3.2-3b-instruct-b10736-compact-union-18810-072b468526-18626-18762-18790-on-main-b3a23ae9.json
echo "REMOTE-RUN END rc=$? end=$(date -u +%FT%TZ)"
