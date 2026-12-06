#!/bin/bash
# start-hold.sh <on|off|status|dry> [slots...]  (L9 2 Dec ~22:0xZ, XO order: quiet worker_a for L6's 7002208b rehearsal, load5 <= 50)
# A pick-time avoid (pick-pause.sh) does not stop rows ALREADY queued on a host's slots from starting. This holds STARTS: on each named
# worker_a slot a `bvm hold` placeholder (lane union, purpose l9-starthold-<S>) goes to the FRONT of the queue; the running holder
# finishes normally, then the placeholder takes the slot and the queued waiters stay queued. off = release (the next waiter starts).
# Refuses slot 1E (the rehearsal's) and any slot whose first waiter is prio (a cut-33 red-fix row). Default slot list = the last `on`.
# Host side: lane-fleet/starthold/remote.sh (self-test starthold/selftest.sh: 6 PASS 2 Dec 21:5xZ). One CHANGES line per on/off.
set -u; A=${1:?on|off|status|dry}; shift; H=worker_a; B=/var/tmp/lane-fleet; ST=$B/starthold/SLOTS; C=/var/tmp/l8-buildnode_b/CHANGES.md
S="$*"; [ -z "$S" ] && S=$(cat $ST 2>/dev/null); [ -n "$S" ] || { echo "no slots"; exit 2; }
S=$(tr a-z A-Z <<< "$S")
check() {   # prints "<slot> OK|REFUSE <why>" from the live queue files
  bash $B/bh.sh $H run "for s in $S; do L=~/locks/BUILD-VM-IN-USE-\$s.lock; [ \$s = 1E ] && { echo \"\$s REFUSE rehearsal slot\"; continue; }
    w=\$(grep -m1 '^WAITING ' \$L | grep -oE '\"lane\":\"[^\"]*\"|remote-run [0-9a-f]{8}' | paste -sd' ')
    case \"\$w\" in *'\"lane\":\"prio\"'*) echo \"\$s REFUSE first waiter is prio (\$w)\";; *) echo \"\$s OK holder=\$(grep -m1 '^HOLDER ' \$L | grep -oE 'remote-run [0-9a-f]{8}' | cut -c12-) first=\${w:-none} waiting=\$(grep -c '^WAITING ' \$L)\";; esac; done" 2>/dev/null; }
case $A in
  dry) check; echo "DRY: nothing changed";;
  on) o=$(check); echo "$o"; echo "$o" | grep -q REFUSE && { echo "REFUSED: drop those slots and re-run"; exit 3; }
      bash $B/bh.sh $H run 'mkdir -p ~/l9-starthold && cat > ~/l9-starthold/bvm.sh' < $B/starthold/bvm.sh
      bash $B/bh.sh $H run 'cat > ~/l9-starthold/remote.sh' < $B/starthold/remote.sh
      r=$(bash $B/bh.sh $H run "bash ~/l9-starthold/remote.sh on $S" 2>&1); echo "$r"; echo "$S" > $ST
      echo "- (L9 $(date -u +%H:%MZ) 2 Dec, XO order) START-HOLD ON worker_a slots: $S (placeholder bvm hold at the front of each queue; running holders finish, waiters stay queued) for L6's 7002208b rehearsal (load5 <= 50). $(grep -c '^ON ' <<< "$r") placed. Revert: bash /var/tmp/lane-fleet/start-hold.sh off" >> $C;;
  off) r=$(bash $B/bh.sh $H run "bash ~/l9-starthold/remote.sh off $S" 2>&1); echo "$r"
      echo "- (L9 $(date -u +%H:%MZ) 2 Dec) START-HOLD OFF worker_a slots: $S ($(grep -c '^OFF ' <<< "$r") released; queued waiters start as normal)" >> $C;;
  status) bash $B/bh.sh $H run "bash ~/l9-starthold/remote.sh status $S" 2>&1;;
esac
