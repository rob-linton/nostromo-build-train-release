#!/bin/bash
# fixture: $1 = placed.sh to test. DUP-NOT-LAUNCHED -> duplicate; other words unchanged.
. "$1"; f=0
t(){ local w; w=$(l6_why "$2"); [ "$w" = "$1" ] && echo "ok $1" || { echo "FAIL want $1 got $w :: $2"; f=$((f+1)); }; }
t duplicate " WHOLE: DUP-NOT-LAUNCHED l6uv16420 75ab3598: every test is already green or running at this head"
t duplicate "DUP-NOT-LAUNCHED l6uv16420 75ab3598: every test"
t duplicate "TL-DUP none 640f0878"
t refused "DETACHED-LAUNCH rc=1 tag=x"
t head-moved "SKIP #85377 x: head now 'e'"
t not-due "TL-NOTDUE x"
t error "q launch failed rc=2: boom"
t error "MYDUP-NOT-LAUNCHEDX"
l=$(l6_first "noise line
 WHOLE: DUP-NOT-LAUNCHED l6uv16420 75ab3598: x"); case "$l" in *DUP-NOT-LAUNCHED*) echo "ok first";; *) echo "FAIL first: $l"; f=$((f+1));; esac
echo "fails=$f"; exit $f
