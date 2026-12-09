#!/bin/bash
# test-stayinline.sh [header lp slotdefault] (L6 10 Dec): stub test of the stay-in-line fix (XO 14:06Z). Defaults are the staged
# copies (postcut-hdr-wx.sh, lp.sh.wx, slotdefault.sh.wx); pass the live trio to see the arms fail. Every picker, launcher,
# placement and gh call is a stub in a scratch dir; nothing live is read or written (the header's `cd $RR` is a cd only, and
# the header holds definitions only).
HD=${1:-/tmp/lane_six/postcut-hdr-wx.sh}; LP=${2:-/tmp/lane_six/lp.sh.wx}; SD=${3:-/tmp/lane_six/slotdefault.sh.wx}
H=807460dbb3213e7a3285116fe0b7f417b7e7584f; H2=bbb2c6529045a2d32979d405f7a4a22f47a9bc14
T=$(mktemp -d /tmp/lane_six/tsl.XXXX); trap 'rm -rf "$T"' EXIT; mkdir -p $T/sd $T/run $T/wd $T/wx
pass=0; fail=0; ok() { if eval "$2"; then pass=$((pass+1)); echo "PASS $1"; else fail=$((fail+1)); echo "FAIL $1 ${3:-}"; fi; }
# --- S1: slotdefault's wait is wall-clock and ends in a countable WAIT-EXPIRED line
cp "$SD" $T/sd/slotdefault.sh; echo 'l6_docsonly() { return 1; }' > $T/sd/docsonly.sh
printf 'sleep 2; echo HOLD\n' > $T/sd/slotpick.sh; printf '. "$(dirname "$0")/slotdefault.sh"\necho "SLOT=$L6_SLOT"\n' > $T/sd/queue-X-t.sh
t0=$(date +%s); o=$(cd $T/sd && env -u L6_SLOT SLOTPICK_TAGHINT="sdtag #86164" SLOTPICK_HOLD_WAIT_S=4 SLOTPICK_HOLD_SLEEP_S=1 SLOTPICK_WX_LOG=$T/sd/wx.log timeout 30 bash queue-X-t.sh $H 2>&1); rc=$?; el=$(( $(date +%s) - t0 ))
ok S1-wallclock-bound '[ $rc = 4 ] && [ $el -le 11 ]' "(rc=$rc elapsed=${el}s: limit 4 s + one pick round; a bound, not the discriminating arm: live adds 60 per HOLD round and ends early here)"
ok S1-wait-expired-line 'grep -q "^WAIT-EXPIRED sdtag d0f5767d waited" <<< "$o" && grep -q "WAIT-EXPIRED sdtag d0f5767d" $T/sd/wx.log 2>/dev/null' "(out: $(tr '\n' '|' <<< "$o" | cut -c1-200))"
# --- the launcher helpers, sourced with stubs
cat > $T/placed.sh <<EOF
l6_placed() { echo "\$*" >> $T/placements; }; l6_placed_recent() { return 1; }; l6_why() { echo error; }; l6_first() { echo "\${1:0:80}"; }
EOF
printf 'echo "${SLOTPICK_STUB:-HOLD}"\n' > $T/run/slotpick.sh
printf 'echo "DETACHED-LAUNCH rc=0 stub $*"\n' > $T/run/queue-X-gaterow.sh
printf 'echo "WAIT-EXPIRED chtag d0f5767d waited 4 s"; echo "HELD-NOT-LAUNCHED stub" >&2; exit 4\n' > $T/run/queue-X-chatfull.sh
helpers() {  # helpers <cmd...>: run one helper call in a subshell with the header sourced and every outside call stubbed
  ( set +u; export L6_PLACED_SH=$T/placed.sh L6_LP_SH="$LP" L6_FIRSTASK_LOG=$T/fa.log LP_WAITDIR=$T/wd L6_WX_DIR=$T/wx L6_WX_LOG=$T/wx.log
    export L6_PICK_WAIT_S=3 LP_SLEEP_S=1 LP_FAST_S=1 SLOTPICK_HOLD_WAIT_S=2 L6_LAUNCH_GRACE_S=2
    . "$HD" >/dev/null 2>&1; cd $T/run; cur() { echo "${CUR_STUB:-$H OPEN}"; }; tlg_step() { echo 'T:check-tests-lane|true'; }
    "$@" ) 2>&1; }
# S2 gate: a pick that never gets a slot gives up by wall clock, writes WAIT-EXPIRED and the re-place record of the call
t0=$(date +%s); o=$(timeout 20 bash -c "$(declare -f helpers); T=$T; H=$H; HD=$HD; LP=$LP; helpers gate 16164 $H gwtag 0 scripts/x.sh"); el=$(( $(date +%s) - t0 ))
ok S2-pick-wallclock '[ $el -le 10 ]' "(elapsed ${el}s)"
ok S2-wait-expired-log 'grep -q "WAIT-EXPIRED gwtag d0f5767d pr=16164" $T/wx.log 2>/dev/null'
ok S2-record-is-the-call '[ "$(cat $T/wx/gwtag-d0f5767d.call 2>/dev/null)" = "gate 16164 $H gwtag 0 scripts/x.sh " ]' "($(cat $T/wx/gwtag-d0f5767d.call 2>/dev/null))"
# S3 ltl (lpick): same, through the tests-lane pick
o=$(timeout 20 bash -c "$(declare -f helpers); T=$T; H=$H; HD=$HD; LP=$LP; helpers ltl 16164 $H tltag $H2")
ok S3-lpick-record '[ -e $T/wx/tltag-d0f5767d.call ] && grep -q "WAIT-EXPIRED tltag" $T/wx.log'
# S4 chat: slotdefault's expiry inside chatfull is recorded; the outer timeout is the wait limit + grace, not 4 h
o=$(timeout 20 bash -c "$(declare -f helpers); T=$T; H=$H; HD=$HD; LP=$LP; helpers chat 16164 $H chtag")
ok S4-chat-record '[ "$(cat $T/wx/chtag-d0f5767d.call 2>/dev/null)" = "chat 16164 $H chtag " ]' "($(tr '\n' '|' <<< "$o" | cut -c1-160))"
printf 'sleep 15; echo late\n' > $T/run/queue-X-chatfull.sh
t0=$(date +%s); o=$(timeout 30 bash -c "$(declare -f helpers); T=$T; H=$H; HD=$HD; LP=$LP; helpers chat 16164 $H chtag2"); el=$(( $(date +%s) - t0 ))
ok S4-launch-bounded '[ $el -le 9 ]' "(elapsed ${el}s; live waits the whole 15 s stub under timeout 14400)"
# S5 a row that gets a slot: launched, no WAIT-EXPIRED, no record
rm -f $T/wx.log; o=$(timeout 20 bash -c "$(declare -f helpers); T=$T; H=$H; HD=$HD; LP=$LP; SLOTPICK_STUB=q helpers gate 16164 $H oktag 0 scripts/x.sh")
ok S5-slot-unchanged 'grep -q "DETACHED-LAUNCH rc=0" <<< "$o" && [ ! -e $T/wx.log ] && [ ! -e $T/wx/oktag-d0f5767d.call ]' "($(tr '\n' '|' <<< "$o" | cut -c1-160))"
# S6 the re-placer: unchanged head -> a one-row launcher with that call; moved head -> dropped
mkdir -p $T/wx2 $T/out; printf 'gate 16164 %s gwtag 0 scripts/x.sh \n' $H > $T/wx2/gwtag-d0f5767d.call; printf 'chat 16165 %s chtag \n' $H > $T/wx2/chtag-d0f5767d.call
printf '#!/bin/bash\ncase "$1" in 16164) echo "%s OPEN";; *) echo "%s OPEN";; esac\n' $H $H2 > $T/cur.sh; chmod +x $T/cur.sh
WX_DRY=1 WX_DIR=$T/wx2 WX_LOG=$T/wx2.log WX_HDR="$HD" WX_OUT=$T/out WX_CUR_CMD=$T/cur.sh bash ${WXR:-/tmp/lane_six/wx-replace.sh}
lf=$(ls $T/out/postcut-rows-wx-gwtag-d0f5767d-*.sh 2>/dev/null | head -1)
ok S6-replaced '[ -n "$lf" ] && grep -qx "( gate 16164 $H gwtag 0 scripts/x.sh  </dev/null ) &" "$lf" && bash -n "$lf" && ls $T/wx2/gwtag-d0f5767d.call.replaced-* >/dev/null 2>&1'
ok S6-dropped 'grep -q "DROPPED chtag-d0f5767d #86165: now f378389f OPEN" $T/wx2.log && ls $T/wx2/chtag-d0f5767d.call.dropped-* >/dev/null 2>&1'
# S7 (observer condition 1): slotdefault writes a .qx record of the exact call for a caller with no helper record; none when L6_CALL is set
q=$(ls $T/sd/wait-expired/*.qx 2>/dev/null | head -1)
ok S7-qx-written '[ -n "$q" ] && sed -n 1p "$q" | grep -qx "cwd=$T/sd" && sed -n 2p "$q" | grep -qF "SLOTPICK_TAGHINT=sdtag\\ #86164" && sed -n 2p "$q" | grep -q "bash $T/sd/queue-X-t.sh $H\$"' "($(cat "$q" 2>/dev/null | tr '\n' '|' | cut -c1-220))"
n0=$(ls $T/sd/wait-expired/*.qx 2>/dev/null | wc -l)
(cd $T/sd && env -u L6_SLOT L6_CALL="gate 1 x" SLOTPICK_TAGHINT="hx #86164" SLOTPICK_HOLD_WAIT_S=2 SLOTPICK_HOLD_SLEEP_S=1 SLOTPICK_WX_LOG=$T/sd/wx.log timeout 30 bash queue-X-t.sh $H2 >/dev/null 2>&1)
ok S7-none-with-helper-record '[ "$(ls $T/sd/wait-expired/*.qx 2>/dev/null | wc -l)" = "$n0" ]'
# S8-S10 the re-placer on .qx records: re-run as written (dry); dropped when launched elsewhere since; dropped at a moved head
mkdir -p $T/wx3 $T/ld; [ -n "$q" ] && cp "$q" $T/wx3/a.qx && cp "$q" $T/wx3/b.qx && sed "s/$H/$H2/g" "$q" > $T/wx3/c.qx
touch -d '1 minute ago' $T/wx3/b.qx; printf '{"tag": "x", "sha": "%s", "args": "%s"}\n' $H $H > $T/ld/x-${H:0:8}-q.json
WX_QX_MIN_WAIT_S=0 WX_DRY=1 WX_DIR=$T/wx3/none WX_LOG=$T/wx3.log WX_HDR="$HD" WX_OUT=$T/out WX_CUR_CMD=$T/cur.sh WX_LAUNCH_DIR=$T/ld bash ${WXR:-/tmp/lane_six/wx-replace.sh}
mkdir -p $T/wx3/one $T/wx3/two $T/wx3/three; mv $T/wx3/a.qx $T/wx3/one/; mv $T/wx3/b.qx $T/wx3/two/; mv $T/wx3/c.qx $T/wx3/three/
touch -d '1 minute ago' $T/wx3/two/b.qx
WX_QX_MIN_WAIT_S=0 WX_DRY=1 WX_DIR=$T/wx3/two WX_LOG=$T/wx3.log WX_CUR_CMD=$T/cur.sh WX_LAUNCH_DIR=$T/ld bash ${WXR:-/tmp/lane_six/wx-replace.sh}
rm -f $T/ld/*.json
WX_QX_MIN_WAIT_S=0 WX_DRY=1 WX_DIR=$T/wx3/one WX_LOG=$T/wx3.log WX_CUR_CMD=$T/cur.sh WX_LAUNCH_DIR=$T/ld bash ${WXR:-/tmp/lane_six/wx-replace.sh}
WX_QX_MIN_WAIT_S=0 WX_DRY=1 WX_DIR=$T/wx3/three WX_LOG=$T/wx3.log WX_CUR_CMD=$T/cur.sh WX_LAUNCH_DIR=$T/ld bash ${WXR:-/tmp/lane_six/wx-replace.sh}
ok S8-qx-replaced 'grep -q "REPLACED(dry) a #86164 d0f5767d: cd $T/sd && env .*bash $T/sd/queue-X-t.sh $H" $T/wx3.log && ls $T/wx3/one/a.qx.replaced-* >/dev/null 2>&1' "($(tr '\n' '|' < $T/wx3.log 2>/dev/null | cut -c1-300))"
ok S9-qx-launched-elsewhere 'grep -q "DROPPED b: launched elsewhere since the record (x-d0f5767d-q.json)" $T/wx3.log'
ok S10-qx-moved-head 'grep -q "DROPPED c #86164: now d0f5767d OPEN (was f378389f)" $T/wx3.log'
# S11 a short-wait caller's record (SLOTPICK_HOLD_WAIT_S below WX_QX_MIN_WAIT_S, as guest-intake's 120 s) is dropped, never re-placed
mkdir -p $T/wx4; [ -n "$q" ] && cp "$q" $T/wx4/g.qx
WX_DRY=1 WX_DIR=$T/wx4 WX_LOG=$T/wx4.log WX_CUR_CMD=$T/cur.sh WX_LAUNCH_DIR=$T/ld bash ${WXR:-/tmp/lane_six/wx-replace.sh}
ok S11-qx-short-wait-dropped 'grep -q "DROPPED g: short-wait caller (SLOTPICK_HOLD_WAIT_S=4 < 300)" $T/wx4.log && ! grep -q REPLACED $T/wx4.log && ls $T/wx4/g.qx.dropped-* >/dev/null 2>&1' "($(tr '\n' '|' < $T/wx4.log 2>/dev/null | cut -c1-200))"
# S12 (observer 9 Dec): a caller waiting 1800 s is above the 300 s threshold and is re-placed as written
mkdir -p $T/wx5; [ -n "$q" ] && sed 's/SLOTPICK_HOLD_WAIT_S=4 /SLOTPICK_HOLD_WAIT_S=1800 /' "$q" > $T/wx5/m.qx
WX_DRY=1 WX_DIR=$T/wx5 WX_LOG=$T/wx5.log WX_CUR_CMD=$T/cur.sh WX_LAUNCH_DIR=$T/ld bash ${WXR:-/tmp/lane_six/wx-replace.sh}
ok S12-qx-1800-replaced 'grep -q "SLOTPICK_HOLD_WAIT_S=1800" $T/wx5/m.qx* && grep -q "REPLACED(dry) m #86164" $T/wx5.log && ! grep -q DROPPED $T/wx5.log' "($(tr '\n' '|' < $T/wx5.log 2>/dev/null | cut -c1-200))"
echo "RESULT $pass pass, $fail fail ($(basename "$HD") $(basename "$LP") $(basename "$SD"))"; [ $fail -eq 0 ]
