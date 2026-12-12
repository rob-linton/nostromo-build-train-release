#!/bin/bash
# wait for a signer gap (last round line "done", no signer python), then restart train-signer.service; read back.
cd /var/tmp/lane-nine
for i in $(seq 1 240); do
  if bash between-rounds.sh; then
    echo "$(date -u +%TZ) gap; restarting train-signer.service"; systemctl --user restart train-signer.service; echo "restart rc=$?"
    sleep 5; systemctl --user show train-signer.service -p MainPID,ActiveState,NRestarts
    pgrep -af 'autosign-timer.sh' | cut -c1-160
    exit 0
  fi; sleep 5
done; echo "TIMEOUT no gap in 20 min"; exit 1
