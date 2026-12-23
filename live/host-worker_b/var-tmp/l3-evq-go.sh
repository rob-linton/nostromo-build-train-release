#!/usr/bin/env bash
# L3 24 Dec: one routing eval at a PR head on worker_b (the XO's eval queue, one at a time). Usage: <pr> <sha40> <port>.
set -u
P=$1; S=$2; PORT=$3
C=/var/tmp/l3-evstage; D=/var/tmp/l3-eval-q$P; A=/var/tmp/l6-eval18285
[ "${#S}" = 40 ] || { echo "REMOTE-RUN END rc=69 reason=bad-sha"; exit 69; }
git -C $C fetch -q /var/tmp/l3-q-src.bundle "+refs/heads/l3q-$P:refs/l3/pr$P" 2>/dev/null || git -C $C cat-file -e $S^{commit} || { echo "REMOTE-RUN END rc=70 reason=bundle-fetch-failed"; exit 70; }
git -C $C cat-file -e $S^{commit} || { echo "REMOTE-RUN END rc=71 reason=head-missing"; exit 71; }
if ss -ltn 2>/dev/null | grep -q ":$PORT "; then echo "REMOTE-RUN END rc=73 reason=port-$PORT-busy"; exit 73; fi
rm -rf $D; mkdir -p $D/src
git -C $C archive $S chat deploy packages scripts | tar -x -C $D/src || { echo "REMOTE-RUN END rc=72 reason=archive"; exit 72; }
echo "head=$S tree=$(git -C $C rev-parse $S^{tree})" > $D/source
cd $D/src || exit 9
export PATH=$HOME/flutter/bin:$PATH
date -u +%FT%TZ > $D/started
timeout 10800 bash scripts/routing-eval-shipped-engine.sh --llama-server $A/stage/sampleci-llm/llama-server --source-tarball $HOME/REHEARSAL-44/in/llama.cpp-b10736.tar.gz --gguf $A/Llama-3.2-3B-Instruct-Q4_K_M.gguf --cores 32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47 --port $PORT --work $D/work --out $D/$(date -u +%F)-llama-3.2-3b-instruct-b10736-compact-pr$P-${S:0:10}.json
echo "REMOTE-RUN END rc=$? end=$(date -u +%FT%TZ)"
