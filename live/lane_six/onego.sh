# onego.sh <num> "<purpose>" <sha40> <stem> <program|pkg:feat:test> <filter> [...pairs]  the file in ONE go on one database (cargo test), as main runs it
cd /tmp/lane_six; FEAT=$(python3 -c "import re;print(re.search(r\"^FEAT='([^']+)'\",open('/tmp/lane_six/nxrow.py').read(),re.M).group(1))")
N=$1 P=$2 H=$3 st=$4; shift 4; s8=${H:0:8}; f=s-$st-$s8.txt; : > $f; i=0
while [ $# -gt 0 ]; do case $1 in api_*) a="-p sample_project-api --features $FEAT --test $1";; *) IFS=: read p fe t <<< "$1"; a="-p $p --features $fe --test $t";; esac; fl="$2::"; [ "$2" = - ] && fl=""
echo "T:one-go-$i-$(echo ${2/#-/$1} | tr '_:,' '---' | cut -c1-44)|bash -o pipefail -c 'O=\$HOME/review_lane/raw/named/$s8-$st-$i.out; ../scripts/test-lane.sh cargo test --locked --no-fail-fast $a -- $fl --test-threads=1 > \$O 2>&1; r=\$?; grep -aE \"^test |DENY|ALLOW|HARNESS|^test result|^error\" \$O | cut -c1-200 | tail -n 100; exit \$r'" >> $f; i=$((i+1)); shift 2; done
timeout 60 bash -c '. ./mkf.sh; mkf "$@"' _ $N "$P" $H $st | tail -1
