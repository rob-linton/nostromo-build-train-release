set -uo pipefail; export PATH=$HOME/flutter/bin:$PATH; R=~/l9-re; cd $R
[ -s Llama-3.2-3B-Instruct-Q4_K_M.gguf ] || curl -fsSL -o Llama-3.2-3B-Instruct-Q4_K_M.gguf https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf
echo "gguf $(sha256sum Llama-3.2-3B-Instruct-Q4_K_M.gguf | cut -c1-16) want ccc29307b39832431"
git -C ~/l9-flt checkout -q --detach refs/l9/pr-v2-peer-fixes-strings; git -C ~/l9-flt log --oneline -1 | cut -c1-50
[ -d ~/l9-remain ] || git -C ~/sample_project worktree add -q --detach ~/l9-remain refs/remotes/origin/main; git -C ~/l9-remain log --oneline -1 | cut -c1-50
LS=$R/out2/sampleci-llm_0.10736.0_amd64.stage/usr/lib/sampleci-llm/llama-server
systemctl --user is-system-running 2>&1 | head -1
for x in "tip ~/l9-flt $(seq -s, 64 79) 18091" "main ~/l9-remain $(seq -s, 80 95) 18092"; do set -- $x; w=$(eval echo $2); mkdir -p /var/tmp/l9-re-$1
  ( cd $w && setsid nohup bash scripts/routing-eval-shipped-engine.sh --llama-server $LS --source-tarball $R/llama.cpp-b10736.tar.gz --gguf $R/Llama-3.2-3B-Instruct-Q4_K_M.gguf --out $R/evidence-$1.json --cores $3 --port $4 --work /var/tmp/l9-re-$1 > $R/run-$1.log 2>&1 < /dev/null & echo $! > $R/run-$1.pid )
done
echo launched
