p=$1; case "$p" in ''|*[!0-9]*) exit 0;; esac
d=/home/builduser/locks/redis-$p; [ -d $d ] || mkdir -p $d 2>/dev/null
# AOF on, as ci.yml's "Enable and verify Redis AOF": sample_storage degrades the async PUT WAL to sync PG
# commits when appendonly != yes, and the WAL tests then refuse (COULD NOT LOOK). XO 2 Dec 04:5xZ.
if redis-cli -p "$p" ping >/dev/null 2>&1; then
  [ "$(redis-cli -p "$p" config get appendonly | tail -1)" = yes ] && exit 0
  redis-cli -p "$p" config set dir "$d" >/dev/null; redis-cli -p "$p" config set appendfsync no >/dev/null; redis-cli -p "$p" config set appendonly yes >/dev/null; exit 0
fi
exec 9>"/home/builduser/locks/slot-redis-$p.flock"; flock 9
redis-cli -p "$p" ping >/dev/null 2>&1 && exit 0
redis-server --port "$p" --bind 127.0.0.1 --databases 64 --save "" --appendonly yes --appendfsync no --dir "$d" --daemonize yes >/dev/null
for i in 1 2 3 4 5 6 7 8 9 10; do redis-cli -p "$p" ping >/dev/null 2>&1 && exit 0; sleep 0.3; done
