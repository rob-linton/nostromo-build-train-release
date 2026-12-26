# . this ; rt <old step file> <old40> <new40> <new stem>: same steps on a new head, then bar check. L6 26 Dec
rt(){ local f=$1 o=$2 n=$3 s=$4 t; t=/tmp/lane_six/s-$s-${n:0:8}.txt; [ ${#o} = 40 ] && [ ${#n} = 40 ] || { echo BAD-SHA; return 1; }
 local os=$(basename $f .txt); os=${os#s-}; os=${os%-*}; sed "s/$o/$n/g; s/${o:0:8}/${n:0:8}/g; s/\b$os\b/$s/g" $f > $t; echo "$t lines $(wc -l < $t) left-old $(grep -c ${o:0:8} $t) spliced $(grep -oE "${n:0:8}[0-9a-f]{1,32}" $t | grep -vc "^$n$")"; timeout 60 bash /tmp/lane_six/bar-check.sh $n $t 2>&1 | grep -vi ' ok' | head -8; }
