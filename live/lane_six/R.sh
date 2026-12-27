cd /tmp/lane_six; timeout 80 bash -c '. ./r1.sh; r1 "$@"' _ "$@" > r.$1 2>&1; tail -1 r.$1
