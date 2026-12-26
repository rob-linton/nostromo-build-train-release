#!/bin/bash
# autoarm.sh (L6 9 Dec 23:1xZ, XO order; moved 23:1xZ to rr/autoarm/ for persistence, XO condition; root finding: nothing armed a new or moved head on its own). One pass:
# list OPEN non-draft PRs on main or integration/ExampleOrg-agents; skip a PR held by name (the exact `hold` label or held-by-name.txt; an rr/HOLD-<PR>.txt head IS armed, L6 23 Dec)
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
# Bound: at most FREE arm places per pass = ARM_PER_HOST(3) x 2 hosts minus the arm units already active (running or waiting).
set -u; C=/home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr; HA=/var/tmp/example-lane/arm_worker; X=/tmp/lane_six; A=$RR/autoarm; LG=$A/autoarm.log   # X: arm-first-seq-noc.sh and the arm .out records stay where the arms write them
. "$RR/autoarm/guest-host.sh"   # L6 12 Dec: guest host rules (HOST-STOPPED / SLOTPICK-AVOID); see that file
[ -e $A/AUTOARM-OFF ] && { echo "$(date -u +%FT%TZ) OFF ($A/AUTOARM-OFF exists)" >> $LG; exit 0; }
say() { echo "$(date -u +%FT%TZ) $*" | tee -a $LG; }
J=$(cd $C && timeout 120 gh pr list --state open --limit 2000 --json number,headRefOid,isDraft,baseRefName,author,labels \
  -q '.[] | select(.isDraft|not) | select(.baseRefName=="main" or .baseRefName=="integration/ExampleOrg-agents") | "\(.number) \(.headRefOid) \(.author.login) ,\([.labels[].name]|join(",")),"' 2>/dev/null) || { say "LIST-FAIL"; exit 2; }
[ -n "$J" ] || { say "LIST-EMPTY"; exit 2; }
live=$(systemctl --user list-units --no-legend --state=active 'l6-arm-*' 'l6-aa-*' 2>/dev/null | awk '{print $1}')
# Build-train optimiser 12 Dec (Captain: one build host, worker_b; worker_a stopped for good): the per-host arm limit is 6 (the two
# hosts' former 3+3 on the one host, load-guarded by arm-first-seq-noc.sh's load5 < 90) and the host count is 1; both pass to the arm.
# L6 23 Dec (observer ruling via XO 11:0xZ, order and pace only): ARM_PER_HOST is 12 while worker_b's load5 is under rr/LOAD-HOLD
# (the file the arm gate reads), and 6 otherwise or when either reading fails. An ARM_PER_HOST from the environment still wins.
# Undo: touch rr/autoarm/PACE12-OFF (back to 6). The 144 brake and the flutter --concurrency cap are untouched.
if [ -z "${ARM_PER_HOST:-}" ]; then ARM_PER_HOST=6; aaLH=$(awk 'NR==1 && $1+0>0 {print $1+0; exit}' $RR/LOAD-HOLD 2>/dev/null)
  aaL5=$(timeout 40 bash /var/tmp/lane-fleet/bh.sh build-2604 run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n 1 | grep -oE '^[0-9]+(\.[0-9]+)?$')
  if [ ! -e $A/PACE12-OFF ] && [ -n "$aaLH" ] && [ -n "$aaL5" ] && awk -v l="$aaL5" -v h="$aaLH" 'BEGIN{exit !(l+0 < h+0)}'; then ARM_PER_HOST=8; fi   # Optimiser 26 Dec: 8, was 12: only as many as can run (arm-par.sh a-h, 8 redis places), so nothing sleeps out of order
  say "PACE load5=${aaL5:-unread} hold=${aaLH:-unread} per_host=$ARM_PER_HOST"; fi
ARM_HOSTS=${ARM_HOSTS:-1}
# L6 23 Dec (same ruling): OLDEST FIRST. rr/autoarm/first-seen.tsv keeps "<PR>\t<h8>\t<epoch first seen at that head>"; the open list is
# walked oldest first (then PR number), so a head that has waited longest for its first check goes ahead of a new push.
# Undo: touch rr/autoarm/OLDEST-FIRST-OFF (list order as gh gives it).
# L6 23 Dec (observer 22:23 train check via XO, install first): CRIT FIRST. A PR whose number is the first word of a line in
# rr/crit-prs.txt goes ahead of every other head (then oldest first among each group), so a week-old flipped draft never goes
# ahead of tonight's release fix. Order only; same switch file undoes it with oldest-first.
if [ ! -e $A/OLDEST-FIRST-OFF ]; then aaFS=$A/first-seen.tsv; aanow=$(date +%s); touch $aaFS
  J=$(echo "$J" | while read -r p H rest; do
      e=$(awk -F'\t' -v p="$p" -v h="${H:0:8}" '$1==p && $2==h {print $3; exit}' $aaFS); [ -n "$e" ] || { e=$(grep -m1 -F "#$p ${H:0:8} " $LG 2>/dev/null | cut -c1-20); e=$(date -d "${e:-now}" +%s 2>/dev/null || echo $aanow); printf '%s\t%s\t%s\n' "$p" "${H:0:8}" "$e" >> $aaFS; }
      c=1; awk -v p="$p" '$1==p {f=1} END {exit !f}' $RR/crit-prs.txt 2>/dev/null && c=0
      [ $c = 1 ] && case "$rest" in *",hold,"*) c=2;; esac   # A309, optimiser 26 Dec: a change with the hold label cannot merge yet, so it takes an arm place after those that can
      echo "$c $e $p $H $rest"; done | sort -k1,1n -k2,2n -k3,3n | cut -d' ' -f3-)
  aak=$(tail -n 2000 $aaFS); printf '%s\n' "$aak" > $aaFS.tmp && mv $aaFS.tmp $aaFS; fi
nact=$(grep -c . <<< "$live"); free=$(( ARM_PER_HOST * ARM_HOSTS - nact )); [ $free -lt 0 ] && free=0
n=0; a=0; s=0; g=0; gused=
# the heads that have a row in state.db (read only, 3 days). Not readable, or rr/autoarm/HELD-ROW-ARM-OFF: none, and the label skips as before (A307)
rowshas=; [ -e "$A/HELD-ROW-ARM-OFF" ] || rowshas=" $(timeout 20 python3 -I -c 'import os, sqlite3, time
c = sqlite3.connect("file:" + os.environ.get("AA_STATE", os.path.expanduser("~/train-v3/state.db")) + "?mode=ro", uri=True, timeout=10)
print(*{r[0] for r in c.execute("SELECT sha FROM rows WHERE state IN (\"running\", \"ended\") AND started_at > ?", (time.time() - 259200,)) if r[0]})' 2>/dev/null) "
while read -r p H au lb; do n=$((n+1)); h8=${H:0:8}
  # L6 23 Dec 16:5xZ (XO priority, observer: 11 of 80 refusals were "A: no arm result" while worker_b sat 8/28 busy): an rr/HOLD
  # file waits on a reader line or a named YES and stops the MERGE, not the proof, so a held head is ARMED here (the arm and the
  # reader wait overlap). The `hold` label and rr/autoarm/held-by-name.txt still skip (those are "spend nothing" holds).
  [ -e "$RR/HOLD-$p.txt" ] && say "HELD-ARM #$p $h8 rr/HOLD-$p.txt: armed anyway (a hold stops the merge, not the arm)"
  grep -qxF "$p" $A/held-by-name.txt 2>/dev/null && { s=$((s+1)); say "SKIP #$p $h8 held by name (rr/autoarm/held-by-name.txt)"; continue; }
  # L6 24 Dec (optimiser 22:53 AEDT, install first): the label skips only when there is NO rr/HOLD-<PR>.txt (a label with a file
  # is the same reader-line hold: armed; the merge stays held). A label alone and held-by-name.txt still skip.
  # A307, optimiser 26 Dec (XO 16:48 AEDT): a label alone no longer skips a head that already has a row (running or ended). In 24 h 96 of 155 such
  # heads had one, and those signed later waited a median 21 min, up to 161, for an arm that began when the label came off. No row: skipped, as before.
  heldok=
  [ -e "$RR/HOLD-$p.txt" ] || case "$lb" in *",hold,"*) case "$rowshas" in *" $H "*) heldok=1; say "HELD-ARM #$p $h8 hold label, but a row ran at this head: armed (a hold stops the merge, not the arm)";;
      *) s=$((s+1)); say "SKIP #$p $h8 held by name (hold label)"; continue;; esac;; esac
  [[ $p =~ ^[0-9]+$ && $H =~ ^[0-9a-f]{40}$ ]] || { s=$((s+1)); say "SKIP bad list line ($p ${H:0:12})"; continue; }
  gp=0; case "$au" in app/*|dependabot*) gp=1;; esac; grep -qxF "$au" "$RR/GUESTS" 2>/dev/null && gp=1
  if [ $gp = 1 ]; then GS=$RR/guest-state; mk=$GS/armed-$p-$h8; gu=l6-guestarm-$p-$h8
    # L6 12 Dec (guest-arm strand, #86298): a marker older than 10 min with no live unit and no "ARM <PR> head=<h8>" line in the run
    # log (lines there carry a "<PR> " prefix) is NOT armed: logged, moved to rr/retired/ with a stamp, and armed again below.
    if [ -e "$mk" ] && ! guest_host_stopped "$(head -n 1 "$mk" 2>/dev/null)"; then mka=$(( $(date +%s) - $(stat -c %Y "$mk" 2>/dev/null || date +%s) ))
      if [ $mka -le 600 ] || systemctl --user is-active -q "$gu.service" 2>/dev/null || grep -qE "^($p )?ARM $p head=$h8" "$HA/run-$p-par.log" 2>/dev/null; then continue; fi
      mkr=$RR/retired/armed-$p-$h8.stale-$(date -u +%Y%m%dT%H%M%SZ)
      if [ "${AUTOARM_DRY:-0}" = 1 ]; then mkr="(DRY: not moved, would be $mkr)"; else mv -f "$mk" "$mkr" 2>/dev/null || mkr="(move failed)"; fi
      say "STALE-MARKER #$p $h8 (age ${mka}s, no unit, no ARM line): not armed; marker -> $mkr"; fi   # L6 12 Dec: a marker naming a stopped host is not armed
    guest_runlog_armed "$p" "$h8" "$HA/run-$p-par.log" && continue
    systemctl --user is-active -q "$gu.service" 2>/dev/null && continue
    [ -e "$GS/stop-$p-$h8" ] && { s=$((s+1)); say "SKIP #$p $h8 guest stop file (head moved)"; continue; }
    gv=$(timeout 90 python3 $RR/guest_gate.py sha "$H" 2>/dev/null | head -n 1); [ -n "$gv" ] || gv="UNKNOWN 0 the gate printed nothing"
    case "$gv" in GUEST*) ;; *) s=$((s+1)); say "SKIP #$p $h8 guest route, gate says: ${gv:0:160}"; continue;; esac
    gh_=; for hh in worker_a worker_b; do case " $gused " in *" $hh "*) continue;; esac; guest_host_ok "$hh" || continue
      lk=/tmp/l6-arm_worker-guest-${hh/interim/i}; ( exec 9>>$lk; flock -n 9 ) && { gh_=$hh; break; }; done
    [ -n "$gh_" ] || { s=$((s+1)); say "SKIP #$p $h8 guest head, no live host (not HOST-STOPPED, not in SLOTPICK-AVOID) with a free guest lock this pass; next pass"; continue; }
    if [ "${AUTOARM_DRY:-0}" = 1 ]; then say "DRY would guest-arm #$p $h8 ($au) on $gh_"; gused="$gused $gh_"; g=$((g+1)); continue; fi
    echo "$gh_" > "$mk"
    if systemd-run --user -q --collect --unit "$gu" -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash $RR/arm-guest.sh $gh_ $p $H; rc=\$?; [ \$rc = 4 ] && rm -f $mk; exit \$rc" </dev/null; then
      gused="$gused $gh_"; g=$((g+1)); say "ARMED-GUEST #$p $h8 unit $gu on $gh_ ($au)"
    else rm -f "$mk"; say "GUEST-ARM-START-FAIL #$p $h8"; fi
    continue
  fi
  # Build-train optimiser 12 Dec (L6 03:16Z: arms the Captain's 02:22Z stop killed left an FS-ARM / "ARM <PR> head=" line with no end,
  # so autoarm never re-armed those heads): an arm record counts only when that arm FINISHED, i.e. the run log has HOST-CHAIN-DONE
  # after its last "ARM <PR> head=<h8>" line, or an .out with "FS-ARM #<PR> <h8>" also has "FS-DONE #<PR>". A live unit still counts (below).
  # L6 12 Dec (observer YES): run-log lines carry a "<PR> " prefix ("16342 ARM 16342 head=..."), so the record is anchored on it.
  # L6 17 Dec (observer ruling, rust-overlap): merge-pinned.sh / merge-int.sh write rr/autoarm/rust-rearm-<PR>-<h8> when the merged
  # tree has a new compile error; that head is re-armed on current main once, whatever its arm records say. The marker goes at arm start.
  l6rr=; [ -e "$A/rust-rearm-$p-$h8" ] && { l6rr=1; say "RUST-REARM #$p $h8 (rust-overlap STOP): re-arming on current main"; }
  if [ -z "$l6rr" ] && awk -v re="^$p ARM $p head=$h8" '$0 ~ re {s=1; d=0; next} s && /HOST-CHAIN-DONE/ {d=1} END {exit !(s && d)}' "$HA/run-$p-par.log" 2>/dev/null; then
    # L6 12 Dec (optimiser 19:24Z: #86295 stuck 18 h): a FINISHED arm counts only when its result json (for the host on its last ARM
    # line) is non-empty JSON. An empty or unreadable one is re-armed ONCE (marker rr/autoarm/rearmed-<PR>-<h8>); a second empty result
    # is logged ARM-RESULT-EMPTY-AGAIN for a person and never armed again by this script.
    ahn=$(grep -E "^$p ARM $p head=$h8" "$HA/run-$p-par.log" 2>/dev/null | tail -n 1 | grep -oE 'host=worker-[0-9]+' | grep -oE '[0-9]+$')
    arf=$HA/l6-$p-res-interim${ahn:-2}-par.json
    python3 -I -c 'import json, sys; sys.exit(0 if json.load(open(sys.argv[1])) else 1)' "$arf" 2>/dev/null && continue
    if [ -e "$A/rearmed-$p-$h8" ]; then s=$((s+1)); say "ARM-RESULT-EMPTY-AGAIN #$p $h8 ($arf empty or unreadable after one re-arm): PAGE, not armed again"; continue; fi
    say "ARM-RESULT-EMPTY #$p $h8 ($arf empty or unreadable after HOST-CHAIN-DONE): re-arming ONCE"
    [ "${AUTOARM_DRY:-0}" = 1 ] || : > "$A/rearmed-$p-$h8"
  fi
  l6aadone=; for l6aaf in $X/arm-$p*.out; do [ -r "$l6aaf" ] || continue; grep -qsE "FS-ARM #$p $h8" "$l6aaf" && grep -qsE "^FS-DONE #$p " "$l6aaf" && { l6aadone=1; break; }; done; [ -z "$l6rr" ] && [ -n "$l6aadone" ] && continue
  grep -qE "^l6-(arm-$p[a-z]*|aa-$p-[0-9a-f]+)\.service" <<< "$live" && continue
  [ $a -ge $free ] && { say "SKIP #$p $h8 no free arm place this pass (free=$free); next pass"; continue; }
  a=$((a+1))
  if [ "${AUTOARM_DRY:-0}" = 1 ]; then say "DRY would arm #$p $h8 ($au)"; continue; fi
  u=l6-aa-$p-$h8; [ -n "$l6rr" ] && { u=l6-aa-$p-$h8$(date +%H%M); echo "$u $(date -u +%FT%TZ)" > "$A/rust-rearming-$p-$h8"; rm -f "$A/rust-rearm-$p-$h8"; }
  systemd-run --user -q --unit $u -p RuntimeMaxSec=infinity -E ARM_PER_HOST=$ARM_PER_HOST -E ARM_HELD_OK=$heldok /usr/bin/bash -c "bash $X/arm-first-seq-noc.sh $p:$H > $X/arm-$p-aa$h8.out 2>&1" </dev/null \
    && say "ARMED #$p $h8 unit $u" || say "ARM-START-FAIL #$p $h8"
done <<< "$J"
say "PASS open-nondraft=$n armed=$a guest-armed=$g skipped=$s free=$free dry=${AUTOARM_DRY:-0}"
