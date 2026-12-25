#!/bin/bash
# L6 25 Dec: st.sh: one look: lifted PRs still open, rows of the watch list, keep folder
cd /tmp/lane_six; for n in ${PRS:-19738 19831 19851 19798 19861 19783 19876 19775 19799 19805 19832 19804 19816 19828 19874 19897 19809 19863}; do gh api repos/ExampleOrg/sample_project/pulls/$n -q '"\(.number) \(if .merged then "MERGED" else .state end) \(.head.sha[0:8])"'; done | paste -sd' ' | fold -w 200
bash rlog.sh "for f in ${ROWS:-l8ci l8cl l8ct l8cu l8cv l8cw l8cy l8da l8db l8dc l8dd}; do g=\$(ls -t \$f-*.log 2>/dev/null | head -1); echo \"\$g \$(grep -aE '^== rc' \$g | cut -c4-80 | tr '\n' ';') \$(grep -ac DETACHED-END \$g)\"; done; ls ~/review_lane/keep/l4-move; uptime" | grep -v '^l8.*-[0-9a-f]\{8\}-.*s1417'
