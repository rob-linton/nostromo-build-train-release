#!/bin/bash
# autoarm.sh (L6 9 Dec 23:1xZ, XO order; moved 23:1xZ to rr/autoarm/ for persistence, XO condition; root finding: nothing armed a new or moved head on its own). One pass:
# list OPEN non-draft PRs on main or integration/ExampleOrg-agents; skip a PR held by name (rr/HOLD-<PR>.txt or the exact `hold` label)
# and guest heads (author not in the fleet list: those go through arm-guest.sh); arm (arm-first-seq-noc.sh, which re-checks head and
# hold itself) every head with NO arm record at that head. Arm record = arm_worker/run-<PR>-par.log "ARM <PR> head=<h8>", or an
# /tmp/lane_six/arm-<PR>*.out "FS-ARM #<PR> <h8>", or a live l6-arm-<PR>* / l6-aa-<PR>-* unit. Adds no gate and no hold.
# AUTOARM_DRY=1: print what it would arm, start nothing. Log: rr/autoarm/autoarm.log (one line per placement and per skip).
# Off switch: the file rr/autoarm/AUTOARM-OFF (exists = the pass does nothing). Held by name: rr/HOLD-<PR>.txt, the exact `hold`
# label, or a PR listed in rr/autoarm/held-by-name.txt (observer ruling 23:13:22Z: #85311 until L8's answer).
# Guests (observer direction via XO 9 Dec 00:0xZ: NO head left unarmed, whoever the author): an author in rr/GUESTS, app/* or
# dependabot* is routed by guest_gate.py's own verdict for the head sha: GUEST -> arm-guest.sh (the host's guest lock) in a unit
# named l6-guestarm-<PR>-<h8>, the same name guest intake uses, so systemd refuses a second start of the same head; DENY/UNKNOWN ->
# logged SKIP with the gate's reason (no path may arm it). Not armed twice: skipped when guest-state/armed-<PR>-<h8> exists (intake
# or a pass of this script wrote it), when that unit is active, or when run-<PR>-par.log already has "ARM <PR> head=<h8>". The
# marker is written BEFORE the start and removed if the start fails or arm-guest.sh exits 4 (guest lock busy), so the next pass retries.
# At most one guest start per host per pass, only on a host whose guest lock is free now. Guest arms take no fleet arm place.
# LIMIT (XO/observer 23:14:58Z): a change whose base is another open change (a stack) is NOT listed; only bases main and
# integration/ExampleOrg-agents are. Right for now: main lands squashed, and a stacked head moves after its parent lands.
# Bound: at most FREE arm places per pass = ARM_PER_HOST(3) x ARM_HOSTS(1) minus the arm units already active (running or waiting).
set -u; C=/home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr; HA=/var/tmp/example-lane/arm_worker; X=/tmp/lane_six; A=$RR/autoarm; LG=/tmp/lane_six/aa-dry-guest.log   # X: arm-first-seq-noc.sh and the arm .out records stay where the arms write them
[ -e $A/AUTOARM-OFF ] && { echo "$(date -u +%FT%TZ) OFF ($A/AUTOARM-OFF exists)" >> $LG; exit 0; }
say() { echo "$(date -u +%FT%TZ) $*" | tee -a $LG; }
J=$(cd $C && timeout 120 gh pr list --state open --limit 2000 --json number,headRefOid,isDraft,baseRefName,author,labels \
  -q '.[] | select(.isDraft|not) | select(.baseRefName=="main" or .baseRefName=="integration/ExampleOrg-agents") | "\(.number) \(.headRefOid) \(.author.login) ,\([.labels[].name]|join(",")),"' 2>/dev/null) || { say "LIST-FAIL"; exit 2; }
[ -n "$J" ] || { say "LIST-EMPTY"; exit 2; }
live=$(systemctl --user list-units --no-legend --state=active 'l6-arm-*' 'l6-aa-*' 2>/dev/null | awk '{print $1}')
nact=$(grep -c . <<< "$live"); free=$(( ${ARM_PER_HOST:-3} * ${ARM_HOSTS:-1} - nact )); [ $free -lt 0 ] && free=0
n=0; a=0; s=0; g=0; gused=
while read -r p H au lb; do n=$((n+1)); h8=${H:0:8}
  [ -e "$RR/HOLD-$p.txt" ] && { s=$((s+1)); say "SKIP #$p $h8 held by name (rr/HOLD-$p.txt)"; continue; }
  grep -qxF "$p" $A/held-by-name.txt 2>/dev/null && { s=$((s+1)); say "SKIP #$p $h8 held by name (rr/autoarm/held-by-name.txt)"; continue; }
  case "$lb" in *",hold,"*) s=$((s+1)); say "SKIP #$p $h8 held by name (hold label)"; continue;; esac
  [[ $p =~ ^[0-9]+$ && $H =~ ^[0-9a-f]{40}$ ]] || { s=$((s+1)); say "SKIP bad list line ($p ${H:0:12})"; continue; }
  gp=0; case "$au" in app/*|dependabot*) gp=1;; esac; grep -qxF "$au" "$RR/GUESTS" 2>/dev/null && gp=1
  if [ $gp = 1 ]; then GS=$RR/guest-state; mk=$GS/armed-$p-$h8; gu=l6-guestarm-$p-$h8
    [ -e "$mk" ] && continue
    grep -qE "^ARM $p head=$h8" "$HA/run-$p-par.log" 2>/dev/null && continue
    systemctl --user is-active -q "$gu.service" 2>/dev/null && continue
    [ -e "$GS/stop-$p-$h8" ] && { s=$((s+1)); say "SKIP #$p $h8 guest stop file (head moved)"; continue; }
    gv=$(timeout 90 python3 $RR/guest_gate.py sha "$H" 2>/dev/null | head -n 1); [ -n "$gv" ] || gv="UNKNOWN 0 the gate printed nothing"
    case "$gv" in GUEST*) ;; *) s=$((s+1)); say "SKIP #$p $h8 guest route, gate says: ${gv:0:160}"; continue;; esac
    gh_=; for hh in worker_a worker_b; do case " $gused " in *" $hh "*) continue;; esac
      lk=/tmp/l6-arm_worker-guest-${hh/interim/i}; ( exec 9>>$lk; flock -n 9 ) && { gh_=$hh; break; }; done
    [ -n "$gh_" ] || { s=$((s+1)); say "SKIP #$p $h8 guest head, no free guest lock this pass; next pass"; continue; }
    if [ "${AUTOARM_DRY:-0}" = 1 ]; then say "DRY would guest-arm #$p $h8 ($au) on $gh_"; gused="$gused $gh_"; g=$((g+1)); continue; fi
    echo "$gh_" > "$mk"
    if systemd-run --user -q --collect --unit "$gu" -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash $RR/arm-guest.sh $gh_ $p $H; rc=\$?; [ \$rc = 4 ] && rm -f $mk; exit \$rc" </dev/null; then
      gused="$gused $gh_"; g=$((g+1)); say "ARMED-GUEST #$p $h8 unit $gu on $gh_ ($au)"
    else rm -f "$mk"; say "GUEST-ARM-START-FAIL #$p $h8"; fi
    continue
  fi
  grep -qE "^ARM $p head=$h8" "$HA/run-$p-par.log" 2>/dev/null && continue
  grep -qsE "FS-ARM #$p $h8" $X/arm-$p*.out 2>/dev/null && continue
  grep -qE "^l6-(arm-$p[a-z]*|aa-$p-[0-9a-f]+)\.service" <<< "$live" && continue
  [ $a -ge $free ] && { say "SKIP #$p $h8 no free arm place this pass (free=$free); next pass"; continue; }
  a=$((a+1))
  if [ "${AUTOARM_DRY:-0}" = 1 ]; then say "DRY would arm #$p $h8 ($au)"; continue; fi
  u=l6-aa-$p-$h8
  systemd-run --user -q --unit $u -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash $X/arm-first-seq-noc.sh $p:$H > $X/arm-$p-aa$h8.out 2>&1" </dev/null \
    && say "ARMED #$p $h8 unit $u" || say "ARM-START-FAIL #$p $h8"
done <<< "$J"
say "PASS open-nondraft=$n armed=$a guest-armed=$g skipped=$s free=$free dry=${AUTOARM_DRY:-0}"
