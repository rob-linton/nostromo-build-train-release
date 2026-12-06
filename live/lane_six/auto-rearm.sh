#!/bin/bash
# auto-rearm.sh guard|sampler (L6 7 Dec 19:5xZ, XO): one-shot. guard: wait for GUARD-END in trial4/guard-rearm21.out, then start
# l6-ord-guard rearm22 (50 min). sampler: wait for l6-ord-sampler (sampler17) to go inactive, then start sampler18 (60 min). Polls 10 s.
set -u; K=$1
if [ "$K" = guard ]; then
  until grep -q GUARD-END /tmp/lane_six/trial4/guard-rearm21.out 2>/dev/null; do sleep 10; done
  until ! systemctl --user is-active -q l6-ord-guard; do sleep 5; done
  systemctl --user reset-failed l6-ord-guard 2>/dev/null; T=$(date +%s)
  systemd-run --user --unit l6-ord-guard -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/trial4/guard.sh $T > /tmp/lane_six/trial4/guard-rearm22.out 2>&1"
  echo "$(date -u +%FT%TZ) L6 auto-rearm: l6-ord-guard rearm22 (50 min, T0 $T) at rearm21 GUARD-END" >> /tmp/lane_six/CHANGES.txt
  echo "REARMED guard rearm22 $(date -u +%TZ) T0=$T"
else
  until ! systemctl --user is-active -q l6-ord-sampler; do sleep 10; done
  systemctl --user reset-failed l6-ord-sampler 2>/dev/null
  systemd-run --user --unit l6-ord-sampler -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/trial4/sampler.sh > /tmp/lane_six/trial4/sampler18.out 2>&1"
  echo "$(date -u +%FT%TZ) L6 auto-rearm: l6-ord-sampler sampler18 (60 min) at sampler17 end" >> /tmp/lane_six/CHANGES.txt
  echo "REARMED sampler sampler18 $(date -u +%TZ)"
fi
