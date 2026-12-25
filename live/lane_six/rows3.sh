# rows3.sh "<stem-sha prefixes>": one line per newest log
bash /tmp/lane_six/rlog.sh 'for t in '"$1"'; do f=$(ls -t $t*.log 2>/dev/null|head -1); [ -n "$f" ] || { echo "none $t"; continue; }; echo "$f ok=$(grep -acE "^== rc=0" $f) $(grep -aE "^== rc=[^0]|^DETACHED-END" $f | tr "\n" " " | cut -c1-330)"; done; uptime'
