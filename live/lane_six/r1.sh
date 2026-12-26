# r1.sh: rows without a pipe, so that every row gets its own slot
cd /tmp/lane_six; . ./mkf.sh
r1(){ local N=$1 P=$2 H st=$4; H=$(git -C /home/reviewer/src/sample_project6 rev-parse "$3") || return; shift 4; python3 -I nxrow.py $H $st "$@" > nxrow.out 2>&1; [ -s s-$st-${H:0:8}.txt ] || { echo "NO-STEPS $st $(tail -1 nxrow.out|cut -c1-200)"; return; }; mkf $N "$P" $H $st > mkf.$N 2>&1; echo "$N $st $(head -1 mkf.$N)"; }
