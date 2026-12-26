A () 
{ 
    systemd-run --user -q --unit l6-aa-$1-${2:0:8}-b -p RuntimeMaxSec=infinity -E ARM_PER_HOST=6 /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh $1:$2 > /tmp/lane_six/arm-$1-aa${2:0:8}.out 2>&1" < /dev/null && echo armed $1
}
