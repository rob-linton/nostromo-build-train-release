#!/bin/bash
# interim-start.sh <worker_a|worker_b|worker_c> [--dry-run]: Captain 2 Dec 12:42 AEDT (build machines stopped when unused,
# started when needed; the XO runs it). Stages, each timestamped:
#   1 ec2 start-instances (default profile, ap-southeast-2; instance id from the fleet table below)
#   2 wait for state running, a public IP and sshd (port 22 answering)
#   3 re-pin: if the public IP changed, bh.sh pin re-reads the host key from the console (no trust on first use) and the old IP is
#     rewritten to the new one in the IP-carrying files (ISTART_REWRITE=l9 -> only L9-owned files, and the L6 files are LISTED;
#     ISTART_REWRITE=all -> L6's too, only with L6's or the XO's GO). Each file is rewritten by copy + mv, with a .bak-ip-<ts> copy.
#   4 RAM PG: ~/review_lane/tools/setup-rampg.sh (fresh /dev/shm after a stop), then the disk PG (pg_ctl start on ~/l6-pg2) if present
#   5 guard: rampg-guard.sh 40 2 127.0.0.12 (detached; it takes its own flock, so a second start is a no-op)
#   6 checks: offload perms and the non-snap aws/az (check-offload-perms.sh for this host)
#   7 take rows: remove the host from rr/SLOTPICK-AVOID (and from SLOT-EXCLUSIVE rows naming its slots), print minutes start->rows
# --dry-run (or ISTART_DRY=1): no AWS change, no host change, no file change: each stage prints what it would do.
# Fixture seams: ISTART_AWS (aws command), ISTART_BH (bh.sh), ISTART_RR, ISTART_FL, ISTART_FILES (IP-carrying file list), ISTART_CHECK.
set -uo pipefail
case " $* " in *" worker_c "*|*i-00000000000000000*) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: never started, stopped, pinned or reached; no third build machine unless the Captain directs it" >&2; exit 3;; esac   # L6 2 Dec (Captain order via XO)
H=${1:?host worker_a|worker_b|worker_c}; DRY=${ISTART_DRY:-0}; [ "${2:-}" = --dry-run ] && DRY=1
AWS=${ISTART_AWS:-aws}; BH=${ISTART_BH:-/var/tmp/lane-fleet/bh.sh}; RR=${ISTART_RR:-/var/tmp/example-lane/rr}; FL=${ISTART_FL:-/var/tmp/lane-fleet}
REG=ap-southeast-2; T0=$(date +%s)
case $H in
  worker_a) IID=i-00000000000000000; SL='h i j k p q r s x y z a b c d e f g';;
  worker_b) IID=i-00000000000000000; SL='l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o';;
  worker_c) IID=i-00000000000000000; SL='3a 3b 3c 3d 3e 3f 3g 3h 3i 3j 3k 3l 3m 3n 3o 3p 3q 3r 3s 3t 3u 3v 3w 3x';;
  *) echo "usage: interim-start.sh <worker_a|worker_b|worker_c> [--dry-run]"; exit 2;;
esac
ts() { echo "[$(date -u +%TZ)] +$(( ($(date +%s) - T0) / 60 ))m $*"; }
run() { if [ "$DRY" = 1 ]; then ts "DRY would: $*"; else "$@"; fi; }
die() { ts "STOP: $*"; exit 1; }
ts "START $H $IID (dry=$DRY)"
# review MED c (XO GO): one start/stop per host at a time (interim-stop.sh takes the same lock)
if [ "$DRY" != 1 ]; then exec 6>"$FL/$H/.startstop.lock"; flock -n 6 || die "another interim-start/stop of $H holds $FL/$H/.startstop.lock"; fi
old_ip=$(cat "$FL/$H/ip" 2>/dev/null); PEND=$FL/$H/ipmove-pending
# review HIGH 1: bh.sh pin overwrites $FL/$H/ip, so a refused or failed first run must not make a re-run see "IP unchanged":
# the old IP is kept in ipmove-pending until every listed file is rewritten, read back and probed.
[ -s "$PEND" ] && old_ip=$(cat "$PEND")
[ -z "$old_ip" ] || [[ "$old_ip" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "STOP: old IP '$old_ip' is not an IPv4 address"; exit 1; }
# 1
st=$($AWS ec2 describe-instances --region $REG --instance-ids $IID --query 'Reservations[0].Instances[0].State.Name' --output text 2>&1) || die "describe failed: $st"
ts "1 state before: $st"
# XO 2 Dec ruling (A): every interim has its own Elastic IP (tag Name=worker-N); a start never comes up on a fresh
# IP. The EIP is associated only while the instance is STOPPED (associating to a running host swaps its IP and drops live ssh).
eip=$($AWS ec2 describe-addresses --region $REG --filters "Name=tag:Name,Values=worker-${H#interim}" --query 'Addresses[0].[AllocationId,InstanceId,PublicIp]' --output text 2>&1) || die "describe-addresses failed (not starting on a possibly fresh IP): $eip"
read -r ealloc einst eip_ip <<< "$eip"
if [[ "$ealloc" != eipalloc-* ]]; then ts "1 WARN: no Elastic IP tagged worker-${H#interim}: the public IP may change"
elif [ "$einst" = "$IID" ]; then ts "1 Elastic IP $eip_ip ($ealloc) already associated"
elif [ "$st" = stopped ] || [ "$st" = stopping ]; then
  [ "$st" = stopping ] && { [ "$DRY" = 1 ] || $AWS ec2 wait instance-stopped --region $REG --instance-ids $IID || die "wait stopped failed"; st=stopped; }
  st2=$($AWS ec2 describe-instances --region $REG --instance-ids $IID --query 'Reservations[0].Instances[0].State.Name' --output text 2>&1)
  [ "$DRY" = 1 ] || [ "$st2" = stopped ] || die "state is now '$st2', not stopped: not associating the EIP (it would swap a live IP)"
  run $AWS ec2 associate-address --region $REG --allocation-id "$ealloc" --instance-id $IID --output text >/dev/null || die "associate-address $ealloc failed"
  ts "1 Elastic IP $eip_ip ($ealloc) associated while stopped"
else ts "1 WARN: Elastic IP $eip_ip not associated and $H is $st with rows: associate at its next stop (interim-stop.sh does it)"; fi
case "$st" in
  running) ts "1 already running: no start";;
  stopped) run $AWS ec2 start-instances --region $REG --instance-ids $IID --output text >/dev/null || die "start-instances failed";;
  stopping) [ "$DRY" = 1 ] || $AWS ec2 wait instance-stopped --region $REG --instance-ids $IID || die "wait stopped failed"
            run $AWS ec2 start-instances --region $REG --instance-ids $IID --output text >/dev/null || die "start-instances failed";;
  *) die "state $st: not starting (terminated or unknown)";;
esac
# 2
if [ "$DRY" != 1 ]; then $AWS ec2 wait instance-running --region $REG --instance-ids $IID || die "never reached running"; fi
ip=$($AWS ec2 describe-instances --region $REG --instance-ids $IID --query 'Reservations[0].Instances[0].PublicIpAddress' --output text 2>/dev/null)
[[ "$ip" =~ ^[0-9.]+$ ]] || die "no public IP ($ip)"
ts "2 running, public IP $ip (was ${old_ip:-none})"
if [ "$DRY" != 1 ]; then for i in $(seq 1 60); do timeout 5 bash -c "exec 3<>/dev/tcp/$ip/22" 2>/dev/null && break; sleep 5; done
  timeout 5 bash -c "exec 3<>/dev/tcp/$ip/22" 2>/dev/null || die "sshd on $ip:22 not answering after 5 min"; fi
ts "2 sshd answering on $ip:22"
# 3  (L6's conditions for the one-time IP move, 2 Dec: whole-token match only in the listed files; copy + perl + mv with
#    .bak-ip-<ts>; per-file read-back old=0 and new gained = old count, else restore and refuse rows; known_hosts keeps the same key
#    bytes (only the host field changes) and a StrictHostKeyChecking=yes probe to the new IP must pass; one line per host in
#    rr/CHANGES.md.) ISTART_REWRITE=l9 limits it to L9-owned files (the L6 files are then listed and rows refused).
if [ "$ip" != "$old_ip" ]; then
  ts "3 IP CHANGED $old_ip -> $ip: the pinned host key moves to the new IP (key continuity, XO GO), proven by a strict probe"
  [ "$DRY" = 1 ] || [ -z "$old_ip" ] || echo "$old_ip" > "$PEND"
  FILES=${ISTART_FILES:-"$RR/ec2-cancel-queued.sh $RR/poll-detached.sh $RR/hostsar.sh $RR/queueprobe.sh $RR/ssh-interim.sh $RR/pg2-drain-restart.sh /var/tmp/example-lane/arm_worker/hostselchain-par-l9.sh /var/tmp/example-lane/arm_worker/hostselchain.sh /var/tmp/example-lane/arm_worker/hostselchain-par.sh /var/tmp/build-train/ec2/env-$H.sh /var/tmp/build-train/ec2/env.sh /var/tmp/build-train/ec2/known_hosts-interim"}
  FILES="$FILES $FL/$H/known_hosts"   # L9's own pin for this host: always moved, always probed
  [ -n "$old_ip" ] && { grep -qF "$old_ip " "$FL/$H/known_hosts" || grep -qF "$ip " "$FL/$H/known_hosts"; } 2>/dev/null \
    || die "the pinned key in $FL/$H/known_hosts is keyed by neither $old_ip nor $ip: re-pin by hand (bh.sh pin) first"
  L9OWN='hostselchain-par-l9.sh known_hosts'; stamp=$(date -u +%Y%m%dT%H%M%SZ); done_files=; summary=
  cnt() { perl -ne 'BEGIN{$n=0} $n++ while /(?<![0-9.])\Q'"$1"'\E(?![0-9])/g; END{print $n}' "$2"; }
  keys() { awk '{ $1=""; print }' "$1"; }
  restore_all() { for g in $done_files; do mv "$g.bak-ip-$stamp" "$g" 2>/dev/null && cp -p "$g" "$g.bak-ip-$stamp" || ts "3 RESTORE FAILED for $g (backup $g.bak-ip-$stamp)"; done; }
  for f in $FILES; do [ -n "$old_ip" ] && [ -f "$f" ] || continue; n_old=$(cnt "$old_ip" "$f"); [ "$n_old" -gt 0 ] || continue
    if [ "${ISTART_REWRITE:-all}" != all ] && [[ " $L9OWN " != *" $(basename "$f") "* ]]; then
      ts "3 NOT REWRITTEN (ISTART_REWRITE=${ISTART_REWRITE}): $f still names $old_ip $n_old time(s)"; IPWARN=1; continue; fi
    if [ "$DRY" = 1 ]; then ts "3 DRY would rewrite $old_ip -> $ip in $f ($n_old token(s))"; continue; fi
    n_new0=$(cnt "$ip" "$f"); cp -p "$f" "$f.bak-ip-$stamp" || { restore_all; die "backup of $f failed: rewritten files restored"; }
    OLD="$old_ip" NEW="$ip" perl -pe 's/(?<![0-9.])\Q$ENV{OLD}\E(?![0-9])/$ENV{NEW}/g' "$f" > "$f.ipnew" && chmod --reference="$f" "$f.ipnew" && mv "$f.ipnew" "$f" \
      || { rm -f "$f.ipnew"; restore_all; die "rewrite of $f failed: every rewritten file restored"; }
    done_files="$done_files $f"; a_old=$(cnt "$old_ip" "$f"); a_new=$(cnt "$ip" "$f")
    ok_rb=1; [ "$a_old" = 0 ] && [ $((a_new - n_new0)) = "$n_old" ] || ok_rb=0
    case "$f" in *known_hosts*) [ "$(keys "$f")" = "$(keys "$f.bak-ip-$stamp")" ] || ok_rb=0;; esac
    if [ $ok_rb = 0 ]; then restore_all; die "read-back of $f: old=$a_old new gained $((a_new - n_new0)) (want 0 / $n_old) or key bytes changed: every rewritten file restored, not taking rows"; fi
    ts "3 rewrote $f: $n_old token(s) $old_ip -> $ip (read-back old=0 new+$n_old)"; summary="$summary $(basename "$f"):$n_old"
  done
  if [ "$DRY" != 1 ]; then
    for kh in $(printf '%s\n' $done_files "$FL/$H/known_hosts" | sort -u); do case "$kh" in *known_hosts*) ;; *) continue;; esac
      if ! bash "${ISTART_PROBE:-$FL/kh-probe.sh}" "$kh" "$ip"; then restore_all; die "ssh StrictHostKeyChecking=yes probe to $ip with $kh failed: files restored, not taking rows"; fi
      ts "3 probe: ssh -o StrictHostKeyChecking=yes builder@$ip with $kh: OK"; done
    echo "$ip" > "$FL/$H/ip.new" && mv "$FL/$H/ip.new" "$FL/$H/ip"; ts "3 $FL/$H/ip -> $ip (after the strict probe)"
    [ -n "${IPWARN:-}" ] || rm -f "$PEND"
    echo "| $(date -u +%FT%TZ) | L9 interim-start.sh (L6 OK 2 Dec, XO ruling A) | one-time IP move $H $old_ip -> $ip:$summary (whole-token, read-back old=0, .bak-ip-$stamp) |" >> "${ISTART_L6_CHANGES:-$RR/CHANGES.md}"
  fi
  [ "$DRY" = 1 ] || [ -n "$done_files" ] || [ -n "${IPWARN:-}" ] || rm -f "$PEND"
else ts "3 IP unchanged: pin kept"; fi
# 3b XO 3 Dec: once the host answers ssh, remove the signer's HOST-STOPPED-<host> marker (interim-stop.sh wrote it) so its rows count again
SM=${ISTART_SM:-/var/tmp/lane-nine}
if [ -e "$SM/HOST-STOPPED-$H" ]; then
  if [ "$DRY" = 1 ]; then ts "3b DRY would remove $SM/HOST-STOPPED-$H once $H answers ssh"
  elif bash "$BH" "$H" run 'echo SSH-OK' 2>/dev/null | grep -qx SSH-OK; then rm -f "$SM/HOST-STOPPED-$H"; ts "3b $H answers ssh: removed $SM/HOST-STOPPED-$H (the signer reads its rows again)"
  else ts "3b WARN: $H does not answer ssh through $BH: $SM/HOST-STOPPED-$H kept (the signer still skips it)"; fi
fi
# 4 + 5
REMOTE='set -u; T=~/review_lane/tools; out=$(bash $T/setup-rampg.sh 2>&1 | tail -n 2); echo "rampg: $out"
  if [ -d ~/l6-pg2/data ]; then /usr/lib/postgresql/16/bin/pg_ctl -D ~/l6-pg2/data status >/dev/null 2>&1 && echo "diskpg: already running" ||
    { /usr/lib/postgresql/16/bin/pg_ctl -D ~/l6-pg2/data -l ~/l6-pg2/pg.log -w start >/dev/null 2>&1 && echo "diskpg: started" || echo "diskpg: START FAILED"; }; fi
  GS=rampg-guard.sh; GA="40 2 127.0.0.12"   # review HIGH 2: the guard command text never appears literally in this remote command
  pgrep -f "[r]ampg-guard.sh 40 2 127.0.0.12" >/dev/null && echo "guard: already running" || { setsid nohup bash "$T/$GS" $GA </dev/null >/dev/null 2>&1 & sleep 2; pgrep -f "[r]ampg-guard.sh 40 2 127.0.0.12" >/dev/null && echo "guard: started" || echo "guard: START FAILED"; }
  /usr/lib/postgresql/16/bin/pg_isready -h 127.0.0.12 -p 5432 -t 10 >/dev/null && echo "rampg-ready: yes" || echo "rampg-ready: NO"'
if [ "$DRY" = 1 ]; then ts "4 DRY would run on $H: setup-rampg.sh, disk PG start (if ~/l6-pg2), 5 rampg-guard.sh 40 2 127.0.0.12, pg_isready 127.0.0.12"
else r=$(bash "$BH" "$H" run "$REMOTE" 2>&1); while read -r l; do ts "4/5 $l"; done <<< "$r"
  grep -q 'rampg-ready: yes' <<< "$r" && ! grep -q 'FAILED' <<< "$r" || die "RAM PG / disk PG / guard not healthy: not taking rows"; fi
# 6
if [ "$DRY" = 1 ]; then ts "6 DRY would run check-offload-perms.sh for $H"
else c=$(HOSTS=$H bash ${ISTART_CHECK:-/var/tmp/lane-nine/check-offload-perms.sh} 2>&1); while read -r l; do ts "6 $l"; done <<< "$c"
  grep -q '^RED' <<< "$c" && die "host checks RED: not taking rows"; fi
# 7
[ -n "${IPWARN:-}" ] && die "L6-owned files still name the old IP (listed above): not taking rows until they are rewritten"
if [ "$DRY" = 1 ]; then ts "7 DRY would remove $H from $RR/SLOTPICK-AVOID and its slots from $RR/SLOT-EXCLUSIVE"
else
  for f in "$RR/SLOTPICK-AVOID" "$RR/SLOT-EXCLUSIVE"; do [ -e "$f" ] || continue; cp -p "$f" "$f.bak-start-$(date -u +%Y%m%dT%H%M%SZ)"; done
  awk -v h="$H" '$0 != h' "$RR/SLOTPICK-AVOID" > "$RR/SLOTPICK-AVOID.new" && mv "$RR/SLOTPICK-AVOID.new" "$RR/SLOTPICK-AVOID"
  [ -e "$RR/SLOT-EXCLUSIVE" ] && awk -v s=" $SL " -v h="$H" '!(index(s, " " $1 " ") > 0 && ($2 ~ ("^" h "-stopping-") || $2 ~ /^worker_c-stopping-captain/))' "$RR/SLOT-EXCLUSIVE" > "$RR/SLOT-EXCLUSIVE.new" && mv "$RR/SLOT-EXCLUSIVE.new" "$RR/SLOT-EXCLUSIVE"
fi
ts "TAKING ROWS $H: $(( ($(date +%s) - T0) / 60 )) min from start to taking rows"
