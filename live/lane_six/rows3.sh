# rows3.sh "<stem-sha prefixes>": one line per newest log
bash /tmp/lane_six/rlog.sh 'for t in '"$1"'; do L=$(ls -t $t*.log 2>/dev/null|head -4); [ -n "$L" ] || { echo "none $t"; continue; }; for f in $L; do echo "$f ok=$(grep -acE "^== rc=0" $f) $(grep -aE "^== rc=[^0]|^DETACHED-END" $f | tr "\n" " " | cut -c1-330)"; done; done; uptime'
