# mkf.sh: . this; mkf <N> "<purpose>" <sha40> <stem> [wanted slot] : like mk, but a slot that has a live row is never taken (L6 26 Dec, after 4 rows waited behind others)
. /dev/stdin <<<"$(sed -n '/^mk ()/,/^}/p' /tmp/lane_six/mk.sh)"
LIVE=" $(bash /tmp/lane_six/live.sh 2>/dev/null | awk 'NR>1{print $1}' | grep -oE '[a-z0-9]+$' | tr '\n' ' ') "
touch /tmp/lane_six/slots.given; LIVE="$LIVE$(awk -v n=$(date +%s) 'n-$1<300{print $2}' /tmp/lane_six/slots.given | tr '\n' ' ') "
mkf(){ local w=${5:-} s; for s in $w 9 8 2e 2m 2o 2p 2r 2u 2y 2z 4c 4h 4i 4j 4m 4n 2s 2t 4a 4e 4q 4r 5 2c 2d 2j 2k 2l 2n 2q 2v 2w 2x 4f 4g 4k 4l 4o 4p 4s 4t 4u 4v 4w 6 7 1 3 4; do [[ $LIVE == *" $s "* ]] || { LIVE="$LIVE$s "; echo "$(date +%s) $s" >> /tmp/lane_six/slots.given; echo "slot $s"; mk "$1" "$2" "$3" "$4" "$s"; return; }; done; echo NO-FREE-SLOT; }
