#!/bin/bash
# arm-after.sh <host> <PR:head40>...: L9. Wait until no hostselchain-par-l9.sh runs for <host>, then arm each in turn (log run-<PR>-par.log).
H=${1:?host}; shift; cd /var/tmp/example-lane/arm_worker
for x in "$@"; do p=${x%%:*}
  sleep 30; while pgrep -f "hostselchain-par-l9.sh $H " >/dev/null; do sleep 15; done
  [ -f run-$p-par.log ] && cp -p run-$p-par.log run-$p-par.log.prev-$(date -u +%H%M%S)
  bash hostselchain-par-l9.sh $H "$x" 2>&1 | tee run-$p-par.log >/dev/null
done
