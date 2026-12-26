#!/bin/bash
# the starter's own ordering block over six changes, first seen at 100 to 600. test_order.sh <autoarm.sh>
F=$1; T=$(mktemp -d); A=$T/a RR=$T/r LG=$T/log; mkdir -p $A $RR; : > $LG; h(){ printf "$1%.0s" $(seq 40); }
J=""; i=0; for x in "1 a ,hold," "2 b ,x," "3 c ,hold,x," "4 d ," "5 e ,hold," "6 f ,"; do set -- $x; i=$((i+100)); J+="$1 $(h $2) dev $3"$'\n'; printf '%s\t%s\t%s\n' $1 $(h $2 | cut -c1-8) $i >> $A/first-seen.tsv; done; J=${J%$'\n'}
echo "5 a crit change that is on hold" > $RR/crit-prs.txt
. <(sed -n '/^if \[ ! -e \$A\/OLDEST-FIRST-OFF \]/,/first-seen.tsv.*fi$\|mv \$aaFS.tmp \$aaFS; fi$/p' $F)
o=$(cut -d' ' -f1 <<< "$J" | tr '\n' ' '); n=$(awk '{print NF}' <<< "$J" | sort -u); rm -rf "${T:?}"; echo "  order: $o fields: $n"; [ "$o" = "5 2 4 6 1 3 " ] && [ "$n" = 4 ] && echo OK || echo "not the new order"
