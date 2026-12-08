#!/bin/bash
# hold-lift.sh (L6 8 Dec; XO 13:5xZ with L9's terms): lifts (stops) ONLY the named l6-autocover-hold-<PR> units. Every 60 s, per PR:
#   signed ($OK/<head40> exists), head moved, PR closed or merged -> lift; for a PR with a tl tag also: its scoped tl ended red or NOT-RUN -> lift.
# An unreadable head, state or host is never a reason to lift. Log: /tmp/lane_six/hold-lift.log
OK=$1; C=/home/reviewer/src/sample_project6; P=/var/tmp/example-lane/rr/placements.log; LG=/tmp/lane_six/hold-lift.log
SET="16054:daf75308:l4tls16054 16057:f200c1f8:l4tls16057 15442:86c2c675: 15384:e88a31af: 15948:81ca5325: 15816:cc2ef58c: 15967:cc03f435: 15962:e83d262f: 15045:25066bf7: 16046:cb4c78e3:l3tls16046 16037:fe33de3d:l5tls16037 16062:01082f0b:l4tls16062 16064:aa3ced96: 16042:95421553:l1tls16042 16029:6c7f9dd1:l2tls16029 16026:5be793d5:l8tls16026 16025:722ace79:l4tls16025 16060:79bf6dcd:l1tls16060 15974:c03bf772:l3tls15974 15976:14b5e089:l3tls15976 15673:a54a1b97:l1tls15673 15660:4c79aeef:l4tls15660 15027:35285733: 16038:5de15a4b:l5tls16038 16067:4bb8f53a:l5tls16067 16030:9f6065ca:l3tls16030 16070:9a68fb57:l1tls16070 16020:3df5a637:l3tls16020 15659:a6f74ac6:l5tls15659 16071:a32dd46b:l1tls16071 16072:e132eef1:l4tls16072 16073:cb8f93e3:l3tls16073 16074:4bd4408d:l3tls16074"
say() { echo "$(date -u +%FT%TZ) $*" >> $LG; }
say "START ok-dir=$OK"
while :; do n=0; for x in $SET; do IFS=: read -r p h t <<< "$x"; u=l6-autocover-hold-$p; systemctl --user -q is-active $u || continue; n=$((n+1)); why=
  j=$(cd $C && timeout 30 gh pr view $p --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); H=${j%% *}; s=${j##* }
  if [ ${#H} = 40 ]; then
    if [ "${H:0:8}" != "$h" ]; then why="head moved to ${H:0:8}"; elif [ "$s" != OPEN ]; then why="PR is $s"; elif [ -n "$t" ] && [ -e "$OK/$H" ]; then why="signed"; fi
    if [ -z "$why" ] && [ -n "$t" ]; then L=$(grep -a "LAUNCHED $t-$h " $P | tail -n 1); if [ -n "$L" ]; then read -r _ _ _ ip sl _ <<< "$L"; [ "$ip" = 198.51.100.66 ] && o=worker_a || o=worker_b
      r=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $o run "f=~/review_lane/detached/$t-$h-$sl.log; grep -a '^DETACHED-END' \$f | tail -n 1; grep -a '^== rc=.* T:check-tests-lane' \$f | sort -u; echo READ-OK" 2>/dev/null </dev/null)
      if grep -q '^READ-OK' <<< "$r" && grep -q '^DETACHED-END' <<< "$r" && ! { [ "$(grep -c '^== rc=' <<< "$r")" = 1 ] && grep -q '^== rc=0 ' <<< "$r"; }; then why="scoped tl $t ended red or NOT-RUN ($(grep -m1 -E '^== rc=|^DETACHED' <<< "$r"))"; fi; fi; fi; fi
  [ -n "$why" ] && { systemctl --user stop $u; say "LIFTED $u: $why; now $(systemctl --user is-active $u)"; }; done
  [ $n = 0 ] && { say "END: no hold left"; exit 0; }; sleep 60; done
