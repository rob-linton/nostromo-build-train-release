#!/bin/bash
# L6 24 Dec (XO): al2.sh <sha> ...: calls of label_floor::answer_label with TWO arguments in a head that main does not have (they break main's compile once #89441 is in)
cd /home/reviewer/src/sample_project6; M=$(git rev-parse refs/l2sim/main-now)
two(){ git grep -hE -A3 'label_floor::answer_label\(|[^.a-z_]answer_label\((&)?(state|lake|self|s\.)' $1 -- backend | tr -d '\n' | grep -oE 'answer_label\([^()]*\)' | sed 's/, *)/)/' | awk -F, 'NF==2' | sort | uniq -c; }
for h in "$@"; do a=$(two $h | awk '{s+=$1} END{print s+0}'); b=$(two $M | awk '{s+=$1} END{print s+0}'); echo "${h:0:8} two-arg=$a main=$b"; done
