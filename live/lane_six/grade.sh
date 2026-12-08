# grade.sh <tag>...: fetch each row's full host log and grade it per step (grade.py)
cd /var/tmp/example-lane/rr; for t in "$@"; do timeout 60 bash poll-detached.sh $t 20000 2>/dev/null > /tmp/lane_six/rg.$t; python3 -I /tmp/lane_six/grade.py /tmp/lane_six/rg.$t $t; done
