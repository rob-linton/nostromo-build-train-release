#!/bin/bash
# queue-X-coversplit.sh <PR> <head40> "<gate tokens>" [tagprefix]: XO 3 Dec 02:3xZ (throughput: one serial cover row of 6 CB
# steps took ~1 h while hosts idled). ONE row PER gate, each through queue-X-gaterow.sh and its own slotpick, so they run in
# parallel. Same gates, same head: the bar is unchanged. Tag <tagprefix>g<4 hex of the gate token>-<h8>-<slot>. Compile and
# bin-target gates are non-DB: SLOTPICK_DB=0 (a DB avoid does not block them; they start no RAM PG run, so l6cap never applies).
set -u; cd "${COVERSPLIT_RR:-/var/tmp/example-lane/rr}"
P=${1:?PR}; H=${2:?head40}; GL=${3:?gates}; TP=${4:-cover${P#\#}}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
# L6 6 Dec (XO 03:2xZ: a stale coversplit held autocover's per-PR lock for 10 h while the PR's head moved, #85788): the PR head is
# read before each gate and every COVERSPLIT_HEAD_POLL_S (60) while a gate row waits for its slot. When it has moved, a row still
# in its slot wait (its only child is the 60 s HOLD sleep) is stopped, no later gate is queued, and the script exits 5 with
# HEAD-MOVED, so cover_finish returns and the per-PR lock is free for the new head's covers. A row that is launching (any other
# child) is never stopped; the next gate's check catches it. An unreadable head (ls-remote fails) counts as not moved.
# L6 9 Dec (XO (b) 16:16Z): headnow() reads the shared head cache rr/pr-heads.tsv (headcache-writer.sh, one gh pr list per 60 s)
# when its "# written <epoch>" line is at most COVERSPLIT_HEADCACHE_MAX_AGE_S (180) old and it names the PR; otherwise (no file,
# stale, bad header, PR not listed) it falls back to the ls-remote it always used. COVERSPLIT_HEAD_CMD (tests) still wins.
headnow() { [ -n "${COVERSPLIT_HEAD_CMD:-}" ] && { $COVERSPLIT_HEAD_CMD 2>/dev/null | cut -c1-40; return; }
  local f=${COVERSPLIT_HEADCACHE:-/var/tmp/example-lane/rr/pr-heads.tsv} w h
  if [ -r "$f" ]; then w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}')
    if [[ "$w" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - w )) -le "${COVERSPLIT_HEADCACHE_MAX_AGE_S:-180}" ]; then
      h=$(awk -F'\t' -v p="${P#\#}" '$1==p {print $2; exit}' "$f"); [ ${#h} = 40 ] && { echo "$h"; return; }; fi; fi
  git -C /home/reviewer/src/sample_project6 ls-remote origin refs/pull/$P/head 2>/dev/null | cut -c1-40; }
# L6 16 Dec (observer YES 11:16 AEDT; 7 cover rows in 24 h dropped, #86952 a release blocker): just after a push the head cache can
# still name the OLD head, and "differs" was read as "moved". A differing head is now read again after COVERSPLIT_REREAD_S (5 s),
# straight from the remote, past the cache. It is a move only if that second read also differs, is not an ancestor of our head, and
# was not seen for this PR before our head (first mention in auto-one.log). Unreadable = not moved, as before. Every kept row is
# logged in coverone.log as STALE-HEAD-KEPT. Off: COVERSPLIT_STALEHEAD=0 or the file rr/COVER-STALEHEAD-OFF (old rule).
headfresh() { [ -n "${COVERSPLIT_FRESH_CMD:-${COVERSPLIT_HEAD_CMD:-}}" ] && { ${COVERSPLIT_FRESH_CMD:-$COVERSPLIT_HEAD_CMD} 2>/dev/null | cut -c1-40; return; }
  git -C /home/reviewer/src/sample_project6 ls-remote origin refs/pull/${P#\#}/head 2>/dev/null | cut -c1-40; }
seenbefore() { awk -v p="#${P#\#}" -v n="${1:0:8}" -v o="${H:0:8}" '{for (i = 2; i < NF; i++) if ($i == p) { if ($(i+1) == n) {r = 1; exit}
  if ($(i+1) == o) exit }} END {exit !r}' "${COVERSPLIT_SEEN_LOG:-/var/tmp/example-lane/rr/auto-one.log}" 2>/dev/null; }
stalekept() { echo "$(date -u +%FT%TZ) #${P#\#} ${H:0:8} STALE-HEAD-KEPT read ${1:0:8}: $2" >> "${COVERSPLIT_ONEROW_LOG:-coverone.log}"; }
moved() { local h f; h=$(headnow); [ ${#h} = 40 ] && [ "$h" != "$H" ] || return 1
  if [ "${COVERSPLIT_STALEHEAD:-1}" = 1 ] && [ ! -e "${COVERSPLIT_STALEHEAD_OFF:-/var/tmp/example-lane/rr/COVER-STALEHEAD-OFF}" ]; then
    sleep "${COVERSPLIT_REREAD_S:-5}"; f=$(headfresh)
    [ ${#f} = 40 ] || { stalekept "$h" "second read unreadable"; return 1; }
    [ "$f" = "$H" ] && { stalekept "$h" "second read is our head"; return 1; }
    git -C "${COVERSPLIT_REPO:-/home/reviewer/src/sample_project6}" merge-base --is-ancestor "$f" "$H" 2>/dev/null && { stalekept "$f" "an ancestor of our head"; return 1; }
    seenbefore "$f" && { stalekept "$f" "seen for this PR before our head"; return 1; }
    h=$f; fi
  MOVEDTO=$h; return 0; }
# L6 9 Dec (XO MAJOR 14:5xZ; release 39): a cover judged needed while the head was unsigned waited 1-3.4 h for a slot and started after
# the sign (#86105, #86149: the start voided the sign). signed() reads the signer's live-sign list; a head it names gets no further gate
# queued, and a row still in its slot wait is stopped (same rule as HEAD-MOVED below); exit 6 SIGNED-HEAD. A missing or stale list
# (older than COVERSPLIT_SIGNS_MAX_AGE_S, 600 s) is unknown: the cover goes ahead (XO: fail toward launching).
signed() { local f=${COVERSPLIT_SIGNS:-/var/tmp/lane-nine/live-signs.tsv} w; [ -r "$f" ] || return 1
  w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}'); [[ "$w" =~ ^[0-9]+$ ]] || return 1
  [ $(( $(date +%s) - w )) -le "${COVERSPLIT_SIGNS_MAX_AGE_S:-600}" ] || return 1
  awk -F'\t' -v p="${P#\#}" -v h="$H" 'NR > 1 && $1 == p && $2 == h {f = 1} END {exit !f}' "$f"; }
sg_exit() { echo "COVERSPLIT #$P ${H:0:8} SIGNED-HEAD: $1; gates not queued:${2:- none}"; exit 6; }
hm_exit() { echo "COVERSPLIT #$P ${H:0:8} HEAD-MOVED to ${MOVEDTO:0:8}: $1; gates not queued:${2:- none}"; exit 5; }
# L6 12 Dec (STAGED v2; Captain: ONE build per PR head, at most one T:-steps row and one gate row per head; 41 per-gate cover rows
# in the hour before): ONE-ROW MODE, live only while rr/COVER-ONE-ROW exists (COVERSPLIT_ONEROW_SWITCH overrides, tests). Undo: remove
# the file. (1) Every uncovered gate goes in ONE queue-X-gaterow.sh row, tag <tagprefix>one-<h8>-<slot>: its launch record's "args"
# names every gate, so autocover's gate_launched() credits each one. (2) A plain scripts/check-tests-lane.sh token (autocover never
# passes one; other callers may) keeps its own row through the per-gate loop below (tlg-v2 at an integration head), as before.
# (3) GREEN-DROP, a SECOND switch, default OFF (COVERONE_GREEN_DROP=1 or the file rr/COVER-ONE-GREEN-DROP; COVERSPLIT_GREENDROP_SWITCH
# overrides the path, tests). Off: newest.py is not asked and nothing is dropped. On: a plain token is dropped only when L9's
# newest.py --json entry for T:<basename .sh> is rc 0 AND carries a "gateev" field (that log's GATEEV-VERDICT / GATEEV-STRICT lines)
# showing the gate's OWN pass: every GATEEV-VERDICT for exactly this script has rc=0 src=repo checks>=1 bad=0 and a last line that is
# "<stem>: PASS", "VERDICT=PASS" or "RESULT: PASS" at line start and no self-test verdict, and its GATEEV-STRICT says sbad=0. #86310
# (12 Dec): a rc 0 step with no GATEEV, or with only the --self-test verdict, is NOT the signer's credit. newest.py has no "gateev"
# field today, so every candidate logs GREEN-DROP-UNSUPPORTED and is kept (needs L9). A token with +args is never dropped. newest.py
# failing, timing out (COVERSPLIT_NEWEST_TIMEOUT_S, 120) or printing COLLECT-FAIL drops nothing: fail toward running.
# Head-moved (exit 5) and signed-head (exit 6) checks, the slot wait and the HELD-NOT-LAUNCHED reading are the per-gate loop's.
# Every decision: rr/coverone.log. In plain English: with the switch on, one pull-request head gets one test row for all its
# leftover checks. With the switch off, this block is skipped and the script runs exactly as before.
if [ -e "${COVERSPLIT_ONEROW_SWITCH:-/var/tmp/example-lane/rr/COVER-ONE-ROW}" ]; then
  orl() { echo "$(date -u +%FT%TZ) #${P#\#} ${H:0:8} $*" >> "${COVERSPLIT_ONEROW_LOG:-coverone.log}"; }
  moved && hm_exit "before the one row" " $GL"
  signed && sg_exit "before the one row" " $GL"
  ogr=; if [ "${COVERONE_GREEN_DROP:-0}" = 1 ] || [ -e "${COVERSPLIT_GREENDROP_SWITCH:-/var/tmp/example-lane/rr/COVER-ONE-GREEN-DROP}" ]; then
    ot=$(mktemp); oe=$(mktemp)
    timeout "${COVERSPLIT_NEWEST_TIMEOUT_S:-120}" python3 "${COVERSPLIT_NEWEST:-/var/tmp/lane-nine/newest.py}" "$H" --json > "$ot" 2> "$oe" < /dev/null; orc=$?
    if [ $orc = 0 ] && ! grep -q '^COLLECT-FAIL' "$oe"; then
      # one line per token: "DROP <token> <log>" or "KEEP <token> <why> [<log>]"; any error = no line = nothing dropped
      ogr=$(python3 -I -c 'import json, os, re, sys
d = json.load(open(sys.argv[1])); ent = {}
for e in (d.get("newest") or []):
    if isinstance(e, dict) and isinstance(e.get("label"), str): ent.setdefault(e["label"], e)
for tok in sys.argv[2:]:
    if "+" in tok: print("KEEP", tok, "ARGS"); continue
    b = os.path.basename(tok); lab = "T:" + (b[:-3] if b.endswith(".sh") else b)
    e = ent.get(lab)
    if not e or str(e.get("rc")) != "0": print("KEEP", tok, "NOT-GREEN"); continue
    lg = str(e.get("log") or "-")
    if "gateev" not in e: print("KEEP", tok, "UNSUPPORTED", lg); continue
    ls = [x.strip() for x in (e.get("gateev") or []) if isinstance(x, str)]
    vs = [x for x in ls if x.startswith("GATEEV-VERDICT script=" + tok + " ")]
    ss = [x for x in ls if x.startswith("GATEEV-STRICT script=" + tok + " ")]
    if not vs: print("KEEP", tok, "NO-GATEEV", lg); continue
    st = re.sub(r"\.(sh|py)$", "", b.lower()).replace("_", "-"); core = re.sub(r"-tests?$", "", re.sub(r"^(test|check)-", "", st))
    names = {st, core, re.sub(r"^(test|check)-", "", st)}; why = None
    for v in vs:
        m = re.fullmatch(r"GATEEV-VERDICT script=\S+ rc=(\d+) src=(\S+) checks=(\d+) bad=(\d+) last=(.*)", v)
        if not m: why = "UNPARSED"; break
        last = m.group(5).strip()
        if re.search(r"self[-_ ]?test", last, re.I): why = "SELFTEST-VERDICT"; break
        if m.group(1) != "0" or m.group(2) != "repo" or int(m.group(3)) < 1 or m.group(4) != "0": why = "VERDICT-NOT-PASS"; break
        if not (any(re.match(re.escape(n) + r": PASS\b", last, re.I) for n in names) or re.match(r"(VERDICT=PASS|RESULT: PASS)\b", last)): why = "NOT-OWN-PASS"; break
    if why is None and not (ss and all(re.fullmatch(r"GATEEV-STRICT script=\S+ sbad=0", x) for x in ss)): why = "STRICT-NOT-0"
    print("KEEP", tok, why, lg) if why else print("DROP", tok, lg)' "$ot" $GL 2>/dev/null) || ogr=
      [ -n "$ogr" ] || { echo "COVERSPLIT #$P ${H:0:8} ONE-ROW newest.py --json unreadable: nothing dropped (fail toward running)"; orl "NEWEST-UNREADABLE: nothing dropped"; }
    else ocf=; grep -q '^COLLECT-FAIL' "$oe" && ocf=" COLLECT-FAIL"
      echo "COVERSPLIT #$P ${H:0:8} ONE-ROW newest.py rc=$orc$ocf: nothing dropped (fail toward running)"; orl "NEWEST-FAIL rc=$orc$ocf: nothing dropped"; fi
    rm -f "$ot" "$oe"
  fi
  okeep=; otl=; for og in $GL; do
    ov=$(awk -v t="$og" '$2 == t {print; exit}' <<< "$ogr"); read -r ov1 _ ov3 ov4 <<< "$ov"
    case "$ov1 $ov3" in
      "DROP "*) echo "COVERSPLIT #$P ${H:0:8} $og GREEN-AT-HEAD with its own GATEEV pass ($ov3): not launched ONEROW-GREEN-DROPPED"; orl "GREEN-DROPPED $og $ov3"; continue;;
      "KEEP UNSUPPORTED") echo "COVERSPLIT #$P ${H:0:8} $og GREEN-DROP-UNSUPPORTED: rc 0 at this head ($ov4) but newest.py gives no GATEEV field (needs L9): kept"; orl "GREEN-DROP-UNSUPPORTED $og $ov4";;
      "KEEP NOT-GREEN"|"KEEP ARGS"|" ") ;;
      "KEEP "*) echo "COVERSPLIT #$P ${H:0:8} $og GREEN-NOT-DROPPED $ov3: rc 0 at this head ($ov4) without the gate's own GATEEV pass: kept"; orl "GREEN-NOT-DROPPED $og $ov3 $ov4";;
    esac
    if [ "$og" = scripts/check-tests-lane.sh ]; then otl=$og; else okeep="$okeep $og"; fi
  done; okeep=${okeep# }
  if [ -z "$okeep" ] && [ -z "$otl" ]; then
    echo "COVERSPLIT #$P ${H:0:8} ONE-ROW ALL-GREEN: every gate is green at this head; no row launched"; orl "ALL-GREEN no row launched: $GL"; exit 0; fi
  if [ -n "$okeep" ]; then
    odb=0; for og in $okeep; do case "$og" in *check-integration-targets-compile*|*check-consumer-workspaces-compile*|*check-bin-target-tests*) ;; *) odb=1;; esac; done
    ot=$(mktemp); ( unset L6_SLOT; SLOTPICK_DB=$odb exec bash queue-X-gaterow.sh "$H" "${TP}one" "$okeep" ) > "$ot" 2>&1 & oc=$!
    on=0; while kill -0 $oc 2>/dev/null; do
      sleep "${COVERSPLIT_TICK_S:-5}" & wait $!; on=$((on + ${COVERSPLIT_TICK_S:-5}))
      kill -0 $oc 2>/dev/null || break; [ $on -ge "${COVERSPLIT_HEAD_POLL_S:-60}" ] || continue; on=0
      if moved && [ "$(ps --ppid $oc -o comm= | tr '\n' ' ')" = "sleep " ]; then
        kill -TERM $oc; wait $oc 2>/dev/null; rm -f "$ot"; orl "HEAD-MOVED in the slot wait: ${TP}one stopped"; hm_exit "stopped ${TP}one in its slot wait (never launched)" " $okeep${otl:+ $otl}"
      fi
      if signed && [ "$(ps --ppid $oc -o comm= | tr '\n' ' ')" = "sleep " ]; then
        kill -TERM $oc; wait $oc 2>/dev/null; rm -f "$ot"; orl "SIGNED-HEAD in the slot wait: ${TP}one stopped"; sg_exit "stopped ${TP}one in its slot wait (never launched)" " $okeep${otl:+ $otl}"
      fi
    done
    wait $oc 2>/dev/null; oa=$(cat "$ot"); rm -f "$ot"
    oo=$(grep -E 'DETACHED-LAUNCH|Error|ERROR|^TL-NOFIX [0-9a-f]+: no gate left' <<< "$oa" | tail -n 1)
    case "$oo" in TL-NOFIX*) oo=; for og in $okeep; do oo="$oo TL-NOFIX-NOT-LAUNCHED $og"; done; oo=${oo# };; esac
    if [ -z "$oo" ] && grep -q '^HELD-NOT-LAUNCHED ' <<< "$oa"; then
      orr=$(grep -E '^slotpick: HOLD: ' <<< "$oa" | tail -n 1 | sed 's/^slotpick: HOLD: //; s/Error/error/g' | tr -c 'A-Za-z0-9 ():;,.=_/+\n' ' ' | tr -s ' ' | cut -c1-160)
      oo="NO LAUNCH LINE (HELD-NOT-LAUNCHED: ${orr:-no slotpick reason})"
    fi
    # L6 16 Dec (observer ruling 02:31 AEDT (a)+(b), #86898): a gate queue-X-gaterow.sh strips at its line 18 (l6_strip_at_cut,
    # rr/moved-to-cut.txt) never runs, so it is not counted: ONEROW-GATES and the coverone.log gates=<n> say what the row carries,
    # and the log line names the stripped gates. Each stripped gate also prints one ONEROW-STRIPPED-AT-CUT token, which autocover
    # counts as handled (like ONEROW-GREEN-DROPPED), so a part-stripped row is not HELD and its stripped gate is not retried. The strip line form is "STRIPPED-AT-CUT <script> <tag> #<PR>" (EMPTY = none left).
    ostr=$(grep -E '^STRIPPED-AT-CUT ' <<< "$oa" | awk '$2 != "EMPTY" {print $2}' | tr '\n' ' '); ostr=${ostr% }
    ong=$(( $(wc -w <<< "$okeep") - $(wc -w <<< "$ostr") )); osf=; grep -q 'DETACHED-LAUNCH rc=0' <<< "$oo" && osf=" ONEROW-GATES=$ong$(for og in $ostr; do printf ' ONEROW-STRIPPED-AT-CUT'; done)"
    echo "COVERSPLIT #$P ${H:0:8} ONE-ROW $okeep db=$odb -> ${oo:-NO LAUNCH LINE}$osf${ostr:+ STRIPPED-AT-CUT: $ostr}"; orl "ROW ${TP}one gates=$ong:$(printf ' %s' $okeep) -> ${oo:-NO LAUNCH LINE}${ostr:+ STRIPPED-AT-CUT: $ostr}"
  fi
  [ -n "$otl" ] || exit 0
  GL=$otl   # the plain tests-lane token alone goes on to the per-gate loop below: its own row, as before
fi
left="$GL"
for g in $GL; do
  left=${left#"$g"}; left=${left# }
  moved && hm_exit "before $g" " $g $left"
  signed && sg_exit "before $g" " $g $left"
  k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  case "$g" in *check-integration-targets-compile*|*check-consumer-workspaces-compile*|*check-bin-target-tests*) db=0;; *) db=1;; esac
  # L6 3 Dec (XO GO 22:2xZ): gaterow's TL-NOFIX refusal (head lacks the tests-lane fix; nothing launched) is passed through as
  # its own token, so autocover does not read it as a slotpick HOLD and retry it for ever (#85063/#85347/#85353, ~570 passes each).
  # L6 9 Dec (XO order 08:0xZ, Captain "narrow to the tests that changed"; observer standing form for tlg-step-v2.sh): a
  # tests-lane cover at an integration head runs SCOPED with the gate-row evidence (tlg-step-v2.sh, B = merge-base(head,
  # integration)) instead of the gate-row form, which on these heads diffs from main and so runs the whole integration delta's
  # crates. Same gate label (T:check-tests-lane), same tag, same GATEEV lines last; main heads are unchanged (scoped already).
  # The API crate inside the lane narrows by itself once a head carries the narrowed check-tests-lane.sh (its own script runs).
  tlg=0
  if [ "$g" = scripts/check-tests-lane.sh ] && [ "${COVERSPLIT_TLG_OFF:-0}" != 1 ]; then
    cb=$(${COVERSPLIT_BASE_CMD:-gh pr view "$P" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName} 2>/dev/null)
    # integration-based = the PR's base is integration itself, or a branch stacked on it (merge-base with integration is
    # newer than with main); a main or main-stacked head keeps the gate-row form (scoped already).
    if [ -n "$cb" ] && [ "$cb" != main ]; then
      CG=${COVERSPLIT_GIT:-/home/reviewer/src/sample_project6}; IB=integration/ExampleOrg-agents
      timeout 120 git -C "$CG" fetch -q origin "+refs/heads/$IB:refs/remotes/origin/$IB" "+refs/heads/main:refs/remotes/origin/main" 2>/dev/null
      git -C "$CG" cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C "$CG" fetch -q origin "$H" 2>/dev/null
      cbm=$(git -C "$CG" merge-base "$H" "origin/$IB" 2>/dev/null); cmm=$(git -C "$CG" merge-base "$H" origin/main 2>/dev/null)
      . "${COVERSPLIT_TLG:-/var/tmp/example-lane/rr/tlg-step-v2.sh}"
      if [[ "$cbm" =~ ^[0-9a-f]{40}$ ]] && [[ "$cmm" =~ ^[0-9a-f]{40}$ ]] && [ "$cbm" != "$H" ] && [ "$cbm" != "$cmm" ] \
         && git -C "$CG" merge-base --is-ancestor "$cmm" "$cbm" 2>/dev/null && tst=$(tlg_step "$cbm" "${TP}g$k" "${H:0:8}"); then tlg=1
        echo "COVERSPLIT #$P ${H:0:8} $g: scoped tlg-v2 cover at an integration-based head (base $cb, B=${cbm:0:10})"
      else echo "COVERSPLIT #$P ${H:0:8} $g: tlg-v2 not built (base=$cb int-mb='${cbm:0:10}' main-mb='${cmm:0:10}'): gate-row form as before"; fi
    fi
  fi
  if [ $tlg = 1 ]; then
    t=$(mktemp); ( unset L6_SLOT; SLOTPICK_DB=1 SLOTPICK_KIND=tests-lane exec bash "${COVERSPLIT_TLROWS:-/var/tmp/example-lane/rr/queue-X-l1-rows-run.sh}" "${TP}g$k" "$H" "$tst" ) > "$t" 2>&1 & c=$!
  else
  t=$(mktemp); ( unset L6_SLOT; SLOTPICK_DB=$db exec bash queue-X-gaterow.sh "$H" "${TP}g$k" "$g" ) > "$t" 2>&1 & c=$!
  fi
  n=0; while kill -0 $c 2>/dev/null; do
    sleep "${COVERSPLIT_TICK_S:-5}" & wait $!; n=$((n + ${COVERSPLIT_TICK_S:-5}))
    kill -0 $c 2>/dev/null || break; [ $n -ge "${COVERSPLIT_HEAD_POLL_S:-60}" ] || continue; n=0
    if moved && [ "$(ps --ppid $c -o comm= | tr '\n' ' ')" = "sleep " ]; then
      kill -TERM $c; wait $c 2>/dev/null; rm -f "$t"; hm_exit "stopped ${TP}g$k in its slot wait (never launched)" " $g $left"
    fi
    if signed && [ "$(ps --ppid $c -o comm= | tr '\n' ' ')" = "sleep " ]; then
      kill -TERM $c; wait $c 2>/dev/null; rm -f "$t"; sg_exit "stopped ${TP}g$k in its slot wait (never launched)" " $g $left"
    fi
  done
  wait $c 2>/dev/null; a=$(cat "$t"); rm -f "$t"
  o=$(grep -E 'DETACHED-LAUNCH|Error|ERROR|^TL-NOFIX [0-9a-f]+: no gate left' <<< "$a" | tail -n 1)
  case "$o" in TL-NOFIX*) o="TL-NOFIX-NOT-LAUNCHED $g";; esac
  # L6 5 Dec (XO GO (a), observer 17:21): a slot HOLD that outlasted SLOTPICK_HOLD_WAIT_S (slotdefault: HELD-NOT-LAUNCHED,
  # exit 4) was dropped by the filter above and logged as a bare NO LAUNCH LINE (#85727 gst, 06:12Z). The token stays (autocover.sh
  # reads it) and slotpick's own HOLD reason follows it, hyphens blanked and "Error" lower-cased so it never reads as a launch
  # tag or an error to autocover's filter.
  if [ -z "$o" ] && grep -q '^HELD-NOT-LAUNCHED ' <<< "$a"; then
    r=$(grep -E '^slotpick: HOLD: ' <<< "$a" | tail -n 1 | sed 's/^slotpick: HOLD: //; s/Error/error/g' | tr -c 'A-Za-z0-9 ():;,.=_/+\n' ' ' | tr -s ' ' | cut -c1-160)
    o="NO LAUNCH LINE (HELD-NOT-LAUNCHED: ${r:-no slotpick reason})"
  fi
  echo "COVERSPLIT #$P ${H:0:8} $g db=$db -> ${o:-NO LAUNCH LINE}"
done
