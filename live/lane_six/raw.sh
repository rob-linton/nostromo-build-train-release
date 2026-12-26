#!/bin/bash
# raw.sh <sha8> <stem> [lines]: the errors out of a row's raw outputs (no step text). L6 27 Dec
bash /tmp/lane_six/rlog.sh "for f in \$(ls ~/review_lane/raw/named/$1-$2-*.out); do echo \"## \$(basename \$f)\"; grep -aE '^ *FAIL|Summary|^error(\\[|:)' \$f | sort -u | cut -c1-260 | head -12; grep -aE -A${3:-6} '^error\\[|panicked at' \$f | cut -c1-500 | head -40; done"
