c='echo "$(date -u +%TZ) memavail_kB=$(awk "/MemAvailable/{print \$2}" /proc/meminfo) load=$(cut -d" " -f1 /proc/loadavg) free_root=$(df --output=avail -BG / | tail -n 1) rows2h=$(pgrep -fc review_lane-2h)"'
for i in $(seq 1 240); do timeout 40 bash /var/tmp/lane-fleet/bh.sh worker_b run "echo $(printf '%s' "$c" | base64 -w0) | base64 -d | bash" 2>&1 | tail -n 1; sleep 60; done
