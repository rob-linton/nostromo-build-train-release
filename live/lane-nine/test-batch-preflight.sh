#!/bin/bash
# test-batch-preflight.sh: XO 3 Dec batched train, review HIGH 1. Stub gh + ci-grade; a chain file of 4 members, tail = member 4.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0; S=${S:-/var/tmp/lane-nine/batch-preflight.sh}
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
mkdir -p $T/u $T/ok; h() { printf '%040d' "$1"; }; tr() { printf '%s%039d' "$1" 0; }   # distinct 12-char prefixes per member
for i in 1 2 3 4; do echo "10$i $(h $i) $(tr $i) sim$i" >> $T/u/chain-integration.txt; echo r > $T/ok/$(h $i); done
TT=$(tr 3 | cut -c1-12)   # tail = member 3 (prefix 103), member 4 is outside this batch
cat > $T/gh <<G
#!/bin/bash
q=\$3; case "\$*" in *statusCheckRollup*) cat $T/ci-\$q 2>/dev/null || echo GREEN; exit;; esac
st=OPEN; [ -e $T/merged-\$q ] && st=MERGED; hd=\$(printf '%040d' \${q#10}); [ -e $T/moved-\$q ] && hd=ffffffffffffffffffffffffffffffffffffffff
echo "{\"state\":\"\$st\",\"isDraft\":false,\"baseRefName\":\"integration/ExampleOrg-agents\",\"headRefOid\":\"\$hd\",\"labels\":[]}"
G
printf '#!/usr/bin/env python3\nimport sys; print(sys.stdin.read().strip())\n' > $T/ci; chmod +x $T/gh $T/ci
printf '#!/bin/bash\ncat > %s/mig-stdin; echo "$*" > %s/mig-args; cat %s/mig-out 2>/dev/null || echo MIG-OK\n' $T $T $T > $T/mig; chmod +x $T/mig
E="UNION_DIR=$T/u AM_GH=$T/gh AM_CIGRADE=$T/ci AM_OK_DIR=$T/ok AM_BATCHMIG=$T/mig"
o=$(eval "$E bash $S 101 $TT"); ok "all later members good -> BATCH-OK 2 (#102 #103; #104 outside the batch)" '[ "$o" = "BATCH-OK 2 #102 #103" ]'
touch $T/moved-103; o=$(eval "$E bash $S 101 $TT"); rc=$?; rm -f $T/moved-103
ok "a later member whose head moved breaks the batch" '[ $rc = 1 ] && grep -q "BATCH-BROKEN #103 head moved" <<<"$o"'
rm $T/ok/$(h 2); o=$(eval "$E bash $S 101 $TT"); rc=$?; echo r > $T/ok/$(h 2)
ok "a later member without a receipt breaks the batch" '[ $rc = 1 ] && grep -q "BATCH-BROKEN #102 no grading receipt" <<<"$o"'
echo RED > $T/ci-102; o=$(eval "$E bash $S 101 $TT"); rc=$?; rm -f $T/ci-102
ok "a later member with CI not GREEN breaks the batch" '[ $rc = 1 ] && grep -q "BATCH-BROKEN #102 CI RED" <<<"$o"'
o=$(eval "$E bash $S 101 ffffffffffff"); rc=$?
ok "a tail no longer in the chain breaks the batch" '[ $rc = 1 ] && grep -q "no longer in the chain" <<<"$o"'
o=$(eval "$E bash $S 103 $TT"); ok "the tail member itself (no later members) -> BATCH-OK 0" '[ "$o" = "BATCH-OK 0" ]'
o=$(eval "$E bash $S 101 $TT"); ok "the migration check gets P, its head and the later members on stdin" '[ "$(cat $T/mig-args)" = "101 $(h 1)" ] && [ "$(cat $T/mig-stdin)" = "$(printf "102 %s\n103 %s" $(h 2) $(h 3))" ]'
echo "BATCH-BROKEN #103 MIGRATION-ORDER BAD 20261202010000 not above max 20261202090100 (dropped from the queue: its owner renumbers)" > $T/mig-out
o=$(eval "$E bash $S 101 $TT"); rc=$?; ok "a migration BAD breaks the batch before anything lands" '[ $rc = 1 ] && grep -q "BATCH-BROKEN #103 MIGRATION-ORDER BAD" <<<"$o"'
: > $T/mig-out; o=$(eval "$E bash $S 101 $TT"); rc=$?; ok "a silent migration check fails closed" '[ $rc = 1 ] && grep -q "printed nothing" <<<"$o"'; rm -f $T/mig-out
[ $bad = 0 ] && echo TEST-BATCH-PREFLIGHT PASS || echo TEST-BATCH-PREFLIGHT FAIL; exit $bad
