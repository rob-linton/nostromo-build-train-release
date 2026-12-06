set -uo pipefail; export PATH=$HOME/flutter/bin:$PATH; R=~/l9-re; cd $R
W=~/l9-lang; if [ -d $W ]; then git -C $W checkout -q --detach refs/l9/pr-lang; else git -C ~/sample_project worktree add -q --detach $W refs/l9/pr-lang; fi
git -C $W log --oneline -1 | cut -c1-40
( cd $W && mkdir -p $R/tmp && TMPDIR=$R/tmp nice bash scripts/build-sampleci-llm-package.sh --source-tag b10736 --source-tarball $R/llama.cpp-b10736.tar.gz --stage-only --target-glibc 2.39 --jobs 32 --out-dir $R/out2 > $R/build.log 2>&1 ); echo "build rc=$?"
[ -s Llama-3.2-3B-Instruct-Q4_K_M.gguf ] || curl -fsSL -o Llama-3.2-3B-Instruct-Q4_K_M.gguf https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf
echo "gguf $(sha256sum Llama-3.2-3B-Instruct-Q4_K_M.gguf | cut -c1-16)"
LS=$R/out2/sampleci-llm_0.10736.0_amd64.stage/usr/lib/sampleci-llm/llama-server
for x in "l1 $(seq -s, 48 63) 18095" "l2 $(seq -s, 64 79) 18096" "l3 $(seq -s, 80 95) 18097"; do set -- $x; mkdir -p /var/tmp/l9-re-$1
  ( cd $W && setsid nohup bash scripts/routing-eval-shipped-engine.sh --llama-server $LS --source-tarball $R/llama.cpp-b10736.tar.gz --gguf $R/Llama-3.2-3B-Instruct-Q4_K_M.gguf --out $R/evidence-$1.json --cores $2 --port $3 --work /var/tmp/l9-re-$1 > $R/run-$1.log 2>&1 < /dev/null & echo $! > $R/run-$1.pid )
done
echo launched
