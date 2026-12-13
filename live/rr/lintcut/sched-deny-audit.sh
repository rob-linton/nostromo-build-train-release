#!/bin/bash
# STAGED (L6 12 Dec, observer item 1b via XO): nightly cargo deny + cargo audit row at main's tip, PR-less (lr form).
# NOT PLACED. Runs only with L6_SCHED_GO=<the Captain's YES stamp>.
# Steps (s-deny-audit.txt, 29): cargo deny per Cargo.lock that has a Cargo.toml (security.yml discover-workspaces, EXCLUDE empty):
# backend "check advisories licenses bans", the other 26 "check advisories" (tools/deny.toml posture); the one lockfile with no
# Cargo.toml (tools/lakekeeper-fips) through scripts/check-lockfile-only-advisories.py (its local-gates row); cargo audit on
# backend/Cargo.lock with ci-nightly.yml's 5 --ignore flags and its non-vacuity floor (no "Scanning N crate dependencies" = NO DATA).
# Advisory DB: RustSec advisory-db (github.com/rustsec/advisory-db), fetched by each tool (no db-urls in deny.toml); needs network.
set -u; [ -n "${L6_SCHED_GO:-}" ] || { echo "SCHED-NOGO: staged only, needs the Captain's YES (L6_SCHED_GO)"; exit 3; }
C=/home/reviewer/src/sample_project6; W=/var/tmp/example-lane/rr/lintcut
R=$(git -C $C ls-remote origin refs/heads/main | cut -f1); [[ "$R" =~ ^[0-9a-f]{40}$ ]] || { echo "SCHED-ERROR no main tip"; exit 2; }
git -C $C cat-file -e "$R^{commit}" 2>/dev/null || timeout 120 git -C $C fetch -q origin "$R"; git -C $C cat-file -e "$R^{commit}" || exit 2
set -u; RR=/var/tmp/example-lane/rr; C=/home/reviewer/src/sample_project6; cd $RR
FEAT="s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
cur() { (cd $C && gh pr view $1 --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); }
okhead() { local c; c=$(cur $1); [ "${c%% *}" = "$2" ] && [ "${c##* }" = OPEN ] || { echo "SKIP #$1 ${3:-}: head now '${c}', want ${2:0:8}"; return 1; }; }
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
for _wf in gate gated rows rowsr rq ltl chat; do declare -F $_wf >/dev/null || continue; declare -F lp_wx_${_wf}_body >/dev/null || eval "lp_wx_${_wf}_body() $(declare -f $_wf | tail -n +2)"
  eval "$_wf() { local L6_CALL; L6_CALL=\$(printf '%q ' $_wf \"\$@\"); export L6_CALL; lp_wx_${_wf}_body \"\$@\"; }"; done; unset _wf
lr() { local R=$1 TP=$2 db=$3 lab=$4 s; shift 4; s=$(H= pick $TP $lab $db); [ -n "$s" ] || { echo "SKIP $TP: no pick"; return; }
  H=$R; echo "$lab $TP-${R:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash /tmp/lane_six/queue-X-l1-rows-run.sh $TP $R "$@" 2>&1)")"; }
. /tmp/lane_six/tlgtest/tlg-step-v2.sh
chatl() { local H=$1 TP=$2 o; o=$(SLOTPICK_TAGHINT="$TP #84961" L6_CHATTAG=$TP-${H:0:8} L6_ENV_U=1 timeout $(( ${SLOTPICK_HOLD_WAIT_S:-14400} + ${L6_LAUNCH_GRACE_S:-900} )) bash queue-X-chatfull.sh $H 2>&1); r=$(res "$o"); [ -n "$r" ] || r="NO-LAUNCH-LINE: $(echo "$o" | tail -n 3 | tr '\n' ' ' | cut -c1-300)"; echo "LOCAL $TP-${H:0:8} :: $r"; }
lgated() { local H=$1 B=$2 only=$3 sfx=$4 s; s=$(H= pick gated$sfx ${sfx} 1); [ -n "$s" ] || { echo "SKIP gated$sfx: no pick"; return; }; H=$1; echo "LOCAL gated$sfx-${H:0:8}-$s :: $(res "$(L6_GATED_ONLY="$only" L6_TAGSFX=$sfx L6_SLOT=$s L6_ENV_U=1 timeout 300 bash queue-X-gated.sh $H $B 2>&1)")"; }
nt() { local lab=$1; shift; echo "T:$lab|($(tl "@TL@ cargo test --locked --no-fail-fast $* -- --test-threads=1"))"; }
G6='^T:(sampleci-mcp\[mcp-server\]|sampleci-agent\[runner\]|sampleci-agent\[pg\]|sampleci-inference\[inference-engine,test-license-injection\]|sample_project-inference\[live-cc\]|sample_project-api\[embedded-frontend\])$'
D=/var/tmp/lane-nine/rowsets-1937
D2=/var/tmp/example-lane/rr/lintcut
( H=$R; mapfile -t S < $D2/s-deny-audit.txt; lr $R l6dnsched 1 deny-audit-main "${S[@]}" </dev/null )
echo "SCHED-DENY-AUDIT DONE $(date -u +%TZ) main=$R"
