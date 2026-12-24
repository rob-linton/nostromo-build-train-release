#!/bin/bash
# L6 24 Dec (observer): gatearm.sh <PR> <head40>: start the gate run (arm-par) by hand at once, once per head; must-contain changes do not wait for the 5-minute timer.
H=${2:?}; L=/var/tmp/example-lane/arm_worker/run-$1-par.log; grep -qs "head=${H:0:8}" $L && { echo "ALREADY #$1 ${H:0:8}"; exit 0; }
u=l6-arm-$1-$(date +%s); systemd-run --user --collect --unit=$u bash -c "cd /var/tmp/example-lane/rr && bash arm-par.sh worker_b $1 $H > /var/tmp/l6rd/arm-$1.log 2>&1" >/dev/null 2>&1; sleep 2; systemctl --user is-active -q $u && echo "GATE-RUN #$1 ${H:0:8} $u" || echo "NOT-STARTED #$1"
