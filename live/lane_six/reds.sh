#!/bin/bash
# L6 24 Dec: reds.sh <full tag>... : red steps, failed test names once, and the panic text (cut), without the echoed step scripts
for t in "$@"; do echo "#### $t"; bash /tmp/lane_six/rlog.sh "cd ~/review_lane/detached; grep -vE '^(grep|cd|export|: ) ' $t.log | awk '/^== rc=[1-9]/{print} / FAIL \\[/{s=\$0; sub(/.*\\) /,\"\",s); if(!(s in f)){f[s]=1; print \"FAIL \" s}} /^test .* FAILED\$/{if(!(\$0 in f)){f[\$0]=1; print}} /panicked at/{k=\$0; sub(/.*backend\\//,\"\",k); if(!(k in p)){p[k]=1; print \"  @\" k; n=3}; next} n>0{n--; print \"    \" substr(\$0,1,330)}'"; done
