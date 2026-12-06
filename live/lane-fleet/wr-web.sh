# wr-web.sh (L9): rebuild ONLY the #85071 web app in ~/l9-fu at refs/l9/pr-wr; the running debug API serves it from disk.
set -uo pipefail; export PATH=$HOME/flutter/bin:$PATH; W=~/l9-fu
git -C $W checkout -q --detach refs/l9/pr-wr && git -C $W log --oneline -1 | cut -c1-60
cd $W/frontend && flutter pub get >~/l9-wr-logs/pub2.log 2>&1 && taskset -c 0-47 flutter build web --release --no-web-resources-cdn >~/l9-wr-logs/web2.log 2>&1; echo "web rc=$?"
tail -2 ~/l9-wr-logs/web2.log
echo "disk main.dart.js $(sha256sum build/web/main.dart.js | cut -c1-16)"
echo "served main.dart.js $(curl -sS --max-time 10 http://127.0.0.1:3302/main.dart.js | sha256sum | cut -c1-16)"
curl -sS --max-time 3 -o /dev/null -w "health %{http_code}\n" http://127.0.0.1:3302/health; ps -p $(cat ~/l9-wr-run/api.pid) -o pid=,etime=
