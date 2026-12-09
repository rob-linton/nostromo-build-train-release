# stop-at-sleep.sh <pid>: wait (<=120 s) until the pick loop <pid>'s only child is "sleep 30" or "sleep 60" (fe loops) (between picks), then kill <pid>; read back.
p=$1; for i in $(seq 1 240); do c=$(ps -o args= --ppid $p 2>/dev/null); [ -z "$(ps -o pid= -p $p)" ] && { echo "GONE-ALREADY $p"; exit 0; }
  { [ "$c" = "sleep 30" ] || [ "$c" = "sleep 60" ]; } && { kill $p; sleep 1; ps -o pid= -p $p >/dev/null && echo "STILL $p" || echo "STOPPED $p $(date -u +%TZ)"; exit 0; }; sleep 0.5; done; echo "NO-SLEEP-WINDOW $p"
