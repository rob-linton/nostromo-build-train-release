# . this ; row <N> "<purpose>" <sha> <stem> <spec>... : step file (nxrow.py) + launch in a free slot. L6 26 Dec
cd /tmp/lane_six; . /tmp/lane_six/mkf.sh
row(){ local N=$1 P=$2 H; H=$(git -C /home/reviewer/src/sample_project6 rev-parse "$3") || return; local st=$4; shift 4; (cd /tmp/lane_six; python3 -I nxrow.py $H $st "$@" 2>&1 | tail -1); [ -s /tmp/lane_six/s-$st-${H:0:8}.txt ] || { echo "NO-STEPS $st"; return; }; cd /tmp/lane_six; mkf $N "$P" $H $st > /tmp/lane_six/mkf.out 2>&1; head -1 /tmp/lane_six/mkf.out; }
