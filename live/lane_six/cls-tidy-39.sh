#!/bin/bash
# cls-tidy-39.sh <HHMMSS>: XO MINUTE (observer YES 23:4xZ): remove class-onething.txt '15295' (was line 56) and class-members.txt '15690' (was line 2), both merged.
# Exact-line removal; abort on any sha change or a line count other than 1 per file.
set -u; M=${1:?HHMMSS}; cd /var/tmp/example-lane/rr
until [ "$(date -u +%H%M%S)" -ge "$M" ]; do sleep 0.2; done
s(){ sha256sum "$1" | cut -c1-8; }
O=class-onething.txt; C=class-members.txt; so=$(s $O); sc=$(s $C)
[ "$(grep -cxE '15295( .*)?' $O)" = 1 ] || { echo "ABORT $O: '15295' line count $(grep -cxE '15295( .*)?' $O)"; exit 3; }
[ "$(grep -cxE '15690( .*)?' $C)" = 1 ] || { echo "ABORT $C: '15690' line count $(grep -cxE '15690( .*)?' $C)"; exit 3; }
S=$(date -u +%Y%m%dT%H%M%SZ); cp -p $O $O.bak-l6-tidy39-$S; cp -p $C $C.bak-l6-tidy39-$S
grep -vxE '15295( .*)?' $O > $O.tmp.$$; grep -vxE '15690( .*)?' $C > $C.tmp.$$
[ "$(s $O)" = $so ] && [ "$(s $C)" = $sc ] || { rm -f $O.tmp.$$ $C.tmp.$$; echo "ABORT sha changed at write"; exit 3; }
mv $O.tmp.$$ $O; mv $C.tmp.$$ $C; T=$(date -u +%FT%T.%3NZ)
echo "$T L6 class tidy 39 (XO MINUTE $M, observer YES): -15295 class-onething (merged 21:54:29Z), -15690 class-members (merged 21:43:21Z); backups *.bak-l6-tidy39-$S" >> CHANGES
echo "WROTE $T onething $so->$(s $O) $(grep -c . $O) lines; members $sc->$(s $C) $(grep -c . $C) lines; hits now: $(grep -cxE '15295( .*)?' $O)/$(grep -cxE '15690( .*)?' $C)"
