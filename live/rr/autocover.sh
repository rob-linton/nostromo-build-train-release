#!/bin/bash
# autocover.sh (L6 3 Dec, XO + Captain "fix the build train"): ONE pass. For every arm result in arm_worker/ newer than the
# back-fill: AUTOCOVER_STAMP=<file dated earlier> AUTOCOVER_KEEPSTAMP=1 (the live stamp is left alone)
# last pass, take the PR's newest finished arm (run-<PR>-par.log: last "ARM <PR> head=<h8> ... host=..." with ARM-DONE after
# it). It acts only when that h8 is the PR's CURRENT origin head (a stale arm never gets covers), runs armcover-list.py and,
# when it lists gates, launches ONE cover row (queue-X-armcover.sh, slotpick picks the slot) unless a cover row for this
# PR+head was already launched (rr/launch/cover<PR>-<h8>-*.json). The bar is unchanged: the same gates at the same head;
# only the hand-off is gone. Log: rr/autocover.log. AUTOCOVER_DRY=1 prints instead of launching (fixture).
set -u; RR=${AUTOCOVER_RR:-/var/tmp/example-lane/rr}; HA=${AUTOCOVER_HA:-/var/tmp/example-lane/arm_worker}; G=/home/reviewer/src/sample_project6
# L6 9 Dec (-54 16:49Z, after (b) the head cache): achead <PR> reads rr/pr-heads.tsv (headcache-writer.sh, one gh pr list per
# 60 s) when its "# written <epoch>" line is at most AUTOCOVER_HEADCACHE_MAX_AGE_S (180) old and it lists the PR; otherwise (no
# file, stale, bad header, PR not listed) the same ls-remote as before. AUTOCOVER_HEAD (tests) still wins at each call site.
achead() { local f=${AUTOCOVER_HEADCACHE:-/var/tmp/example-lane/rr/pr-heads.tsv} w h
  if [ -r "$f" ]; then w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}')
    if [[ "$w" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - w )) -le "${AUTOCOVER_HEADCACHE_MAX_AGE_S:-180}" ]; then
      h=$(awk -F'\t' -v p="$1" '$1==p {print $2; exit}' "$f"); [ ${#h} = 40 ] && { echo "$h"; return; }; fi; fi
  git -C $G ls-remote origin refs/pull/$1/head 2>/dev/null | cut -f1; }
ST=${AUTOCOVER_STAMP:-$RR/autocover.stamp}; LOG=${AUTOCOVER_LOG:-$RR/autocover.log}; now=$(date -u +%TZ)
. $RR/tlhold-int.sh   # L9 2 Dec: TL-HOLD-INT defers the tests-lane cover on integration PRs
. $RR/handrows.sh     # L6 12 Dec (acgate v4, leak (d)): hand_rows for the gate-cover guard in cover_launch
[ -e "$ST" ] || touch -d '30 minutes ago' "$ST"; touch "$ST.new"
# L6 3 Dec (XO: a launch never blocks a turn; a row never vanishes): covers launch with SLOTPICK_HOLD_WAIT_S=0, so a slotpick
# HOLD returns at once (HELD-NOT-LAUNCHED) instead of waiting inside this 600 s pass. When a split launched fewer rows than
# gates, launch/.autocover-held-<PR>-<h8> is written, and every later pass relaunches ONLY the gates with no launch record
# yet (the per-PR glob skip would otherwise hide them), until all have one or the PR head moves.
# L6 5 Dec (XO, autocover finding): a gate counts as launched when a per-gate cover record exists OR any launch record at this
# head names it as its own token in "args" (a hand cover row such as cover15678h or l1nr15682 runs several gates in one row).
gate_launched() { local p=$1 h8=$2 H=$3 g=$4 f a
  compgen -G "$RR/launch/cover${p}g$(printf '%s' "$g" | md5sum | cut -c1-4)-$h8-*.json" >/dev/null && return 0
  for f in "$RR"/launch/*-"$h8"-*.json; do [ -e "$f" ] || continue; grep -qF "\"sha\": \"$H\"" "$f" || continue
    a=$(grep -o '"args": "[^"]*"' "$f"); a=${a#\"args\": \"}; a=${a%\"}; a=${a//'\\ '/ }; case " $a " in *" $g "*) return 0;; esac
    # -54 10 Dec (XO; observer ruling): a v2 tests-lane row (queue-X-l1-rows-run.sh, tlg-v2: its args carry the step as
    # "T:check-tests-lane|<cmd>", JSON-escaped in the record: a backslash or the bar follows the label) runs the check-tests-lane gate at this head; it
    # credits that gate like a cover record, so a held marker stops re-queuing a whole-crate cover (#86119, #86170, #86124).
    if [ "$g" = scripts/check-tests-lane.sh ]; then case " $a " in *" T:check-tests-lane"['\|']*) return 0;; esac; fi; done; return 1; }
# L6 12 Dec (STAGED v2): l6one_launched <PR> <h8> <head40>: 0 when a launch record l6one<PR>[letters]-<h8>-<slot>.json carries "sha": "<head40>"
# (exact head, as gate_launched; a same-h8 other commit does not count). Sets L6ONE_TAG. Records only: a row still waiting for its slot has none.
# v6 (L6 12 Dec 10:0xZ, XO via coordinator, leak (c)): l6one_waiting: a hand l6one<PR> row WAITING at this head, read the way auto-one
# reads it (/tmp/lane_six/live-dup-check.sh <h8> l6one<PR>: LIVE lines of active launchers that hold this head). A LIVE line counts only when
# it names l6one<PR> and either this head's h8 or a variable head ($H/$G rows), so a row for an older head of the PR does not.
l6one_waiting() { local p=$1 h8=$2 o l
  o=$(timeout 60 bash "${AUTOCOVER_DUPCHK:-/tmp/lane_six/live-dup-check.sh}" "$h8" "l6one$p" 2>/dev/null </dev/null 8>&-)
  l=$(grep '^LIVE' <<< "$o" | grep -E "(^|[^0-9A-Za-z])l6one${p}[a-z]*([^0-9A-Za-z]|\$)" | grep -E "${h8}|[$][A-Z]" | head -n 1)
  [ -n "$l" ] || return 1; L6ONE_LIVE=$(awk '{print $2}' <<< "$l" | tr -d :); return 0; }
l6one_launched() { local p=$1 h8=$2 H=$3 f b
  for f in "$RR"/launch/l6one"$p"*-"$h8"-*.json; do [ -e "$f" ] || continue; b=${f##*/}; [[ "${b%%-*}" =~ ^l6one${p}[a-z]*$ ]] || continue
    grep -qF "\"sha\": \"$H\"" "$f" && { L6ONE_TAG=${b%.json}; return 0; }; done; return 1; }
# (b) the launch itself, in the background: it waits for a slot (AUTOCOVER_WAIT_S, default 4 h, like a launcher's pick) instead of
# one slotpick try per pass, under the per-PR lock (fd 8, inherited), so no other pass relaunches the PR while it waits.
# .autocover-wait-<PR>-<h8> tells L6's launchers (lp.sh pick) to yield for 20 min, so a waiting cover wins the next PACE window.
cover_finish() {
  local p=$1 H=$2 h8=$3 k=$4 hm=$5 wf=$6 W=$7 o nl ng ntl lr lk lf
  o=$(SLOTPICK_HOLD_WAIT_S=$W bash $RR/queue-X-coversplit.sh $p $H "$k" 8>&- 2>&1 | grep -oE '[a-z0-9]+-[0-9a-f]{8}-[a-z0-9]+ DETACHED-LAUNCH rc=0|NO LAUNCH LINE|TL-NOFIX-NOT-LAUNCHED|ONEROW-GATES=[0-9]+|ONEROW-GREEN-DROPPED|ONEROW-STRIPPED-AT-CUT|Error.*' | sed 's/ DETACHED-LAUNCH rc=0//' | tr '\n' ' ')
  rm -f "$wf"; echo "$now LAUNCH #$p $h8 gates: $k -> $o (ended $(date -u +%TZ))" >> "$LOG"
  # L6 7 Dec (option B phase 1; -54 contract e7ffe5e9): after an actual whole-crate launch report it: under record with
  # --launched-today (recorded, no later answer changes, so the record still sees DUE), under on with --launched (DUE or fallback);
  # keep a DUE launch's key for the retarget check, and drop the one-time force file
  if [ "${WC_MODE:-off}" != off ] && grep -q "g$(printf '%s' scripts/check-tests-lane.sh | md5sum | cut -c1-4)-$h8-" <<< "$o"; then
    rm -f "$RR/launch/.wholecrate-force-$p-$h8"
    lf=--launched; [ "$WC_MODE" = record ] && lf=--launched-today
    lr=$(timeout 60 python3 "${WC_DUE:-$RR/wholecrate-due.py}" $lf "$p" "$H" 2>/dev/null </dev/null | tail -n 1)
    lk=$(grep -oE 'key=[^ ]+' <<< "$lr" | head -n 1 | cut -c5-)
    # review HIGH-1: only a launch that followed a DUE keeps its key, and never a placeholder key (":?", no key known)
    [ "${WC_DUELAUNCH:-0}" = 1 ] && [ -n "$lk" ] && [ "$lk" != - ] && [[ "$lk" != *:\? ]] && echo "$lk" > "$RR/launch/.wholecrate-key-$p-$h8"
    echo "$now WC-LAUNCHED #$p $h8: ${lr:-no answer from --launched}" >> "$LOG"; fi
  nl=$(grep -oE '[a-z0-9]+-[0-9a-f]{8}-[a-z0-9]+' <<< "$o" | wc -l); ng=$(wc -w <<< "$k")
  ntl=$(grep -o 'TL-NOFIX-NOT-LAUNCHED' <<< "$o" | wc -l)
  [ "$ntl" -gt 0 ] && echo "$now TL-NOFIX #$p $h8: tests-lane cover not launched, the head lacks the tests-lane fix: needs a rebase onto main (no retry)" >> "$LOG"
  # L6 12 Dec (STAGED, one-row mode, rr/COVER-ONE-ROW): one <tagprefix>one row carries ONEROW-GATES=<n> gates (its tag counted once
  # above, so n-1 more), and a gate dropped as green at this head (ONEROW-GREEN-DROPPED) needs no launch; both count as launched.
  # L6 16 Dec (observer 02:31 AEDT, #86898): a gate the cut strip took out of the row (ONEROW-STRIPPED-AT-CUT, one per gate, from
  # coversplit) is handled too: it is not in ONEROW-GATES, and counting it here keeps a part-stripped row from HELD + a retry loop.
  nog=$(grep -oE 'ONEROW-GATES=[0-9]+' <<< "$o" | awk -F= '{s += $2 - 1} END {print s + 0}'); ngr=$(grep -oE 'ONEROW-GREEN-DROPPED|ONEROW-STRIPPED-AT-CUT' <<< "$o" | wc -l)
  nl=$((nl + ntl + nog + ngr))
  if [ "$nl" -lt "$ng" ]; then : > "$hm"; echo "$now HELD #$p $h8 launched $nl of $ng gates (no slot in ${W}s); the rest retry next pass" >> "$LOG"; else rm -f "$hm"; fi
}
cover_launch() {
  local p=$1 H=$2 h8=$3 k k2 g kk o nl ng hm="$RR/launch/.autocover-held-$1-$3"
  # L6 9 Dec (Captain order via XO; observer scope and review 14:44 AEDT): no covers for a documentation-only change, judged
  # by rr/docs_no_rows.py against the PR's own base.
  # L6 10 Dec (XO + observer: the DOCS-ONLY re-ask): the answer may predate the signer's first grade of this head, so a marker
  # (.autocover-docsonly-<PR>-<h8> = the epoch of this answer) lets the docs-only loop below re-ask once the signer grades it later.
  . $RR/docsonly.sh; if l6_docsonly "$H" "$p" "cover$p"; then echo "$now DOCS-ONLY #$p $h8 (${L6_DOCSONLY_WHY:-}: no covers, Captain order 9 Dec)" >> "$LOG"; rm -f "$hm"; date +%s > "$RR/launch/.autocover-docsonly-$p-$h8"; return; fi
  rm -f "$RR/launch/.autocover-docsonly-$p-$h8"
  k=$(python3 $RR/armcover-list.py $p $H 2>&1 | tail -n 1)
  case "$k" in scripts/*|Documentation/*) ;; *) echo "$now NONE #$p $h8 ($k)" >> "$LOG"; rm -f "$hm"; return;; esac
  # L6 11 Dec 14:4xZ (XO MAJOR, after the Captain's no-whole-crate order): where the arm lists the tests-lane gate (now always dropped
  # below), launch the change's NAMED-program cover instead (rr/namedcover-launch.sh: once per head, OVER-BUDGET checked, detached).
  # L6 12 Dec (STAGED v2, one build per head; optimiser via XO): while rr/COVER-ONE-ROW exists (AUTOCOVER_ONEROW_SWITCH overrides), a head
  # that already has an l6one<PR> launch record AT THIS head40 (l6one_launched: the record's full "sha", as gate_launched reads it) gets
  # no named-cover row (cover<PR>g1281): its named/clippy T: steps ride in the l6one row. Switch absent: the call is as before.
  if [[ " $k " == *" scripts/check-tests-lane.sh "* ]]; then
    if [ -e "${AUTOCOVER_ONEROW_SWITCH:-/var/tmp/example-lane/rr/COVER-ONE-ROW}" ] && l6one_launched "$p" "$h8" "$H"; then
      echo "$now NAMED-COVER-SKIP #$p $h8: $L6ONE_TAG is launched at this head (one build per head): no cover${p}g1281" >> "$LOG"
    # AUTO-ONE (L6 12 Dec, optimiser + Captain throughput via L6): rr/auto-one.sh placed l6one<PR> at this head WITH its named tests
    # (marker launch/.autoone-<PR>-<h8> "PLACED <epoch> <labels>"): no second named row. A marker whose labels hold no -named/-lib step
    # (a top-up of CI steps only) does not skip it.
    elif grep -qE '^PLACED .*-(named|lib)( |$)' "$RR/launch/.autoone-$p-$h8" 2>/dev/null; then
      echo "$now NAMED-COVER-SKIP #$p $h8: auto-one placed l6one$p with its named tests at this head (one build per head): no cover${p}g1281" >> "$LOG"
    # v6 (leak (c), #85200 35df3741 and #86231 4e0c974b: the hand l6one was still WAITING in its launcher, so the named cover went too):
    # (1) a hand l6one<PR> waiting at this head counts like a launched one; (2) XO 12 Dec: while auto-one is live (rr/auto-one.sh, no
    # rr/AUTO-ONE-OFF) and serves this PR's base (main or integration/ExampleOrg-agents), its l6one carries the named tests when no row
    # has them, so autocover places no named row. A stacked base, or a base gh cannot read, keeps the named cover (auto-one never
    # serves those heads).
    elif [ -e "${AUTOCOVER_ONEROW_SWITCH:-/var/tmp/example-lane/rr/COVER-ONE-ROW}" ] && l6one_waiting "$p" "$h8"; then
      echo "$now NAMED-COVER-SKIP #$p $h8: a hand l6one$p row waits at this head in launcher $L6ONE_LIVE (one build per head): no cover${p}g1281" >> "$LOG"
    elif [ ! -e "${AUTOONE_OFF:-$RR/AUTO-ONE-OFF}" ] && [ -e "$RR/auto-one.sh" ] \
         && aob=$(timeout 30 ${AUTOCOVER_GH:-gh} pr view "$p" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName 2>/dev/null </dev/null 8>&-) \
         && { [ "$aob" = main ] || [ "$aob" = integration/ExampleOrg-agents ]; }; then
      echo "$now NAMED-COVER-SKIP #$p $h8: auto-one is live and serves base $aob; its l6one carries the named tests (XO 12 Dec): no cover${p}g1281" >> "$LOG"
    else now="$now" bash $RR/namedcover-launch.sh "$p" "$H" >> "$LOG" 2>&1; fi; fi
  k=$(tlhold_filter "$p" "$k" "$H"); [ -n "$k" ] || { echo "$now NONE #$p $h8 (TL-HOLD-INT left no gate)" >> "$LOG"; rm -f "$hm"; return; }
  # L6 9 Dec (observer P = A, via XO; live only in the SAME minute as L9's signer change): the three workspace-compile checks no
  # longer run per head; the union runs them on the landing tree. They are dropped from the cover list and logged, never launched.
  k2=; for g in $k; do case "$g" in scripts/check-integration-targets-compile.sh|scripts/check-consumer-workspaces-compile.sh|scripts/check-consumer-workspaces-test.sh)
    echo "$now UNION-ONLY #$p $h8 $g (runs in the union, not per head)" >> "$LOG";; *) k2="$k2 $g";; esac; done; k=${k2# }
  [ -n "$k" ] || { echo "$now NONE #$p $h8 (only union-only gates were listed)" >> "$LOG"; rm -f "$hm"; return; }
  # L6 12 Dec (Captain #3/#4 via optimiser: GATES34): built on COVER-ONE-ROW v2 (3349d499). While rr/GATES34-SCHEDULED or rr/GATESC-SCHEDULED exists, the gates that
  # now run on a schedule (rr/gates34.py: GATES34 = vector security suites, bin-target tests, governance battery; GATESC = package
  # manifest, retrieval eval, and API-only build when the signer hook says so) leave this list, unless the PR is in rr/CUT3-KEEP.txt
  # or edits that gate's own suite. The arm's NOT-RUN/CB list (armcover-list.py, the signer's reasons) is filtered here, so a
  # filtered gate never gets a cover row or a held marker. v2 (Part D): + the share-cap guard and the four always-run arm gates. Every decision is one line in autocover.log. Both files absent: the
  # helper is not called and the list is as before. A helper that gives no answer keeps every gate (fail toward running).
  if { [ -e "${GATES34_SCHEDULED_FILE:-/var/tmp/example-lane/rr/GATES34-SCHEDULED}" ] || [ -e "${GATESC_SCHEDULED_FILE:-/var/tmp/example-lane/rr/GATESC-SCHEDULED}" ]; } \
     && [[ " $k " =~ (vector-security-suites|bin-target-tests|governance-safety-battery|api-only-build|sampleci-package-manifest|retrieval-eval|share-cap-guard|config-safety-battery|gate-nonvacuity-floors|secrets-off-argv-s13y|vector-ux-acceptance) ]]; then
    g34o=$(timeout 180 python3 -I "${GATES34_HELPER:-$RR/gates34.py}" filter "$p" "$H" - $k 2>/dev/null </dev/null)
    if grep -q '^TOKENS' <<< "$g34o"; then awk -v n="$now" '/^LOG /{print n " " substr($0, 5)}' <<< "$g34o" >> "$LOG"; k=$(sed -n 's/^TOKENS //p' <<< "$g34o" | tail -n 1)
    else echo "$now GATES34-ERROR #$p $h8: rr/gates34.py gave no answer; every gate kept (today's behaviour)" >> "$LOG"; fi
    [ -n "$k" ] || { echo "$now NONE #$p $h8 (only scheduled gates were listed: GATES34)" >> "$LOG"; rm -f "$hm"; return; }
  fi
  # L6 6 Dec (XO; L9 finding 12:16Z): EVERY cover_launch, held or new-arm, launches only the gates with no launch record at this
  # sha (a hand row's or an earlier cover's). Before, only a held PR was filtered: the new-arm pass launched cover15926gf384 six
  # minutes after l1tl15926 ran the same gate at the same head, and it held the ordered head at TL-CAP for 11+ minutes.
  # L6 7 Dec (option B phase 1): a DUE under a new key (base retargeted) has a force file and passes gate_launched once; the
  # file goes when cover_finish sees that gate launched. The ready file (this pass's DUE) gives the launch the "wcready" hint word.
  k2=; for g in $k; do
    if [ "$g" = scripts/check-tests-lane.sh ] && [ -e "$RR/launch/.wholecrate-force-$p-$h8" ]; then k2="$k2 $g"; continue; fi
    gate_launched "$p" "$h8" "$H" "$g" || k2="$k2 $g"; done; k=${k2# }
  ut=; wd=0; ak=; if [ -e "$RR/launch/.wholecrate-ready-$p-$h8" ]; then [ "$k" = scripts/check-tests-lane.sh ] && ut=wcready; [[ " $k " == *" scripts/check-tests-lane.sh "* ]] && wd=1; ak=; [ $wd = 1 ] && ak=$(head -n 1 "$RR/launch/.wholecrate-ready-$p-$h8" 2>/dev/null); [[ "$ak" =~ ^$H:[A-Za-z0-9._/-]+$ ]] || ak=; rm -f "$RR/launch/.wholecrate-ready-$p-$h8"; fi
  # L6 7 Dec (XO + observer 19:32): this pass's own DUE answer (key from the ready file) rides to the guard, so it is not asked again;
  # WCG_CALLER=cover labels the guard's path. Neither is L6_-prefixed (the launch record does not keep them).
  ac="WCG_CALLER=cover"; [ -n "${ak:-}" ] && ac="$ac WCG_ASKED_BY=cover WCG_ASKED_KEY=$ak L6_PR=$p"
  if [ -z "$k" ]; then
    if [ -e "$hm" ]; then echo "$now HELD-DONE #$p $h8 every gate has a launch record" >> "$LOG"; rm -f "$hm"
    else echo "$now NEW-DONE #$p $h8 every gate has a launch record (no cover launched)" >> "$LOG"; fi; return; fi
  # L6 12 Dec (acgate v4, XO minute 10:55:23Z, leak (d); observer option (a)) rr/handrows.sh hand_rows reads the hand L6 rows at this head
  # (l6*<PR>, gatedw<PR>, lc*; auto-one's own l6one is not one). (1) A gate a hand row's launch record carries (gaterow token or a
  # T:<gate>| step) leaves the list for good, even after that row ends; every gate carried = no cover, marker dropped. (2) While any hand
  # row is not finished (state.db queued/running, not yet seen, or waiting in a launcher) the rest WAIT: one SKIP-GATE-COVER line, the held
  # marker is kept, so every pass asks again and, once every hand row has finished, the cover places what the arm still lists.
  # In plain English: while lane 6's own row is still running on this commit the gate row waits; then it runs what that row did not.
  ac_hc=$(hand_rows "$p" "$h8" "$H" gates $k); ac_hk=; k2=
  for g in $k; do ac_ht=$(awk -v g="$g" '$1 == "CARRIED" && $2 == g {print $3; exit}' <<< "$ac_hc"); if [ -n "$ac_ht" ]; then ac_hk="$ac_hk $g=$ac_ht"; else k2="$k2 $g"; fi; done
  grep -q '^UNREADABLE ' <<< "$ac_hc" && echo "$now HAND-RECORD-UNREADABLE #$p $h8: $(sed -n 's/^UNREADABLE //p' <<< "$ac_hc" | tr '\n' ' ')(carries and holds nothing)" >> "$LOG"
  grep -q '^CARRY-DROPPED ' <<< "$ac_hc" && echo "$now HAND-CARRY-DROPPED #$p $h8: $(sed -n 's/^CARRY-DROPPED //p' <<< "$ac_hc" | tr '\n' ';')(v5: the gate goes back on the list)" >> "$LOG"
  grep -q '^DBDOWN ' <<< "$ac_hc" && echo "$now HAND-STATE-UNREADABLE #$p $h8: $(sed -n 's/^DBDOWN //p' <<< "$ac_hc" | head -n 1) (hand rows count as not finished; asked again next pass)" >> "$LOG"
  if [ -n "$ac_hk" ]; then k=${k2# }
    # v5 (L9 strand finding): while a hand row is still live its carry may yet end notrun/lost, so the held marker stays and the next pass
    # asks again; only when every hand row has finished (each carry proven by an "== rc=" line) does the marker go.
    if [ -z "$k" ]; then echo "$now SKIP-GATE-COVER #$p $h8: hand rows at head carry every gate (${ac_hk# })" >> "$LOG"
      if grep -q '^LIVE ' <<< "$ac_hc"; then [ "${AUTOCOVER_DRY:-0}" = 1 ] || : > "$hm"; else rm -f "$hm"; fi; return; fi
    echo "$now GATE-COVER-PARTIAL #$p $h8: hand rows carry ${ac_hk# }; the cover keeps: $k" >> "$LOG"; fi
  ac_hl=$(awk '$1 == "LIVE" {print $2}' <<< "$ac_hc" | tr '\n' ' '); ac_hl=${ac_hl% }
  if [ -n "$ac_hl" ]; then echo "$now SKIP-GATE-COVER #$p $h8: hand rows at head not finished ($ac_hl); held, asked again each pass: $k" >> "$LOG"
    [ "${AUTOCOVER_DRY:-0}" = 1 ] || : > "$hm"; return; fi
  # L6 13 Dec (optimiser hourly 17:24Z: all 15 STRIPPED-AT-CUT EMPTY rows that hour were cover<PR>one rows, the same heads every pass,
  # each a slot pick + pacing charge for nothing): predict the cut strip (rr/headgate.sh l6_strip_at_cut, as auto-one's strip_predict;
  # nothing logged there) before any slot is asked. An empty prediction logs one STRIP-EMPTY-PREDICTED line, drops the held marker and
  # writes .autocover-stripempty-<PR>-<h8> holding the gate list; a later pass with the SAME list returns silently, a changed list
  # (a new arm gate) is predicted again. A helper that cannot load predicts nothing (fail toward launching, today's behaviour).
  if [ "$(cat "$RR/launch/.autocover-stripempty-$p-$h8" 2>/dev/null)" = "$k" ]; then rm -f "$hm"; return; fi
  if ( . "${AUTOCOVER_HEADGATE:-$RR/headgate.sh}" 2>/dev/null || exit 0; declare -F l6_strip_at_cut >/dev/null || exit 0
       L6_SAC_RR=${L6_SAC_RR:-$RR} L6_SAC_LOG=/dev/null l6_strip_at_cut "$p" "cover${p}one cover${p}one #$p" "$H" gates $k > /dev/null 2>&1 ) 7>&- 8>&- </dev/null; [ $? = 3 ]; then
    echo "$now STRIP-EMPTY-PREDICTED #$p $h8: the cut strip would empty cover${p}one ($k): no slot asked; not asked again for this gate list" >> "$LOG"
    [ "${AUTOCOVER_DRY:-0}" = 1 ] || { printf '%s' "$k" > "$RR/launch/.autocover-stripempty-$p-$h8"; rm -f "$hm"; }; return; fi
  if [ "${AUTOCOVER_DRY:-0}" = 1 ]; then echo "$now DRY #$p $h8 would launch: $k${ut:+ hint=$ut}" >> "$LOG"; return; fi
  # L6 7 Dec (XO 10:24Z, observer ruling 21:24 AEDT): L6_TAGSFX="#<PR>" puts the change number into the slot hint
  # (slotdefault.sh builds it from L6_TAGSFX), so slotpick classes the cover as its own change: release 1, members 2,
  # one-thing 3, else 4/5 as for any row naming a PR. L6_TAGSFX is kept in the launch record, so a mover relaunch keeps it.
  # (a) L6 5 Dec (XO): the marker goes down BEFORE the launch, so a pass killed mid-launch leaves it and the held loop retries
  # only the gates with no launch record; it is removed once every gate has one (cover_finish, or HELD-DONE).
  # L6 12 Dec (XO order B, throughput): NO .autocover-wait marker. Under the ordered picker (PICKER-ORDERED, ORDERED-K=1) a launcher that
  # yields to it (lp.sh pick: no ask while a marker is under 20 min old) keeps its rank, so a yielding HEAD blocked every waiter,
  # covers included, until pruned at 600 s stale (14:29:04-14:43:05Z: head gatedl4kg14961 silent 841 s; no pick 14:33:28-14:38:45Z).
  # The picker's class order already puts covers first. cover_finish still removes the (absent) file: harmless. Undo: restore the .bak.
  : > "$hm"
  export RR LOG now; U_TAG="$ut" L6_TAGSFX="#$p" WC_MODE="$(wc_mode)" WC_DUE="${WC_DUE:-}" WC_DUELAUNCH=$wd env $ac setsid bash -c "$(declare -f cover_finish); cover_finish \"\$@\"" _ "$p" "$H" "$h8" "$k" "$hm" "$RR/launch/.autocover-wait-$p-$h8" "${AUTOCOVER_WAIT_S:-14400}" </dev/null >/dev/null 2>&1 &
  echo "$now LAUNCH-BG #$p $h8 gates: $k${ut:+ hint=$ut} (waits up to ${AUTOCOVER_WAIT_S:-14400}s for slots, pid $!)" >> "$LOG"
}
# L6 12 Dec (XO, Captain rule 1 "draft until finished": the automatic loop skips drafts): ONE gh call gives the open PRs (OPEN)
# and, among them, the drafts (DRAFTS). A draft keeps its place in OPEN (held, docs-only and whole-crate markers are kept, not
# dropped as closed), but gets NO new cover: the cover pass logs "SKIP #N draft" and a held retry waits. A test may preset OPEN and
# DRAFTS (unset DRAFTS = none). In plain English: a pull request still being worked on gets no automatic test runs.
open_read() { local l; l=$(gh pr list -R ExampleOrg/sample_project --state open --limit 1000 --json number,isDraft -q '.[] | "\(.number) \(.isDraft)"' 2>/dev/null)
  OPEN=" $(awk '{print $1}' <<< "$l" | tr '\n' ' ') "; DRAFTS=" $(awk '$2 == "true" {print $1}' <<< "$l" | tr '\n' ' ') "; }
for j in $(find "$HA" -maxdepth 1 -name 'l6-*-res-*-par.json' -newer "$ST" 2>/dev/null); do
  p=$(basename "$j" | sed -E 's/^l6-([0-9]+)-res-.*/\1/'); L=$HA/run-$p-par.log; [ -f "$L" ] || continue
  h8=$(grep -oE "ARM $p head=[0-9a-f]{8}" "$L" | tail -n 1 | grep -oE '[0-9a-f]{8}$'); [ -n "$h8" ] || continue
  awk -v p="$p" -v h="$h8" '$0 ~ "ARM " p " head=" h {s=1} s && $0 ~ "ARM-DONE " p {d=1} END {exit d ? 0 : 1}' "$L" || continue
  H=${AUTOCOVER_HEAD:-$(achead $p)}
  [ "${H:0:8}" = "$h8" ] || { echo "$now SKIP #$p arm $h8 is not the origin head ${H:0:8}" >> "$LOG"; continue; }
  # a closed/merged PR keeps refs/pull/N/head: only OPEN PRs get covers (one gh call per pass, on the first candidate)
  [ -n "${OPEN+x}" ] || open_read
  [ "$OPEN" != "  " ] || { echo "$now SKIP #$p cannot read the open PR list" >> "$LOG"; unset OPEN; continue; }
  case "$OPEN" in *" $p "*) ;; *) echo "$now SKIP #$p not open" >> "$LOG"; continue;; esac
  case " ${DRAFTS:-} " in *" $p "*) echo "$now SKIP #$p draft (rule 1: no automatic covers until ready)" >> "$LOG"; continue;; esac
  case " ${DONE_PH:-} " in *" $p-$h8 "*) continue;; esac; DONE_PH="${DONE_PH:-} $p-$h8"   # one PR, two host results: once per pass
  # L6 4 Dec (Program C): a DENY head (unlisted author, fork, draft, hold, not on main, old head) gets no covers; a GUEST head's
  # covers go through slot_tier's guest tier and rows cap (a row over the cap is HELD and retried); fleet heads as before
  gv=$(python3 $RR/guest_gate.py sha "$H" 2>/dev/null | head -n 1); case "$gv" in DENY*) echo "$now SKIP #$p $h8 $gv (no covers)" >> "$LOG"; continue;; esac
  exec 8>"$RR/launch/.autocover-$p.lock"; flock -n 8 || { echo "$now SKIP #$p another autocover run is launching it" >> "$LOG"; continue; }   # live loop vs back-fill
  # L6 5 Dec (XO, (a)): an existing cover file no longer means "done" (a partial launch could leave no marker): it becomes a held
  # marker, so cover_launch launches only the gates with no launch record (HELD-DONE when there are none).
  if compgen -G "$RR/launch/cover$p-$h8-*.json" >/dev/null || compgen -G "$RR/launch/cover${p}g[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-$h8-*.json" >/dev/null; then
    [ -e "$RR/launch/.autocover-held-$p-$h8" ] || [ "${AUTOCOVER_DRY:-0}" = 1 ] || { : > "$RR/launch/.autocover-held-$p-$h8"; echo "$now RECHECK #$p $h8 cover records exist: only gates with no launch record go" >> "$LOG"; }; fi
  cover_launch "$p" "$H" "$h8"
done
# L6 5 Dec (XO GO 03:2xZ): the stamp moves once the new-arm loop is done, before the held loop. A pass the 600 s timeout
# cuts inside the held loop still advances it (the held markers carry their own retries), so the new-arm loop stays short.
[ "${AUTOCOVER_KEEPSTAMP:-0}" = 1 ] && rm -f "$ST.new" || mv "$ST.new" "$ST"
for hm in $(ls -tr "$RR"/launch/.autocover-held-* 2>/dev/null); do   # held PRs: their arm is not newer than the stamp any more. L6 5 Dec (XO GO): least recently tried first; a retry rewrites its marker, so a pass cut by the 600 s timeout no longer starves the markers that sort last
  [ -e "$hm" ] || continue; b=${hm##*/.autocover-held-}; p=${b%-*}; h8=${b##*-}
  H=${AUTOCOVER_HEAD:-$(achead $p)}
  [ -n "$H" ] || continue
  [ "${H:0:8}" = "$h8" ] || { echo "$now HELD-STALE #$p $h8: head is now ${H:0:8}; marker dropped (the new head's arm gets its own covers)" >> "$LOG"; rm -f "$hm"; continue; }
  # L6 3 Dec (XO GO): a held PR that is no longer OPEN gets no more retries (could not read the list = keep the marker, retry as before)
  [ -n "${OPEN+x}" ] || open_read
  if [ "$OPEN" = "  " ]; then unset OPEN; else case "$OPEN" in *" $p "*) ;; *) echo "$now HELD-CLOSED #$p $h8: PR is not open; marker dropped" >> "$LOG"; rm -f "$hm"; continue;; esac; fi
  case " ${DRAFTS:-} " in *" $p "*) echo "$now HELD-DRAFT #$p $h8: draft, held marker kept, no retry until ready" >> "$LOG"; continue;; esac
  exec 8>"$RR/launch/.autocover-$p.lock"; flock -n 8 || continue
  cover_launch "$p" "$H" "$h8"
done
# L6 10 Dec (XO + observer: the DOCS-ONLY re-ask). A DOCS-ONLY answer asked before the signer graded the head would never be
# asked again (no new arm, no held marker). Each .autocover-docsonly-<PR>-<h8> marker is re-asked through cover_launch once the
# signer's skip cache holds a grade of THAT head (H starts with h8) newer than the marker; a still-DOCS-ONLY answer rewrites the
# marker, so one signer grade gives at most one re-ask. Dropped at a moved head, a closed PR, or after DOCSONLY_MAX_AGE_S (24 h).
for dm in $(ls -tr "$RR"/launch/.autocover-docsonly-* 2>/dev/null); do
  [ -e "$dm" ] || continue; b=${dm##*/.autocover-docsonly-}; p=${b%-*}; h8=${b##*-}
  read -r dfirst _ 2>/dev/null < "$dm"; [[ "${dfirst:-}" =~ ^[0-9]+$ ]] || { rm -f "$dm"; continue; }
  if [ $(( $(date +%s) - dfirst )) -ge "${DOCSONLY_MAX_AGE_S:-86400}" ]; then
    echo "$now DOCS-ONLY-EXPIRED #$p $h8: no newer signer grade in $(( $(date +%s) - dfirst ))s; marker dropped" >> "$LOG"; rm -f "$dm"; continue; fi
  ct=$(timeout 30 python3 -I -c 'import json,sys
e=json.load(open(sys.argv[1])).get(sys.argv[2])
print(int(float(e["t"]))) if isinstance(e, dict) and str(e.get("H") or "").startswith(sys.argv[3]) else None' \
       "${AUTOCOVER_SKIP_CACHE:-/var/tmp/lane-nine/skip-cache.json}" "$p" "$h8" 2>/dev/null | grep -xE '[0-9]+')
  [ -n "$ct" ] && [ "$ct" -gt "$dfirst" ] || continue
  H=${AUTOCOVER_HEAD:-$(achead $p)}
  [ -n "$H" ] || continue
  [ "${H:0:8}" = "$h8" ] || { echo "$now DOCS-ONLY-STALE #$p $h8: head is now ${H:0:8}; marker dropped" >> "$LOG"; rm -f "$dm"; continue; }
  [ -n "${OPEN+x}" ] || open_read
  if [ "$OPEN" = "  " ]; then unset OPEN; continue; else case "$OPEN" in *" $p "*) ;; *) echo "$now DOCS-ONLY-CLOSED #$p $h8: PR is not open; marker dropped" >> "$LOG"; rm -f "$dm"; continue;; esac; fi
  case " ${DRAFTS:-} " in *" $p "*) echo "$now DOCS-ONLY-DRAFT #$p $h8: draft, marker kept, no re-ask until ready" >> "$LOG"; continue;; esac   # L6 12 Dec: rule 1 (the 15:09Z #85985 leak)
  exec 8>"$RR/launch/.autocover-$p.lock"; flock -n 8 || continue
  echo "$now DOCS-ONLY-REASK #$p $h8: the signer graded this head at $ct, after the DOCS-ONLY answer at $dfirst" >> "$LOG"
  cover_launch "$p" "$H" "$h8"
done
# L6 7 Dec (option B phase 1, XO; TEST-SCOPE-B section 4): whole-crate held markers (tlhold-int.sh wc_filter). record/on: every
# pass re-asks them through cover_launch, least recently tried first, at most WC_MAX_PER_PASS (8). A marker at a moved head or a
# closed PR is dropped. A marker older than WC_MAX_AGE_S (24 h), once its PR lock is held: under "on" its PR goes through
# cover_launch as today (WC_TODAY=1, WC-EXPIRED-FALLBACK, review HIGH-2: a held gate is never dropped unlaunched); under
# "record" (today's launch already happened) it is dropped.
# Switch removed (the undo): each marker is dropped and its PR goes through cover_launch once more, so a held gate launches as today.
wm_mode=$(wc_mode); wn=0
for wm in $(ls -tr "$RR"/launch/.wholecrate-held-* 2>/dev/null); do
  [ -e "$wm" ] || continue; [ "$wn" -lt "${WC_MAX_PER_PASS:-8}" ] || break
  b=${wm##*/.wholecrate-held-}; p=${b%-*}; h8=${b##*-}
  H=${AUTOCOVER_HEAD:-$(achead $p)}
  [ -n "$H" ] || continue
  [ "${H:0:8}" = "$h8" ] || { echo "$now WC-STALE #$p $h8: head is now ${H:0:8}; marker dropped" >> "$LOG"; rm -f "$wm"; continue; }
  [ -n "${OPEN+x}" ] || open_read
  if [ "$OPEN" = "  " ]; then unset OPEN; else case "$OPEN" in *" $p "*) ;; *) echo "$now WC-CLOSED #$p $h8: PR is not open; marker dropped" >> "$LOG"; rm -f "$wm"; continue;; esac; fi
  case " ${DRAFTS:-} " in *" $p "*) echo "$now WC-DRAFT #$p $h8: draft, marker kept, no re-ask until ready" >> "$LOG"; continue;; esac   # L6 12 Dec: rule 1; the WC loop launched drafts #85985 15:09Z and #84942 15:16Z
  read -r wfirst _ 2>/dev/null < "$wm"; [[ "${wfirst:-}" =~ ^[0-9]+$ ]] || wfirst=$(date +%s)
  exec 8>"$RR/launch/.autocover-$p.lock"; flock -n 8 || continue
  wn=$((wn + 1))
  if [ "$wm_mode" != off ] && [ $(( $(date +%s) - wfirst )) -ge "${WC_MAX_AGE_S:-86400}" ]; then rm -f "$wm"
    if [ "$wm_mode" = on ]; then echo "$now WC-EXPIRED-FALLBACK #$p $h8: held 24 h+; launches as today" >> "$LOG"; WC_TODAY=1 cover_launch "$p" "$H" "$h8"
    else echo "$now WC-EXPIRED #$p $h8: record marker dropped (today's launch already happened)" >> "$LOG"; fi; continue; fi
  touch "$wm"
  if [ "$wm_mode" = off ]; then rm -f "$wm"; echo "$now WC-UNDO #$p $h8: switch off, marker dropped; cover_launch as today" >> "$LOG"; fi
  cover_launch "$p" "$H" "$h8"
done
rm -f "$RR/launch/.wholecrate-spent-$$"
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34); AUTO-ONE, optimiser + Captain throughput order via L6): once every AUTOONE_EVERY_S (60 s; was 300, optimiser PR-hour cut 12 Dec 12:0xZ) a pass starts
# rr/auto-one.sh --sweep, detached and alone (flock on launch/.autoone.lock; a sweep still running is left to finish): every open
# ready PR head on main or integration/ExampleOrg-agents gets l6one<PR> with the CI/named steps its launched rows lack (auto-one.sh
# header: guards, coverage, kill switch rr/AUTO-ONE-OFF, log rr/auto-one.log). The gate row stays this script's cover<PR>one.
if [ ! -e "${AUTOONE_OFF:-$RR/AUTO-ONE-OFF}" ] && [ -e "$RR/auto-one.sh" ] && [ "${AUTOCOVER_DRY:-0}" != 1 ]; then
  aos="$RR/launch/.autoone-sweep.stamp"
  if [ ! -e "$aos" ] || [ $(( $(date +%s) - $(stat -c %Y "$aos") )) -ge "${AUTOONE_EVERY_S:-60}" ]; then touch "$aos"
    # v5 (L6 12 Dec 08:5xZ): new lock name .autoone-sweep.lock (a v5 auto-one row still holds the old .autoone.lock on fd 7); a busy lock
    # is one line in rr/auto-one.log, so a stalled sweep shows.
    setsid bash -c 'exec 7>"$1/launch/.autoone-sweep.lock"; flock -n 7 || { echo "$(date -u +%FT%TZ) SWEEP-BUSY: launch/.autoone-sweep.lock held (a sweep still running, or a holder: fuser it); no sweep this pass" >> "${AUTOONE_LOG:-$1/auto-one.log}"; exit 0; }; timeout 1500 bash "$1/auto-one.sh" --sweep 7>&-' _ "$RR" </dev/null >/dev/null 2>&1 8>&- & fi; fi   # 8>&-: never hold a PR's lock
