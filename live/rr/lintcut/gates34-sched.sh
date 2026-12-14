#!/bin/bash
# gates34-sched.sh (sourced; installs as rr/lintcut/gates34-sched.sh). L6 12 Dec (Captain #3/#4 via optimiser: GATES34).
# ONE definition of the gates that left the per-PR rows and run instead at the branch tips (sched-wholesuite-v2.sh: main and
# integration/ExampleOrg-agents, twice a day) and at the cut sha (precut-rows-template.sh), graded by sched-wholesuite-grade.sh and
# precut-grade.sh. Two gaterow rows per sha, the per-PR gate-row form (queue-X-gaterow.sh <sha40> <tag> "<tokens>"; GATEEV lines):
#   <tag>   SLOTPICK_DB=1: G34_DB   = vector security suites, governance battery (gaterow adds SAMPLECI_BATTERY_DB=1), retrieval eval,
#                                     API-only build, package manifest
#   <tag>c  SLOTPICK_DB=0: G34_ND   = bin-target tests and the three compile gates the union used to run (non-DB, as coversplit
#                                     already classes them)
# Tokens: each script's args come from scripts/local-gates.tsv column 4 AT THAT SHA (the first row whose column 4 is not
# --self-test, else its --self-test row; "-" = no args), so no script runs bare when its row names args (check-sampleci-package-manifest.sh -> +--build).
# Two exceptions, on purpose: check-vector-security-suites.sh and check-bin-target-tests.sh take +--all, because at a branch tip
# their own narrow default diffs from origin/main and finds nothing in scope (a vacuous green). A script with no usable row at
# the sha prints "G34-NOROW <script> <sha8>" and is left out; the grade then reads it MISSING, which blocks a cut.
# In plain English: the list of slow checks that now run on a schedule, and how each one is called.
G34_DB="scripts/check-vector-security-suites.sh scripts/governance-safety-battery.sh scripts/check-retrieval-eval.sh scripts/check-api-only-build.sh scripts/check-sampleci-package-manifest.sh"
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34) v2, Part D (Captain standing order via the optimiser, both branches): + the share-cap guard (off per PR unless the PR
# edits it or the code it guards) and the four always-run arm gates that left the per-PR arm (config-safety battery, gate
# non-vacuity floors, secrets-off-argv s13y, vector UX acceptance --self-test). check-anchors: see MOVED below (premerge-sim prints
# MOVED-TO-CUT since 09:26:14Z, so it runs here now).
G34_DB="$G34_DB scripts/check-share-cap-guard.sh scripts/config-safety-battery.sh scripts/check-gate-nonvacuity-floors.sh scripts/test-secrets-off-argv-s13y.sh scripts/check-vector-ux-acceptance.py"
G34_ND="scripts/check-bin-target-tests.sh scripts/check-integration-targets-compile.sh scripts/check-consumer-workspaces-compile.sh scripts/check-consumer-workspaces-test.sh"
# L6 12 Dec (MOVED; optimiser safety gap, observer condition via XO: each moved check blocks a cut when red or missing): the 4 NOT-ARM
# gates the signer stopped requiring per PR at 08:34Z, and check-anchors (premerge-sim MOVED-TO-CUT 09:26:14Z). All 4 need a lane
# database (full-surface classification lane run; vector wire: PostgreSQL + Redis >= 48 dbs; pymilvus e2e: test-lane.sh + a pymilvus
# venv, gaterow wraps it in lanes 13-15; memory drop-in: test-lane.sh + psql), so G34_DB; check-anchors reads the tree, so G34_ND.
# Args: scripts/local-gates.tsv column 4 at the sha (all "-" today). Each has a RUN PROOF in g34_grade below: no proof = NOT-RUN.
# L6 12 Dec (fspartial v5, XO (b)): the full-surface gate is the LANE itself, scripts/full-surface-classification-lane.sh with no
# args (both arms, the default since SG.3-3), not the --debug-only wrapper check-full-surface-classification.sh, which can only end
# PARTIAL. worker_b ran exactly this through gaterow on 6 Dec (l4cls15888-6e33be98: PASS both arms, STEPSECS=9314, about 2.6 h).
G34_DB="$G34_DB scripts/full-surface-classification-lane.sh scripts/check-vector-wire-conformance.sh scripts/milvus-pymilvus-e2e.sh scripts/test-sampleci-memory-dropin.sh"
G34_ND="$G34_ND Documentation/verification/check-anchors.py"
# L6 15 Dec (XO 23:1xZ: the Captain's 12 Dec "generate them at the cut" order covers line-number citations; check-chat-design-citations
# is the same class as check-anchors): it left the per-PR arm and rows (arm_worker/remote-arm-par.sh, rr/moved-to-cut.txt; kept per PR only when
# the PR edits chat/design/ or the checker) and runs here, at the branch tips and the cut. It reads the tree, so G34_ND.
G34_ND="$G34_ND scripts/check-chat-design-citations.py"
G34_ALL="$G34_DB $G34_ND"
# g34_tokens <sha40> <script>...: the gaterow tokens, one line, space separated; G34-NOROW lines on stderr
g34_tokens() { local sha=$1 g a out=; shift
  local tsv; tsv=$(git -C "${G34_GIT:-/home/reviewer/src/sample_project6}" show "$sha:scripts/local-gates.tsv" 2>/dev/null)
  for g in "$@"; do
    case "$g" in scripts/check-vector-security-suites.sh|scripts/check-bin-target-tests.sh) out="$out $g+--all"; continue;; esac
    # v5: the lane's only local-gates.tsv row is --self-test (stubs, no cargo); the real both-arms run is the bare script
    case "$g" in scripts/full-surface-classification-lane.sh) out="$out $g"; continue;; esac
    # L6 15 Dec: the citations checker opens its DOC args from its cwd, and gaterow runs a gate from backend/, so its local-gates.tsv
    # doc paths (repo-relative) get a ../ prefix here; it resolves the citations themselves from the repo root (its own REPO).
    case "$g" in scripts/check-chat-design-citations.py) a=$(awk -F'\t' -v g="$g" '$1 == g && $4 != "--self-test" {print $4; exit}' <<< "$tsv")
      if [ -z "$a" ] || [ "$a" = - ]; then echo "G34-NOROW $g ${sha:0:8}" >&2; continue; fi
      out="$out $g+$(tr ' ' '\n' <<< "$a" | sed 's#^#../#' | paste -sd+)"; continue;; esac
    a=$(awk -F'\t' -v g="$g" '$1 == g && $4 != "--self-test" {print $4; exit}' <<< "$tsv")
    # v2: a gate whose ONLY row is --self-test (check-vector-ux-acceptance.py) runs that row's args
    [ -n "$a" ] || a=$(awk -F'\t' -v g="$g" '$1 == g && $4 == "--self-test" {print $4; exit}' <<< "$tsv")
    if [ -z "$a" ]; then echo "G34-NOROW $g ${sha:0:8}" >&2; continue; fi
    if [ "$a" = - ]; then out="$out $g"; else out="$out $g+$(tr ' ' '+' <<< "$a")"; fi
  done; echo "${out# }"; }
# g34_pick <tag> <sha40> <db> <tokens> <note>: pick a slot (no tests-lane kind) and launch one gaterow row; same retry as pickrun
g34_pick() { local tag=$1 sha=$2 db=$3 tok=$4 note=$5 i s
  [ -n "$tok" ] || { echo "$tag G34-NOTOKENS ${sha:0:8}: nothing to launch"; return 1; }
  for i in $(seq 1 480); do
    s=$(SLOTPICK_DB=$db SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="$tag-${sha:0:8} $sha" bash slotpick.sh </dev/null 2>/dev/null)
    if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) PICK $tag $s"
      L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh "$sha" "$tag" "$tok" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|CAPTAIN-NO-WHOLECRATE|HEADGATE|REFUSED' | cut -c1-200
      echo "$(date -u +%FT%TZ) L6 launched $tag-${sha:0:8}-$s ($note; GATES34)" >> CHANGES; return 0; fi
    sleep "${G34_PICK_SLEEP_S:-30}"; done; echo "$tag NO-PICK"; return 1; }
# g34_rows <tag> <sha40> <note>: both rows, in the background of the caller (it waits)
g34_rows() { local tag=$1 sha=$2 note=$3
  ( g34_pick "$tag" "$sha" 1 "$(g34_tokens "$sha" $G34_DB)" "$note" ) &
  ( g34_pick "${tag}c" "$sha" 0 "$(g34_tokens "$sha" $G34_ND)" "$note" ) & }
# PARALLEL GATES (XO order 14 Dec 2026, observer YES on the optimiser's measurement), staged by L6: at the scheduled fire
# (sched-wholesuite-v2.sh) every G34 gate is its OWN gaterow row, its own wave item and its own slot pick, instead of the two serial
# rows above (g34_rows stays for the pre-cut, precut-rows-template.sh, unchanged). Same tokens (g34_tokens, one gate at a time), same
# DB split (G34_DB gates SLOTPICK_DB=1, G34_ND gates 0), same gaterow, so every gate runs exactly the command it ran before.
#   Tag <tag>g<k>-<sha8>-<slot>, as queue-X-coversplit.sh tags PR covers (<tagprefix>g<4 hex>), with k = g34_gkey <gate script>:
#   the first 4 hex of md5(<script path>) (coversplit's function), except that an all-digit key moves on to the first 4-char window
#   of the same md5 with a letter in it: build-train trainlib.parse_tag reads any 4-5 digit run in a stem as a PR number
#   (crschedgg1594 -> PR 1594), and coversplit's tags escape that only because the PR number comes first. Keyed on the script path,
#   not the +args, so a stem stays the same at every sha and the grade can name it from G34_ALL alone.
#   Ledger G34_LEDGER (state/g34-gates.log), one line per event, "<epoch>\t<utc>\t<stem>-<sha8>\t<WORD>\t<detail>": QUEUED when
#   the fire queues the item, then LAUNCHED (gaterow printed DETACHED-LAUNCH rc=0), REFUSED (gaterow ran, no launch line), NO-PICK
#   (the 4 h pick loop gave up) or NOTOKENS; NOROW when local-gates.tsv has no usable row for the gate at the sha (G34-NOROW,
#   nothing queued). sched-wholesuite-grade.sh reads it: a gate whose row never launched grades NOT-RUN, never PENDING for ever.
# In plain English: each slow check gets its own build slot and they run side by side; a small log says which ones started.
g34_gkey() { local h i k; h=$(printf '%s' "$1" | md5sum | cut -c1-32)
  for ((i = 0; i <= 28; i++)); do k=${h:i:4}; [[ "$k" =~ [a-f] ]] && { echo "$k"; return 0; }; done; echo "${h:0:4}"; }
g34_gstem() { echo "${1}g$(g34_gkey "$2")"; }   # g34_gstem <tag> <gate script>: the per-gate row stem
g34_isdb() { case " $G34_ND " in *" $1 "*) return 1;; esac; return 0; }
g34_gled() { printf '%s\t%s\t%s\t%s\t%s\n' "$(date +%s)" "$(date -u +%FT%TZ)" "$1" "$2" "${3:-}" >> "${G34_LEDGER:-/var/tmp/example-lane/rr/lintcut/state/g34-gates.log}"; }
g34_gled_last() { awk -F'\t' -v k="$1" '$3 == k {w = $4 " " $5} END {print w}' "${G34_LEDGER:-/var/tmp/example-lane/rr/lintcut/state/g34-gates.log}" 2>/dev/null; }
g34_gled_any() { awk -F'\t' -v p="$1" -v s="$2" 'index($3, p "g") == 1 && $3 ~ ("^" p "g[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-" s "$") {f = 1; exit} END {exit !f}' "${G34_LEDGER:-/var/tmp/example-lane/rr/lintcut/state/g34-gates.log}" 2>/dev/null; }
# g34_gpick <stem> <sha40> <db> <token> <note>: g34_pick (unchanged) for one gate row, then one ledger line for what happened
g34_gpick() { local st=$1 sha=$2 tf r w sl; tf=$(mktemp); g34_pick "$@" | tee "$tf"; r=${PIPESTATUS[0]}
  sl=$(awk -v t="$st" '$2 == "PICK" && $3 == t {s = $4} END {print s}' "$tf")
  if grep -q 'DETACHED-LAUNCH rc=0' "$tf"; then w=LAUNCHED; elif [ "$r" = 0 ]; then w=REFUSED; elif grep -q 'G34-NOTOKENS' "$tf"; then w=NOTOKENS; else w=NO-PICK; fi
  g34_gled "$st-${sha:0:8}" "$w" "${sl:+slot $sl}"; rm -f "$tf"; return "$r"; }
# g34_gate_waverows <tag> <sha40> <note>: one wave item per G34_ALL gate (rank key gate:<script>, G34_WAVE_ORDER below)
g34_gate_waverows() { local tag=$1 sha=$2 note=$3 g st tok db
  for g in $G34_ALL; do st=$(g34_gstem "$tag" "$g"); if g34_isdb "$g"; then db=1; else db=0; fi
    tok=$(g34_tokens "$sha" "$g" 2>/dev/null)
    if [ -z "$tok" ]; then echo "G34-NOROW $g ${sha:0:8}: $st-${sha:0:8} not queued (graded NOT-RUN)"; g34_gled "$st-${sha:0:8}" NOROW "$g"; continue; fi
    g34_gled "$st-${sha:0:8}" QUEUED "$g"
    g34_wave_addk "gate:$g" 1 "$st" g34_gpick "$st" "$sha" "$db" "$tok" "$note; gate $g"; done; }
# g34_grade <db-log> <nd-log> <tag> <sha8>: one line per gate in G34_ALL, "GRADE G34 <script> <tag>-<sha8> <V> [(why)]" with V:
#   GREEN   every "GATEEV-VERDICT script=<g> " line rc=0 src=repo bad=0, every "GATEEV-STRICT script=<g> " line sbad=0 (at least
#           one), and the step line "== rc=0 T:<stem>..." present
#   RED     any of those fails;  MISSING  no GATEEV line in a row that ended (DETACHED-END);  PENDING  its row has not ended
g34_grade() { local dl=$1 nl=$2 tag=$3 s8=$4 g st vs ss why v sl ended lg vre fl pr nc vr fv
  for g in $G34_ALL; do case " $G34_ND " in *" $g "*) lg=$nl;; *) lg=$dl;; esac
    ended=0; grep -q '^DETACHED-END ' "$lg" 2>/dev/null && ended=1
    st=$(basename "$g" .sh)   # v2: the gaterow step label (basename .sh; a .py gate keeps its .py)
    vs=$(grep -aF "GATEEV-VERDICT script=$g " "$lg" 2>/dev/null); ss=$(grep -aF "GATEEV-STRICT script=$g " "$lg" 2>/dev/null)
    if [ -z "$vs" ]; then
      if [ $ended = 1 ]; then echo "GRADE G34 $g $tag-$s8 MISSING (row ended, no GATEEV line)"; else echo "GRADE G34 $g $tag-$s8 PENDING (no row result yet)"; fi; continue; fi
    # check-anchors: gaterow counts its 2 informational GATEEV-BAD lines, so a green run reads bad=2 (l3va16247-79cfd6a3); its
    # failure count is the "GATEEV-BAD FAILED : N" line instead (N must be 0)
    vre='rc=0 src=repo checks=[0-9]+ bad=0( |$)'; [ "$g" = Documentation/verification/check-anchors.py ] && vre='rc=0 src=repo( |$)'
    why=; while read -r v; do [[ "$v" =~ $vre ]] || why="${why:+$why, }verdict '${v:0:120}'"; done <<< "$vs"
    if [ "$g" = Documentation/verification/check-anchors.py ]; then fl=$(grep -aE '^GATEEV-BAD +FAILED +: *[0-9]+' "$lg" | grep -oE '[0-9]+ *$' | tr -d ' ' | sort -u | paste -sd,)
      [ "$fl" = 0 ] || why="${why:+$why, }FAILED count ${fl:-missing}"; fi
    if [ -z "$ss" ]; then why="${why:+$why, }no GATEEV-STRICT line"
    else while read -r v; do [[ "$v" =~ sbad=0$ ]] || why="${why:+$why, }strict '${v:0:80}'"; done <<< "$ss"; fi
    grep -aqE "^== rc=0 T:$st( |\+|$)" "$lg" || { sl=$(grep -aE "^== rc=[0-9]+ T:$st( |\+|$)" "$lg" | tail -n 1); why="${why:+$why, }step ${sl:-line missing}"; }
    # L6 12 Dec (XO): the vector suites must have RUN at the tip: "SCOPE mode=all rows=N of N", N>0. A changed-mode or 0-row run
    # (l6bgm: 0 of 99) proves nothing, so it reads NOT-RUN, a missing gate that refuses the cut, never GREEN.
    if [ "$g" = scripts/check-vector-security-suites.sh ]; then vr=$(grep -aoE "SCOPE mode=[a-z]+( files=[0-9]+)? rows=[0-9]+ of [0-9]+" "$lg" | tail -n 1)
      if ! [[ "$vr" =~ ^SCOPE\ mode=all\ rows=([1-9][0-9]*)\ of\ ([0-9]+)$ ]] || [ "${BASH_REMATCH[1]}" != "${BASH_REMATCH[2]}" ]; then
        echo "GRADE G34 $g $tag-$s8 NOT-RUN (want SCOPE mode=all rows=N of N, N>0; got: ${vr:-no SCOPE line}${why:+; also $why})"; continue; fi; fi
    # L6 12 Dec (MOVED): the run proof of each moved gate; a missing proof (it skipped, could not run here, or ran nothing) is NOT-RUN
    pr=; case "$g" in
      # L6 12 Dec (fspartial, XO): the LAST "FULL-SURFACE VERDICT=" line must be PASS with BOTH arms (debug:pass,release:pass) and
      # executed_tests and release_executed_tests > 0. The gate wrapper runs the lane --debug-only, which can only end PARTIAL
      # (release:skipped) and exits 0 for it, and the release arm runs nowhere else now: PARTIAL is RED, never green; FAIL is RED.
      scripts/check-full-surface-classification.sh|scripts/full-surface-classification-lane.sh) fv=$(grep -aoE 'FULL-SURFACE VERDICT=.*' "$lg" | tail -n 1)
        if [ -z "$fv" ]; then pr="no 'FULL-SURFACE VERDICT=' line"
        elif [[ "$fv" =~ ^FULL-SURFACE\ VERDICT=PASS\ arms=debug:pass,release:pass\  ]] && [[ "$fv" =~ [[:space:]]executed_tests=[1-9][0-9]*([[:space:]]|$) ]] && [[ "$fv" =~ [[:space:]]release_executed_tests=[1-9][0-9]*([[:space:]]|$) ]]; then :
        elif [[ "$fv" =~ ^FULL-SURFACE\ VERDICT=PARTIAL ]]; then echo "GRADE G34 $g $tag-$s8 RED (PARTIAL: release arm not run (zero-leak full-surface needs both arms); ${fv:0:110}${why:+; also $why})"; continue
        else echo "GRADE G34 $g $tag-$s8 RED (full-surface verdict not a both-arms PASS: ${fv:0:130}${why:+; also $why})"; continue; fi;;
      scripts/check-vector-wire-conformance.sh) grep -aqE '^ *VECTOR-WIRE-CONFORMANCE VERDICT=PASS' "$lg" || pr="no 'VECTOR-WIRE-CONFORMANCE VERDICT=PASS' line";;
      scripts/milvus-pymilvus-e2e.sh) grep -aqF '=== pymilvus e2e exit code: 0 ===' "$lg" || pr="no '=== pymilvus e2e exit code: 0 ===' line (a real pymilvus client never ran)";;
      scripts/test-sampleci-memory-dropin.sh) grep -aqE '^test-sampleci-memory-dropin: ALL PASS' "$lg" || pr="no 'test-sampleci-memory-dropin: ALL PASS' line";;
      # L6 15 Dec: the citations checker must have read its docs and found citations (docs>0, citations>0); then its rc/verdict decide GREEN or RED
      scripts/check-chat-design-citations.py) grep -aqE '^CHECK_CHAT_DESIGN_CITATIONS VERDICT=(PASS|FAIL) docs=[1-9][0-9]* citations=[1-9][0-9]*( |$)' "$lg" || pr="no 'CHECK_CHAT_DESIGN_CITATIONS VERDICT=... docs=N citations=M' line, N,M>0 (a FAIL that read its docs is RED, not NOT-RUN)";;
      Documentation/verification/check-anchors.py) nc=$(grep -aoE 'verification doc anchors: [0-9]+ citation' "$lg" | tail -n 1 | grep -oE '[0-9]+')
        { [ -n "$nc" ] && [ "$nc" != 0 ]; } || pr="want 'verification doc anchors: N citation(s)', N>0; got ${nc:-no such line}";;
    esac
    [ -n "$pr" ] && { echo "GRADE G34 $g $tag-$s8 NOT-RUN ($pr${why:+; also $why})"; continue; }
    if [ -z "$why" ]; then echo "GRADE G34 $g $tag-$s8 GREEN"; else echo "GRADE G34 $g $tag-$s8 RED ($why)"; fi
  done; }
# L6 12 Dec (Captain via XO: "make sure everything applies to both branches"): the rest of a scheduled fire, for any sha.
# g34_whole <tag> <sha40> <note> [<main sha40>]: the whole suite at that sha, the same two rows as crsched/crapisched (tests-lane kind pick):
#   <tag> = scripts/check-tests-lane.sh+--all through queue-X-gaterow.sh (its CAPTAIN-NO-WHOLECRATE filter must name <tag>:
#   crall|crsched|crschedi, staged queue-X-gaterow.sh.gates34-v1) and crapi<tag minus cr> = queue-X-cut33pp.sh with L6_PPTAG.
# L6 12 Dec (XO minute 12:2xZ; the 12:00Z fire started main's and int's whole suites at once and worker_b free fell 1,680 -> 1,159 GB
# in 13 min): g34_whole <tag> <sha40> <note> [<main sha40>]. With the 4th arg (main fired too) each int row follows its main twin
# (crschedi after crsched, crapischedi after crapisched): it reads the slot main's pickrun wrote to $G34_TWIN_DIR/<main tag>-<sha8>.slot,
# waits for that row's END in state.db (ended|notrun; absent for G34_TWIN_ABSENT_S (1800) = go on, the slot lock keeps the order),
# then launches in THAT slot with L6_CAP=450 (main's target reused in place). No 4th arg, or main got no slot (NO-PICK): its own pick.
# Either way it launches only when worker_b free >= G34_INT_FREE_G (700); below that one WAIT-FREE line, re-read every
# G34_TWIN_POLL_S (60). Past G34_TWIN_WAIT_S (39600 = 11 h, so a waiting leg ends before the next fire) it launches nothing and
# says INT-NOT-LAUNCHED. In plain English: int's big run waits for main's to finish and reuses its build space.
g34_whole() { local tag=$1 sha=$2 note=$3 ms=${4:-} at; at=crapi${tag#cr}
  ( g34_after "$tag" "$sha" "$ms" && g34_pinrun "$tag" "$sha" "$note" bash queue-X-gaterow.sh "$sha" "$tag" scripts/check-tests-lane.sh+--all ) &
  ( g34_after "$at" "$sha" "$ms" && { g34_api1 "$at" "$sha"; g34_pinrun "$at" "$sha" "$note" env L6_PPTAG=$at bash queue-X-cut33pp.sh "$sha"; } ) & }
# Optimiser spec 13 Dec 2026 (observer YES), staged by L6: g34_api1 <tag> <sha40>: the api-full row of a scheduled suite asks
# rr/lintcut/api-one.sh first (one scheduled API suite at a time, crapi4h > crapisched > crapischedi > cra5int, 45-min ceiling;
# any other tag passes at once). In g34_whole it runs AFTER g34_after: int's crapischedi first waits for main's crapisched to END
# (the twin rule, unchanged), and only then queues in api-one, so it never holds an admission that main's row would wait on (no
# deadlock); main's admission falls away once state.db shows its row ended. A failing helper never stops the launch.
g34_api1() { bash "${API_ONE_SH:-/var/tmp/example-lane/rr/lintcut/api-one.sh}" "$1" "$2" || echo "$(date -u +%TZ) API-ONE-ERROR $1-${2:0:8}: helper failed; launching anyway"; }
# Optimiser spec 13 Dec 2026 (observer YES), staged by L6: THE FIRE IN WAVES. sched-wholesuite-v2.sh queues every row of a fire except
# the two API suites (rule 1 above) with g34_wave_add <rows> <tag> <cmd...> and launches them with g34_wave_go: waves of at most
# G34_WAVE_SIZE rows (8) every G34_WAVE_INTERVAL_S (600), longest first. The order is G34_WAVE_ORDER, by the median row time in
# state.db at 13 Dec 2026 13:30Z (crschedgi 387 min, crschedg 305, gatedcrschedvi 133, crsched 96, gatedcrschedv 93, crschedisec 71,
# crschedsec 65, crschedgic 61, crlint(i) 57-59 (+ its 6-min tools row), crschedgc 53, then the cut-ready step rows 17 min down to
# under 1); a tag not in the list goes last, in the order it was added. Each item runs in the background as before (its own slot
# pick loop), so a wave only sets when an item starts asking for a slot. In plain English: the long rows start first, a few at a
# time, instead of forty at once.
# PARALLEL GATES (XO order 14 Dec 2026), staged by L6: a per-gate item's rank key is gate:<script>. The long gates head wave 1 (both
# tips: int's item first, it is queued first): the full-surface lane (127-155 min; l4cls15888 9314 s), the vector suites +--all (7121 and
# 7363 s at the 13 Dec tips), the package manifest +--build (median 75 min over 10 green rows in state.db). The rest of the gates sit
# among the other rows by measured time (single-gate green rows in state.db, 14 Dec 03:30Z, median): bin-target +--all 26 min at the
# tips, integration-targets compile 16, retrieval eval 17, vector wire 15, governance battery 11, pymilvus 12, consumer-workspaces test 7,
# config-safety 5, memory drop-in 4, API-only build 3, consumer compile 1, share-cap guard / secrets-off-argv / check-anchors under 1;
# gate non-vacuity floors and vector UX acceptance have no measured row and go with the short ones. crschedg(i)/crschedg(i)c keep their
# old places for G34_PERGATE=0 (the two-row form); the relative order of every other tag is unchanged.
G34_WAVE_ORDER="gate:scripts/full-surface-classification-lane.sh gate:scripts/check-vector-security-suites.sh gate:scripts/check-sampleci-package-manifest.sh
  crschedgi crschedg gatedcrschedvi crsched gatedcrschedv crschedisec crschedsec crschedgic crlinti crlint crschedgc
  gate:scripts/check-bin-target-tests.sh gate:scripts/check-integration-targets-compile.sh gate:scripts/check-retrieval-eval.sh gate:scripts/check-vector-wire-conformance.sh
  crschedi3bin crsched3bin crschedis3 crscheds3 crschedissf crschedssf crschedihooks crschedhooks crschedife-full crschedfe-full
  crschedizstd crschedzstd gate:scripts/governance-safety-battery.sh gate:scripts/milvus-pymilvus-e2e.sh gate:scripts/check-consumer-workspaces-test.sh
  crschedictl crschedctl crschediscr crschedscr crschedilkh crschedlkh crschediks crschedks crscheditools crschedtools
  gate:scripts/config-safety-battery.sh gate:scripts/test-sampleci-memory-dropin.sh gate:scripts/check-api-only-build.sh gate:scripts/check-consumer-workspaces-compile.sh
  gate:scripts/check-gate-nonvacuity-floors.sh gate:scripts/check-vector-ux-acceptance.py gate:scripts/check-share-cap-guard.sh gate:scripts/test-secrets-off-argv-s13y.sh
  gate:Documentation/verification/check-anchors.py gate:scripts/check-chat-design-citations.py crschedichat crschedchat crschediimg crschedimg crschedicon crschedcon"
G34_WAVE=()
g34_wave_rank() { local t i=0; for t in $G34_WAVE_ORDER; do i=$((i + 1)); [ "$t" = "$1" ] && { echo $i; return; }; done; echo 999; }
g34_wave_add() { g34_wave_addk "$2" "$@"; }   # g34_wave_add <rows> <tag> <cmd...>: ranked by the tag
# g34_wave_addk <rank key> <rows> <tag> <cmd...>: ranked by the key (PARALLEL GATES: gate:<script> for a per-gate row)
g34_wave_addk() { local k=$1 n=$2 tag=$3 c; shift 3; printf -v c '%q ' "$@"; G34_WAVE+=("$(printf '%03d %04d %s %s' "$(g34_wave_rank "$k")" ${#G34_WAVE[@]} "$n" "$tag") $c"); }
g34_wave_go() { local w=1 k=0 r o n tag c; [ ${#G34_WAVE[@]} -gt 0 ] || return 0
  while read -r r o n tag c; do
    if [ $k -gt 0 ] && [ $(( k + n )) -gt "${G34_WAVE_SIZE:-8}" ]; then echo "$(date -u +%TZ) WAVE $w launched $k row(s); next in ${G34_WAVE_INTERVAL_S:-600} s"
      sleep "${G34_WAVE_INTERVAL_S:-600}"; w=$((w + 1)); k=0; fi
    echo "$(date -u +%TZ) WAVE $w $tag ($n row(s))"; ( eval "$c" ) & k=$((k + n))
  done < <(printf '%s\n' "${G34_WAVE[@]}" | sort -k1,1n -k2,2n)
  echo "$(date -u +%TZ) WAVE $w launched $k row(s); waves done"; G34_WAVE=(); }
g34_free() { timeout 90 bash "${G34_BH:-/var/tmp/lane-fleet/bh.sh}" worker_b run "df -BG --output=avail /home/builduser | tail -1 | tr -dc 0-9" 2>/dev/null </dev/null | tail -n 1 | tr -dc 0-9; }
g34_rowstate() { timeout 30 python3 -I -c 'import sqlite3,sys
r=sqlite3.connect("file:%s?mode=ro" % sys.argv[1],uri=True).execute("select state from rows where tag=?",(sys.argv[2],)).fetchone(); print(r[0] if r else "absent")' "${G34_STATEDB:-/home/reviewer/train-v3/state.db}" "$1" 2>/dev/null || echo unread; }
g34_late() { [ $(( $(date +%s) - $3 )) -ge "${G34_TWIN_WAIT_S:-39600}" ] || return 1
  echo "$(date -u +%TZ) INT-NOT-LAUNCHED $1-${2:0:8} after $(( $(date +%s) - $3 )) s ($4); relaunch by hand"
  echo "$(date -u +%FT%TZ) L6 NOT launched $1-${2:0:8} (waited past G34_TWIN_WAIT_S: $4; GATES34)" >> CHANGES; return 0; }
# g34_after <int tag> <sha40> <main sha40 or empty>: wait as above; sets G34_PIN (main's slot, or empty = own pick); 1 = do not launch
g34_after() { local tag=$1 sha=$2 ms=$3 mt=${1%i} t0 f sl= st ab= told=0 fr; t0=$(date +%s); G34_PIN=
  if [ -n "$ms" ]; then f=${G34_TWIN_DIR:-/var/tmp/example-lane/rr/lintcut/state/twin}/$mt-${ms:0:8}.slot
    until [ -s "$f" ]; do g34_late "$tag" "$sha" "$t0" "no $mt pick yet" && return 1; sleep "${G34_TWIN_POLL_S:-60}"; done
    read -r sl _ < "$f"
    if [[ "$sl" =~ ^[a-z0-9]{1,2}$ ]]; then
      while st=$(g34_rowstate "$mt-${ms:0:8}-$sl"); do case "$st" in
        ended|notrun) echo "$(date -u +%TZ) TWIN-END $mt-${ms:0:8}-$sl state=$st: $tag-${sha:0:8} goes next in slot $sl"; break;;
        absent) [ -n "$ab" ] || ab=$(date +%s); [ $(( $(date +%s) - ab )) -ge "${G34_TWIN_ABSENT_S:-1800}" ] && { echo "$(date -u +%TZ) TWIN-ABSENT $mt-${ms:0:8}-$sl not in state.db: $tag-${sha:0:8} queues in slot $sl (its lock keeps the order)"; break; };;
        *) ab=;; esac
        g34_late "$tag" "$sha" "$t0" "$mt-${ms:0:8}-$sl state $st" && return 1; sleep "${G34_TWIN_POLL_S:-60}"; done; G34_PIN=$sl
    G34_TWINTAG=$mt-${ms:0:8}-$sl
    else echo "$(date -u +%TZ) NO-TWIN $mt-${ms:0:8} (${sl:-empty}): $tag-${sha:0:8} picks its own slot"; fi; fi
  until fr=$(g34_free); [ -n "$fr" ] && [ "$fr" -ge "${G34_INT_FREE_G:-700}" ]; do
    [ $told = 1 ] || { echo "$(date -u +%TZ) WAIT-FREE $tag-${sha:0:8} worker_b free=${fr:-?}G < ${G34_INT_FREE_G:-700}G"; told=1; }
    g34_late "$tag" "$sha" "$t0" "worker_b free ${fr:-?}G < ${G34_INT_FREE_G:-700}G" && return 1; sleep "${G34_TWIN_POLL_S:-60}"; done
  echo "$(date -u +%TZ) FREE-OK $tag-${sha:0:8} free=${fr}G${G34_PIN:+; slot $G34_PIN, L6_CAP=450}"; return 0; }
# g34_pinrun <tag> <sha40> <note> <cmd...>: in G34_PIN's slot with L6_CAP=450 when set, else g34_pickrun (unchanged)
g34_pinrun() { local tag=$1 sha=$2 note=$3; [ -n "${G34_PIN:-}" ] || { g34_pickrun "$@"; return; }; shift 3
  echo "$(date -u +%TZ) PIN $tag $G34_PIN"; L6_SLOT=$G34_PIN L6_CAP=450 "$@" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|NOFULL|CAPTAIN-NO-WHOLECRATE' | cut -c1-200
  echo "$(date -u +%FT%TZ) L6 launched $tag-${sha:0:8}-$G34_PIN ($note; after its main twin, same slot, L6_CAP=450; GATES34)" >> CHANGES
  g34_reusehold rm "${G34_TWINTAG:-}"; }
# L6 12 Dec (observer YES with conditions, via L6): g34_reusehold set <main row tag> <slot> | rm <main row tag>. A REUSE-HOLD on
# worker_b, ~/review_lane/raw/reuse-hold/<row tag>.hold ("target=<slot target> tag= written= ttl=2700 cap=<written + 12 h>"), keeps
# the idle-target reclaim (~/l6-reclaim-idle.sh) off main's target so int can reuse it. sched-wholesuite-v2.sh sets it when main's
# row launches and int fired; the pinned int launch removes it. The reclaim honours it until 45 min after main's DETACHED-END (a
# launch-time 45 min would lapse mid-row: crapisched-f9fc4ba2-5 still ran 58 min after its 12:00Z start), never past the cap, so a
# failed int launch cannot pin the disk. Unreachable host: one line, the TTL covers it.
g34_reusehold() { local op=$1 tag=$2 sl=${3:-} n c r d='$HOME/review_lane/raw/reuse-hold'; [ -n "$tag" ] || return 0; n=$(date +%s)
  case $op in set) c="mkdir -p $d && printf 'target=%s tag=%s written=%s ttl=%s cap=%s\n' \$HOME/review_lane-$sl/remote-target-l6 $tag $n ${G34_REUSE_TTL_S:-2700} $((n + 43200)) > $d/.$tag.new && mv $d/.$tag.new $d/$tag.hold && echo REUSE-HOLD-SET";;
    rm) c="rm -f $d/$tag.hold && echo REUSE-HOLD-REMOVED";; *) return 1;; esac
  r=$(timeout 90 bash "${G34_BH:-/var/tmp/lane-fleet/bh.sh}" worker_b run "$c" 2>/dev/null </dev/null | tail -n 1)
  echo "$(date -u +%TZ) REUSE-HOLD $op $tag: ${r:-worker_b not reached (the TTL covers it)}"; }
g34_pickrun() { local tag=$1 sha=$2 note=$3 i s; shift 3; for i in $(seq 1 480); do
  s=$(SLOTPICK_KIND=tests-lane SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="$tag-${sha:0:8} $sha" bash slotpick.sh </dev/null 2>/dev/null)
  if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) PICK $tag $s"; L6_SLOT=$s "$@" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|NOFULL|CAPTAIN-NO-WHOLECRATE' | cut -c1-200
    echo "$(date -u +%FT%TZ) L6 launched $tag-${sha:0:8}-$s ($note; GATES34)" >> CHANGES; return 0; fi
  sleep "${G34_PICK_SLEEP_S:-30}"; done; echo "$tag NO-PICK"; return 1; }
# g34_variants <sfx> <sha40> <note>: the feature variants (every rr/gated-rows.tsv row) at that sha, ONE gated row, tag gated<sfx>
#   (queue-X-gated.sh <sha> <sha> with L6_GATED_MODE=--all, which its NOFULL guard allows only with L6_CUT_FULL=1: these
#   scheduled and pre-cut runs are where the variants run now). <sfx> holds no digit, so no guard reads a PR number from the tag.
#   L6_GATED_SWEEP=1 (live 10:55:39Z 12 Dec, 305fb532; XO final scope: cluster-mode "rides gatedcrschedv"): queue-X-gated-nx.sh keeps the
#   gated-rows.py PER_PR_EXCLUDE labels (sample_project-api[cluster-mode], cluster-crates[cluster-mode]); without it they are dropped
#   even with --all (queue-X-gated-nx.sh lines 21-24), and no scheduled or pre-cut run would ever run them.
g34_variants() { local sfx=$1 sha=$2 note=$3 i s; ( for i in $(seq 1 480); do
  s=$(SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="gated$sfx-${sha:0:8} $sha" bash slotpick.sh </dev/null 2>/dev/null)
  if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) PICK gated$sfx $s"
    L6_NX_EXCLUDE="^T:(sampleci-inference|$(g34_var_serial_ere))" L6_GATED_SWEEP=1 L6_GATED_MODE=--all L6_CUT_FULL=1 L6_TAGSFX=$sfx L6_SLOT=$s SLOTPICK_DB=1 L6_ENV_U=1 timeout 300 bash queue-X-gated.sh "$sha" "$sha" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|NOFULL|REFUSED' | cut -c1-200
    echo "$(date -u +%FT%TZ) L6 launched gated$sfx-${sha:0:8}-$s ($note; GATES34 feature variants)" >> CHANGES; exit 0; fi
  sleep "${G34_PICK_SLEEP_S:-30}"; done; echo "gated$sfx NO-PICK" ) & }
# L6 12 Dec (zlfloor v3.1): g34_stepscan <log>: one "<T:label> <rc> <z>" line per "== rc=N T:" step line, the step's section being
#   the lines since the previous step line; z=1 = the step RAN 0 TESTS: its cargo "test result:" lines sum to 0 passed+failed, or its
#   FEIT-SUMMARY says pass+fail=0, or its flutter summary ("+N: All tests passed!" / "Some tests failed", "No tests ran") has N=0,
#   or any ci-isolated-test-runner "RESULT <binary> rc=N passed=0" line in it (crhooks, crs3: one binary that ran nothing), or its
#   nextest "Summary [...] N tests run" lines sum to 0 (the gated variant rows run under nextest-lanes).
#   A shell-script step that prints none of these (crimg, crscr, crlkh) is graded on its rc alone. Shared by precut-grade.sh
#   (grade_steps) and sched-wholesuite-grade.sh (g34_sgrade).
g34_stepscan() { awk 'function num(s, w,   m) { if (match(s, "[0-9]+ " w)) { m = substr(s, RSTART, RLENGTH); sub(/ .*/, "", m); return m + 0 }; return 0 }
    function kv(s, k,   m) { if (match(s, k "=[0-9]+")) { m = substr(s, RSTART, RLENGTH); sub(/^[^=]*=/, "", m); return m + 0 }; return 0 }
    /^ *test result:/ { nr++; run += num($0, "passed") + num($0, "failed"); next }
    /^FEIT-SUMMARY / { fs = 1; fr = kv($0, "pass") + kv($0, "fail"); next }
    /[+][0-9]+.*: (All tests passed|Some tests failed)/ { ft = 1; if (match($0, /[+][0-9]+/)) { n = substr($0, RSTART + 1, RLENGTH - 1) + 0; if (n > fn) fn = n }; next }
    /No tests ran|No tests were found/ { ft = 1; next }
    /^RESULT [^ ]+ rc=[0-9]+ passed=0( |$)/ { rz = 1; next }
    /Summary \[ *[0-9.]+s\] +[0-9]+ tests? run/ { nx = 1; if (match($0, /\] +[0-9]+ test/)) { m = substr($0, RSTART, RLENGTH); gsub(/[^0-9]/, "", m); nxn += m + 0 }; next }
    /^== rc=[0-9]+ T:/ { rc = $2; sub(/^rc=/, "", rc); z = ((nr > 0 && run == 0) || (fs && fr == 0) || (ft && fn == 0) || rz || (nx && nxn == 0)) ? 1 : 0; print $3, rc, z; nr = 0; run = 0; fs = 0; fr = 0; ft = 0; fn = 0; rz = 0; nx = 0; nxn = 0 }' "$1"; }
# L6 15 Dec (chatfull; optimiser, on the observer's ask): g34_required_steps <tag>: the step labels a row MUST have, one per line,
#   from the tag's stem (the part before the first "-": crchat, crschedchat, crschedichat, crcchat, ...). A stem ending in "chat" needs
#   T:chat-llm-budget-and-language and T:chat-tests (cutready-nonbackend.sh crchat); any other stem needs nothing. Shared by
#   g34_sgrade and precut-grade.sh grade_steps: an ENDED row with steps but without a required label is RED "MISSING-STEP <label>",
#   so a row launched without the full chat suite can never grade GREEN. In plain English: the chat row must run both chat steps.
g34_required_steps() { local st=${1%%-*}; case "$st" in *chat) printf '%s\n' T:chat-llm-budget-and-language T:chat-tests;; esac; }
# g34_missing_steps <tag> <stepscan output>: one "<label>" per required label with no "== rc=N <label>" line in the scan.
g34_missing_steps() { local l; while read -r l; do [ -n "$l" ] || continue; awk -v l="$l" '$1 == l {f = 1} END {exit !f}' <<< "$2" || echo "$l"; done < <(g34_required_steps "$1"); }
# g34_sgrade <log> <tag> <sha8> <missing-final 0|1>: a steps row (the scheduled cut-ready rows). One "GRADE STEPS <tag>-<sha8> <V> (...)"
#   line: GREEN (ended, >= 1 step, every step rc 0 and none ran 0 tests) / RED (each red or RAN-0-TESTS step named; also while running)
#   / MISSING (no row log and <missing-final>=1, or ended with no step line) / PENDING (no log yet, or not ended).
#   chatfull (15 Dec): an ENDED row with >= 1 step line that lacks a g34_required_steps label is RED "MISSING-STEP <label>" (with any
#   other reds); while the row runs a missing label is not a red yet (PENDING, or the running RED it already has).
g34_sgrade() { local lg=$1 tag=$2 s8=$3 mf=$4 sc n bad ms
  if [ ! -s "$lg" ]; then [ "$mf" = 1 ] && echo "GRADE STEPS $tag-$s8 MISSING (no row log detached/$tag-$s8-*.log)" || echo "GRADE STEPS $tag-$s8 PENDING (no row log yet)"; return; fi
  sc=$(g34_stepscan "$lg"); n=$(grep -c . <<< "$sc")
  bad=$(awk '$2 != 0 {print $1 " rc=" $2; next} $3 == 1 {print $1 " RAN-0-TESTS"}' <<< "$sc" | paste -sd',' | sed 's/,/, /g')
  if [ -n "$sc" ] && grep -q '^DETACHED-END ' "$lg"; then ms=$(g34_missing_steps "$tag" "$sc" | sed 's/^/MISSING-STEP /' | paste -sd',' | sed 's/,/, /g')
    [ -n "$ms" ] && bad="${bad:+$bad, }$ms"; fi
  if [ -n "$bad" ]; then grep -q '^DETACHED-END ' "$lg" && echo "GRADE STEPS $tag-$s8 RED ($bad)" || echo "GRADE STEPS $tag-$s8 RED ($bad; row still running)"
  elif ! grep -q '^DETACHED-END ' "$lg"; then echo "GRADE STEPS $tag-$s8 PENDING"
  elif [ -z "$sc" ]; then echo "GRADE STEPS $tag-$s8 MISSING (row ended, no step line)"
  else echo "GRADE STEPS $tag-$s8 GREEN ($n steps)"; fi; }
# L6 12 Dec (zlfloor v3.1; XO buildcheck items): g34_buildcheck <log> <tag> <sha8> <missing-final 0|1>: L4's CI security row. Each step of
#   buildcheck.sh ends with one "BUILDCHECK-VERDICT step=<s> verdict=<PASS|FAIL> executed=<n> head=<h8> <detail>" line (the row log may
#   repeat it: the last one counts). GREEN only when the row ended and EVERY required step (the 11 pinned below, plus any other
#   T:buildcheck-<s> label in BUILDCHECK_STEPS) has verdict=PASS, executed > 0, head = <sha8> and step rc 0. Each failing step is its own
#   reason (a missing verdict is NO-VERDICT), printed again as its own "BUILDCHECK-RED <tag>-<sha8> <step> <why>" line so a grade
#   lists each one separately. No row log: MISSING when <missing-final>=1 (fail-closed), else PENDING.
#   One "GRADE BUILDCHECK <tag>-<sha8> <V> (...)" line, then one "BUILDCHECK-REPORT ..." line (trivy, osv and dart-format counts taken from
#   those steps' verdict lines; "?" when absent): reported, never gating. Read-only: the SARIF stays in the row's artefact dir.
# Observer condition (2), 12 Dec: CodeQL gates on Rust only (step codeql, like-for-like with .github/workflows/codeql.yml); the
#   JavaScript scan is step codeqljs, REPORT ONLY: it prints one "BUILDCHECK-REPORT step=codeqljs ..." line and no verdict, is never
#   required, and nothing it prints (a stray verdict, an rc) gates. Its fields ride on the BUILDCHECK-REPORT line below.
# buildcheck v3.2 (XO minute 12 Dec; L4's stage-v3.2, bundle 9cd670cb336c90cc): codeqljs GATES too (12 of 12). It blocks only on a NEW
#   high/critical in the SHIPPED hand-written JS; the rest (tooling, e2e, reports) is its BUILDCHECK-REPORT line. A step that exits 2 could
#   not look: its own "<step> NOT-RUN could-not-look" item, a red, never green (buildcheck.sh: exit 0 PASS, 1 FAIL, 2 could not look).
BUILDCHECK_REQUIRED="tools trivy spdx cdx cosign audit fips osv dartfmt codeql codeqljs cleanup"; BUILDCHECK_REPORT_ONLY=""
g34_is_buildcheck() { case "$1" in buildcheck|crschedsec|crschedisec) return 0;; esac; return 1; }
g34_buildcheck() { local lg=$1 tag=$2 s8=$3 mf=$4 req ex end=0 bad
  if [ ! -s "$lg" ]; then [ "$mf" = 1 ] && echo "GRADE BUILDCHECK $tag-$s8 MISSING (no row log detached/$tag-$s8-*.log)" || echo "GRADE BUILDCHECK $tag-$s8 PENDING (no row log yet)"; return; fi
  ex=$( [ -s "$BUILDCHECK_STEPS" ] && grep -oE '^T:buildcheck-[a-z0-9_-]+[|]' "$BUILDCHECK_STEPS" | sed 's/^T:buildcheck-//; s/|$//')
  req=$(printf '%s\n' $BUILDCHECK_REQUIRED $ex | awk -v ro=" $BUILDCHECK_REPORT_ONLY " '!s[$0]++ && index(ro, " " $0 " ") == 0' | paste -sd' '); grep -q '^DETACHED-END ' "$lg" && end=1
  bad=$(awk -v req="$req" -v s8="$s8" -v end=$end '
    function kv(k,   i) { for (i = 2; i <= NF; i++) if (index($i, k "=") == 1) return substr($i, length(k) + 2); return "" }
    /^BUILDCHECK-VERDICT / { s = kv("step"); v[s] = kv("verdict"); x[s] = kv("executed"); h[s] = kv("head"); r[s] = ""; if (i = index($0, " reason=")) r[s] = substr($0, i + 8); next }
    /^== rc=[0-9]+ T:buildcheck-/ { s = $3; sub(/^T:buildcheck-/, "", s); rc = $2; sub(/^rc=/, "", rc); c[s] = rc; next }
    END { n = split(req, q, " "); for (i = 1; i <= n; i++) { s = q[i]; o = ""
      if ((s in c) && c[s] == 2) o = s " NOT-RUN could-not-look rc=2" (r[s] != "" ? " reason=" r[s] : ((s in v) ? "" : " (no verdict)"))
      else if (!(s in v)) { if (end || (s in c)) o = s " NO-VERDICT" }
      else if (v[s] != "PASS") o = s " verdict=" v[s] (r[s] != "" ? " reason=" r[s] : "")
      else if (x[s] !~ /^[0-9]+$/ || x[s] + 0 <= 0) o = s " executed=" (x[s] == "" ? "?" : x[s])
      else if (h[s] != s8) o = s " head=" (h[s] == "" ? "?" : h[s]) " not " s8
      if (o == "" && (s in c) && c[s] != 0) o = s " rc=" c[s]
      if (o != "") print o } }' "$lg")
  if [ -n "$bad" ]; then [ $end = 1 ] && echo "GRADE BUILDCHECK $tag-$s8 RED ($(paste -sd',' <<< "$bad" | sed 's/,/, /g'))" || echo "GRADE BUILDCHECK $tag-$s8 RED ($(paste -sd',' <<< "$bad" | sed 's/,/, /g'); row still running)"
    sed "s/^/BUILDCHECK-RED $tag-$s8 /" <<< "$bad"
  elif [ $end = 0 ]; then echo "GRADE BUILDCHECK $tag-$s8 PENDING"
  else echo "GRADE BUILDCHECK $tag-$s8 GREEN ($(wc -w <<< "$req") of $(wc -w <<< "$req") steps BUILDCHECK-VERDICT PASS, executed > 0, head $s8)"; fi
  awk -v t="$tag-$s8" 'function kv(k,   i) { for (i = 2; i <= NF; i++) if (index($i, k "=") == 1) return substr($i, length(k) + 2); return "" }
    /^BUILDCHECK-VERDICT / { s = kv("step"); if (s == "trivy") { tp = kv("packages"); tl = kv("lockfiles") } else if (s == "osv") op = kv("packages"); else if (s == "dartfmt") df = kv("files") }
    /^BUILDCHECK-VERDICT step=codeql / { mt = kv("minor-in-tests") }
    /^BUILDCHECK-REPORT step=codeqljs / { js = $0; sub(/^BUILDCHECK-REPORT step=codeqljs( head=[^ ]*)? */, "", js); sub(/ list=[^ ]*/, "", js); sub(/ *\(tooling: report only\)$/, "", js) }
    END { printf "BUILDCHECK-REPORT trivy packages=%s lockfiles=%s osv packages=%s dartfmt files=%s codeql minor-in-tests=%s codeqljs %s (%s; reported, not gating)\n", (tp == "" ? "?" : tp), (tl == "" ? "?" : tl), (op == "" ? "?" : op), (df == "" ? "?" : df), (mt == "" ? "?" : mt), (js == "" ? "?" : js), t }' "$lg"; }
# L6 12 Dec (zlfloor v3.1; XO final scope (d)): buildcheck_launch <tag> <sha40> <note>: L4's row of the CI security jobs, one
#   queue-X-l1-rows.sh row whose steps are the "T:<label>|<command>" lines of BUILDCHECK_STEPS (L4 writes it; L6 places nothing until
#   then). No steps file: prints BUILDCHECK-NOSTEPS, launches nothing, and the grade of <tag> reads MISSING (a red, on purpose).
BUILDCHECK_STEPS=${BUILDCHECK_STEPS:-/var/tmp/example-lane/rr/lintcut/buildcheck-steps.txt}
buildcheck_launch() { local tag=$1 sha=$2 note=$3 st=()
  [ -s "$BUILDCHECK_STEPS" ] && mapfile -t st < <(grep -E '^T:[^|]+[|]' "$BUILDCHECK_STEPS")
  [ ${#st[@]} -gt 0 ] || { echo "$tag BUILDCHECK-NOSTEPS ${sha:0:8}: no steps in $BUILDCHECK_STEPS: nothing launched (graded MISSING)"; return 1; }
  ( g34_pickrun "$tag" "$sha" "$note" bash queue-X-l1-rows.sh "$tag" "$sha" "${st[@]}" ) & }
# g34_vgrade <log> <tag> <sha8>: the variants row: GREEN = ended, at least one "== rc=N T:" step, every one rc 0; RED (each red
# step named) / MISSING (ended, no step) / PENDING (not ended). One "GRADE VAR <tag>-<sha8> <V> [(...)]" line.
# zlfloor v3.1 (XO final scope (f)): also RED when a gated-rows.tsv label has no step line in the ended row (MISSING-STEP: the live
#   variants run dropped both cluster-mode labels without a word) or a step other than a -doc] step ran 0 tests (g34_stepscan).
#   The labels come from G34_GATED_ROWS (default rr/gated-rows.tsv, the table queue-X-gated-nx.sh launched from).
# Observer ruling (2), 12 Dec: a label whose crate is NOT in `cargo tree -p sample_project-api -e normal --features
#   embedded-frontend,monoio-storage,cluster-mode` (checked at main 84c58897) is EXCLUDED-SINGLE-SERVER: its red, missing or 0-test
#   step is printed with the reason and does not make the row red. In the graph (the 5 cluster crates, sample_project-api) = must run.
g34_var_excluded() { printf '%s\t%s\n' 'sample_project-inference[live-cc]' 'EXCLUDED-SINGLE-SERVER (sample_project-inference is not in the single-server graph; cc_live_verify is #[ignore] and needs the live NVIDIA-CC H100 box)'; }
# XO minute 11:40:15Z (5), 12 Dec: every --test binary named by a G34_VAR_SERIAL label's gated-rows.tsv command must run > 0 tests in
#   the scheduled and pre-cut variants row (it includes pr_2026_07_27_node_fingerprint_single_implementation_tests, the #85718
#   node-fingerprint lock). Under nextest-lanes the row log keeps only "Summary [" lines (no per-binary count), so g34_variants
#   runs these labels as plain serial cargo through queue-X-gated.sh's own L6_NX_EXCLUDE hook; the row log keeps cargo's
#   "Running tests/<bin>.rs" and "test result:" lines. A named binary with no Running line in its step is NOT-RUN; one whose
#   result line says 0 passed and 0 failed is RAN-0-TESTS. Both are reds. Lines after a step's "-- tail" marker repeat and are skipped.
# L6 13 Dec (MAIN RED #6): at a fold sha the fold translator runs each named stem inside its folded program, so the step log reads
#   "=== fold stem <stem> <program> ===" then "Running tests/fold/<program>.rs" and that stem's "test result:" line; there is no
#   "Running tests/<stem>.rs" line at all. g34_vbins only knew the old shape, so on main 6f4383d9 it called all 87 cluster-mode
#   stems NOT-RUN although every one ran (gatedcrschedv-6f4383d9-o). It now credits a stem from its marker when the next Running
#   line is the marker's own folded program, and counts that stem's result line as before (0 passed and 0 failed is still
#   RAN-0-TESTS; a stem with no marker is still NOT-RUN). A pre-fold log has no marker, so its grade is unchanged.
#   In plain English: a test file that ran inside a combined test program now counts as having run.
# L6 13 Dec (MAIN RED #6): a gated-rows.tsv label none of whose crates exists at the row's sha (sampleci-agent on main 6f4383d9: no
#   backend/crates/sampleci-agent there; it lives only on integration) cannot have a step, and queue-X-gated-nx.sh rightly leaves it
#   out (gated-rows.py never selects it). g34_vgrade called that MISSING-STEP, a red. g34_var_notatsha <sha40> <crates,csv> is
#   true only when the sha is in the clone and no Cargo.toml at that sha names any of the crates; such a label is moved to
#   "[not counted: ... NOT-AT-SHA]". The sha is read from the log's own "REMOTE-RUN START ... sha=" line (g34_var_sha).
#   Fail closed: no sha line, a sha missing from the clone or a git error keeps the old MISSING-STEP red.
g34_var_sha() { sed -nE '1,40{s/^REMOTE-RUN START .* sha=([0-9a-f]{40})( .*)?$/\1/p}' "$1" 2>/dev/null | head -n 1; }
g34_var_notatsha() { local sha=$1 c g=${G34_GIT:-/home/reviewer/src/sample_project6}
  [ ${#sha} = 40 ] && git -C "$g" cat-file -e "$sha^{commit}" 2>/dev/null || return 1
  for c in ${2//,/ }; do git -C "$g" grep -q -E "^name *= *\"$c\"" "$sha" -- '*Cargo.toml' 2>/dev/null; case $? in 1) ;; *) return 1;; esac; done; return 0; }
G34_VAR_SERIAL=${G34_VAR_SERIAL:-sample_project-api[cluster-mode]}
g34_var_serial_ere() { local l e o=; for l in $G34_VAR_SERIAL; do e=${l//[/\\[}; e=${e//]/\\]}; e=${e//./\\.}; o="${o:+$o|}$e"; done; echo "$o"; }
g34_vbins() { local lg=$1 l bins   # g34_vbins <row log>: one "T:<label> <bin> NOT-RUN|RAN-0-TESTS" line per bad binary (labels with a step line only)
  for l in $G34_VAR_SERIAL; do
    awk -v t="T:$l" '$1 == "==" && $3 == t {f = 1} END {exit !f}' "$lg" 2>/dev/null || continue   # no step: MISSING-STEP says so
    [ "$l" = "${G34_CLUSTER_KEEP_LABEL:-sample_project-api[cluster-mode]}" ] && { g34_vkeep "$lg" "$l"; continue; }   # L6 14 Dec: keep list, g34_vkeep
    bins=$(awk -F'\t' -v l="$l" '$2 == l {print $3}' "${G34_GATED_ROWS:-/var/tmp/example-lane/rr/gated-rows.tsv}" | grep -oE -- '--test [A-Za-z0-9_]+' | awk '{print $2}' | sort -u | paste -sd' ')
    [ -n "$bins" ] || continue
    awk -v t="T:$l" -v bins="$bins" '
      /^== rc=[0-9]+ T:/ { if ($3 == t) { done = 1; exit } ; delete run; delete cnt; cur = ""; tl = 0; fs = ""; next }
      /^-- tail$/ { tl = 1; next }
      tl { next }
      /^=== fold stem [A-Za-z0-9_]+ [A-Za-z0-9_]+ ===$/ { fs = $4; fp = $5; next }
      /^ *Running tests\/fold\// && fs != "" { if ($2 == "tests/fold/" fp ".rs") { cur = fs; run[fs] = 1 }; fs = ""; next }
      /^ *Running tests\// { b = $2; sub(/^tests\//, "", b); sub(/\.rs$/, "", b); cur = b; run[b] = 1; next }
      /^test result:/ && cur != "" { x = $0; if (match(x, /[0-9]+ passed/)) cnt[cur] += substr(x, RSTART, RLENGTH) + 0
        if (match(x, /[0-9]+ failed/)) cnt[cur] += substr(x, RSTART, RLENGTH) + 0; cur = ""; next }
      END { if (!done) exit; n = split(bins, q, " "); for (i = 1; i <= n; i++) { b = q[i]
        if (!(b in run)) print t " " b " NOT-RUN"; else if (cnt[b] + 0 == 0) print t " " b " RAN-0-TESTS" } }' "$lg"
  done; }
# L6 14 Dec (XO order, observer-accepted ONE SERVER PRODUCT split): sample_project-api[cluster-mode] runs only L4's keep list (rr/cluster-keep.tsv;
#   G34_CLUSTER_KEEP overrides; queue-X-gated-nx.sh builds the command from it with rr/cluster_keep.py), so its expected stems come from
#   that list, not from gated-rows.tsv. g34_vkeep <row log> <label> (called by g34_vbins for that label only; every other label is graded
#   exactly as before) prints one "T:<label> <stem> <REASON>" line per red, from the same per-stem credit and count as g34_vbins:
#   B stem: NOT-RUN, or RAN-0-TESTS (0 passed and 0 failed). ARM stem: NOT-RUN; passed+failed below the number of its ARM rows is
#   ARM-DROPPED (a listed test did not run), above it ARM-EXTRA (an unlisted test ran). A credited stem that is neither B nor ARM is
#   A-GRADED (an excluded cluster file ran). A keep file cluster_keep.py refuses is one CLUSTER-KEEP-INVALID red (fail closed).
#   The row log keeps Running and test result lines, not one line per passing test, so the grade is by counts.
#   In plain English: the cluster label is green only if exactly the listed tests ran, and nothing else from the cluster files.
g34_vkeep() { local lg=$1 l=$2 sp
  sp=$(python3 -I "${G34_CLUSTER_KEEP_PY:-/var/tmp/example-lane/rr/cluster_keep.py}" spec --keep "${G34_CLUSTER_KEEP:-/var/tmp/example-lane/rr/cluster-keep.tsv}" 2>&1) \
    || { echo "T:$l CLUSTER-KEEP-INVALID $(tail -n 1 <<< "$sp" | sed 's/^CLUSTER-KEEP-REFUSED //' | tr ',()' ';[]' | cut -c1-200)"; return 0; }
  awk -v t="T:$l" -v spec="$(grep -E '^(B|ARM) ' <<< "$sp" | paste -sd'|')" '
    BEGIN { n = split(spec, q, "|"); for (i = 1; i <= n; i++) { split(q[i], w, " "); ord[i] = w[2]; if (w[1] == "B") kb[w[2]] = 1; else ka[w[2]] = w[3] + 0 } }
    function credit(b) { if (!(b in run)) ro[++nr] = b; run[b] = 1; cur = b }
    /^== rc=[0-9]+ T:/ { if ($3 == t) { done = 1; exit } ; delete run; delete cnt; delete ro; nr = 0; cur = ""; tl = 0; fs = ""; next }
    /^-- tail$/ { tl = 1; next }
    tl { next }
    /^=== fold stem [A-Za-z0-9_]+ [A-Za-z0-9_]+ ===$/ { fs = $4; fp = $5; next }
    /^ *Running tests\/fold\// && fs != "" { if ($2 == "tests/fold/" fp ".rs") credit(fs); fs = ""; next }
    /^ *Running tests\// { b = $2; sub(/^tests\//, "", b); sub(/\.rs$/, "", b); credit(b); next }
    /^test result:/ && cur != "" { x = $0; if (match(x, /[0-9]+ passed/)) cnt[cur] += substr(x, RSTART, RLENGTH) + 0
      if (match(x, /[0-9]+ failed/)) cnt[cur] += substr(x, RSTART, RLENGTH) + 0; cur = ""; next }
    END { if (!done) exit; for (i = 1; i <= n; i++) { s = ord[i]; c = cnt[s] + 0
        if (!(s in run)) print t " " s " NOT-RUN"
        else if (s in kb) { if (c == 0) print t " " s " RAN-0-TESTS" }
        else if (c < ka[s]) print t " " s " ARM-DROPPED ran=" c " listed=" ka[s]
        else if (c > ka[s]) print t " " s " ARM-EXTRA ran=" c " listed=" ka[s] }
      for (i = 1; i <= nr; i++) { s = ro[i]; if (!(s in kb) && !(s in ka)) print t " " s " A-GRADED" } }' "$lg"; }
# g34_vkeepnotes <row log>: the observer's guard (informational; the grade above already counts). In the keep label's step, every
#   failed test (a "test <name> ... FAILED" or "---- <name> stdout ----" line, anywhere in the step, tail included) of an ARM stem whose
#   name is not one of that stem's ARM paths prints one "CLUSTER-KEEP-UNLISTED-FAIL <stem> <name>" line, once. A folded name starts
#   with "<stem>::"; a pre-fold name has no prefix and belongs to the stem of the last "Running tests/<stem>.rs" line. Prints nothing
#   for a log without that step or with an unreadable keep file (g34_vkeep already reds that). Callers print it after the GRADE line.
g34_vkeepnotes() { local lg=$1 l=${G34_CLUSTER_KEEP_LABEL:-sample_project-api[cluster-mode]} sp
  sp=$(python3 -I "${G34_CLUSTER_KEEP_PY:-/var/tmp/example-lane/rr/cluster_keep.py}" spec --keep "${G34_CLUSTER_KEEP:-/var/tmp/example-lane/rr/cluster-keep.tsv}" 2>/dev/null) || return 0
  awk -v t="T:$l" -v spec="$(grep -E '^(ARM|PATH) ' <<< "$sp" | paste -sd'|')" '
    BEGIN { n = split(spec, q, "|"); for (i = 1; i <= n; i++) { split(q[i], w, " "); if (w[1] == "ARM") ka[w[2]] = 1; else kp[w[3]] = 1 } }
    /^== rc=[0-9]+ T:/ { if ($3 == t) { done = 1; exit } ; delete hit; delete seen; nh = 0; pre = ""; next }
    /^ *Running tests\/fold\// { pre = ""; next }
    /^ *Running tests\// { b = $2; sub(/^tests\//, "", b); sub(/\.rs$/, "", b); pre = b; next }
    /^test [^ ]+ \.\.\. FAILED/ || /^---- [^ ]+ stdout ----$/ { nm = $2; s = nm; sub(/::.*/, "", s)
      if (!(s in ka) || index(nm, "::") == 0) { if (pre == "" || !(pre in ka)) next; s = pre; nm = pre "::" nm }
      if (!(nm in kp) && !((s " " nm) in seen)) { seen[s " " nm] = 1; hit[++nh] = s " " nm } }
    END { if (!done) exit; for (i = 1; i <= nh; i++) print "CLUSTER-KEEP-UNLISTED-FAIL " hit[i] }' "$lg"; }
g34_vgrade() { local lg=$1 tag=$2 s8=$3 n r z miss l x xn cr na= vs
  n=$(grep -acE '^== rc=[0-9]+ T:' "$lg" 2>/dev/null); r=$(grep -aE '^== rc=[1-9][0-9]* T:' "$lg" 2>/dev/null | awk '{print $3 " " $2}' | paste -sd',' | sed 's/,/, /g')
  z=$(g34_stepscan "$lg" 2>/dev/null | awk '$2 == 0 && $3 == 1 && $1 !~ /-doc\]$/ {print $1 " RAN-0-TESTS"}' | paste -sd',' | sed 's/,/, /g')
  [ -n "$z" ] && r="${r:+$r, }$z"
  if grep -q '^DETACHED-END ' "$lg" 2>/dev/null && [ "${n:-0}" != 0 ]; then miss=; vs=$(g34_var_sha "$lg")
    while IFS=$'\t' read -r cr l _; do [ -n "$l" ] || continue
      # L6 13 Dec (MAIN RED #6): a label with no crate at the sha is not counted (g34_var_notatsha above); any other gap stays MISSING-STEP
      awk -v t="T:$l" '$1 == "==" && $3 == t {f = 1} END {exit !f}' "$lg" && continue
      if g34_var_notatsha "$vs" "$cr"; then na="${na:+$na; }T:$l NOT-AT-SHA (no crate $cr at ${vs:0:8})"; else miss="${miss:+$miss, }MISSING-STEP T:$l"; fi
    done < <(grep -v '^#' "${G34_GATED_ROWS:-/var/tmp/example-lane/rr/gated-rows.tsv}")
    [ -n "$miss" ] && r="${r:+$r, }$miss"
    miss=$(g34_vbins "$lg" | paste -sd',' | sed 's/,/, /g'); [ -n "$miss" ] && r="${r:+$r, }$miss"; fi
  # L6 13 Dec (MAIN RED #6): the NOT-AT-SHA notes join the not-counted list; with none the line reads exactly as before
  x=; xn=$na; if [ -n "$r" ]; then while IFS=$'\t' read -r l xr; do   # move the excluded labels' items out of the reds
      xi=$(tr ',' '\n' <<< "$r" | sed 's/^ *//' | grep -F "T:$l" | paste -sd',' | sed 's/,/, /g')
      [ -n "$xi" ] || continue; xn="${xn:+$xn; }$xi: $xr"; r=$(tr ',' '\n' <<< "$r" | sed 's/^ *//' | grep -vF "T:$l" | paste -sd',' | sed 's/,/, /g')
    done < <(g34_var_excluded); fi; [ -n "$xn" ] && x=" [not counted: $xn]"
  if ! grep -q '^DETACHED-END ' "$lg" 2>/dev/null; then [ -n "$r" ] && echo "GRADE VAR $tag-$s8 RED ($r; row still running)$x" || echo "GRADE VAR $tag-$s8 PENDING$x"
  elif [ -n "$r" ]; then echo "GRADE VAR $tag-$s8 RED ($r)$x"
  elif [ "${n:-0}" = 0 ]; then echo "GRADE VAR $tag-$s8 MISSING (row ended, no step line)"
  else echo "GRADE VAR $tag-$s8 GREEN ($n steps)$x"; fi; }
