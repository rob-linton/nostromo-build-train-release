#!/bin/bash
# PACKAGE 3 (XO 23 Dec 12:35Z, observer refined trigger): cut from the FIRST main tip containing #89079 (its merge commit);
# if #89079 has not merged by 13:15:00Z (00:15 AEDT), cut from the newest main tip then, CSV-export row known red (#89079).
set -u; cd /home/reviewer/src/sample_project6 || exit 9
DL=$(date -u -d '2026-12-23 13:15:00' +%s); m=; why=
while :; do
  P=$(grep -oE '^[0-9]{5}$' /tmp/lane_six/pkg3-pr.txt 2>/dev/null | head -n1); P=${P:-19079}
  r=$(timeout 30 gh pr view $P --json state,mergeCommit --jq '.state+" "+(.mergeCommit.oid // "")' 2>/dev/null)
  if [ "${r%% *}" = MERGED ] && [[ "${r#* }" =~ ^[0-9a-f]{40}$ ]]; then m=${r#* }; why="first main tip with #$P (merge commit)"; break; fi
  if [ $(date +%s) -ge $DL ]; then m=$(timeout 30 git ls-remote origin refs/heads/main | awk '{print $1}'); why="deadline 13:15Z, #${P:-19079} not merged: CSV-export row known red on main (#89079)"; break; fi
  sleep 30
done
[[ "$m" =~ ^[0-9a-f]{40}$ ]] || { echo "PKG3-NO-SHA r=$r"; exit 2; }
s8=${m:0:8}; echo "$(date -u +%TZ) PKG3 TIP $m ($why)"
for p in 19079 19081 19082 19084 19089 ${P:-}; do
  st=$(timeout 30 gh api "repos/ExampleOrg/sample_project/pulls/$p" --jq '.state+" merged="+(.merged|tostring)+" mc="+(.merge_commit_sha // "")' 2>/dev/null)
  mc=$(echo "$st" | grep -oE 'mc=[0-9a-f]{40}' | cut -c4-); inn=NOT-IN
  if echo "$st" | grep -q 'merged=true' && [ -n "$mc" ]; then c=$(timeout 30 gh api "repos/ExampleOrg/sample_project/compare/$mc...$m" -q .status 2>/dev/null); case "$c" in identical|ahead) inn=IN;; esac; fi
  echo "SHEET #$p $inn ($st)"; done
cd /tmp/lane_six || exit 9
sed -e "s/952a3bffb6058a7c01a28a2791e3b2ce4b02e5b9/$m/g" -e "s/a95de0ec/$s8/g" s-l6pkd-a95de0ec.txt > s-l6pkd-$s8.txt
[ "$s8" = a95de0ec ] || [ "$(grep -c a95de0ec s-l6pkd-$s8.txt)" = 0 ] || { echo PKG3-RETARGET-FAIL; exit 3; }
[ "$(grep -oE "${s8}[0-9a-f]{32}" s-l6pkd-$s8.txt | grep -cx "$m")" = 2 ] && [ "$(wc -l < s-l6pkd-$s8.txt)" = 3 ] || { echo PKG3-STEP-BAD; exit 3; }
d=$(bash /tmp/lane_six/live-dup-check.sh $s8 l6pkd 2>&1 | tail -n1); [ "$d" = DUP-NONE ] || { echo "PKG3-DUP $d"; exit 4; }
N=; for n in $(seq 10390 10399); do [ -e postcut-rows-$n.sh ] || systemctl --user cat l6-launch-$n >/dev/null 2>&1 || { N=$n; break; }; done
[ -n "$N" ] || { echo PKG3-NO-N; exit 4; }; LL=/tmp/lane_six/postcut-rows-$N.sh
lab="PACKAGE 3 cut at main $s8 ($why): sampleci amd64 deb no-LTO + chat web"
{ head -n 44 postcut-rows-5860.sh; cat pick-no-ol.snip; echo "export SLOTPICK_CRIT=1"
  echo "( mapfile -t S < /tmp/lane_six/s-l6pkd-$s8.txt; test \${#S[@]} = 3 || exit 1; lr $m l6pkd 1 \"$lab\" \"\${S[@]}\" </dev/null ) &"; echo wait; } > $LL
sed -i "1s|.*|# PURPOSE $N (L6 $(date -u +%d' Dec '%H:%MZ)): PACKAGE 3 deb at main $s8 ($why), CRIT|" $LL
sed -n 2p $LL | grep -q '^set -u; RR=' && [ "$(grep -c '^pick()' $LL)" = 2 ] && bash -n $LL || { echo PKG3-LAUNCHER-BAD; exit 5; }
cp -p mon.conf mon.conf.bak-pkg3-$(date -u +%Y%m%dT%H%M%SZ); echo "TAGS=\"\$TAGS|l6pkd-$s8\"" >> mon.conf; bash -n mon.conf || { echo PKG3-MONCONF-BAD; exit 6; }
systemd-run --user --unit=l6-launch-$N --collect -p WorkingDirectory=/var/tmp/example-lane/rr bash $LL 2>&1 | tail -n1
echo "$(date -u +%TZ) PKG3 LAUNCHER $N started"
for i in $(seq 1 60); do g=$(grep -aE "LAUNCHED l6pkd-$s8 " /var/tmp/example-lane/rr/placements.log | tail -n1); [ -n "$g" ] && break; sleep 15; done
echo "PLACED: ${g:-none after 15 min}"; journalctl --user -u l6-launch-$N --no-pager 2>/dev/null | tail -n 5
echo "$(date -u +%FT%TZ) L6 PKG3 launcher $N tag l6pkd-$s8 at $m ($why); mon.conf +l6pkd-$s8" >> /home/reviewer/src/sample_project6/CHANGES-l6.txt
