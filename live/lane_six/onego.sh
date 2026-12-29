# onego.sh <num> "<purpose>" <sha40> <stem> <program|pkg:feat:test> <filter> [...pairs]  the file in ONE go on one database (cargo test), as main runs it
cd /tmp/lane_six; FEAT=$(python3 -c "import re;print(re.search(r\"^FEAT='([^']+)'\",open('/tmp/lane_six/nxrow.py').read(),re.M).group(1))")
N=$1 P=$2 H=$3 st=$4; shift 4; s8=${H:0:8}; f=s-$st-$s8.txt; : > $f; i=0
while [ $# -gt 0 ]; do O=/home/builduser/review_lane/raw/named/$s8-$st-$i.out; case $1 in api_*) a="-p sample_project-api --features $FEAT --test $2 -- --test-threads=1";; *) IFS=: read p fe t <<< "$1"; a="-p $p --features $fe --test $t -- --test-threads=1";; esac
echo "T:one-go-$i-$(echo ${2/#-/$1} | tr '_:,' '---' | cut -c1-44)|../scripts/test-lane.sh cargo test --locked --no-fail-fast $a > $O 2>&1; r=\$?; grep -aE \"^test |^ +test |DENY|ALLOW|HARNESS|PREMISE|^test result|^error\" $O | cut -c1-260 | tail -n 80; (exit \$r)" >> $f; i=$((i+1)); shift 2; done
timeout 60 bash -c '. ./mkf.sh; mkf "$@"' _ $N "$P" $H $st | tail -1
sleep 5; tail -1 /var/tmp/l6rd/launch-$N.log | cut -c1-260
