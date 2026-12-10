#!/bin/bash
# wx-replace.sh (L6 10 Dec, XO 14:06Z stay-in-line item 3; STAGED, observer read pending): ONE pass. For each re-place record
# rr/wait-expired/<tag>-<h8>.call (written by lp.sh l6_wx when a launcher row's wall-clock wait expired), read the call the row
# helper was given ("<fn> <PR> <head40> ..."), re-read the PR, and:
#   OPEN and the head unchanged -> a one-row launcher /tmp/lane_six/postcut-rows-wx-<tag>-<h8>-<ts>.sh (the live header + that call),
#                                  started as unit l6-rows-wx-<tag>-<ts>; the record becomes .call.replaced-<ts>;
#   head moved / PR closed      -> the record becomes .call.dropped-<ts> (the new head gets its own rows);
#   unreadable                  -> kept for the next pass.
# Each outcome is one line in rr/wait-expired.log ("REPLACED|DROPPED <tag> <h8> ..."). WX_DRY=1 writes the launcher but starts
# nothing (fixture). WX_DIR, WX_LOG, WX_HDR, WX_OUT, WX_CUR_CMD (prints "<headOid> <STATE>" for a PR) override for tests only.
set -u
D=${WX_DIR:-/var/tmp/example-lane/rr/wait-expired}; L=${WX_LOG:-/var/tmp/example-lane/rr/wait-expired.log}
HDR=${WX_HDR:-/tmp/lane_six/postcut-hdr-live.sh}; OUT=${WX_OUT:-/tmp/lane_six}
cur() { if [ -n "${WX_CUR_CMD:-}" ]; then $WX_CUR_CMD "$1"; else (cd /home/reviewer/src/sample_project6 && timeout 60 gh pr view "$1" --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); fi; }
for f in "$D"/*.call; do
  [ -e "$f" ] || continue; k=$(basename "$f" .call); ts=$(date -u +%Y%m%dT%H%M%SZ)
  line=$(head -n 1 "$f"); declare -a a=(); eval "a=( $line )" 2>/dev/null || { echo "$(date -u +%FT%TZ) DROPPED $k unparsable record" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; }
  fn=${a[0]:-}; p=${a[1]:-}; H=${a[2]:-}
  case "$fn" in gate|gated|rows|rowsr|rq|ltl|chat) ;; *) echo "$(date -u +%FT%TZ) DROPPED $k unknown helper '$fn'" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue;; esac
  [[ "$p" =~ ^[0-9]{1,6}$ ]] && [[ "$H" =~ ^[0-9a-f]{40}$ ]] || { echo "$(date -u +%FT%TZ) DROPPED $k record lacks <PR> <head40>" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; }
  c=$(cur "$p"); read -r ch cs <<< "$c"
  [[ "${ch:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "$(date -u +%FT%TZ) KEPT $k #$p: PR unreadable ('$c'); next pass" >> "$L"; continue; }
  if [ "$cs" != OPEN ] || [ "$ch" != "$H" ]; then echo "$(date -u +%FT%TZ) DROPPED $k #$p: now ${ch:0:8} $cs (was ${H:0:8}); the new head gets its own rows" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; fi
  lf="$OUT/postcut-rows-wx-$k-$ts.sh"
  { cat "$HDR"; echo "# wx re-place (date -u $(date -u +%H:%M)): $k waited out its wall-clock limit (rr/wait-expired.log); same call at the unchanged head #$p ${H:0:8}."
    echo "( $line </dev/null ) &"; echo wait; } > "$lf"
  bash -n "$lf" || { echo "$(date -u +%FT%TZ) KEPT $k #$p: generated launcher failed bash -n ($lf)" >> "$L"; continue; }
  if [ "${WX_DRY:-0}" = 1 ]; then echo "$(date -u +%FT%TZ) REPLACED(dry) $k #$p ${H:0:8} -> $lf" >> "$L"
  else systemd-run --user --unit="l6-rows-wx-$k-$ts" --collect bash -c "bash $lf > ${lf%.sh}.out 2>&1" >/dev/null 2>&1 \
         && echo "$(date -u +%FT%TZ) REPLACED $k #$p ${H:0:8} -> unit l6-rows-wx-$k-$ts" >> "$L" \
         || { echo "$(date -u +%FT%TZ) KEPT $k #$p: systemd-run failed; next pass" >> "$L"; continue; }; fi
  mv -f "$f" "$f.replaced-$ts"
done
# Observer condition 1 (14:16Z): slotdefault's own records, rr/wait-expired/<tag>-<h8>-<k>.qx ("cwd=<dir>" then one line
# "env <K=V>... bash <script> <args>"), for callers with no helper record. Re-run as written, at the same head, unless (a) the PR
# (from "#NNNN" in SLOTPICK_TAGHINT, or L6_PR) is closed or its head moved, or (b) a launch record newer than this record has the
# same sha and the same args (the caller's own retry, e.g. autocover's held pass, launched it): then dropped and logged.
LR=${WX_LAUNCH_DIR:-/var/tmp/example-lane/rr/launch}
for f in "$D"/*.qx; do
  [ -e "$f" ] || continue; k=$(basename "$f" .qx); ts=$(date -u +%Y%m%dT%H%M%SZ)
  cwd=$(sed -n '1s/^cwd=//p' "$f"); line=$(sed -n '2p' "$f"); declare -a a=()
  eval "a=( $line )" 2>/dev/null && [ "${a[0]:-}" = env ] && [ -d "$cwd" ] || { echo "$(date -u +%FT%TZ) DROPPED $k unparsable record" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; }
  i=1; p=; hw=; while [ $i -lt ${#a[@]} ] && [ "${a[$i]}" != bash ]; do kv=${a[$i]}
    case "$kv" in SLOTPICK_TAGHINT=*) [ -n "$p" ] || p=$(grep -oE '#[0-9]{4,6}' <<< "${kv#*=}" | head -n 1 | tr -d '#');; L6_PR=*) p=${kv#*=};;
      SLOTPICK_HOLD_WAIT_S=*) hw=${kv#*=};; esac; i=$((i + 1)); done
  # L6 9 Dec 14:3xZ: a caller that chose a short wait (guest-intake.py:165 waits 120 s and retries on its own next pass, line 211;
  # queue-T-l9.sh and queue-X-coversplit.sh do the same) owns its retry, so a re-place here would double its row. Only a wait of at
  # least WX_QX_MIN_WAIT_S (default 300 s, observer 9 Dec: the 1800 s callers and the 4 h in-line ones) is re-placed.
  if [[ "${hw:-}" =~ ^[0-9]+$ ]] && [ "$hw" -lt "${WX_QX_MIN_WAIT_S:-300}" ]; then
    echo "$(date -u +%FT%TZ) DROPPED $k: short-wait caller (SLOTPICK_HOLD_WAIT_S=$hw < ${WX_QX_MIN_WAIT_S:-300}) retries on its own pass" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; fi
  args=("${a[@]:$((i + 2))}"); H=; for x in "${args[@]}"; do [[ "$x" =~ ^[0-9a-f]{40}$ ]] && { H=$x; break; }; done
  if [[ "$p" =~ ^[0-9]{1,6}$ ]] && [ -n "$H" ]; then
    c=$(cur "$p"); read -r ch cs <<< "$c"
    [[ "${ch:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "$(date -u +%FT%TZ) KEPT $k #$p: PR unreadable ('$c'); next pass" >> "$L"; continue; }
    if [ "$cs" != OPEN ] || [ "$ch" != "$H" ]; then echo "$(date -u +%FT%TZ) DROPPED $k #$p: now ${ch:0:8} $cs (was ${H:0:8}); the new head gets its own rows" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; fi
  fi
  want="${args[*]}"; dup=
  if [ -n "$H" ]; then for j in $(find "$LR" -maxdepth 1 -name "*-${H:0:8}-*.json" -newer "$f" 2>/dev/null); do
    ja=$(python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("sha","")+"\t"+" ".join(str(d.get("args","")).split()))' "$j" 2>/dev/null)
    [ "${ja%%$'\t'*}" = "$H" ] && [ "${ja#*$'\t'}" = "$(tr -s ' ' <<< "$want" | sed 's/ $//')" ] && { dup=$j; break; }; done; fi
  [ -z "$dup" ] || { echo "$(date -u +%FT%TZ) DROPPED $k: launched elsewhere since the record ($(basename "$dup"))" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; }
  # L6 10 Dec 11:2xZ (XO, ROW-LAUNCHED-REPEATEDLY on #85993: three tl copies at one head, u/v from two wxq chains of one key
  # beside autocover's own waiter). A LIVE TWIN means the row is still being asked for, so a re-place would double it:
  #   (1) a wxq unit of this same key is still active (an earlier re-place of it waits or runs), or
  #   (2) rr/slotpick-waiters.tsv holds a live pid whose key names this tag and this sha (or this tag, for a key with no sha:
  #       rows-run waiters hint "<tag> #<PR> ..."). The tag is the first arg that is neither a 40-hex sha nor T:/scripts/.
  tw=; act=$(if [ -n "${WX_ACTIVE_CMD:-}" ]; then $WX_ACTIVE_CMD; else systemctl --user list-units --type=service --state=active,activating --no-legend --plain 2>/dev/null | awk '{print $1}'; fi)
  grep -q "^l6-rows-wxq-$(sed 's/[][\.*^$]/\\&/g' <<< "$k")-[0-9TZ]*\.service$" <<< "$act" && tw="active unit l6-rows-wxq-$k-*"
  if [ -z "$tw" ]; then tg=; for x in "${args[@]}"; do case "$x" in T:*|scripts/*|*/*) ;; *) [[ "$x" =~ ^[0-9a-f]{40}$ ]] || { tg=$x; break; };; esac; done
    if [ -n "$tg" ]; then while IFS=$'\t' read -r wk _ || [ -n "${wk:-}" ]; do wp=${wk##*|}; wk=${wk%|*}; [[ "$wp" =~ ^[0-9]+$ ]] || continue
        case " $wk " in *" $tg "*) ;; *) continue;; esac
        if [[ "$wk" =~ [0-9a-f]{40} ]]; then case "$wk" in *"$H"*) ;; *) continue;; esac; fi
        kill -0 "$wp" 2>/dev/null && { tw="live waiter pid $wp ($tg)"; break; }
      done < "${WX_WAITERS:-/var/tmp/example-lane/rr/slotpick-waiters.tsv}"; fi; fi
  [ -z "$tw" ] || { echo "$(date -u +%FT%TZ) DROPPED $k ${p:+#$p }${H:0:8}: live twin ($tw): a re-place would double the row" >> "$L"; mv -f "$f" "$f.dropped-$ts"; continue; }
  if [ "${WX_DRY:-0}" = 1 ]; then echo "$(date -u +%FT%TZ) REPLACED(dry) $k ${p:+#$p }${H:0:8}: cd $cwd && $line" >> "$L"
  else systemd-run --user --unit="l6-rows-wxq-$k-$ts" --collect bash -c "cd $(printf %q "$cwd") && $line > /tmp/lane_six/wxq-$k-$ts.out 2>&1" >/dev/null 2>&1 \
         && echo "$(date -u +%FT%TZ) REPLACED $k ${p:+#$p }${H:0:8} -> unit l6-rows-wxq-$k-$ts" >> "$L" \
         || { echo "$(date -u +%FT%TZ) KEPT $k: systemd-run failed; next pass" >> "$L"; continue; }; fi
  mv -f "$f" "$f.replaced-$ts"
done
