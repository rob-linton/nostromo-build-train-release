# reds.sh <minutes>: red steps in logs that changed in the last N minutes, with the row's end state
bash /tmp/lane_six/rlog.sh "find . -maxdepth 1 -name '*.log' -mmin -$1 | sed 's#./##' | while read f; do r=\$(grep -aoE '^== rc=[1-9][0-9]* .*' \$f | cut -c4-90 | tr '\n' ' '); [ -n \"\$r\" ] && echo \"\${f%.log} \$(grep -ac '^DETACHED-END' \$f) \$r\"; done"
