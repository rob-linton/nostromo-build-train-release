# rw.sh "<row logs by name with sha8>" <loops of ~14 s, max 15>: waits until ONE more of the named rows has ended than at the start; prints rc lines
cd /tmp/lane_six; L=""; for x in $1; do L="$L ~/review_lane/detached/$x.log"; done
c(){ bash rlog.sh "grep -hE '^DETACHED-END' $L 2>/dev/null" | grep -c '^DETACHED-END'; }
a=$(c); for i in $(seq ${2:-14}); do read -t 10 -r _ < <(sleep 10); b=$(c); [ "$b" != "$a" ] && break; done
bash rlog.sh "for f in $L; do echo \"# \$(basename \$f)\"; grep -hE '^== rc=|^DETACHED-END|^ +Summary|^PASSED=[0-9]' \$f 2>/dev/null | sort -u | cut -c1-120; done"; date
