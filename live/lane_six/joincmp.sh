# joincmp.sh <old40/8> <joined>: lines the joined head removes from / adds to main that the old head did not (must be empty for a carry)
cd /home/reviewer/src/sample_project6; M=${3:-refs/l6o/mainnow}; P=$1; J=$2; b=$(git merge-base $M $P); jb=$(git merge-base $M $J)
d(){ git diff $1 $2 | grep -E "^$3[^$4]" | sort; }
echo "-- removed only by the join:"; comm -13 <(d $b $P - -) <(d $jb $J - -) | cut -c1-200 | head -${4:-12}; echo "-- added differently:"; comm -3 <(d $b $P '\+' +) <(d $jb $J '\+' +) | cut -c1-200 | head -${4:-12}
