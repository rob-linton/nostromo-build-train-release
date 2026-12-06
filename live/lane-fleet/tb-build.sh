set -uo pipefail; export PATH=$HOME/.cargo/bin:$HOME/flutter/bin:$PATH
cd ~/sample_project; W=~/l9-fu
if [ -d $W ]; then git -C $W checkout -q --detach refs/l9/pr-tb; else git worktree add -q --detach $W refs/l9/pr-tb; fi
git -C $W log --oneline -1
mkdir -p ~/l9-tb-logs; [ -d ~/l9-tb-target ] || { du -sh ~/l9-wr-target | cut -f1; cp -a ~/l9-wr-target ~/l9-tb-target; echo "target copied"; }
( cd $W/frontend && flutter pub get >~/l9-tb-logs/pub.log 2>&1 && taskset -c 0-47 flutter build web --release --no-web-resources-cdn >~/l9-tb-logs/web.log 2>&1; echo "web rc=$?" >> ~/l9-tb-logs/web.log ) &
WP=$!
( cd $W/backend && CARGO_TARGET_DIR=~/l9-tb-target taskset -c 0-47 nice cargo build -j 40 -p sample_project-api --bin sample_project-api --features embedded-frontend >~/l9-tb-logs/cargo.log 2>&1; echo "cargo rc=$?" >> ~/l9-tb-logs/cargo.log ) &
CP=$!
wait $WP; tail -3 ~/l9-tb-logs/web.log; wait $CP; tail -4 ~/l9-tb-logs/cargo.log
