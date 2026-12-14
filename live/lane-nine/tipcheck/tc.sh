#!/bin/bash
# tipcheck tc.sh: one advisory check of the NEWEST int tip on node_d buildnode_a (XO 14 Dec option (a); observer YES).
# Fetches the tip into dryG, ships it as a git bundle over pinned ssh (no token on the VM), and runs run.sh there
# under the VM's queue (scripts/build-vm-queue.sh `bvm run`, BUILD-VM-IN-USE.lock plus the legacy locks).
# Writes logs/<utc>-<tip8>.log and one JSON line per run to runs.jsonl. Exit: 0 green or same-tip-last-green, 4 same-tip-last-not-green, 1 red,
# 3 could not look (fetch, ssh, queue).
set -u
. "${TC_CLASS:-/var/tmp/lane-nine/tipcheck/tcclass.sh}"   # L9 14 Dec (observer 14:09 AEDT): LINT-ONLY vs RED
D=${TC_D:-/var/tmp/lane-nine/tipcheck}; G=/var/tmp/lane-nine/dryG.git   # TC_D, TC_CLASS: the fixture only
export GIT_OPTIONAL_LOCKS=0
export GIT_ALTERNATE_OBJECT_DIRECTORIES=/home/reviewer/src/sample_project/.git/objects:/home/reviewer/src/sample_project2/.git/objects:/home/reviewer/src/sample_project3/.git/objects:/home/reviewer/src/sample_project4/.git/objects:/home/reviewer/src/sample_project5/.git/objects
BR=${TC_BR:-int}   # L9 14 Dec (XO option (c)): main runs here too while node_a is under its 120 GiB floor
case $BR in int) REF=integration/ExampleOrg-agents ;; main) REF=main ;; *) echo "TC could-not-look: unknown TC_BR=$BR"; exit 3 ;; esac
HOST=contact-489077@example.invalid; KEYP=/nottracked/example-observer/ssh-node_d-buildnode_a-0720c8b.txt
LEG="/tmp/rb-slot1.lock /tmp/rb-slot2.lock /tmp/rb-slot3.lock /home/builduser/.train.lock"
VMBASE=696999f504   # the VM clone's HEAD (28 Sep): the first bundle's basis
KH=/var/tmp/lane-nine/bvm-known-hosts
S=/nonexistent/review/credential-helper-disabled
mkdir -p "$D/logs"

git -C "$G" fetch -q origin "+refs/heads/$REF:refs/l9/tc/$BR" || { echo "TC could-not-look: fetch"; exit 3; }
tip=$(git -C "$G" rev-parse "refs/l9/tc/$BR")
if [ -z "${FORCE:-}" ] && [ "$tip" = "$(cat "$D/last-run-$BR" 2>/dev/null)" ]; then if [ "$tip" = "$(cat "$D/last-exampleuserly-$BR" 2>/dev/null)" ]; then echo "TC same tip ${tip:0:8} (last verdict LINT-ONLY (clippy-workspace), not re-run; lint is swept at the cut)"; exit 0; elif [ "$tip" = "$(cat "$D/last-green-$BR" 2>/dev/null)" ]; then echo "TC same tip ${tip:0:8} (last verdict GREEN, not re-run)"; exit 0; else echo "TC same tip ${tip:0:8} (last verdict NOT GREEN, not re-run: still RED)"; exit 4; fi; fi
base=$(cat "$D/shipped-$BR" 2>/dev/null || echo "$VMBASE")
git -C "$G" merge-base --is-ancestor "$base" "$tip" || base=$VMBASE
git -C "$G" update-ref "refs/l9/tc/ship-$BR" "$tip"
rm -f "$D/ship-$BR.bundle"
if [ "$base" = "$tip" ]; then base=$(git -C "$G" rev-parse "$tip^"); fi   # a bundle is never empty: ship the tip's last commit again
git -C "$G" bundle create -q "$D/ship-$BR.bundle" "refs/l9/tc/ship-$BR" "^$base" || { echo "TC could-not-look: bundle"; exit 3; }
git -C "$G" show "$tip:scripts/build-vm-queue.sh" > "$D/bvm.sh" || exit 3

k=$(mktemp /var/tmp/lane-nine/.k.XXXXXX); chmod 600 "$k"; trap 'rm -f "$k"' EXIT
python3 "$S" get "$KEYP" --out - > "$k" 2>/dev/null || { echo "TC could-not-look: key"; exit 3; }
SSHO=(-i "$k" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$KH" -o ConnectTimeout=15 -o ServerAliveInterval=30)
ssh -n "${SSHO[@]}" "$HOST" 'mkdir -p ~/tipcheck' || { echo "TC could-not-look: ssh"; exit 3; }
scp -q "${SSHO[@]}" "$D/ship-$BR.bundle" "$D/run.sh" "$D/bvm.sh" "$HOST:tipcheck/" || { echo "TC could-not-look: scp"; exit 3; }

t0=$(date -u +%Y%m%dT%H%M%SZ); s0=$(date +%s)
log="$D/logs/$t0-${tip:0:8}.log"
# bvm's waiter leaves the queue when its stdin closes, so stdin stays open (a sleep we kill after) for the whole run.
exec 3< <(sleep 21600); spid=$!
ssh "${SSHO[@]}" "$HOST" "cd ~/tipcheck && HH=fsp-developer LN=developer FL=nostromo LA=L9 PU='tip-check $BR ${tip:0:8} (advisory, XO 14 Dec)' MI=60 BVM_LEGACY='$LEG' BVM_CMD='bash ~/tipcheck/run.sh $BR $tip' bash ~/tipcheck/bvm.sh run" <&3 > "$log" 2>&1
rc=$?
kill "$spid" 2>/dev/null; exec 3<&-
secs=$(( $(date +%s) - s0 ))
v=$(grep -aE '^TC-VERDICT ' "$log" | tail -n 1)
echo "$tip" > "$D/last-run-$BR"
case $v in "TC-VERDICT GREEN"*|"TC-VERDICT RED"*) echo "$tip" > "$D/shipped-$BR" ;; esac
case $v in "TC-VERDICT GREEN"*) echo "$tip" > "$D/last-green-$BR" ;; esac
cls=$(tc_class "${v:-}")
case $cls in LINT-ONLY) echo "$tip" > "$D/last-exampleuserly-$BR" ;; esac
tiers=$(awk '/^== rc=/{for(i=1;i<=NF;i++){if($i~/^tier=/)t=substr($i,6); if($i~/^secs=/)s=substr($i,6)}; sum[t]+=s} END{for(t in sum) printf "%s\"%s\":%d", (n++?",":""), t, sum[t]}' "$log")
disk=$(grep -aoE '^TC-DISK target=[0-9]*' "$log" | tail -n 1 | cut -d= -f2)
printf '{"utc":"%s","branch":"%s","tip":"%s","ssh_rc":%s,"secs":%s,"tier_secs":{%s},"target_bytes":"%s","verdict":"%s","class":"%s","log":"%s"}\n' \
  "$t0" "$BR" "$tip" "$rc" "$secs" "$tiers" "${disk:-}" "${v:-NO-VERDICT}" "$cls" "$log" >> "$D/runs.jsonl"
echo "TC ${tip:0:8} ${v:-NO-VERDICT rc=$rc} secs=$secs log=$log"
case $cls in LINT-ONLY) echo "TC $BR LINT-ONLY (clippy-workspace) ${tip:0:8}: not an int/main RED (observer 14:09 AEDT: lint is swept at cut points only)" ;; RED) echo "TC $BR RED ($(tc_reds "$v")) ${tip:0:8}" ;; esac
case $cls in GREEN|LINT-ONLY) exit 0 ;; RED) exit 1 ;; *) exit 3 ;; esac
