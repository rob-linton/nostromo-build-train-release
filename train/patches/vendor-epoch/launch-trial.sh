#!/bin/bash
# launch-trial.sh <same|changed> <commit> [--go]: one ordinary row whose one step is trial.sh. Without --go it prints the launch only.
set -eu; cd "$(dirname "$0")"; m=$1 h=$2
st="T:a302-$m|( d=\$(mktemp -d); echo $(gzip -9c trial.sh | base64 -w0) | base64 -d | gunzip > \$d/t.sh; echo $(gzip -9c vendor_epoch.py | base64 -w0) | base64 -d | gunzip > \$d/s.py; @TL@ bash \$d/t.sh $m \$d/s.py; r=\$?; rm -f \$d/t.sh \$d/s.py; rmdir \$d; exit \$r )"
echo "launch a302${m:0:1} at $h: $(printf %s "$st" | wc -c) bytes"
[ "${3:-}" = --go ] || exit 0
systemd-run --user --collect --quiet --unit="a302-$m-$(date +%s)" --setenv="SLOTPICK_TAGHINT=a302${m:0:1} pairwatch" --setenv=SLOTPICK_DB=1 --setenv=L6_ENV_U=1 -p "StandardOutput=append:$HOME/train-v3/a302-$m.out" -p "StandardError=append:$HOME/train-v3/a302-$m.out" bash /tmp/lane_six/queue-X-l1-rows-run.sh "a302${m:0:1}" "$h" "$st"
