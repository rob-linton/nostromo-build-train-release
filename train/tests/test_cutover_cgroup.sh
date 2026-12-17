#!/bin/bash
# test_cutover_cgroup.sh: cutover.sh stops a transient loop only when it is between rounds AND nothing else lives in its
# cgroup (observer 17 Dec 2026 21:20 AEDT: autocover.sh's setsid work stays in the cgroup but leaves the loop's tree).
# Temp dirs and own processes only: a stub systemctl names a fake cgroup whose cgroup.procs this test writes.
set -u; H=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d /tmp/cutover-cg.XXXX)
pass=0; fail=0; chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:200})"; fi; }
mkdir -p $T/bin $T/cg/fake.service; printf '#!/bin/bash\necho /fake.service\n' > $T/bin/systemctl; chmod +x $T/bin/systemctl
bash -c 'while :; do sleep 30; done' & loop=$!
setsid sleep 30 & stray=$!
trap 'pkill -P $loop 2>/dev/null; kill $loop $stray 2>/dev/null; rm -rf "$T"' EXIT
for i in $(seq 1 50); do [ -n "$(cat /proc/$loop/task/*/children 2>/dev/null)" ] && break; sleep 0.1; done
kid=$(cat /proc/$loop/task/*/children)
export PATH=$T/bin:$PATH CUTOVER_CGROOT=$T/cg CUTOVER_LIB=1
. $H/bin/cutover.sh
printf '%s\n%s\n' $loop $kid > $T/cg/fake.service/cgroup.procs
chk "the loop asleep is between rounds"                      '0' "$(between_rounds $loop; echo $?)"
chk "no strays: only the loop and its sleep in the cgroup"    ''  "$(cg_strays fake $loop)"
chk "quiet with no strays"                                    '0' "$(quiet fake $loop; echo $?)"
echo $stray >> $T/cg/fake.service/cgroup.procs
chk "a setsid process in the cgroup is a stray"               "$stray sleep*" "$(cg_strays fake $loop)"
chk "between_rounds alone does not see it (the old gap)"      '0' "$(between_rounds $loop; echo $?)"
chk "quiet refuses while the stray lives"                     '1' "$(quiet fake $loop; echo $?)"
mkdir -p $T/cg/fake.service/sub; echo $stray > $T/cg/fake.service/sub/cgroup.procs; printf '%s\n%s\n' $loop $kid > $T/cg/fake.service/cgroup.procs
chk "a stray in a sub-cgroup counts too"                      '1' "$(quiet fake $loop; echo $?)"
chk "no unit name: quiet is between_rounds alone"             '0' "$(quiet '' $loop; echo $?)"
rm -rf $T/cg/fake.service/sub; : > $T/cg/fake.service/cgroup.procs
chk "an empty or unreadable cgroup list is not quiet"          '1' "$(quiet fake $loop; echo $?)"
echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]
