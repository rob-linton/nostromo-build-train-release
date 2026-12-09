# postcut-rows-65.sh (5 Dec 04:3xZ): L4 #85764 362c0a02 zstd golden row (expect parquet golden RED; L4 wants left/right SHA-256), then L5 #85763 4f20cb2f receipts (isolated-runner self-test, check-tests-lane -p sampleci-accesscheck for the batch-order line).
# postcut-rows-64.sh (5 Dec 04:2xZ, L4): #85762 a7ee0cd1 (test-only, main): gate rows T:test-sampleci-day1-leader + T:test-sampleci-appliance-arm (ROOT_CWD).
# before its launch (moved = SKIP). Slot from slotpick over both hosts (LOAD-HOLD 90, PACE retry). A gate row stays under the
# remote arg limit (13 gates = 152448 bytes refused): at most 9 gates per row.
set -u; RR=/var/tmp/example-lane/rr; C=/home/reviewer/src/sample_project6; cd $RR
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
cur() { (cd $C && gh pr view $1 --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); }
okhead() { local c; c=$(cur $1); [ "${c%% *}" = "$2" ] && [ "${c##* }" = OPEN ] || { echo "SKIP #$1 ${3:-}: head now '${c}', want ${2:0:8}"; return 1; }; }
# L6 9 Dec 13:1xZ (XO minute 13:13:59Z; observer YES): FIRST-ASK metric. A row's first slot ask (entry to pick() or lpick(), once
# per row) appends "<epoch> <tag> <head8> #<PR>" to rr/row-first-ask.log (L6_FIRSTASK_LOG overrides), so a row's ask-to-start
# wait is its LAUNCHED time minus this line. A side file only: pick/lpick stdout, placements.log and every launcher line are as before.
FAL=${L6_FIRSTASK_LOG:-$RR/row-first-ask.log}; fask() { local h=${H:-${R:-}}; echo "$(date +%s) $1 ${h:0:8} #$2" >> "$FAL" 2>/dev/null; }
pick() { local s i; fask "$1" "$2"; for i in $(seq 1 480); do s=$(SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  [ -n "$s" ] && [ "$s" != HOLD ] && { echo "$s"; return; }; sleep 30; done; echo ""; }
res() { echo "$1" | grep -aE 'DETACHED-LAUNCH|ERROR|could not|remote command is|NEED-|GATED-NONE|TL-NOFIX' | tail -n 2 | tr '\n' ' ' | cut -c1-200; }
gate() { local p=$1 H=$2 TP=$3 db=$4 G=$5; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh $H $TP "$G" 2>&1)")"; }
gated() { local p=$1 H=$2 B=$3 only=$4 sfx=$5; okhead $p $H gated$sfx || return; local s; s=$(pick gated$sfx $p 1); [ -n "$s" ] || { echo "SKIP #$p gated$sfx: no pick"; return; }
  echo "#$p gated$sfx-${H:0:8}-$s :: $(res "$(L6_GATED_ONLY="$only" L6_TAGSFX=$sfx L6_SLOT=$s L6_ENV_U=1 timeout 300 bash queue-X-gated.sh $H $B 2>&1)")"; }
rows() { local p=$1 H=$2 TP=$3 db=$4; shift 4; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash queue-X-l1-rows.sh $TP $H "$@" 2>&1)")"; }
chat() { local p=$1 H=$2 TP=$3; okhead $p $H $TP || return; echo "#$p $TP-${H:0:8} :: $(res "$(L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout 600 bash queue-X-chatfull.sh $H 2>&1)")"; }
TL="awk '{print} /^test .* \\.\\.\\. (ok|FAILED|ignored)/{print \"TLINE(passed-scan) \" \$0}'"
tl() { echo "$1 2>&1 | $TL; exit \${PIPESTATUS[0]}"; }
EF='^T:sample_project-api\[embedded-frontend\]$'
rowsr() { local p=$1 H=$2 TP=$3 db=$4; shift 4; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash /tmp/lane_six/queue-X-l1-rows-run.sh $TP $H "$@" 2>&1)")"; }
. "${L6_LP_SH:-/tmp/lane_six/lp.sh}"
chat() { local p=$1 H=$2 TP=$3 o; okhead $p $H $TP || return; o=$(SLOTPICK_TAGHINT="$TP #$p" L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout $(( ${SLOTPICK_HOLD_WAIT_S:-14400} + ${L6_LAUNCH_GRACE_S:-900} )) bash queue-X-chatfull.sh $H 2>&1); grep -qa "^WAIT-EXPIRED " <<< "$o" && l6_wx "$TP" "$p" "$H" "chat: $(grep -am1 "^WAIT-EXPIRED " <<< "$o")"; r=$(res "$o"); [ -n "$r" ] || r="NO-LAUNCH-LINE: $(echo "$o" | tail -n 3 | tr "\n" " " | cut -c1-300)"; echo "#$p $TP-${H:0:8} :: $r"; }   # L6 5 Dec 12:3xZ (XO): PRIO hint + 4 h timeout; never silent
rq() { local p=$1 H=$2 TP=$3 db=$4 sc=$5 sfx=${6:-}; okhead $p $H $TP || return; local s; s=$(pick $TP $p $db); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 L6_TAGSFX=$sfx timeout 200 bash $( case "$sc" in /*) echo "$sc";; *) echo /var/tmp/example-lane/rr/$sc;; esac ) $H 2>&1)")"; }
. /tmp/lane_six/tlgtest/tlg-step-v2.sh
lpick() { local s t0; fask "$1" "$2"; t0=$(date +%s); while [ $(( $(date +%s) - t0 )) -lt "${L6_PICK_WAIT_S:-14400}" ]; do if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && declare -F l6_signed >/dev/null && l6_signed "$2" "$H"; then l6_signed_skip "$1" "$2" "$H"; echo ""; return; fi; s=$(SLOTPICK_TAGHINT="$1 #$2 check-tests-lane" SLOTPICK_KIND=tests-lane SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  [ -n "$s" ] && [ "$s" != HOLD ] && { if declare -F lp_postpick >/dev/null; then lp_postpick "$1" "$2" "$s"; else echo "$s"; fi; return; }; sleep "${LP_SLEEP_S:-30}"; done; l6_pick_gaveup "$@"; echo ""; }   # L6 10 Dec (XO): head recheck + slot give-back after the pick (lp.sh lp_postpick)
ltl() { local p=$1 H=$2 TP=$3 B=$4 ST; ST=$(tlg_step $B $TP ${H:0:8}) || { echo "SKIP #$p $TP: tlg_step refused"; return; }; okhead $p $H $TP || return; local s; s=$(lpick $TP $p); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=1 L6_ENV_U=1 timeout 200 bash /tmp/lane_six/queue-X-l1-rows-run.sh $TP $H "$ST" 2>&1)")"; }
# 1671 (11:05:12Z): L3 rename-one-event 318ceb45 (local, new branch, on #86139 d2b8b582; XO MAJOR fix; L9 carry-reading): check (lib --no-run + 6 named tests), whole crate + clippy + fmt, v2 tl B d2b8b582. Tag l3rn. Gated [test-fakes] after numbering; RED row after L3 names the allow tests.
# L6 10 Dec (XO 14:06Z, stay-in-line; observer read pending): the wait is wall-clock (lp.sh pick, lpick: L6_PICK_WAIT_S; chatfull via
# slotdefault: SLOTPICK_HOLD_WAIT_S), chat()'s outer timeout only bounds the launch after that wait (+L6_LAUNCH_GRACE_S 900), and an
# expired wait leaves "WAIT-EXPIRED <tag> <head8>" in rr/wait-expired.log plus rr/wait-expired/<tag>-<head8>.call. Each row helper is
# wrapped once so L6_CALL holds its own call (printf %q), which is what the re-placer relaunches at the PR's current head.
for _wf in gate gated rows rowsr rq ltl chat; do declare -F $_wf >/dev/null || continue; declare -F lp_wx_${_wf}_body >/dev/null || eval "lp_wx_${_wf}_body() $(declare -f $_wf | tail -n +2)"
  eval "$_wf() { local L6_CALL; L6_CALL=\$(printf '%q ' $_wf \"\$@\"); export L6_CALL; lp_wx_${_wf}_body \"\$@\"; }"; done; unset _wf
