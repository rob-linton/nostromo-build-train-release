D=$HOME/review_lane/detached; for s in a71953c6 446a8e13 90784ba1 22cc7680 12f71c84 c4e6a134 b362d224 9dba3db6 708715f1 5685f955 aa086d66; do r=0 q=0 e=0 c=0
 for L in $D/*-$s-*.log; do [ -f "$L" ] || continue; if grep -q '^NOT-RUN' $L; then c=$((c+1)); elif grep -q '^DETACHED-END' $L; then e=$((e+1)); elif grep -q 'REMOTE-RUN START' $L; then r=$((r+1)); else q=$((q+1)); fi; done
 echo "$s $r $q $e $c"; done
