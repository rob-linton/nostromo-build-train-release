#!/bin/bash
# auto-one.sh (NEW; installs as rr/auto-one.sh). L6 12 Dec (optimiser and Captain throughput order via L6: AUTO l6one for every
# ready PR head, no hand step; Captain ONE BUILD PER PR HEAD). Usage:
#   auto-one.sh --sweep                 every open, ready (non-draft) FLEET PR on main or integration/ExampleOrg-agents, at its current
#                                       head (one gh pr list); at most AUTOONE_MAX_PER_SWEEP (12; was 4, optimiser PR-hour cut 12 Dec) new placements per sweep
#   auto-one.sh <PR> <head40> <base>    one head
# Called by autocover.sh at the end of each pass (detached, one at a time, every AUTOONE_EVERY_S, 300 s). Kill switch rr/AUTO-ONE-OFF.
# AUTO_ONE_DRY=1: decide and print the row, place nothing, write no marker.
#
# The row: l6one<PR> through /tmp/lane_six/queue-X-l1-rows-run.sh (its own rule-4 budget, rule-2 and HEADGATE guards apply), steps in order:
#   (a) T:rustfmt|cargo fmt --all -- --check                            when any .rs file changed (the signer's bare literal)
#   (b) T:flutter-analyze, the exact literal in autosign-l9.py CI_SUB_STEPS   when a frontend/ .dart or pubspec file changed
#   (c) T:frontend-unit (the s-feu form: cd ../frontend, flutter test)   when anything under frontend/ changed
#   (d) the named tests per changed crate: L9's rowsets <PR>-<h4>.named for THIS head when it exists, else rr/named-cover.py
#       (its Rust lines); T:clippy-* lines are left out while rr/CLIPPY-AT-CUT exists (the cut lints the workspace)
#   (e) chat/ changed: T:analyze (the s-ch15450 chat form) + named-cover.py's T:chat-named-tests line
# The gate row is NOT placed here: autocover's own one-row cover (cover<PR>one, COVER-ONE-ROW) already runs the head's per-PR gates
# after the GATES34 filters, so a separate l6ong would be a third row. Two rows per head at most: l6one + cover<PR>one.
# Guards, each a logged SKIP with its reason (rr/auto-one.log; a reason is logged once per head until it changes):
#   guest_gate.py not FLEET or GUEST (DENY / UNKNOWN); draft; base not main or integration/ExampleOrg-agents; a marker for this head
#   (placed once, never twice); /tmp/lane_six/live-dup-check.sh <h8> shows a LIVE hand launcher with this head, or an l6one<PR> record;
#   over budget (rr/overbudget.sh, rule 4); no step missing (COVERAGE below: only what the head's launched rows lack is placed).
# In plain English: every ready pull request gets its own test row automatically, once per pushed commit, without a person placing it.
# v9 (L6 13 Dec, STAGED; optimiser spec, five items + one cargo shape per row kind). AUTOONE_V9=0 = v8 exactly; rr/AUTO-ONE-OFF stops all.
#   (1) After the v8 guards, ONE read of the signer's COMPLETE reasons for this head (why_read: the signer's own back-test grade,
#       `<PR>:<head40> --json`, run the way its whole_crate_view runs it: private refs/l9wc/, no writer script, no FETCH_HEAD; every
#       why[] line, its GATE-PER-PR notes and its FEATURE-GATE-MISSING rows). v9_plan maps every reason to at most ONE test row
#       (l6one<PR>: the v8 steps + a gated-rows.tsv step per "G: gated row <label> ... (missing)" and per FEATURE-GATE row
#       (featgate-rows.py), + a named-cover line per "T: unit <crate>" no step carries) and ONE gate row (cover<PR>one through
#       rr/queue-X-coversplit.sh, autocover's own one-row form and per-PR lock: every "A: arm bad <g> rc=NOT-RUN", "A: arm CB <g>",
#       "N: NOT-ARM gate <g>", "gate=<tok>" and XO-REQUIRE script). A reason no row can clear is one NOTE line. A read that fails
#       (LOOK fail) = v8 behaviour for this head, logged WHY-UNREAD.
#   (2) No named-cover line for a crate a launch record at this head already tests (a cargo test -p <crate> step), or that a step
#       of this row already tests: per crate, not per head.
#   (3) Each row is put through the real strip first (rr/headgate.sh l6_strip_at_cut, log /dev/null): a row the strip would empty
#       is not placed (SKIP ... STRIP-EMPTY-PREDICTED), so no slot is picked for "STRIPPED-AT-CUT EMPTY".
#   (4) A gate the signer requires per PR at this head (GATE-PER-PR kept, or still named by an A/N/gate=/XO-REQUIRE reason) is
#       never stripped from auto-one's rows: its moved-to-cut rule lines are left out of a per-head copy of the list
#       (launch/.autoone-sac-<PR>-<h8>.txt), passed as L6_SAC_LIST (the strip's own list override) to both rows.
#   (5) READY: a PR that was a draft at the previous sweep (launch/.autoone-drafts.prev) goes first in this sweep, ahead of the
#       cap; with no arm result yet ("A: no arm result"), its kept gates go into the gate row then, not after the arm.
#   Shapes (optimiser 13 Dec): the row's named steps "( @TL@ cargo test --locked --no-fail-fast -p <pkg> [--features F] --test ..
#       -- --test-threads=1 )" of one package and one feature set become ONE cargo call (AUTOONE_MERGE_SHAPES=1 = on; DEFAULT OFF, observer 13 Dec Q6). Never merged:
#       different packages or features (that changes what the tests compile with), --lib/filter steps, gated-label steps.
# RELOOK (L6 13 Dec, STAGED; optimiser spec, PR-hour). AUTOONE_RELOOK=0 = the marker returns early as before. A head WITH a marker is
#   looked at again when its last look (launch/.autoone-relook-<PR>-<h8>, an epoch; no stamp yet = this look starts the clock) is at
#   least AUTOONE_RELOOK_S (600) s old, no row at the head is waiting here (a queue-X-*.sh process naming the head) or running/queued
#   (the signer's "R: still running/queued" reason), no hand launcher waits (live-dup-check, as before), the budget allows, and v9_plan
#   still finds a step or gate no record at the head carries. It places under a new stem (l6one<PR>r..z, cover<PR>r..zone: a
#   same-slot tag would overwrite the old record) and logs RELOOK before PLACED; otherwise SKIP RELOOK-BUSY / RELOOK-NOTHING.
# RELOOK v2 (L6 13 Dec, STAGED; both decided by L6):
#   (a) RAN = CARRIED. A gate whose record ENDED at this head with the gate's step run (any numeric rc, red included) is carried:
#       no automatic rerun of a red at an unchanged head (the owner pushes a fix, or a hand row is placed). Only a NOT-RUN record
#       (state.db state notrun, or the gate's step absent from its steps) leaves the gate uncarried. Queued/running: carried, as before.
#   (b) RELOOK-CAP (Captain: one build per PR head, at most 2 rows per head). Before a re-look places, the head's launch records
#       (sha == head) that are not notrun in state.db are counted (a record state.db lacks counts as a row); if the placement would
#       take the head above AUTOONE_HEAD_CAP (2), nothing is placed and one line "RELOOK-CAP #<PR> <h8>: <n> rows at this head
#       (cap 2); missing: <items>" is logged (once per reason): a hand row decides. The first look is unchanged. REMOVED in v3 (b).
# RELOOK v3 (L6 13 Dec, STAGED; decided by L6 with the optimiser). AUTOONE_RELOOK=0 is still the kill switch (= live on every check).
#   (a) EXACT TOKEN. A gate is carried only when the EXACT token the signer names (full string, +args included) is in a record at
#       this head, and the record is queued/running or ENDED with that token's own step run (any rc: a red stays carried, no automatic
#       rerun at an unchanged head). The step label must be the token's own: T:<name> (gaterow: basename, .sh dropped), or
#       T:<name>+self-test when the signer asks for a self-test row (its "needs a green self-test row" reason; gaterow labels it so only
#       with L6_GATEROW_CMDLINE=1, queue-X-gaterow.sh:341, so a queued record must carry that flag in its env). scripts/x.sh+--self-test
#       is not scripts/x.sh; T:offload+self-test is not T:offload; a plain T:<label> step in a rows-run row is no gate token. NOT-RUN
#       records carry nothing.
#   (b) RELOOK-CAP removed. A re-look instead stops on: RELOOK-MANY (the head already has AUTOONE_RELOOK_MANY (10) re-look rows:
#       launch records l6one<PR>[r-z]-<h8>-* / cover<PR>[r-z]one-<h8>-* with sha == head) and RELOOK-BUDGET (the head has
#       AUTOONE_HEAD_BUDGET (40) launch records rr/launch/*-<h8>-*.json with sha == head, NOT-RUN ones counted: they were launches).
#       Both are read before the signer is asked; each logs one line (once per reason) and places nothing. rr/overbudget.sh
#       (l6_overbudget, rule 4: state.db rows at the PR's current head, notrun left out, refused above 40) still runs for every look.
#   (c) ONE row per re-look. The stamp (launch/.autoone-relook-<PR>-<h8>) allows one re-look per AUTOONE_RELOOK_S (600) s and a re-look
#       places at most ONE row holding every missing piece of its kind. A test step and a gate cannot share a row (gaterow takes only
#       scripts/ tokens, queue-X-gaterow.sh:7), so with both missing the test row goes now and the gates wait for the next look (NOTE).
#       Test rows and gate rows take their stem letters r..z separately (l6one<PR>r.., cover<PR>r..one). Every re-look placement logs
#       "RELOOK #<PR> <h8> <token(s)> :: <signer reason(s)>".
#   AUTOONE_DRY_RELOOK=1 (with AUTO_ONE_DRY=1): a marker head is planned as a re-look (age printed, stamp not read as a gate, nothing written).
set -u; RR=${AUTOONE_RR:-/var/tmp/example-lane/rr}; G=${AUTOONE_GIT:-/home/reviewer/src/sample_project6}; LOG=${AUTOONE_LOG:-$RR/auto-one.log}
ROWS=${AUTOONE_ROWS:-/tmp/lane_six/queue-X-l1-rows-run.sh}; DUPCHK=${AUTOONE_DUPCHK:-/tmp/lane_six/live-dup-check.sh}; RS=${AUTOONE_ROWSETS:-/var/tmp/lane-nine/rowsets-1937}
SIGNER=${AUTOONE_SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; DRY=${AUTO_ONE_DRY:-0}; now=$(date -u +%FT%TZ)
lg() { echo "$now $*" >> "$LOG"; [ "$DRY" = 1 ] && echo "$*"; return 0; }
# RELOOK v3.2 (L6 13 Dec, XO 16:2xZ fix-forward + observer review): (1) RELOOK-CAP restored per the Captain's 12 Dec 07:22Z order
#   "one build per PR head": a re-look places only while the head has fewer than AUTOONE_HEAD_CAP (2) rows that RAN, re-looks included
#   (headrows: launch records at the head whose state.db state is not notrun; a record state.db lacks counts, so an unreadable read
#   never places a third). RELOOK-BUDGET 40 / RELOOK-MANY 10 stay as outer stops. (2) RELOOK-STUCK: when the newest re-look row at the
#   head ended NOT-RUN and this look would place the SAME token(s) as the previous RELOOK line, the head is not looked at again
#   (marker launch/.autoone-stuck-<PR>-<h8>) and one line "RELOOK-STUCK #<PR> <h8> <token(s)> :: <reason>" is logged for the owner.
#   In plain English: a head gets at most two real builds, and a re-look that keeps not running stops after one repeat.
# FIRST-LOOK CAP v3.3 (L6 13 Dec, XO 17:1xZ): see the block before "lab=" in one(): a first look counts ran rows too; at the cap the
#   uncovered steps are logged as CAP-HIT, never placed and never silent.
skip() { local raw=; [ "$1" = -r ] && { raw=1; shift; }   # -r (RELOOK v2 (b)): the line is logged as given, no "SKIP #<PR> <h8> " prefix
  local p=$1 h8=$2 m; shift 2; m="$RR/launch/.autoone-skip-$p-$h8"
  if [ "$DRY" = 1 ] || [ "$(cat "$m" 2>/dev/null)" != "$*" ]; then if [ -n "$raw" ]; then lg "$*"; else lg "SKIP #$p $h8 $*"; fi; [ "$DRY" = 1 ] || echo "$*" > "$m"; fi; return 1; }
[ -e "${AUTOONE_OFF:-$RR/AUTO-ONE-OFF}" ] && { lg "AUTO-ONE-OFF: nothing placed (rr/AUTO-ONE-OFF exists)"; exit 0; }
# L6 12 Dec (coordinator 08:5xZ, AUTO-ONE v6): T:frontend-unit is read at run time from /tmp/lane_six/s-feu.txt (AUTOONE_FEU_FILE), the one
# source of truth: L6's form prints the failing test names ([E] lines + 25 lines after each) and exits with flutter's rc, where a bare
# "| tail -n 60" hid them. A missing file, or one with no T:frontend-unit| line, falls back to the old literal below. Label kept (coverage).
FEU=$(grep -a -m1 '^T:frontend-unit|' "${AUTOONE_FEU_FILE:-/tmp/lane_six/s-feu.txt}" 2>/dev/null) || \
FEU="T:frontend-unit|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; cd ../frontend && flutter pub get > /dev/null || exit 9; flutter test --concurrency=4 test/lint/ 2>&1 | tail -n 60'"
# L6 15 Dec (XO MAIN RED MAJOR, observer repeat-preventer): chat analyze now runs as the tip check flutter-analyze-chat does
# (tipcheck/run.sh:68: cd chat && flutter analyze --no-pub, infos FATAL, whole package); was --no-fatal-infos lib test (#86576 info slipped).
# S13.19 (L6 14 Dec): the paths that trigger T:agent-eval-py (step (f)); the step itself is rr/aev-step.txt (@H8@ = head8).
TOOLDEF_RE='^(backend/crates/sampleci-agent/src/(chat_tools|contract)\.rs|backend/crates/sampleci-mcp/src/contract\.rs|chat/lib/features/mcp/dispatch/mcp_tool_mapping\.dart|chat/lib/features/mcp/contract/[^/]+\.dart)$'
TOOLDEF_STEP='T:reader-chat-contract-tests|bash -o pipefail -c '"'"'export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; o=$(mktemp); flutter test --concurrency=4 test/mcp/mcp_contract_test.dart test/chat/s13_10_every_tool_titled_test.dart test/agents/s13_10_card_edit_test.dart > $o 2>&1; r=$?; grep -E "\[E\]|Expected:|Actual:|Which:" $o | head -n 30; tail -n 8 $o; git checkout -q -- pubspec.lock 2>/dev/null; rm -f $o; exit $r'"'"''
LICEDGE_RE='^backend/crates/(sample_project-auth/src/license\.rs|sample_project-api/src/(licence_features|routes/license|routes/features|tasks/license_reconcile)\.rs|sample_project-db/src/models/settings\.rs)$'
I18NEDGE_RE='^((chat|frontend)/assets/i18n/[^/]+\.json|scripts/i18n-seed-validate\.py)$'
ROUNDSHAPE_RE='^(chat/lib/features/llm/(sampleci_system_prompt|governed_round_shape)\.dart|chat/lib/config/governed_chat_budget\.dart|chat/lib/features/agent/providers/(tool_registry|render_tool_contributor|tool_contributor_composition)\.dart|chat/lib/features/mcp/providers/mcp_tool_contributor\.dart|chat/lib/features/mcp/contract/[^/]+\.dart|chat/lib/features/mcp/dispatch/(mcp_tool_mapping|mcp_name_arg_schemas)\.dart|backend/crates/sampleci-agent/src/(small_round|plain_round|chat_tools|contract)\.rs|backend/crates/sampleci-mcp/src/contract\.rs)$'
ROUNDSHAPE_STEP='T:reader-round-shape-tests|bash -o pipefail -c '"'"'export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; o=$(mktemp); flutter test --concurrency=4 test/routing_eval/c2_write_offer_test.dart test/routing_eval/routing_cases_offered_test.dart test/routing_eval/routing_eval_tool_text_test.dart test/llm/governed_round_shape_test.dart test/llm/s26_2_plain_actions_round_test.dart test/llm/s26_2_confirm_follow_up_round_test.dart test/llm/s26_2_full_round_route_hints_test.dart test/llm/governed_chat_budget_test.dart test/llm/sampleci_system_prompt_test.dart > $o 2>&1; r=$?; grep -E "\[E\]|Expected:|Actual:|Which:" $o | head -n 30; tail -n 8 $o; git checkout -q -- pubspec.lock 2>/dev/null; rm -f $o; exit $r'"'"''
# (q) the chat tests that walk chat/lib (L16's list, 25 Dec 2026, row 9): a test file added to test/lint or named *_lint_test is picked up by itself
CHATWALK_RE='^chat/test/(lint/[^/]+|(.+/)?[^/]+_lint|transport/no_bare_dio_to_sampleci_origin|agent/trust/markdown_surface_completeness|chat/turn_outcome|chat/governed_card_requires_server_envelope|agents/s13_20_approvals_control|chat/chat_in_browser_by_default|work/pr_2026_12_24_no_hand_over_while_a_card_waits)_test\.dart$'
AEV_RE='^(backend/crates/sampleci-agent/src/(engine|runner|instructions|effort|contract)\.rs|backend/crates/sampleci-agent/src/bin/|backend/crates/sample_project-inference/src/adapters/common\.rs|backend/crates/sampleci-mcp/skills/|tools/agent-eval/)'
AEV_FILE=${AUTOONE_AEV_FILE:-$RR/aev-step.txt}
CHA="T:analyze|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null && flutter analyze --no-pub 2>&1 | tail -n 60'"
# (b) the signer's own literal, read from its source (no copy to drift)
# v10 (L6 12 Dec, optimiser via coordinator): T:flutter-analyze is /tmp/lane_six/s-ci-rffa.txt line 2 (AUTOONE_RFFA_FILE), and it must equal
# "T:flutter-analyze|" + the signer's CI_SUB_STEPS literal; any difference or a missing file prints nothing (the head then SKIPs).
fa_literal() { python3 -I - "$SIGNER" "${AUTOONE_RFFA_FILE:-/tmp/lane_six/s-ci-rffa.txt}" <<'PY' 2>/dev/null
import ast, sys
sig = None
for n in ast.walk(ast.parse(open(sys.argv[1]).read())):
    if isinstance(n, ast.Assign) and any(getattr(t, 'id', None) == 'CI_SUB_STEPS' for t in n.targets):
        sig = 'T:flutter-analyze|' + ast.literal_eval(n.value)['T:flutter-analyze']; break
L = open(sys.argv[2]).read().split('\n')
if len(L) > 1 and sig and L[1] == sig:
    print(L[1])
PY
}
# v10: which CI contexts the change needs, by the poster's own path filters (ci-status-post.py:23-24, = main ci.yml :163 Rust and
# :176 Dart). Read at run time from the poster's source (ast, never executed); the copy below is the fallback, byte-exact, and
# test-autoone-v4.sh fails if it drifts from the poster. stdin: the changed paths; prints "rust=0|1 dart=0|1 src=poster|copy".
ci_need() { python3 -I -c '
import ast, re, sys
R = {"RUST_RE": r"""(\.rs$|(^|/)Cargo\.(toml|lock)$|^rust-toolchain|^backend/|^\.github/workflows/ci\.yml$|^scripts/check-test-lane-coverage\.py$)""",
     "DART_RE": r"""(\.dart$|(^|/)pubspec\.(yaml|lock)$|^frontend/|^packages/|(^|/)analysis_options\.ya?ml$|^\.github/workflows/ci\.yml$)"""}
src = "copy"
try:
    got = {}
    for n in ast.walk(ast.parse(open(sys.argv[1]).read())):
        if (isinstance(n, ast.Assign) and len(n.targets) == 1 and getattr(n.targets[0], "id", None) in R and isinstance(n.value, ast.Call)
                and n.value.args and isinstance(n.value.args[0], ast.Constant) and isinstance(n.value.args[0].value, str)):
            got[n.targets[0].id] = n.value.args[0].value
    if set(got) == set(R):
        R, src = got, "poster"
except Exception:
    pass
fl = [l for l in sys.stdin.read().split("\n") if l]
rust = any(re.search(R["RUST_RE"], f) for f in fl); dart = any(re.search(R["DART_RE"], f) for f in fl)
print("rust=%d dart=%d src=%s" % (rust, dart, src))' "${AUTOONE_POSTER:-/home/reviewer/src/build-train/train/bin/ci-status-post.py}"; }
steps() {  # steps <PR> <head40> <base-ref>: the l6one steps, one per line (empty = none)
  local p=$1 H=$2 b=$3 mb fl nf nc
  mb=$(git -C "$G" merge-base "$b" "$H" 2>/dev/null) || return 2
  fl=$(git -C "$G" diff --name-only "$mb" "$H" 2>/dev/null) || return 2
  hv() { [[ " ${AUTOONE_HAVE:-} " == *" $1 "* ]]; }
  cn=$(ci_need <<< "$fl")   # v10: the poster's RUST_RE / DART_RE decide (v5-v9 used .rs only and frontend/*.dart|pubspec only)
  [[ " $cn " == *" rust=1 "* ]] && ! hv rustfmt && echo "T:rustfmt|cargo fmt --all -- --check"
  if [[ " $cn " == *" dart=1 "* ]] && ! hv flutter-analyze; then x=$(fa_literal); [ -n "$x" ] && echo "$x" || echo "AUTOONE-ERROR T:flutter-analyze: /tmp/lane_six/s-ci-rffa.txt line 2 missing or not the signer's CI_SUB_STEPS literal"; fi
  [[ " $cn " == *" rust="* ]] || echo "AUTOONE-ERROR could not classify the changed paths (ci_need gave: ${cn:-nothing})"
  nc=; hv named || nc=$(NAMED_COVER_LOG=${NAMED_COVER_LOG:-/dev/null} timeout 300 python3 -I "$RR/named-cover.py" "$p" "$H" "$b" 2>/dev/null)
  nf="$RS/$p-${H:0:4}.named"
  if hv named; then :
  elif [ -s "$nf" ]; then grep -E '^T:' "$nf" | { if [ -e "${CLIPPY_AT_CUT_FILE:-$RR/CLIPPY-AT-CUT}" ]; then grep -v '^T:clippy-'; else cat; fi; } | grep -vE '^T:(frontend|chat)-named-tests\|'
  else grep -E '^T:' <<< "$nc" | grep -vE '^T:(frontend|chat)-named-tests\|'; fi | sed -E '/(^|[[:space:](])-p[[:space:]]+sample_storage-api([[:space:])]|$)/ s/@TL@ cargo /@TL@ --aof-redis cargo /' | sed -E '/--features[= ][^ ]*embedded-frontend/{/frontend\/build\/web/!s#^(T:[^|]*)[|][(] #\1|( mkdir -p ../frontend/build/web \&\& cp -rn ../frontend/web/. ../frontend/build/web/; #}'   # L6 20 Dec (XO; observer YES pending): a named step built with --features ...embedded-frontend gets the frontend/build/web stub first (derive(Embed) folder; l6ra-58a5c3e6 E0599 FrontendAssets::get) # L6 20 Dec (observer YES 10:15 AEDT via XO): a sample_storage-api named step runs test-lane --aof-redis (the async-WAL tests need AOF, else COULD NOT LOOK = NO DATA; l6one17700-950102eb)
  if grep -q '^chat/' <<< "$fl"; then hv analyze || echo "$CHA"; grep -E '^T:chat-named-tests\|' <<< "$nc"; fi
  # L6 23 Dec (Captain 21:19 AEDT 'reverse that', XO GO install-first): frontend is a NAMED step (named-cover.py: the change's own
  # frontend test files + tests importing a changed lib file + test/lint/), never the whole suite; no named file -> T:frontend-unit = test/lint/ only.
  if grep -q '^frontend/' <<< "$fl" && ! hv frontend-unit && ! hv frontend-named-tests; then fx=$( { [ -s "$nf" ] && cat "$nf"; echo "$nc"; } | grep -m1 -E '^T:frontend-named-tests\|'); [ -n "$fx" ] && echo "$fx" || echo "$FEU"; fi
  # (f) S13.19 (L6 14 Dec, XO order): the agent eval set runs when the PR edits the engine, the instructions (system prompt),
  # the runner, or a file the eval itself reads (effort.rs, contract.rs, the inference adapters' common.rs, sampleci-mcp skills,
  # tools/agent-eval/). rr/moved-to-cut.txt strips the same step from any row whose PR edits none of them (same globs).
  if grep -qE "$AEV_RE" <<< "$fl" && ! hv agent-eval-py; then
    if [ -s "$AEV_FILE" ]; then sed "s/@H8@/${H:0:8}/" "$AEV_FILE" | grep -m1 '^T:agent-eval-py|'; else echo "AUTOONE-ERROR T:agent-eval-py: $AEV_FILE missing"; fi; fi
  # (g) signer .78 READERS-OWN-T (L9 15 Dec 01:32Z, XO ruling (ii); observer 12:41 AEDT), widened to the LIGHT reader set
  # (L9, observer YES 17:12 AEDT 22 Dec 2026 via XO): a changed path that a reader binary reads needs that binary run green at
  # the head. rr/readers-place.py derives the steps from the repository's own scripts/check-tests-lane-readers.tsv at the
  # head AND the merge base (as the signer reads it, the same glob rule) and the ONE light list /var/tmp/lane-nine/readers-light.tsv
  # (heavy crates and excluded binaries; the signer reads the same file): every light (crate, binary) row a changed path
  # matches gets one step, with the --features its test file's #![cfg] names. A binary that does not exist or whose cfg is
  # not a feature form gets a READER-ERROR step (exit 1). A launch record at this head with the same reader-<binary> label
  # covers it (AUTOONE_HAVE). AUTOONE_READERS=0 = off.
  if [ "${AUTOONE_READERS:-1}" != 0 ]; then local flr
    flr=$(git -C "$G" diff --no-renames --name-only "$mb" "$H" 2>/dev/null) || echo "AUTOONE-ERROR T:reader: changed-file list unreadable (git diff --no-renames ${mb:0:8} ${H:0:8})"
    G="$G" H="$H" MB="$mb" FLR="$flr" HAVE="${AUTOONE_HAVE:-}" python3 -I "${AUTOONE_READERS_PLACE:-/var/tmp/example-lane/rr/readers-place.py}" </dev/null \
      || echo "AUTOONE-ERROR T:reader: readers-place.py failed (rc=$?)"
  fi
  # (h) READER EDGE: runner tool definitions -> the chat app's contract tests (L6 16 Dec, XO/observer queue line after #86910
  # merged without them and main went red at c9f10468). A change to sampleci-agent's chat_tools.rs or contract.rs, sampleci-mcp's
  # contract.rs, or the chat's MCP tool mapping owes chat/test/mcp/mcp_contract_test.dart, s13_10_every_tool_titled_test.dart
  # and s13_10_card_edit_test.dart, one named flutter step. Cause read 16 Dec: #86910 (8557b97c) bumped kMcpContractVersion in
  # chat/lib/features/mcp/contract/mcp_contract.dart and added tools to mcp_phase2_tools.g.dart, which the tests read: so that dir is in the pattern. Changed parts only: nothing else gains the step. AUTOONE_TOOLDEF=0 = off.
  if [ "${AUTOONE_TOOLDEF:-1}" != 0 ] && grep -qE "$TOOLDEF_RE" <<< "$fl" && ! hv reader-chat-contract-tests; then
    echo "$TOOLDEF_STEP"; fi
  # (i) LICENCE/DEFAULTS EDGE (L6 16 Dec, XO after r43 crrelf): a change to the licence, the feature defaults or a migration that
  # writes system_settings owes api_tli_0's archiving_harness_selfproof (it pins what the full-licence seam leaves stored).
  # #86893 (features on by default) merged with it red; no scheduled pass ran api-full after it, so the cut found it.
  # The fold binary is read at the head (fold-translate.sh map). AUTOONE_LICEDGE=0 = off.
  if [ "${AUTOONE_LICEDGE:-1}" != 0 ] && ! hv edge-archiving-harness-selfproof; then local le=
    grep -qE "$LICEDGE_RE" <<< "$fl" && le=1
    [ -z "$le" ] && for mf in $(grep -E '^backend/migrations/[^/]+\.sql$' <<< "$fl"); do
      git -C "$G" diff "$mb" "$H" -- "$mf" 2>/dev/null | grep -E '^\+' | grep -qiE 'system_settings|features' && { le=1; break; }; done
    if [ -n "$le" ]; then local fb
      fb=$(bash "$RR/fold-translate.sh" map "$H" archiving_harness_selfproof 2>/dev/null | awk '/^FOLD-MAP /{print $3; exit}')
      if [ -n "$fb" ]; then echo "T:edge-archiving-harness-selfproof|( @TL@ cargo test --locked --no-fail-fast -p sample_project-api --features test-license-injection --test $fb -- archiving_harness_selfproof:: --test-threads=1 )"
      else echo "AUTOONE-ERROR T:edge-archiving-harness-selfproof: fold-translate.sh map gave no binary at ${H:0:8}"; fi; fi; fi
  # (j) TRANSLATION EDGE (L6 16 Dec, observer 08:55 AEDT, install-first): a change to chat's or the frontend's translation files
  # (<dir>/assets/i18n/*.json) or to scripts/i18n-seed-validate.py owes that dir's per-language checks, the same command the tip
  # check runs (build-train lane-nine/tipcheck/run2.sh: i18n-<dir>-<lang>, every non-en json at the head). An unescaped apostrophe in
  # it.json reached main five times (#86459, #86508, #86509, #86799, #86957), each caught later by hand. About 10 s a language.
  # AUTOONE_I18NEDGE=0 = off.
  if [ "${AUTOONE_I18NEDGE:-1}" != 0 ] && grep -qE "$I18NEDGE_RE" <<< "$fl"; then local d f lg
    for d in chat frontend; do
      grep -qE "^($d/assets/i18n/[^/]+\.json|scripts/i18n-seed-validate\.py)$" <<< "$fl" || continue
      for f in $(git -C "$G" ls-tree --name-only "$H" "$d/assets/i18n/" 2>/dev/null | grep -E '\.json$'); do
        lg=$(basename "$f" .json); [ "$lg" = en ] && continue; hv "i18n-$d-$lg" && continue
        echo "T:i18n-$d-$lg|( cd .. && python3 scripts/i18n-seed-validate.py --en $d/assets/i18n/en.json --target $f --lang $lg )"
      done; done; fi
  # (k) ROUND-SHAPE EDGE (L6 23 Dec, observer's order via XO, install-first): a change to the system prompt, the tool text or
  # schemas, or the round-shaping code (chat governed_round_shape/budget/tool registry and contributors, sampleci-agent small_round/
  # plain_round/chat_tools/contract, sampleci-mcp contract) owes the round-shape and routing_eval offer tests, one named flutter step.
  # Cause: main went red twice on round shape (s26_2_plain_actions_round from #88626; c2_write_offer W2 from #88885) with no row
  # testing it. Changed parts only. AUTOONE_ROUNDSHAPE=0 = off.
  if [ "${AUTOONE_ROUNDSHAPE:-1}" != 0 ] && grep -qE "$ROUNDSHAPE_RE" <<< "$fl" && ! hv reader-round-shape-tests; then
    echo "$ROUNDSHAPE_STEP"; fi
  # (l) SERVER-MIRROR EDGE (L6 23 Dec, observer's question via XO, installed like (k)): a change to a backend .rs file owes every chat
  # or frontend test that names that file by its repo path at the head (e.g. pr_2026_12_23_s28_9_outside_link_rule_test.dart reads
  # ../backend/crates/sample_project-api/src/routes/sensitivity_labels.rs and pins kExternalShareDeniedSentence to it word for word). Cause: a
  # server sentence changed (#89040) with no row running the chat test that mirrors it, and main went red. One named flutter step per
  # package (T:reader-server-mirror-chat / -frontend). Changed .rs paths only. AUTOONE_SRVMIRROR=0 = off.
  if [ "${AUTOONE_SRVMIRROR:-1}" != 0 ]; then local smd smf smt
    for smd in chat frontend; do hv "reader-server-mirror-$smd" && continue
      smt=$(for smf in $(grep -E '^backend/.+\.rs$' <<< "$fl"); do git -C "$G" grep -lF "$smf" "$H" -- "$smd/test" 2>/dev/null; done | sed "s|^$H:$smd/||" | grep -E '_test\.dart$' | sort -u | head -n 40 | tr '\n' ' ')
      [ -n "$smt" ] || continue
      echo "T:reader-server-mirror-$smd|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../$smd && flutter pub get --enforce-lockfile > /dev/null || exit 9; o=\$(mktemp); flutter test --concurrency=4 ${smt% } > \$o 2>&1; r=\$?; grep -E \"\\[E\\]|Expected:|Actual:|Which:\" \$o | head -n 30; tail -n 8 \$o; git checkout -q -- pubspec.lock 2>/dev/null; rm -f \$o; exit \$r'"
    done; fi
  # (m) EN-CATALOGUE EDGE (L6 23 Dec, observer's direction via XO, install-first): a change to chat's or the frontend's English
  # catalogue (chat|frontend/assets/i18n/en.json) owes frontend/test/lint/sentence_case_ratchet_test.dart (it reads BOTH catalogues),
  # one named flutter step. Cause: #88741's two "I'll" strings reached main with no row running the ratchet. Not on a draft fill
  # (drafts refuse a ratchet step). AUTOONE_ENRATCHET=0 = off.
  if [ "${AUTOONE_ENRATCHET:-1}" != 0 ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && grep -qE '^(chat|frontend)/assets/i18n/en\.json$' <<< "$fl" && ! hv reader-sentence-case-ratchet; then
    echo "T:reader-sentence-case-ratchet|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../frontend && flutter pub get --enforce-lockfile > /dev/null || exit 9; o=\$(mktemp); S237_PRINT=1 flutter test test/lint/sentence_case_ratchet_test.dart > \$o 2>&1; r=\$?; grep -E \"S237|\\[E\\]|Expected:|Actual:\" \$o | head -n 30; tail -n 4 \$o; git checkout -q -- pubspec.lock 2>/dev/null; rm -f \$o; exit \$r'"; fi
  # (n) CHAT-READS EDGE (L6 23 Dec, XO/observer coverage gap, STAGED for L9's read): a change to the runner's direct save path
  # (sampleci-mcp's whose.rs, api_tool.rs or forwarded.rs, sampleci-agent's engine.rs or runner.rs: #88795's 7.2 runner half) owes api_23's
  # pr_2026_12_16_chat_reads_level_sweep_tests, the whole file, one nextest step. Cause: #88795 changed what a runner copy of a
  # level-3 file does (it saves and raises the chat) and no row ran that file: sample_project-api is HEAVY in readers-light.tsv, so its
  # reader rows run only at the cut and in the daily full run, and the tip check runs no sample_project-api binary. The binary is
  # read at the head (fold-translate.sh map). Not on a draft fill (drafts refuse nx steps). AUTOONE_CHATREADS=0 = off.
  # L6 24 Dec (observer's list via XO): also sampleci-mcp tools.rs and sampleci-agent compose.rs, chat_tools.rs. That file holds the runner's tool
  # ceiling test; #88769 added my_work, an administrator's chat had 45 tools against 44, and no row ran it.
  if [ "${AUTOONE_CHATREADS:-1}" != 0 ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && grep -qE '^backend/crates/(sampleci-mcp/src/(whose|api_tool|forwarded)|sampleci-agent/src/(engine|runner|compose|chat_tools)|sampleci-mcp/src/tools)\.rs$' <<< "$fl" && ! hv edge-chat-reads-level-sweep; then local cb
    cb=$(bash "$RR/fold-translate.sh" map "$H" pr_2026_12_16_chat_reads_level_sweep_tests 2>/dev/null | awk '/^FOLD-MAP /{print $3; exit}')
    if [ -n "$cb" ]; then echo "T:edge-chat-reads-level-sweep|( D=\$HOME/review_lane/raw/named; mkdir -p \$D; R=\$(mktemp -p \$D ${H:0:8}-api-XXXXXX.out) || exit 2; ( ../scripts/nextest-lanes.sh --slots 4 --fresh test -- --locked --no-fail-fast -p sample_project-api --features s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness --test $cb -E 'binary(=$cb) & test(/^pr_2026_12_16_chat_reads_level_sweep_tests::/)' ) > \$R 2>&1; l6r=\$?; echo RAW=\$R; grep -aE '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' \$R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -aE '^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error' \$R | tail -n 8; (exit \$l6r) )"
    else echo "AUTOONE-ERROR T:edge-chat-reads-level-sweep: fold-translate.sh map gave no binary at ${H:0:8}"; fi; fi
  # (o) MCP-ERROR-CODE EDGE (L6 23 Dec, observer's order via XO): a change to sampleci-mcp's refusal or error codes (contract.rs,
  # tool_support.rs, refused.rs) owes chat/test/mcp/mcp_error_code_emission_test.dart, one named flutter step. Cause: #88800 emitted
  # CHAT_LEVEL_UNLABELLED from tool_support.rs without declaring it in contract.rs and merged red (main red 23 Dec, cure #89193).
  # Not on a draft fill. AUTOONE_MCPCODES=0 = off.
  if [ "${AUTOONE_MCPCODES:-1}" != 0 ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && grep -qE '^backend/crates/sampleci-mcp/src/(contract|tool_support|refused)\.rs$' <<< "$fl" && ! hv edge-mcp-error-code-emission; then
    echo "T:edge-mcp-error-code-emission|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; o=\$(mktemp); flutter test test/mcp/mcp_error_code_emission_test.dart > \$o 2>&1; r=\$?; grep -E \"Violation|not declared|Expected:|Actual:|\\[E\\]\" \$o | head -n 30; tail -n 4 \$o; git checkout -q -- pubspec.lock 2>/dev/null; rm -f \$o; exit \$r'"; fi
  # (p) PARKED-LIBRARY AUDIT EDGE (L6 23 Dec, XO/observer order): a change to a backend Rust source file (not under tests/) that holds
  # a library query (FROM or JOIN libraries, at the head) owes api_05's pr_1703_followup_parked_library_query_audit, one nextest step.
  # Cause: #88837 added two library label reads in chat_plan.rs without `parked_at IS NULL` and merged red (main red 23 Dec, cure
  # #89195). The binary is read at the head (fold-translate.sh map). Not on a draft fill. AUTOONE_PARKEDAUDIT=0 = off.
  if [ "${AUTOONE_PARKEDAUDIT:-1}" != 0 ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && ! hv edge-parked-library-query-audit; then local plf pb
    plf=$(grep -E '^backend/crates/[^/]+/src/.+\.rs$' <<< "$fl" | head -n 200)
    if [ -n "$plf" ] && git -C "$G" grep -qE '(FROM|JOIN)[[:space:]]+libraries\b' "$H" -- $plf 2>/dev/null; then
      pb=$(bash "$RR/fold-translate.sh" map "$H" pr_1703_followup_parked_library_query_audit 2>/dev/null | awk '/^FOLD-MAP /{print $3; exit}')
      if [ -n "$pb" ]; then echo "T:edge-parked-library-query-audit|( D=\$HOME/review_lane/raw/named; mkdir -p \$D; R=\$(mktemp -p \$D ${H:0:8}-api-XXXXXX.out) || exit 2; ( ../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked --no-fail-fast -p sample_project-api --features s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness --test $pb -E 'binary(=$pb) & test(/^pr_1703_followup_parked_library_query_audit::/)' ) > \$R 2>&1; l6r=\$?; echo RAW=\$R; grep -aE '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' \$R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -aE -A4 'panicked at|audit failed' \$R | cut -c1-260 | head -n 20; grep -aE '^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error' \$R | tail -n 8; (exit \$l6r) )"
      else echo "AUTOONE-ERROR T:edge-parked-library-query-audit: fold-translate.sh map gave no binary at ${H:0:8}"; fi; fi; fi
  # (q) CHAT WIDE EDGE (optimiser 25 Dec 2026, the XO's order from L16's list of tests nobody runs): chat tests that count or read a
  # whole folder run when the folder they read changes, not only when their own file does. One named flutter step, only the lists owed:
  #   sampleci-mcp/src/**          -> test/mcp/pr_2026_12_21_manual_page_decode_test.dart, test/mcp/mcp_error_code_emission_test.dart
  #   chat/assets/i18n/*.json  -> every chat test that names assets/i18n (41 on 25 Dec; read at the head)
  #   chat/lib/**              -> test/lint/*_test.dart, every *_lint_test.dart, and the tests named in CHATWALK_RE (they walk lib/)
  # A file the chat named step already holds is left out. Measured on worker_b, main c6602ee0: all 63 files 49 s, the first two alone 6 s.
  # Causes: #89512, #89283, and #89494 (red on main since 00:50 AEDT 25 Dec, seen by nobody). Not on a draft fill. AUTOONE_CHATWIDE=0 = off.
  if [ "${AUTOONE_CHATWIDE:-1}" != 0 ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && ! hv edge-chat-wide-tests \
     && grep -qE '^(backend/crates/sampleci-mcp/src/|chat/assets/i18n/[^/]+\.json$|chat/lib/)' <<< "$fl"; then local cwt cwa cwn
    cwt=$(git -C "$G" ls-tree -r --name-only "$H" chat/test 2>/dev/null | grep -E '^chat/test/[A-Za-z0-9_./-]+_test\.dart$')
    cwa=$( { grep -q '^backend/crates/sampleci-mcp/src/' <<< "$fl" && grep -E '^chat/test/mcp/(pr_2026_12_21_manual_page_decode|mcp_error_code_emission)_test\.dart$' <<< "$cwt"
             grep -qE '^chat/assets/i18n/[^/]+\.json$' <<< "$fl" && git -C "$G" grep -lF 'assets/i18n' "$H" -- chat/test 2>/dev/null | sed "s|^$H:||" | grep -Fxf <(echo "$cwt")
             grep -q '^chat/lib/' <<< "$fl" && grep -E "$CHATWALK_RE" <<< "$cwt"; } | sort -u | sed 's|^chat/||')
    cwn=$(grep -m1 -E '^T:chat-named-tests\|' <<< "$nc" | grep -oE 'test/[A-Za-z0-9_./-]+_test\.dart')
    [ -n "$cwn" ] && cwa=$(grep -vFxf <(echo "$cwn") <<< "$cwa")
    cwa=$(tr '\n' ' ' <<< "$cwa"); cwa=${cwa%"${cwa##*[! ]}"}
    [ -n "$cwa" ] && echo "T:edge-chat-wide-tests|bash -o pipefail -c 'export PATH=\$HOME/opt/node-v24.22.3/bin:\$HOME/flutter/bin:\$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../chat && flutter pub get --enforce-lockfile > /dev/null || exit 9; o=\$(mktemp); flutter test --concurrency=4 $cwa > \$o 2>&1; r=\$?; grep -a -A12 \"\\[E\\]\$\" \$o | head -n 80; tail -n 2 \$o; git checkout -q -- pubspec.lock 2>/dev/null; rm -f \$o; exit \$r'"; fi
  # (r) BACKEND SCANNER EDGE (same order): a change to any backend/crates/*/src/**.rs owes the test programs that read the source of
  # EVERY crate. The list is the product's own, scripts/check-tests-lane-scanners.tsv (#89155) at the head, and ONLY its lines marked
  # "always" (7 on 25 Dec): the "if-built" ones need the API's tests, 8 to 11 minutes, and stay out. The XO's limit: nothing but the
  # "always" lines, and never more than 3 minutes. Measured on worker_b, main c6602ee0: 2 min alone (build 60 s, run 60 s). A line whose
  # names are not plain, or whose test file is not at the head, is left out (the product's own --check fails on it). Causes: #88795,
  # #88773, #89280, and on 25 Dec #89306 and #89094, both red on main and seen by nobody. Not on a draft fill. AUTOONE_SCANNERS=0 = off.
  if [ "${AUTOONE_SCANNERS:-1}" != 0 ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && ! hv edge-backend-scanners && grep -qE '^backend/crates/[^/]+/src/.+\.rs$' <<< "$fl"; then local scc scb scw scp= sct=
    while IFS=$'\t' read -r scc scb scw; do
      [ "$scw" = always ] && [[ "$scc" =~ ^[a-z0-9][a-z0-9_-]*$ && "$scb" =~ ^[a-z0-9][a-z0-9_]*$ ]] || continue
      git -C "$G" cat-file -e "$H:backend/crates/$scc/tests/$scb.rs" 2>/dev/null || continue
      [[ " $scp " == *" -p $scc "* ]] || scp+=" -p $scc"; sct+=" --test $scb"
    done < <(git -C "$G" show "$H:scripts/check-tests-lane-scanners.tsv" 2>/dev/null)
    [ -n "$sct" ] && echo "T:edge-backend-scanners|( @TL@ cargo test --locked --no-fail-fast$scp$sct -- --test-threads=4 )"; fi
  return 0; }
# why_round <PR> <head40> <base-branch> (L6 23 Dec, observer's placer idea; rr/PLACE-FROM-ROUND, absent = off): the signer's reasons for
# this head taken from its newest COMPLETE round in its own log (autosign-timer.log) instead of a fresh grade (35-55 s a head), printed in
# why_read's exact shape. Prints NOTHING and returns 1 (the caller grades as today) unless ALL hold: the round names this head (same h8)
# once, REFUSE, base main; every reason is T:/G:/A: (never R:/S:/P:/V:/C: or any other kind) and none of them a red (a red step,
# reader or arm check); if any reason or note reads the base (inherited, base tip, merge-base, target tip), main has not moved since the
# round's start (no AUTOMERGED to main after it, and ls-remote main = the last merge before it); fewer than 8 reasons printed (the log keeps 8); no
# reason cut by the log's 4220-char limit; no FEATURE-GATE-MISSING line; if a G: reason is named, fewer than 4 notes printed (a kept
# gate note could be hidden); no row at this head launched, queued, started or ended since the round's start (state.db, launch records),
# and no autoarm.log line for this head since then (an arm placed after the round makes its A: reason stale).
why_round() {
  [ -e "${AUTOONE_PFR_FILE:-$RR/PLACE-FROM-ROUND}" ] || return 1
  [ "$3" = main ] || return 1
  python3 -I - "${AUTOONE_PFR_LOG:-/var/tmp/lane-nine/autosign-timer.log}" "$1" "$2" "${AUTOONE_PFR_LSREMOTE:-ls-remote:$G}" "${AUTOONE_PFR_MERGELOG:-$RR/automerge.log}" \
    "${AUTOONE_STATEDB:-/home/reviewer/train-v3/state.db}" "$RR/launch" "${AUTOONE_PFR_ARMLOG:-$RR/autoarm/autoarm.log}" 2>/dev/null </dev/null 7>&- 8>&- <<'PY'
import calendar, glob, json, os, re, sqlite3, sys, time
lf, p, H, lr, mlf, db, ld, alf = sys.argv[1:9]
def no(): sys.exit(1)
def ts(s): return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))
with open(lf, 'rb') as fh:
    fh.seek(0, 2); n = fh.tell(); fh.seek(max(0, n - 6 * 1024 * 1024)); L = fh.read().decode('utf-8', 'replace').split('\n')
done = [i for i, l in enumerate(L) if re.match(r'== round \d+ done in \d+ s$', l)]
if not done: no()
de = done[-1]; N = re.match(r'== round (\d+) done', L[de]).group(1)
rs = [i for i in range(de - 1, -1, -1) if re.match(r'== (\S+) round ' + N + r' ready:', L[i])]
if not rs: no()
r0 = rs[0]; T0 = ts(re.match(r'== (\S+) round', L[r0]).group(1)); B = L[r0 + 1:de]
if any(re.match(r'== ', l) for l in B): no()
hd = [i for i, l in enumerate(B) if l.startswith(f'#{p} ')]
if len(hd) != 1: no()
m = re.match(r'#(\d+) ([0-9a-f]{8}) base=(\S+) (\S+)', B[hd[0]])
if not m or m.group(2) != H[:8] or m.group(3) != 'main' or m.group(4) != 'REFUSE': no()
blk = []
for l in B[hd[0] + 1:]:
    if l.startswith('   '): blk.append(l[3:]); continue
    break
j = hd[0] + 1 + len(blk)   # an indented line after a break in this head's block would be a split block: refuse
for l in B[j:]:
    if l.startswith('#') or re.match(r'(SKIP-SUMMARY|WC-READY) ', l): break
    if l.startswith('   '): no()
main_, cont = [], {}
for l in blk:
    c = re.match(r'\(cont\. reason (\d+)\) (.*)$', l, re.S)
    if c: cont.setdefault(int(c.group(1)), []).append(c.group(2)); continue
    if l.startswith('FEATURE-GATE-MISSING'): no()
    if cont: no()   # a reason line after the cont. lines: not the printer's order
    main_.append(l)
why, ign = [], []
for l in main_:
    if re.match(r'[A-Z]: ', l):
        if ign: no()
        why.append(l)
    else: ign.append(l)
if not why or len(why) >= 8: no()
if any(l[0] not in 'TGA' for l in why): no()
# a red among the T:/G:/A: reasons (a red step, a red reader, a bad arm check) is not a missing row: the whole head is graded as today
RED = re.compile(r'\(red rc=|is red at|\bred\b|rc=[1-9]')
if any(RED.search(l) and not re.match(r'A: arm (bad \S+(?: \S+)* rc=NOT-RUN|CB )', l) for l in why): no()
# a reason or note that reads the base (inherited, base tip, merge-base, target tip) is valid only while main has not moved
BASEDEP = any(re.search(r'inherit|base[- ]tip|merge-base|target tip', l, re.I) for l in main_ + [x for v in cont.values() for x in v])
if any(k < 1 or k > len(why) for k in cont): no()
full = []
for i, w in enumerate(why, 1):
    if i in cont and len(w) != 220: no()
    x = w + ''.join(cont.get(i, []))
    if len(x) >= 4220: no()
    full.append(x)
if any(w.startswith('G: ') for w in why) and len(ign) >= 4: no()
kept = []
for x in ign:
    k = re.match(r'GATE-PER-PR: (\S+) kept: (.*)', x)
    if k:
        if len(x) >= 220: no()
        kept.append(f'KEPT {k.group(1)} ' + ' '.join(k.group(2).split()))
# main unmoved since the round's start: asked only when a reason or note reads the base (ls-remote only then, after the cheap checks)
if BASEDEP:
    if lr.startswith('ls-remote:'):
        import subprocess
        try: lr = subprocess.run(['git', '-C', lr[10:], 'ls-remote', 'origin', 'refs/heads/main'], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout[:40]
        except (OSError, subprocess.SubprocessError): no()
    if not re.fullmatch(r'[0-9a-f]{40}', lr): no()
    last, after = None, False
    try:
        for l in open(mlf, errors='replace'):
            a = re.match(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) AUTOMERGED #\d+ \S+ -> main ([0-9a-f]{40})', l)
            if not a: continue   # the log's oldest lines carry a bare HH:MM:SSZ; the writer has used the full UTC form since
            if ts(a.group(1)) <= T0: last = a.group(2)
            else: after = True
    except OSError: no()
    if after or last != lr: no()   # main moved: a base-reading reason may be stale; a head-only need stays valid
# no row at this head launched/queued/started/ended since the round's start
try:
    c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
    for row in c.execute('select launched_at, queued_at, started_at, ended_at from rows where sha8 = ?', (H[:8],)):
        if any(isinstance(t, (int, float)) and t >= T0 for t in row): no()
except sqlite3.Error: no()
for f in glob.glob(os.path.join(ld, f'*-{H[:8]}-*.json')):
    try:
        d = json.load(open(f))
        if d.get('sha') == H and float(d.get('t', 0)) >= T0: no()
    except (OSError, ValueError, TypeError): no()
# the arm timer acted on this head since the round's start (an A: reason may be stale): grade
try:
    for l in open(alf, errors='replace'):
        a = re.match(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) .*#' + p + r' ' + H[:8], l)
        if a and ts(a.group(1)) >= T0: no()
except OSError: no()
print('\n'.join([f'LOOK ok verdict=REFUSE reasons={len(full)} round={N}'] + ['WHY ' + ' '.join(w.split()) for w in full] + kept))
PY
}
# ---- v9 (STAGED) ------------------------------------------------------------------------------------------------------------
# why_read <PR> <head40>: the signer's own grade of this head, every reason. Lines: "LOOK ok|fail <why>", "WHY <reason>" (all of
# why[], in order), "KEPT <gate> <why>" (its GATE-PER-PR notes), "FGM <json>" (its fgmissing rows). AUTOONE_WHY_CMD (tests) replaces it.
why_read() {
  if [ -n "${AUTOONE_WHY_CMD:-}" ]; then timeout "${AUTOONE_WHY_TIMEOUT_S:-300}" $AUTOONE_WHY_CMD "$1" "$2" 2>/dev/null </dev/null; return; fi
  timeout "${AUTOONE_WHY_TIMEOUT_S:-300}" python3 -I - "$SIGNER" "$1" "$2" 2>/dev/null </dev/null 7>&- 8>&- <<'PY'
import contextlib, importlib.util, io, json, re, sys
path, p, H = sys.argv[1:4]; argv = sys.argv
def done(*l): print('\n'.join(l)); sys.exit(0)
try:   # as wholecrate-due.py loads it: the signer's top level must not read our arguments
    sys.argv = ['x']; sp = importlib.util.spec_from_file_location('autosign', path); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
except BaseException as e: done(f'LOOK fail the signer could not be loaded ({type(e).__name__})')
priv = getattr(m, '_wc_private_sh', None)
if not callable(priv) or not callable(getattr(m, 'main', None)) or not callable(getattr(m, 'sh', None)): done('LOOK fail the signer has no _wc_private_sh/main/sh')
refused, reused, buf, real = [], [], io.StringIO(), m.sh
try:   # = whole_crate_view: back-test grade, refs/l9wc/, no FETCH_HEAD, a writer script refused
    sys.argv = ['autosign-l9', f'{p}:{H}', '--json']; m.sh = priv(real, refused, reused, p, H)
    with contextlib.redirect_stdout(buf): m.main()
except SystemExit: pass
except BaseException as e: done(f'LOOK fail the grade raised {type(e).__name__}')
finally: m.sh = real; sys.argv = argv
t = buf.getvalue(); i = t.find('{')
try: r = json.JSONDecoder().raw_decode(t[i:])[0].get(p) if i >= 0 else None
except (ValueError, AttributeError): r = None
if refused: done('LOOK fail a writer was needed: ' + '; '.join(x[:80] for x in refused[:2]))
if not isinstance(r, dict) or r.get('head') != H or 'verdict' not in r: done('LOOK fail no grade of this head in the output')
o = [f"LOOK ok verdict={r['verdict']} reasons={len(r.get('why') or [])}"]
o += ['WHY ' + ' '.join(str(w).split()) for w in r.get('why') or []]
for x in r.get('ignored') or []:
    k = re.match(r'GATE-PER-PR: (\S+) kept: (.*)', str(x))
    if k: o.append(f'KEPT {k.group(1)} ' + ' '.join(k.group(2).split()))
o += ['FGM ' + json.dumps(x, sort_keys=True) for x in r.get('fgmissing') or [] if isinstance(x, dict)]
done(*o)
PY
}
# rowstate <h8> (RELOOK, coordinator 13 Dec item 2): state.db's rows at this head as JSON {tag: [state, [green T: labels]]}, read-only,
# exported as AUTOONE_RSJ. A record in it that has ended (ended or notrun) counts only for the steps it ran green: a NOT-RUN record
# carries nothing, and is no "l6one row launched at this head"; a gate token or label counts for a GATE only from a record still
# queued or running (the signer has read the ended ones and still names the gate). A record state.db does not hold yet counts as
# queued. Printed nothing (AUTOONE_RELOOK=0, or state.db unreadable) = no filter: every record counts, as before.
# RELOOK v2 (a): a third list, the labels whose step RAN (any numeric rc, red included; "T:" dropped), [] for a notrun record (a
# notrun record can hold steps of a cancelled run: state notrun wins). steps is a list of [rc, label]; NULL = no step ran.
rowstate() { [ "${AUTOONE_RELOOK:-1}" = 1 ] || return 0
  python3 -I - "${AUTOONE_STATEDB:-/home/reviewer/train-v3/state.db}" "$1" <<'PY' 2>/dev/null
import json, sqlite3, sys
c = sqlite3.connect('file:' + sys.argv[1] + '?mode=ro', uri=True, timeout=20); o = {}
for t, st, s in c.execute('select tag, state, steps from rows where sha8 = ?', (sys.argv[2],)):
    try: js = json.loads(s or '[]'); g = [str(l)[2:] for rc, l in js if rc == 0 and str(l).startswith('T:')]
    except (ValueError, TypeError): js, g = [], []
    try: ran = [] if st == 'notrun' else [str(l)[2:] if str(l).startswith('T:') else str(l) for rc, l in js if isinstance(rc, int) and not isinstance(rc, bool)]
    except (ValueError, TypeError): ran = []
    o[t] = [st, g, ran]
print(json.dumps(o))
PY
}
# cv9 <PR> <h8> <head40>: what the launch records at this head carry, per item (v8's CV reads labels only): "LAB <label>" (every
# T:<label>| step), "TOK <scripts/... token>" (gaterow tokens), "CRATE <pkg>" (a cargo test step with -p <pkg>), "NCRATE <pkg>" (the
# same in a -named/-lib step or a named row: cover<PR>g1281, l6one<PR>, l6nr<PR>; item 2), "UNREADABLE <file>"; with AUTOONE_RSJ set
# (rowstate) an ended record gives only its green labels and no TOK, and "GLAB <label>" marks a label from a queued/running record.
# RELOOK v2 (a): "RTOK <scripts/... token>" = a gate token of a record that ENDED (state ended, not notrun) whose gate step ran there
# (state.db's ran list holds T:<script name> or T:<script name>+..., any rc): v9_plan's carried() counts it. A plain T:<label> step
# is no gate row form and gives no RTOK (the signer still names the gate after it: #86290 shape).
# RELOOK v3 (a): RTOK is replaced by "RTOKL <token> <label>": an ENDED record holds the exact token and ran that token's own label
# (T:<name>, or T:<name>+self-test for a token whose args are exactly --self-test); "TOKC <token>": a queued/running record holds the
# token with L6_GATEROW_CMDLINE=1 in its env (its step will be labelled T:<name>+self-test).
cv9() { python3 -I - "$RR/launch" "$2" "$3" "$1" <<'PY' 2>/dev/null
import glob, json, os, re, shlex, sys
d, h8, H, p = sys.argv[1:5]; RS = json.loads(os.environ.get('AUTOONE_RSJ') or 'null')
GK = re.compile(r'(?:scripts|Documentation|deploy|docs|\.claude|keyservice|bench)/[^\s+]+\.(?:sh|py)(?:\+|$)')   # optimiser 17 Dec: the gate paths queue-X-gaterow.sh accepts; scripts/ alone lost deploy/test-*.sh, so a live or red one was placed again
def tlb(w):   # gaterow's label for token w: basename $g .sh (queue-X-gaterow.sh:340)
    b = os.path.basename(w.split('+', 1)[0]); return b[:-3] if b.endswith('.sh') else b
for f in sorted(glob.glob(os.path.join(d, '*-' + h8 + '-*.json'))):
    try: r = json.load(open(f)); toks = shlex.split(r.get('args') or '') if r.get('sha') == H else []
    except Exception: print('UNREADABLE ' + os.path.basename(f)); continue
    if r.get('sha') != H: continue
    e = RS.get(os.path.basename(f)[:-5]) if RS is not None else None
    k = None if e is None or e[0] in ('queued', 'running') else set(e[1])   # None = the whole record counts
    ran = set(e[2]) if e is not None and e[0] == 'ended' and len(e) > 2 else set()
    for t in toks:
        if t.startswith('T:') and '|' in t:
            lab, cmd = t[2:].split('|', 1)
            if k is not None and lab not in k:
                if lab in ran: print('RLAB ' + lab)   # optimiser 13 Dec RED-AT-HEAD: the step ran in an ended record and is not green
                continue
            print('LAB ' + lab)
            if k is None: print('GLAB ' + lab)
            if re.search(r'\bcargo\s+(test|nextest)\b|nextest-lanes\.sh', cmd):
                for c in re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', cmd):
                    print('CRATE ' + c)
                    b = os.path.basename(f)
                    if lab.endswith(('-named', '-lib')) or b.startswith(('cover' + p + 'g1281-', 'l6one' + p, 'l6nr' + p)): print('NCRATE ' + c)
        elif k is None:
            ev = r.get('env'); cl = 'L6_GATEROW_CMDLINE=1' in (str(ev) if not isinstance(ev, dict) else ' '.join(f'{a}={b}' for a, b in ev.items()))
            for w in t.split():
                if w.startswith('scripts/') or GK.match(w): print('TOK ' + w); cl and print('TOKC ' + w)
        elif ran:
            for w in t.split():
                if not (w.startswith('scripts/') or GK.match(w)): continue
                need = {tlb(w)} | ({tlb(w) + '+self-test'} if w.split('+', 1)[1:] == ['--self-test'] else set())
                for x in sorted(ran & need): print('RTOKL ' + w + ' ' + x)
    # optimiser 18 Dec 2026 (L6's find, A193): launch records store env as ONE shell string, never a dict (11,170 of 11,170
    # in 7 days), so a gated-only row was never counted here and auto-one placed the same gated row again (#87461:
    # gated87461g by hand 21:46:40Z, gated87461gd992 by auto-one 21:49:10Z, both green). Read the string too; a hand row's
    # form ^T:\(label\)$ loses its brackets; an ENDED record counts when the label ran green there (k).
    ev = r.get('env'); gl = None
    if isinstance(ev, dict): gl = ev.get('L6_GATED_ONLY')
    elif isinstance(ev, str) and 'L6_GATED_ONLY=' in ev:
        try: gl = next((x.split('=', 1)[1] for x in shlex.split(ev) if x.startswith('L6_GATED_ONLY=')), None)
        except ValueError: gl = None
    if gl:
        gll = re.sub(r'^\^?T:', '', gl).replace('\\', '').rstrip('$')
        if gll.startswith('(') and gll.endswith(')'): gll = gll[1:-1]
        if k is None or gll in k: print('LAB ' + gll)
PY
}
# v9_plan <PR> <head40> <base-ref> <h8> <whyfile> <carryfile> <stepsfile>: prints "STEP <step>" (the test row, in order), "GATE <token>"
# (the gate row), "KEEP <gate>" (gates the signer requires per PR here), "SAC <file> <n>" (the per-head strip list, item 4), "NOTE <text>".
v9_plan() { FA9=$(fa_literal) FEU9="$FEU" CHA9="$CHA" python3 -I - "$@" "$RR" "$G" <<'PY' 2>&1
import hashlib, json, os, re, subprocess, sys
p, H, B, h8, wf, cf, sf, RR, G = sys.argv[1:10]; E = os.environ.get
why, kept, fgm = [], {}, []
for l in open(wf).read().split('\n'):
    if l.startswith('WHY '): why.append(l[4:])
    elif l.startswith('KEPT '): g, _, w = l[5:].partition(' '); kept[g] = w
    elif l.startswith('FGM '):
        try: fgm.append(json.loads(l[4:]))
        except ValueError: pass
lab, tok, crate, ncrate, glab, rtok, tokc, rtokl = set(), set(), set(), set(), set(), set(), set(), set()
rlab = set()
for l in open(cf).read().split('\n'):
    k, _, v = l.partition(' ')
    if k == 'LAB': lab.add(v)
    elif k == 'GLAB': glab.add(v)
    elif k == 'TOK': tok.add(v)
    elif k == 'RTOK': rtok.add(v)
    elif k == 'TOKC': tokc.add(v)   # RELOOK v3 (a)
    elif k == 'RTOKL': rtokl.add(tuple(v.split(' ', 1)))
    elif k == 'RLAB': rlab.add(v)   # optimiser 13 Dec RED-AT-HEAD
    elif k == 'CRATE': crate.add(v)
    elif k == 'NCRATE': ncrate.add(v)
S = [l for l in open(sf).read().split('\n') if l]
out, notes = [], []
def note(x): notes.append(x)
def run(cmd, t=300):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=t, stdin=subprocess.DEVNULL).stdout
    except Exception as e: note(f'{os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0]} could not run ({type(e).__name__})'); return ''
def slab(s): return s.split('|', 1)[0][2:] if s.startswith('T:') and '|' in s else ''
def pkgs(s): return set(re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', s.split('|', 1)[1])) if '|' in s and re.search(r'\bcargo\s+(test|nextest)\b|nextest-lanes\.sh', s) else set()
def have_lab(l): return l in lab or any(slab(s) == l for s in S)
def crate_tested(c): return c in crate or any(c in pkgs(s) for s in S)
# gated-rows.tsv: label -> command ($TL becomes the rows-run placeholder @TL@)
GR = {}
try:
    for l in open(E('AUTOONE_GATED_TSV') or f'{RR}/gated-rows.tsv'):
        c = l.rstrip('\n').split('\t')
        if not l.startswith('#') and len(c) >= 3 and c[1].strip(): GR[c[1].strip()] = c[2].strip()
except OSError: note('gated-rows.tsv unreadable: no gated step')
def gated(label, why_):
    # L6 23 Dec (Captain 21:25 AEDT 'accept your test cut suggestions', XO GO install-first): no per-PR feature-gated crate rows;
    # the daily GitHub full run covers every feature. rr/PER-PR-GATED-ON restores the old behaviour.
    if not os.path.exists(f'{RR}/PER-PR-GATED-ON'): note(f'{why_}: T:{label} not placed (per-PR gated rows off, Captain 21:25 AEDT; daily GitHub full run)'); return
    if have_lab(label): note(f'{why_}: T:{label} is carried at this head or in this row'); return
    if label not in GR: note(f'{why_}: T:{label} is not in gated-rows.tsv (hand row)'); return
    S.append(f'T:{label}|( ' + GR[label].replace('$TL', '@TL@') + ' )')
# (2) named-cover, read once, only when a unit reason needs it
NC = None
def nc_lines():
    global NC
    if NC is None:
        cmd = (E('AUTOONE_NAMED_COVER') or f'python3 -I {RR}/named-cover.py').split() + [p, H, B]
        NC = [l for l in run(cmd).split('\n') if l.startswith('T:')]
    return NC
# gate tokens: the arm's own (armcover-list.py, args kept), else the head's local-gates.tsv row when there is exactly one
AC = None
def arm_tokens():
    global AC
    if AC is None: AC = run((E('AUTOONE_ARMCOVER') or f'python3 -I {RR}/armcover-list.py').split() + [p, H]).split()
    return AC
LG = None; LGT = {}
def lg_token(g):
    global LG
    if LG is None:
        LG = {}
        try: txt = subprocess.run(['git', '-C', G, 'show', f'{H}:scripts/local-gates.tsv'], capture_output=True, text=True, timeout=60).stdout
        except Exception: txt = ''
        for l in txt.split('\n'):
            c = l.split('\t')
            if l.startswith('#') or len(c) < 4 or c[1].strip() == 'excluded': continue
            LG.setdefault(c[0].strip(), []).append(c[3].strip()); LGT.setdefault(c[0].strip(), []).append((c[3].strip(), c[2].strip()))
    a = LG.get(g) or []
    if len(a) != 1: return None, f'{len(a)} local-gates.tsv rows'
    return (g if a[0] in ('-', '') else g + '+' + '+'.join(a[0].split())), None
# L6 16 Dec (observer 10:47 AEDT): a gate with several argument rows and no bare one owes EACH row whose own trigger globs match a file
# the change touches, with that row's argument (a self-test row: the script itself; a check row: the files it guards). '!' globs
# exclude. A trigger written as prose (check-tests-lane-readers.py) is read as the paths it names plus the script itself.
# scripts/check-sampleci-package-manifest.sh: only its --self-test row follows this; its --build row (a two-hour package build, moved to
# the cut by the Captain) is never chosen here. No match, or the diff unreadable: [] = the token stays as the signer wrote it.
CHF = None
def row_tokens(g):
    global CHF
    import fnmatch
    if CHF is None:
        mb = run(['git', '-C', G, 'merge-base', H, B], 60).strip()
        CHF = [x for x in run(['git', '-C', G, 'diff', '--no-renames', '--name-only', mb, H], 60).split('\n') if x] if mb else []
    out_ = []
    for a, tr in LGT.get(g) or []:
        gl = [x.strip() for x in tr[5:].split(',')] if tr.startswith('glob:') else re.findall(r'(?:[\w.*-]+/)+[\w.*-]+', tr) + [g]
        pos = [x for x in gl if x and x[0] != '!']; neg = [x[1:] for x in gl if x[:1] == '!']
        if g == 'scripts/check-sampleci-package-manifest.sh' and a != '--self-test': continue
        if any(any(fnmatch.fnmatch(f, x) for x in pos) and not any(fnmatch.fnmatch(f, x) for x in neg) for f in CHF): out_.append(g + '+' + '+'.join(a.split()))
    return out_
RSJ = json.loads(E('AUTOONE_RSJ') or 'null')   # RELOOK item 2: with state.db read, a gate is carried by a queued/running record
def gran(ran, g):   # = cv9's gran: the gate script g's step is in a record's ran list
    b = os.path.basename(g.split('+', 1)[0]); ns = {b, os.path.splitext(b)[0], b[:-3] if b.endswith('.sh') else b}
    return any(r == n or r.startswith(n + '+') for r in ran for n in ns)
EXACT = E('AUTOONE_RELOOK', '1') == '1'   # RELOOK v3 (a); AUTOONE_RELOOK=0 keeps the v2 carried() below byte for byte
def tlb(t):   # = cv9's tlb: gaterow's label for token t
    b = os.path.basename(t.split('+', 1)[0]); return b[:-3] if b.endswith('.sh') else b
def recenv_cmdl(x):   # the launch record x has L6_GATEROW_CMDLINE=1 in its env
    try: ev = json.load(open(f'{RR}/launch/{x}')).get('env')
    except Exception: return False
    return 'L6_GATEROW_CMDLINE=1' in (str(ev) if not isinstance(ev, dict) else ' '.join(f'{a}={b}' for a, b in ev.items()))
def carried_exact(t):   # RELOOK v3 (a): the exact token, and its own label (T:<name>+self-test when the signer asks a self-test row)
    need = tlb(t) + '+self-test' if t in CM else tlb(t)
    if t in tok and (t not in CM or t in tokc): return 'held'
    if (t, need) in rtokl: return 'ran'
    if not os.path.isdir(f'{RR}/launch'): return ''
    for x in sorted(os.listdir(f'{RR}/launch')):
        if not (x.endswith('.json') and x.startswith(f'cover{p}g' + hashlib.md5(t.encode()).hexdigest()[:4] + f'-{h8}-')): continue
        e = None if RSJ is None else (RSJ.get(x[:-5]) or ['queued', [], []])   # a record state.db lacks = queued
        if e is None or e[0] in ('queued', 'running'):
            if t not in CM or recenv_cmdl(x): return 'held'
            continue
        if e[0] == 'ended' and need in (e[2] if len(e) > 2 else []): return 'ran'
    return ''
def carried(t):   # '' = not carried; else why (RELOOK v2 (a): an ENDED record whose gate step ran, red or green, carries too)
    if EXACT: return carried_exact(t)
    g = t.split('+', 1)[0]; st = os.path.splitext(os.path.basename(g))[0]
    if t in tok or ('+' not in t and st in (lab if RSJ is None else glab)): return 'held'
    if t in rtok: return 'ran'
    if not os.path.isdir(f'{RR}/launch'): return ''
    for x in os.listdir(f'{RR}/launch'):
        if not (x.endswith('.json') and x.startswith(f'cover{p}g' + hashlib.md5(t.encode()).hexdigest()[:4] + f'-{h8}-')): continue
        e = None if RSJ is None else (RSJ.get(x[:-5]) or ['queued', [], []])   # a record state.db lacks = queued
        if e is None or e[0] in ('queued', 'running'): return 'held'
        if e[0] == 'ended' and gran(e[2] if len(e) > 2 else [], g): return 'ran'
    return ''
GT, KEEP, CM = [], [], []   # CM: tokens from the signer's "needs a green self-test row" reason (RELOOK item 1: CMDL lines)
def gate(g, why_, t=None):
    if g not in KEEP: KEEP.append(g)
    if t is None:
        t = next((x for x in arm_tokens() if x.split('+', 1)[0] == g), None)
        if t is None:
            t, err = lg_token(g)
            if t is None: note(f'{why_}: {g} has {err}: no token (the arm or a hand row places it)'); return
    c_ = carried(t)
    if c_: note(f'{why_}: {t} is carried at this head' + (' (its record ended with the step run, red or green: no automatic rerun at an unchanged head)' if c_ == 'ran' else '')); return
    if t not in GT: GT.append(t)
RSN = {}   # RELOOK v3 (c): piece (T:<label> or gate token) -> the signer reason that put it in the row
def rsn(k, w): RSN.setdefault(k, w)
noarm = any(w.startswith('A: no arm result') for w in why)
for w in why:
    n0, g0 = len(S), len(GT)
    try:
        m = re.match(r'G: gated row (\S+) has no rc-0 step at this head \(missing\)$', w)
        if m: gated(m.group(1), 'G'); continue
        m = re.match(r'A: arm (?:bad (\S+) rc=NOT-RUN|CB (\S+) rc=)', w)
        if m: gate(m.group(1) or m.group(2), 'A'); continue
        m = re.match(r'N: NOT-ARM gate (\S+) needs ', w)
        if m: gate(m.group(1), 'N'); continue
        # optimiser 17 Dec (L6's design, #87260): a shell unit's own test ("T: unit deploy/x.sh: no green gate row T:test-x at this
        # head (its own test)") names only the label. Its script is the ONE local-gates.tsv script at the head with that label (tlb,
        # the signer's gate_row_label rule); it then goes down the same road as "gate=<script>" below. 0 or 2+ scripts: a hand row.
        # Off: AUTOONE_OWNGATE=0.
        own = None
        m = re.match(r'T: unit \S+: no green gate row T:(\S+) at this head \(its own test\)$', w) if E('AUTOONE_OWNGATE', '1') == '1' else None
        if m:
            lg_token('')   # reads LG once
            c_ = sorted(x for x in LG if tlb(x) == m.group(1))
            if len(c_) != 1: note(f'own test T:{m.group(1)}: {len(c_)} local-gates.tsv scripts carry that label (hand row)'); continue
            if not re.match(r'(?:scripts|Documentation|deploy|docs|\.claude|keyservice|bench)/', c_[0]):   # queue-X-gaterow.sh refuses a WHOLE gate list for one other path (tests/, tools/, chat/, frontend/)
                note(f'own test T:{m.group(1)}: the gate row refuses {c_[0]} (hand row)'); continue
            own = c_[0]
        m = re.search(r' gate=(scripts/\S+)', w)
        if w.startswith('T: ') and (m or own):
            if m and ' needs a green self-test row ' in w and m.group(1).endswith('+--self-test'): CM.append(m.group(1))
            # L6 16 Dec (L9 on #86949): a reason that names the gate without arguments takes them from the head's one local-gates.tsv
            # row (scripts/test-sampleci-agent-package-runtime-on.sh needs --self-test: run bare it printed its usage, rc 2, a false red).
            # 0 or 2+ rows, or a row with no arguments: the token stays as the signer wrote it. Off: AUTOONE_TGATE_ARGS=0.
            tg = own or m.group(1)
            if '+' not in tg and E('AUTOONE_TGATE_ARGS', '1') == '1':
                tt, er = lg_token(tg)
                if tt: tg = tt
                elif not any(x in ('-', '') for x in (LG.get(tg) or ['?'])):
                    tk = row_tokens(tg)
                    if tk:
                        note(f'T gate: {tg} has {er}; the change owes: ' + ' '.join(tk))
                        for t_ in tk:
                            if len(tk) > 1 and t_.endswith('+--self-test'): CM.append(t_)   # its own label T:<name>+self-test beside the check
                            gate(tg, 'T gate', t_)
                        continue
                    note(f'T gate: {tg} placed as the signer wrote it: the head has {er}' + (': ' + ' | '.join(LG[tg]) + ', none chosen for this change' if LG.get(tg) else ' for it'))
            gate(tg.split('+', 1)[0], 'T gate', tg); continue
        if w.startswith('T: ') and 'FEATURE-GATE' in w: continue   # the FGM rows below
        m = re.match(r'T: unit (?:backend/crates|tools)/([A-Za-z0-9_.-]+): no green step at this head ran a test of it$', w)
        if m:
            c = m.group(1)
            for s_ in S:
                if c in pkgs(s_): rsn('T:' + slab(s_), w)   # RELOOK v3 (c): a v8 step of this row answers this reason
            if crate_tested(c): note(f'T {c}: a cargo test step for it is carried at this head or in this row (no named cover)'); continue
            add = [l for l in nc_lines() if c in pkgs(l) and not l.startswith('T:clippy-')]
            if add: S.extend(add)
            else: note(f'T {c}: named-cover.py printed no line for it (hand row)')
            continue
        # L6 15 Dec (observer 19:27 AEDT: #86845 and #86852 waited on this by hand): a Flutter package under packages/ (ExampleOrg_ui,
        # sampleci_core, ...) is credited by a green step whose command cds into it and runs flutter test (signer t_unit_tested, kind
        # flutter: the step's paths name the unit). Placed only when <pkg>/pubspec.yaml exists at the head; plain pub get (sampleci_core
        # has no pubspec.lock); Flutter 3.44.2 or rc 7; the step's own rc is flutter's. Label T:<pkg with _ as ->-flutter-test, as the
        # hand rows l6su16845/l6su16852 that the signer credited.
        m = re.match(r'T: unit (packages/[A-Za-z0-9_][A-Za-z0-9_.-]*): no green step at this head ran a test of it$', w)   # observer (a): no leading dot
        if m:
            pk = m.group(1); lb = pk.split('/', 1)[1].replace('_', '-') + '-flutter-test'
            if have_lab(lb): continue
            if not run(['git', '-C', G, 'ls-tree', '--name-only', H, f'{pk}/pubspec.yaml'], 60).strip():
                note(f'T {pk}: no pubspec.yaml at the head (hand row)'); continue
            if not re.search(r'(?m)^\s+sdk:\s*flutter\s*$', run(['git', '-C', G, 'show', f'{H}:{pk}/pubspec.yaml'], 60)):   # L6: a pure Dart package (policy_stream_client) needs dart test, not flutter test
                note(f'T {pk}: not a Flutter package (no sdk: flutter in pubspec.yaml; dart test form not automated: hand row)'); continue
            # observer (b) 19:32 AEDT: --enforce-lockfile where the package has a pubspec.lock at the head; plain pub get only without one
            pg = 'flutter pub get --enforce-lockfile' if run(['git', '-C', G, 'ls-tree', '--name-only', H, f'{pk}/pubspec.lock'], 60).strip() else 'flutter pub get'
            S.append(f'T:{lb}|( set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | grep 3.44.2 > /dev/null || {{ echo NO-FLUTTER-3.44.2; exit 7; }}; cd ../{pk} && {pg} > /dev/null || exit 9; flutter test --concurrency=4 2>&1 | tail -n 40 )')
            continue
        if re.match(r'T: unit frontend: no green step', w):
            fx = [l for l in nc_lines() if l.startswith('T:frontend-named-tests|')]   # L6 23 Dec: named, not the whole suite
            if fx:
                if not have_lab('frontend-named-tests'): S.extend(l for l in fx if l not in S)
            elif not have_lab('frontend-unit'): S.append(E('FEU9'))
            continue
        if re.match(r'T: unit chat: no green step', w):
            if not have_lab('analyze'): S.append(E('CHA9'))
            S.extend(l for l in nc_lines() if l.startswith('T:chat-named-tests|') and l not in S)
            continue
        m = re.match(r'C: CI .*needs a green (T:rustfmt|T:flutter-analyze) step', w)
        if m:
            k = m.group(1)[2:]
            if not have_lab(k):
                x = 'T:rustfmt|cargo fmt --all -- --check' if k == 'rustfmt' else E('FA9')
                if x: S.append(x)
                else: note('C: T:flutter-analyze literal unreadable (hand row)')
            elif any(slab(s_) == k for s_ in S): rsn('T:' + k, w)   # RELOOK v3 (c): the v8 step answers this reason
            continue
        # optimiser 13 Dec (observer ruling B 12:3x AEDT for the Captain; XO minute 01:3xZ): a lock-file change (Dependency Review, CI
        # off) is credited by the signer from a green T:dependency-advisory-new step at the head (its depadv_credit: PASS, new=0 for
        # that lock). The step existed (rr/depadv-step.py, L6 12 Dec) and nothing placed it, so each case waited for a person
        # (#86347, #86393). It compares the head's lock files with the merge-base's; a NEW advisory fails it (rc 1), a scanner or
        # read fault fails it closed (rc 2). An unreadable merge-base or generator places nothing: the reason stands (hand row).
        m = re.match(r'C: CI NONE \(CI-DISABLED: (\S+) changed \(Dependency Review\).*no train advisory gate covers', w)
        if m:
            k = 'dependency-advisory-new'
            if not have_lab(k):
                mb = run(['git', '-C', G, 'merge-base', B, H], 60).strip()
                x = run(['python3', '-I', f'{RR}/depadv-step.py', H, mb], 60).strip() if re.fullmatch(r'[0-9a-f]{40}', mb) else ''
                if x.startswith('T:' + k + '|') and '\n' not in x: S.append(x)
                else: note(f'C: T:{k} not placed for {m.group(1)}: merge-base or generator unreadable (hand row)')
            elif any(slab(s_) == k for s_ in S): rsn('T:' + k, w)
            continue
        m = re.match(r'R: XO-REQUIRE (.+) green at ', w)
        if m:
            for it in m.group(1).split():
                if it.startswith('scripts/'): gate(it.split('+', 1)[0], 'XO-REQUIRE', it)
                elif it.startswith('T:') and it[2:] in GR: gated(it[2:], 'XO-REQUIRE')
                else: note(f'XO-REQUIRE {it}: no row form known (hand row)')
            continue
        # L6 23 Dec (Captain GO 23 Dec routing-eval own diff; XO stage GO): the signer's own-diff arm names a missing
        # T:routing-eval-base-digests step ("[own-diff arm: no T:routing-eval-base-digests step at this head (merge-base <mb12>)]").
        # Its step comes from the signer-side generator (/var/tmp/lane-nine/mkevalbase.sh, moved from after-cut/reval-own 23 Dec: the MERGE-BASE's own gate over git archive
        # <mb>, never the head's code), with the target = the signer's own base ref refs/l9s/base-<PR> in ITS clone (G there is
        # /home/reviewer/src/sample_project), read only and used when this clone holds that commit; else the base branch ref.
        # The generator's merge-base must equal the reason's <mb12>, else a NOTE and nothing placed. Never on a draft fill (headgate
        # refuses a non-named step on a draft): placed at READY. A test-kind step: it shares the l6one row. AUTOONE_EVB=0 = off.
        m = re.match(r'R: T:check-routing-eval-evidence newest rc=2 \(.*\[own-diff arm: no T:routing-eval-base-digests step at this head \(merge-base ([0-9a-f]{12})\)\]$', w)
        if m:
            k = 'routing-eval-base-digests'
            if E('AUTOONE_EVB', '0') != '1': note(f'R own-diff: T:{k} off (per-PR routing-eval-base-digests stopped, Captain 21:25 AEDT; AUTOONE_EVB=1 restores)'); continue
            if E('AUTOONE_FILL_DRAFT', '0') == '1': note(f'R own-diff: T:{k} not placed on a draft fill (headgate refuses a non-named step): placed at READY'); continue
            if have_lab(k): continue
            # XO 23 Dec 06:2xZ: only on hosts with the pinned flutter (3.44.2, read on worker_b 06:35Z). A step cannot pick its host, so
            # it is placed only while rr/SLOTPICK-AVOID keeps every non-worker_b host out (worker_a + worker_c), i.e. every slot slotpick
            # can choose is an worker_b slot; the step also carries the chat steps' NO-FLUTTER-3.44.2 exit-7 guard.
            try: av = set(open('/var/tmp/example-lane/rr/SLOTPICK-AVOID').read().split())
            except OSError: av = set()
            if not {'worker_a', 'worker_c'} <= av: note(f'R own-diff: T:{k} not placed: rr/SLOTPICK-AVOID does not exclude worker_a+worker_c, so a host without flutter 3.44.2 could be picked (hand row on worker_b)'); continue
            sb = run(['git', '-C', E('AUTOONE_EVB_SIGNER_GIT', '/home/reviewer/src/sample_project'), 'rev-parse', '-q', '--verify', f'refs/l9s/base-{p}^{{commit}}'], 60).strip()   # the signer's clone (read only)
            tr = sb if re.fullmatch(r'[0-9a-f]{40}', sb) and run(['git', '-C', G, 'rev-parse', '-q', '--verify', f'{sb}^{{commit}}'], 60).strip() == sb else B
            x = run([E('AUTOONE_EVB_GEN', '/var/tmp/lane-nine/mkevalbase.sh'), H, tr], 120).strip()
            mm = re.search(r'\( MB=([0-9a-f]{40}); ', x)
            if not (x.startswith('T:' + k + '|') and '\n' not in x and mm): note(f'R own-diff: T:{k}: the generator printed no step for {tr} (hand row)'); continue
            if mm.group(1)[:12] != m.group(1): note(f'R own-diff: T:{k} not placed: the signer names merge-base {m.group(1)}, {tr} gives {mm.group(1)[:12]} (hand row)'); continue
            S.append(x); continue
        note('not placeable here: ' + w[:160])
    finally:
        for s_ in S[n0:]: rsn('T:' + slab(s_), w)
        for t_ in GT[g0:]: rsn(t_, w)
# FEATURE-GATE: the signer's own missing rows -> the gated-rows.tsv label the signer credits (featgate-rows.py --missing)
n0 = len(S)
if fgm:
    import tempfile
    fd, tf = tempfile.mkstemp(prefix='autoone-fgm-')
    try:
        with os.fdopen(fd, 'w') as fh: json.dump({p: dict(head=H, missing=fgm)}, fh)
        o = run((E('AUTOONE_FEATGATE') or f'python3 -I {RR}/featgate-rows.py').split() + [p, H, '--missing', tf])
    finally:
        try: os.remove(tf)
        except OSError: pass
    for l in o.split('\n'):
        if l.startswith('FG-LABEL '): gated(l[9:].strip(), 'FEATURE-GATE')
        elif l.startswith(('FG-NOROW ', 'FG-NONE ')): note('FEATURE-GATE ' + l)
for s_ in S[n0:]: rsn('T:' + slab(s_), 'FEATURE-GATE (the signer\'s fgmissing row) ' + json.dumps(fgm, sort_keys=True)[:200])
# A193 (optimiser 18 Dec 2026; the observer and the XO asked): FEATURE-GATE at the FIRST launch. Before any row has run, the
# signer has no fgmissing row for this head, so the gated row went out one refusal later (24 h to 20:52Z 17 Dec: 38 heads on
# 31 PRs, median 8.5 min). featgate-rows.py --from-head asks the signer's own fg_why of the test steps planned here, and names
# the gated row only for a crate that a planned step tests and no planned step covers (the signer's "near" refusal, made in
# advance). Replayed on 258 heads: the same row as the later refusal on 20 of the 38, a row added on 4 of the other 220.
# Off: AUTOONE_FG_FIRST=0.
if not fgm and E('AUTOONE_FG_FIRST', '1') != '0' and any(w.startswith('T: unit ') and 'no green step at this head ran a test of it' in w for w in why):
    import tempfile
    fd, tf = tempfile.mkstemp(prefix='autoone-fgfirst-')
    n0 = len(S)
    try:
        with os.fdopen(fd, 'w') as fh: fh.write('\n'.join(s.split('|', 1)[1] for s in S if s.startswith('T:') and '|' in s) + '\n')
        o = run((E('AUTOONE_FEATGATE') or f'python3 -I {RR}/featgate-rows.py').split() + [p, H, '--from-head', B, '--planned', tf])
    finally:
        try: os.remove(tf)
        except OSError: pass
    for l in o.split('\n'):
        if l.startswith('FG-LABEL '): gated(l[9:].strip(), 'FEATURE-GATE-FIRST (A193)')
        elif l.startswith('FG-NOROW '): note('FEATURE-GATE-FIRST ' + l)
    for s_ in S[n0:]: rsn('T:' + slab(s_), 'FEATURE-GATE-FIRST (A193): a planned step tests the crate without the features its gated files need (the signer\'s fg_why)')
# (5) READY: no arm yet: the gates the signer keeps per PR go in now
if noarm:
    for g in kept:
        g0 = len(GT); gate(g, 'KEPT at READY (no arm result)')
        for t_ in GT[g0:]: rsn(t_, f'A: no arm result; GATE-PER-PR {g} kept: {kept[g]}')
for g in kept:
    if g not in KEEP: KEEP.append(g)
# (2) a named-cover / .named step for a crate a launch record at this head already tests is not placed again
S2 = []
for s in S:
    l_, ps = slab(s), pkgs(s)
    if ps and l_ not in GR and ps <= ncrate:
        note(f'NAMED-CARRIED {l_}: {" ".join(sorted(ps))} is tested by a launch record at this head'); continue
    if s not in S2: S2.append(s)
S = S2
# shapes: one cargo call per (package, features) for the plain --test steps
NR = re.compile(r'T:([^|]+)\|\( @TL@ cargo test --locked --no-fail-fast ((?:--manifest-path \S+ )?)-p (\S+)((?: --features \S+)?) ((?:--test \S+ )+)-- --test-threads=1 \)$')
if E('AUTOONE_MERGE_SHAPES', '0') == '1':  # default OFF (observer 13 Dec Q6): on only with a per-binary floor in the grade
    grp, order = {}, []
    for i, s in enumerate(S):
        m = NR.fullmatch(s)
        if not m or m.group(1) in GR: continue
        k = (m.group(2), m.group(3), ','.join(sorted(m.group(4).replace('--features', '').strip().split(',')) if m.group(4).strip() else []))
        grp.setdefault(k, []).append((i, m)); order.append(k)
    drop, put = set(), {}
    for k, ms in grp.items():
        if len(ms) < 2: continue
        tests = []
        for _, m in ms:
            for t in m.group(5).split()[1::2]:
                if t not in tests: tests.append(t)
        lb = f'{k[1]}-named'; n = 2
        while any(slab(x) == lb for j, x in enumerate(S) if j not in [i for i, _ in ms]): lb = f'{k[1]}-named{n}'; n += 1
        put[ms[0][0]] = (f'T:{lb}|( @TL@ cargo test --locked --no-fail-fast {k[0]}-p {k[1]}' + (f' --features {k[2]}' if k[2] else '')
                         + ' ' + ' '.join('--test ' + t for t in tests) + ' -- --test-threads=1 )')
        drop |= {i for i, _ in ms[1:]}
        note(f'SHAPES {k[1]}[{k[2] or "default"}]: {len(ms)} cargo test calls -> 1 ({len(tests)} --test targets)')
    fs = {}
    for k in grp: fs.setdefault((k[0], k[1]), set()).add(k[2])
    for (mp, pk), v in fs.items():
        if len(v) > 1: note(f'SHAPES {pk}: {len(v)} feature sets kept as separate calls (merging changes what a test compiles with)')
    S = [put.get(i, s) for i, s in enumerate(S) if i not in drop]
# (4) the per-head strip list: moved-to-cut rules that would strip a gate the signer requires here are left out
sac, nd = '', 0
src = E('L6_SAC_LIST') or f'{RR}/moved-to-cut.txt'
if KEEP:
    try:
        keepf = []
        for l in open(src):
            c = l.rstrip('\n').split('\t'); rx = c[0].strip()
            if l.strip() and not l.lstrip().startswith('#') and not rx.startswith('@'):
                try: r_ = re.compile(rx)
                except re.error: r_ = None
                if r_ and any(r_.search(g) or r_.search('T:' + os.path.splitext(os.path.basename(g))[0]) for g in KEEP):
                    nd += 1; keepf.append('# v9 not applied at #%s %s (the signer requires the gate per PR): %s' % (p, h8, l.rstrip('\n'))); continue
            keepf.append(l.rstrip('\n'))
        if nd:
            sac = os.path.join(E('AUTOONE_SAC_DIR') or f'{RR}/launch', f'.autoone-sac-{p}-{h8}.txt')
            with open(sac + '.new', 'w') as fh: fh.write('\n'.join(keepf) + '\n')
            os.replace(sac + '.new', sac)
    except OSError as e: note(f'SAC list not written ({type(e).__name__}): the live list applies')
# optimiser 13 Dec RED-AT-HEAD (XO ask 05:1xZ, install-first; waste seen right after the Captain's no-ceiling order: #86374 8be4b5c3
# had T:flutter-analyze re-placed at 04:56Z and 05:06Z and red both times): a test step whose label already ran RED at this head
# (an ended record, not green anywhere at the head, none queued or running) is not placed again. The head has not changed, so the
# result cannot; it is the owner's to fix or push. Gates already behave this way (RAN = CARRIED). AUTOONE_RED_REPLACE=1 turns
# this off. One NOTE a step, so it is never silent.
if E('AUTOONE_RED_REPLACE', '0') != '1':
    red_ = [s for s in S if slab(s) and slab(s) in rlab and slab(s) not in lab]
    if red_:
        S = [s for s in S if s not in red_]
        for s in red_: note(f'RED-AT-HEAD T:{slab(s)}: it already ran red at this head and the head has not changed; not placed again (the owner fixes it or pushes)')
for s in S: print('STEP ' + s)
for t in GT: print('GATE ' + t)
for t in GT:
    if t in CM and E('AUTOONE_RELOOK', '1') == '1': print('CMDL ' + t)
for g in KEEP: print('KEEP ' + g)
if EXACT:   # RELOOK v3 (c): one reason line per piece ("RSN <piece>\t<reason>"); a piece no reason named = a v8 changed-path step
    for s in S: print('RSN ' + 'T:' + slab(s) + '\t' + ' '.join(RSN.get('T:' + slab(s), 'the changed paths need it (v8 step, no signer reason names it)').split()))
    for t in GT: print('RSN ' + t + '\t' + ' '.join(RSN.get(t, '-').split()))
if sac: print(f'SAC {sac} {nd}')
for n_ in notes: print('NOTE ' + ' '.join(n_.split()))
PY
}
# strip_predict <PR> <tag> <head40> rows|gates <item>...: the real strip (rr/headgate.sh), nothing logged; rc 3 = it would empty the row.
strip_predict() { ( . "${AUTOONE_HEADGATE:-$RR/headgate.sh}" 2>/dev/null || exit 0; declare -F l6_strip_at_cut >/dev/null || exit 0
  L6_SAC_RR=${L6_SAC_RR:-$RR} L6_SAC_LOG=/dev/null l6_strip_at_cut "$@" > /dev/null 2>&1 ) 7>&- 8>&-; }
# relook_due <PR> <h8>: rc 0 = a marker head may be looked at again (RELOOK header). Read-only except the first look's stamp.
# headcount <PR> <h8> <head40> (RELOOK v3 (b)): "<launches> <relooks>": launches = launch records rr/launch/*-<h8>-*.json whose "sha" is
# the head, NOT-RUN ones included (they were launches; an unreadable record counts too); relooks = those among them with a re-look
# stem, l6one<PR>[r-z] or cover<PR>[r-z]one. rr/overbudget.sh l6_overbudget is the rule-4 budget (state.db, notrun left out, n > 40);
# this count is the per-head launch budget L6 set for re-looks (records at the current commit, notrun counted).
headcount() { python3 -I - "$RR/launch" "$1" "$2" "$3" <<'PY' 2>/dev/null
import glob, json, os, re, sys
d, p, h8, H = sys.argv[1:5]; n = m = 0; rx = re.compile(r'^(l6one%s[r-z]|cover%s[r-z]one)-%s-' % (p, p, h8))
for f in glob.glob(os.path.join(d, '*-' + h8 + '-*.json')):
    try: r = json.load(open(f)); ok = isinstance(r, dict) and r.get('sha') == H
    except Exception: ok = True
    if not ok: continue
    n += 1; m += bool(rx.match(os.path.basename(f)))
print(n, m)
PY
}
headrows() { python3 -I - "$RR/launch" "$1" "$2" "${3:-}" <<'PY' 2>/dev/null
import glob, json, os, re, sys
d, h8, H = sys.argv[1:4]; RS = json.loads(os.environ.get('AUTOONE_RSJ') or 'null') or {}; n = 0; tags = []
# optimiser 13 Dec (XO MINUTE 03:3xZ, counting only, not the ceiling; #86384 5d092e99 sat 45 min with no row because L1's two
# pre-push rows filled the cap): when the caller gives the PR number (argv 4), a row counts only if its tag carries that number
# as a whole number (l6one<PR>, cover<PR>one, cover<PR>g..., gated<PR>g..., a hand row named for the PR). A row whose tag has no
# PR number is an owner's pre-push row at the same sha: it does not count. No PR number given = every row counts, as before.
# An unreadable record still counts (unchanged).
P = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4].isdigit() else ''
PRX = re.compile(r'(?<![0-9])' + P + r'(?![0-9])') if P else None
# L6 12 Dec (L9 ruling 21:3xZ, #86374): tags in rr/autoone-cap-ignore.txt (one tag per line, '#' comments) are an owner's
# pre-push measurement rows at the same sha, not the PR's verification rows: they never count toward the per-head cap.
try: IGN = {l.split('#')[0].strip() for l in open(os.environ.get('AUTOONE_CAP_IGNORE') or os.path.join(os.path.dirname(d), 'autoone-cap-ignore.txt'))} - {''}
except OSError: IGN = set()
for f in glob.glob(os.path.join(d, '*-' + h8 + '-*.json')):
    try: r = json.load(open(f))
    except Exception: n += 1; tags.append(os.path.basename(f)[:-5] + '(unreadable)'); continue
    if not isinstance(r, dict) or r.get('sha') != H: continue
    t = os.path.basename(f)[:-5]; st = RS.get(t) or ['absent', [], []]
    # L6 12 Dec (optimiser 19:24Z, #84943 counted 4 for 3): an ENDED row counts only when at least one step has a numeric rc (st[2],
    # rowstate's "ran"); a notrun row never counts; queued, running and not-yet-recorded rows count (they will run).
    if st[0] == 'notrun' or (st[0] == 'ended' and len(st) > 2 and not st[2]): continue
    if t in IGN: continue
    if PRX is not None and not PRX.search(t.split('-' + h8 + '-')[0]): continue   # the tag's stem, before -<h8>-<slot>
    n += 1; tags.append(t)
print(n, ','.join(sorted(tags)) or '-')
PY
}
# lastrelook_notrun <PR> <h8>: rc 0 = the newest re-look record at the head (l6one<PR>[r-z] / cover<PR>[r-z]one) is notrun in state.db.
lastrelook_notrun() { local f; f=$(ls -t "$RR/launch/l6one$1"[r-z]"-$2-"*.json "$RR/launch/cover$1"[r-z]"one-$2-"*.json 2>/dev/null | head -n 1)
  [ -n "$f" ] || return 1; f=${f##*/}; python3 -I -c 'import json,os,sys; RS=json.loads(os.environ.get("AUTOONE_RSJ") or "null") or {}; sys.exit(0 if (RS.get(sys.argv[1]) or ["absent"])[0] == "notrun" else 1)' "${f%.json}"; }
# REFUSED AS A DRAFT IS NOT PLACED (L6's find, optimiser 24 Dec 2026): one_() writes the placed marker before the launcher runs, and the
# launcher then refuses a second row on a draft (REFUSE-DRAFT, nothing started). When the draft was made ready at the same head the marker
# still said "placed", so no row came until a re-look: #89330 lost 16 minutes, #89356 eight. A head whose launch output ends in a
# REFUSE-DRAFT with no DETACHED-LAUNCH after it has no row: its marker and re-look stamp go, and it is placed as a first look. Called only
# for a PR that is not a draft now. Off: AUTOONE_DRAFTMARK=0. In plain English: "refused" no longer counts as "done".
draft_unmark() { local m="$RR/launch/.autoone-$1-$2"
  [ "${AUTOONE_DRAFTMARK:-1}" = 1 ] && [ "$DRY" != 1 ] && [ -e "$m" ] && [ -r "$m.out" ] || return 0
  awk '/^REFUSE-DRAFT /{r = 1} /DETACHED-LAUNCH/{r = 0} /^DRAFT-UNMARK /{r = 0} END {exit !r}' "$m.out" || return 0
  pgrep -f -- "$(basename "$ROWS") l6one$1[a-z]* $3" > /dev/null && return 0   # another row of that look still waits for a slot
  echo "DRAFT-UNMARK $(date +%s)" >> "$m.out"; rm -f "$m" "$RR/launch/.autoone-relook-$1-$2"
  lg "DRAFT-UNMARK #$1 $2: its last launch was refused as a draft and it is ready now: placed as a first look"; }
relook_due() { local f="$RR/launch/.autoone-relook-$1-$2" t
  [ "${AUTOONE_RELOOK:-1}" = 1 ] && [ "${AUTOONE_V9:-1}" = 1 ] || return 1; t=$(cat "$f" 2>/dev/null)
  [[ "$t" =~ ^[0-9]+$ ]] || { date +%s > "$f"; return 1; }
  [ $(( $(date +%s) - t )) -ge "${AUTOONE_RELOOK_S:-600}" ]; }
# ONE CALLER PER CHANGE (optimiser 24 Dec 2026): one_() checks the placed marker (launch/.autoone-<PR>-<h8>) first and writes it only
# after the signer's dry read, so a hand call (auto-one.sh <PR> ..., rs-one.sh, a restack) and a sweep that met at the same change both
# placed its row: 24 twin rows from 23 Dec 03:49Z to 24 Dec 01:39Z, 6.65 row-hours, none in the 5 days before. The second caller now
# leaves (ONE-BUSY): the first is placing the row, and the next sweep looks again. fd 5 is closed for one_ and all it starts, so a row
# that waits hours never holds the lock (as fds 7 and 8, below). A dry read takes no lock; a lock file that cannot be opened = no lock,
# as before. Off: AUTOONE_ONELOCK=0. In plain English: only one launcher at a time may decide about a change.
one() { local r lk="$RR/launch/.autoone-one-${1//[^0-9]/}.lock"
  if [ "$DRY" = 1 ] || [ "${AUTOONE_ONELOCK:-1}" != 1 ] || ! { : >> "$lk"; } 2>/dev/null; then one_ "$@"; return; fi
  exec 5>> "$lk"; flock -n 5 || { exec 5>&-; lg "ONE-BUSY #$1 ${2:0:8}: another auto-one call is deciding about this change"; return 1; }
  one_ "$@" 5>&-; r=$?; exec 5>&-; return $r; }
one_() {  # one <PR> <head40> <base-branch> [<mergeable> <mergeStateStatus>]
  local p=$1 H=$2 bb=$3 h8=${2:0:8} mg=${4:-} ms=${5:-} gv o r S lab bm pm rl=0 rla= rp= st cs= x RSJ= cmdl= cmt= rsl= dfr= rline=
  [[ "$p" =~ ^[0-9]{3,6}$ ]] && [[ "$H" =~ ^[0-9a-f]{40}$ ]] || { lg "SKIP #$p bad args"; return 1; }
  st=l6one$p
  if [ "$DRY" != 1 ] && [ -e "$RR/launch/.autoone-$p-$h8" ]; then   # placed (or decided) once per head, unless a RELOOK is due
    relook_due "$p" "$h8" || return 0
    [ ! -e "$RR/launch/.autoone-stuck-$p-$h8" ] || return 0   # RELOOK v3.2 (2): RELOOK-STUCK was logged once; the owner has it
    rl=1; rp="RELOOK-NOTHING: "; rla=$(( $(date +%s) - $(cat "$RR/launch/.autoone-relook-$p-$h8") )); date +%s > "$RR/launch/.autoone-relook-$p-$h8"
  elif [ "$DRY" = 1 ] && [ "${AUTOONE_DRY_RELOOK:-0}" = 1 ] && [ "${AUTOONE_RELOOK:-1}" = 1 ] && [ "${AUTOONE_V9:-1}" = 1 ] && [ -e "$RR/launch/.autoone-$p-$h8" ]; then
    rl=1; rp="RELOOK-NOTHING: "; x=$(cat "$RR/launch/.autoone-relook-$p-$h8" 2>/dev/null); [[ "$x" =~ ^[0-9]+$ ]] && rla="$(( $(date +%s) - x ))s ago" || rla="never stamped (the next sweep starts the clock)"
    lg "DRY #$p $h8 RELOOK preview: marker present, last look ${rla} (due at ${AUTOONE_RELOOK_S:-600} s; age not applied in a dry read)"; x=; fi
  case "$bb" in main|integration/ExampleOrg-agents) ;; *) { [ "${AUTOONE_FILL_DRAFT:-0}" = 1 ] && [ -e "$RR/FILL-DRAFTS-STACKED" ]; } || { skip "$p" "$h8" "base '$bb' is not main or integration/ExampleOrg-agents (stacked: hand rows)"; return 1; };; esac   # L6 24 Dec: stacked drafts in the filler only (rr/FILL-DRAFTS-STACKED)
  # v11 (L6 12 Dec, XO 09:2xZ lift condition via coordinator): a head that cannot merge gets no row. GitHub's mergeable/mergeStateStatus
  # (from the sweep's one gh pr list; a single-head call asks gh pr view): CONFLICTING or DIRTY = SKIP. UNKNOWN (GitHub still
  # computing, usual right after a push) or an unreadable answer does not skip: the next sweep reads it again.
  if [ -z "$mg$ms" ]; then read -r mg ms < <(timeout 60 gh pr view "$p" -R ExampleOrg/sample_project --json mergeable,mergeStateStatus -q '"\(.mergeable) \(.mergeStateStatus)"' 2>/dev/null </dev/null); fi
  if [ "$mg" = CONFLICTING ] || [ "$ms" = DIRTY ]; then skip "$p" "$h8" "CONFLICTING (mergeable=$mg mergeStateStatus=$ms): no row until it is rebased"; return 1; fi
  gv=$(timeout 90 python3 "$RR/guest_gate.py" sha "$H" 2>/dev/null | head -n 1); case "$gv" in FLEET*|GUEST*) ;; *) skip "$p" "$h8" "guest_gate says ${gv:-nothing}: no row"; return 1;; esac
  # a hand launcher still waiting with this head (live-dup-check LIVE line) = a placement is under way: the hand placement wins
  # (a launcher that holds this head may also hold other PRs' rows: only LIVE lines naming THIS PR count)
  o=$(timeout 60 bash "$DUPCHK" "$h8" . 2>/dev/null); lv=$(grep '^LIVE' <<< "$o" | grep -E "(^|[^0-9])$p([^0-9]|$)")
  [ -z "$lv" ] || { skip "$p" "$h8" "live-dup-check: $(head -n 2 <<< "$lv" | tr '\n' ' ' | cut -c1-200)"; return 1; }
  RSJ=$(rowstate "$h8"); if [ -n "$RSJ" ]; then export AUTOONE_RSJ="$RSJ"; else unset AUTOONE_RSJ; fi
  [ "$rl" != 1 ] && [ -z "$RSJ" ] && grep -qE "(^| )l6one${p}[a-z]*-${h8}-" <<< "$o" && { skip "$p" "$h8" "live-dup-check: an l6one$p row is launched at this head"; return 1; }
  # RELOOK: an ended record does not block; a row still waiting on this box (its queue-X launcher names the head) does
  [ "$rl" != 1 ] || ! pgrep -f -- "queue-X-[A-Za-z0-9_.-]+\.sh .*$H" > /dev/null || { skip "$p" "$h8" "RELOOK-BUSY: a queue-X row launcher on this box still waits with this head"; return 1; }
  # COVERAGE (one build per head): what the head's launched rows already carry. A launch record at <h8> whose "sha" is this head
  # and whose args hold a step label counts for that step: T:rustfmt|, T:flutter-analyze|, T:frontend-unit|, T:analyze| (chat);
  # the named tests count when a named row ran (cover<PR>g1281, l6one/l6nr<PR>, or any "-named|" / "-lib|" step). l6one<PR> then
  # carries ONLY what is missing; nothing missing = no row (a SKIP "covered" line).
  # v9 (L6 12 Dec 09:2xZ, coordinator order after the 09:10Z duplicates): a record's "args" is the shell-quoted argv (printf %q:
  # T:rustfmt\|cargo\ fmt...), so v5-v7's literal grep for "T:<k>|" never matched a real record and 9 of 12 first placements
  # repeated hand steps. The args are now parsed like the shell does (python shlex.split) and each step token's label read as the
  # text between "T:" and its first "|". A record at this head that cannot be read or parsed makes the head SKIP (never a guess
  # that could place a duplicate). Tested on copies of real records (fixtures-real/: rows-run, gaterow, cover forms).
  CV=$(python3 -I - "$RR/launch" "$h8" "$H" "$p" <<'PY'
import glob, json, os, shlex, sys
d, h8, H, p = sys.argv[1:5]; have = set(); bad = []; RS = json.loads(os.environ.get('AUTOONE_RSJ') or 'null')
for f in sorted(glob.glob(os.path.join(d, '*-' + h8 + '-*.json'))):
    b = os.path.basename(f)
    try:
        r = json.load(open(f))
    except Exception:
        bad.append(b); continue
    if r.get('sha') != H:
        continue
    k = RS.get(b[:-5]) if RS is not None else None   # RELOOK item 2 (rowstate): an ended record counts for its green steps only
    k = None if k is None or k[0] in ('queued', 'running') else set(k[1])
    if k is None: have.add('@busy')
    if RS is not None and b.startswith('l6one' + p) and (k is None or k): have.add('@l6one')
    if b.startswith(('cover' + p + 'g1281-', 'l6one' + p, 'l6nr' + p)) and (k is None or k):
        have.add('named')
    try:
        toks = shlex.split(r.get('args') or '')
    except ValueError:
        bad.append(b); continue
    for t in toks:
        if t.startswith('T:') and '|' in t:
            lab = t[2:].split('|', 1)[0]
            if k is not None and lab not in k:
                continue
            if lab in ('rustfmt', 'flutter-analyze', 'frontend-unit', 'analyze'):
                have.add(lab)
            if lab.endswith(('-named', '-lib')):
                have.add('named')
            if lab.startswith('reader-'):
                have.add(lab)
if bad:
    print('UNREADABLE ' + ' '.join(bad[:3]))
else:
    print(' '.join(sorted(have)))
PY
)
  case "$CV" in UNREADABLE*) skip "$p" "$h8" "coverage: launch record(s) at this head could not be read: ${CV#UNREADABLE }"; return 1;; esac
  CV=" $CV"
  [ "$rl" != 1 ] && [[ "$CV " == *" @l6one "* ]] && { skip "$p" "$h8" "an l6one$p row at this head is queued, running or ran a step green"; return 1; }
  [ "$rl" = 1 ] && [[ "$CV " == *" @busy "* ]] && { skip "$p" "$h8" "RELOOK-BUSY: a launch record at this head has not ended (state.db)"; return 1; }
  # RELOOK v3 (b): instead of RELOOK-CAP, a re-look stops at AUTOONE_RELOOK_MANY (10) re-look rows or AUTOONE_HEAD_BUDGET (40) launches at
  # this head (headcount; unreadable = stop, never a guess that could place one more). Read before the signer is asked.
  if [ "$rl" = 1 ]; then local hc hn hm; hc=$(headcount "$p" "$h8" "$H"); read -r hn hm <<< "$hc"
    [[ "$hn" =~ ^[0-9]+$ && "$hm" =~ ^[0-9]+$ ]] || { skip -r "$p" "$h8" "RELOOK-BUDGET #$p $h8: launches unreadable (budget ${AUTOONE_HEAD_BUDGET:-40})"; return 1; }
    [ "$hm" -lt "${AUTOONE_RELOOK_MANY:-10}" ] || { skip -r "$p" "$h8" "RELOOK-MANY #$p $h8: $hm re-look rows; stopping for this head"; return 1; }
    [ "$hn" -lt "${AUTOONE_HEAD_BUDGET:-40}" ] || { skip -r "$p" "$h8" "RELOOK-BUDGET #$p $h8: $hn launches (budget ${AUTOONE_HEAD_BUDGET:-40})"; return 1; }
    # Captain 13 Dec 04:49Z (/blockers, "Remove the ceiling"): the per-head row ceiling is OFF by default (0 = no ceiling). What
    # still stops a head: RELOOK-MANY (10 automatic re-look rows) and the 40-launch budget just above, and rr/overbudget.sh (40).
    # AUTOONE_HEAD_CAP=<n> in the environment brings a ceiling of n back; the .bak restores the old default of 2.
    local hr htg hc2=${AUTOONE_HEAD_CAP:-0}; read -r hr htg <<< "$(headrows "$h8" "$H" "$p")"; [[ "$hr" =~ ^[0-9]+$ ]] || { hr=$hc2; htg=unreadable; }   # RELOOK v3.2 (1); unreadable = at the cap
    [ "$hc2" -le 0 ] || [ "$hr" -lt "$hc2" ] || { skip -r "$p" "$h8" "RELOOK-CAP #$p $h8: $hr rows ran at this head (cap $hc2, Captain: one build per PR head; counted: ${htg:--})"; return 1; }; fi
  export AUTOONE_HAVE="$CV "
  git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { [ "$DRY" = 1 ] || [ "${AUTOONE_FD_NOFETCH:-0}" = 1 ] || timeout 120 git -C "$G" fetch -q origin "$H" 2>/dev/null; }
  git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || { skip "$p" "$h8" "head not in the clone (fetch failed)"; return 1; }
  [ "$DRY" = 1 ] || [ "${AUTOONE_FD_NOFETCH:-0}" = 1 ] || timeout 120 git -C "$G" fetch -q origin "+refs/heads/$bb:refs/remotes/origin/$bb" 2>/dev/null
  # v11: MIGRATION-ORDER-BAD, pc-base's own check (/tmp/lane_six/pc-base.sh:16): the lowest 14-digit stamp of a migration the head adds
  # (a name under backend/migrations/ the base lacks) must be above the base's highest stamp. Not above = SKIP (it cannot land).
  bm=$(git -C "$G" ls-tree --name-only "origin/$bb" backend/migrations/ 2>/dev/null | sed "s#.*/##" | grep -oE "^[0-9]{14}" | sort | tail -n 1)
  pm=$(comm -13 <(git -C "$G" ls-tree --name-only "origin/$bb" backend/migrations/ 2>/dev/null | sort) <(git -C "$G" ls-tree --name-only "$H" backend/migrations/ 2>/dev/null | sort) | sed "s#.*/##" | grep -oE "^[0-9]{14}" | sort | head -n 1)
  if [ -n "$pm" ] && [ -z "$bm" ]; then skip "$p" "$h8" "MIGRATION-ORDER-UNKNOWN: base max unreadable (origin/$bb)"; return 1; fi
  # XO 12 Dec ~20:5xZ (observer direction, delegated): WINDOW-ONLY exemption (rr/window-migexempt.sh): a window PR's BAD stamps
  # pass only when each file is on integration byte-identical or pinned in rr/window-migexempt-edits.txt; logged WINDOW-EXEMPT.
  if [ -n "$pm" ] && ! [ "$pm" \> "$bm" ]; then
    local wx=; [ "$DRY" = 1 ] || [ "${AUTOONE_FD_NOFETCH:-0}" = 1 ] || timeout 120 git -C "$G" fetch -q origin "+refs/heads/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents" 2>/dev/null
    if wx=$(bash "$RR/window-migexempt.sh" "$G" "$p" "$H" "origin/$bb" 2>&1 </dev/null); then echo "$(date -u +%FT%TZ) NOTE #$p $h8 $wx" >> "$LOG"
    else skip "$p" "$h8" "MIGRATION-ORDER-BAD PR min $pm <= base max $bm"; return 1; fi
  fi
  mapfile -t S < <(steps "$p" "$H" "origin/$bb")
  if [ "${AUTOONE_V9:-1}" != 1 ] && [ ${#S[@]} = 0 ]; then skip "$p" "$h8" "no step missing (changes need none, or the launched rows carry:${CV:- nothing})"; [ "$DRY" = 1 ] || : > "$RR/launch/.autoone-$p-$h8"; return 1; fi
  if printf '%s\n' "${S[@]}" | grep -q '^AUTOONE-ERROR'; then skip "$p" "$h8" "$(printf '%s\n' "${S[@]}" | grep -m1 '^AUTOONE-ERROR')"; return 1; fi
  . "$RR/overbudget.sh"; if ob=$(l6_overbudget "$p" "l6one$p" 2>&1); then skip "$p" "$h8" "budget: $(tr '\n' ' ' <<< "$ob" | cut -c1-200)"; return 1; fi
  # v9 (STAGED, header): the signer's complete reasons -> one test row + one gate row; strip predicted; kept gates never stripped.
  local GT=() SAC= v9t pe= ge= wl
  if [ "${AUTOONE_V9:-1}" = 1 ]; then
    v9t=$(mktemp -d "${TMPDIR:-/tmp}/autoone-v9.XXXXXX")
    if [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && why_round "$p" "$H" "$bb" > "$v9t/why"; then lg "ROUND-LIST #$p $h8 $(head -n 1 "$v9t/why" | sed 's/^LOOK ok //'): the signer's reasons from its last complete round, no fresh grade"
    else why_read "$p" "$H" > "$v9t/why"; fi; wl=$(grep -m1 '^LOOK ' "$v9t/why")   # L6 23 Dec: why_round (rr/PLACE-FROM-ROUND), else the grade as before
    if [ "$rl" = 1 ]; then o=   # RELOOK: the signer must still refuse, with nothing running or queued at the head
      [[ "$wl" == "LOOK ok"* ]] || o="RELOOK-NOTHING: the signer's reasons could not be read (${wl:-no answer})"
      grep -q '^WHY R: still running/queued' "$v9t/why" && o="RELOOK-BUSY: the signer reads a row at this head as running or queued"
      grep -q '^WHY ' "$v9t/why" || o=${o:-"RELOOK-NOTHING: the signer gives no reason at this head"}
      [ -z "$o" ] || { rm -rf "$v9t"; skip "$p" "$h8" "$o"; return 1; }; fi
    if [[ "$wl" != "LOOK ok"* ]]; then lg "WHY-UNREAD #$p $h8 ${wl:-no answer from the signer}: v8 steps only, no gate row"
    else
      cv9 "$p" "$h8" "$H" > "$v9t/carry"; printf '%s\n' "${S[@]}" > "$v9t/steps"
      AUTOONE_SAC_DIR=$([ "$DRY" = 1 ] && echo "$v9t" || echo "$RR/launch") v9_plan "$p" "$H" "origin/$bb" "$h8" "$v9t/why" "$v9t/carry" "$v9t/steps" > "$v9t/plan"
      if [ $? != 0 ] || grep -qvE '^(STEP|GATE|KEEP|SAC|NOTE|CMDL|RSN) ' "$v9t/plan"; then lg "PLAN-ERROR #$p $h8 $(grep -vE '^(STEP|GATE|KEEP|SAC|NOTE|CMDL|RSN) ' "$v9t/plan" | tail -n 1 | cut -c1-200): v8 steps only, no gate row"
        [ "$rl" != 1 ] || { rm -rf "$v9t"; skip "$p" "$h8" "RELOOK-NOTHING: PLAN-ERROR"; return 1; }
      else
        mapfile -t S < <(sed -n 's/^STEP //p' "$v9t/plan"); mapfile -t GT < <(sed -n 's/^GATE //p' "$v9t/plan"); cmt=$(sed -n 's/^CMDL //p' "$v9t/plan" | tr '\n' ' '); SAC=$(sed -n 's/^SAC \([^ ]*\) .*/\1/p' "$v9t/plan" | head -n 1); rsl=$(grep '^RSN ' "$v9t/plan")
        lg "WHY #$p $h8 ${wl#LOOK ok }: test steps ${#S[@]}, gate tokens ${#GT[@]}; kept per PR: $(sed -n 's/^KEEP //p' "$v9t/plan" | tr '\n' ' ')${SAC:+; strip list $SAC ($(sed -n 's/^SAC [^ ]* //p' "$v9t/plan") rule(s) not applied)}"
        while IFS= read -r wl; do lg "NOTE #$p $h8 ${wl#NOTE }"; done < <(grep '^NOTE ' "$v9t/plan")
      fi
    fi
    # (3) the real strip, before any slot is picked: a row it would empty is not placed
    if [ ${#S[@]} -gt 0 ]; then L6_SAC_LIST=${SAC:-${L6_SAC_LIST:-}} strip_predict "$p" "l6one$p l6one$p #$p" "$H" rows "${S[@]}"; [ $? = 3 ] && { pe="l6one$p (${#S[@]} step(s))"; S=(); }; fi
    if [ ${#GT[@]} -gt 0 ] && [ ! -e "${AUTOONE_ONEROW_SWITCH:-$RR/COVER-ONE-ROW}" ]; then lg "NOTE #$p $h8 rr/COVER-ONE-ROW is absent: no gate row from auto-one (coversplit would split it); autocover places ${GT[*]}"; GT=(); fi
    if [ ${#GT[@]} -gt 0 ]; then L6_SAC_LIST=${SAC:-${L6_SAC_LIST:-}} strip_predict "$p" "cover${p}one cover${p}one #$p" "$H" gates "${GT[@]}"; [ $? = 3 ] && { ge="cover${p}one (${GT[*]})"; GT=(); }; fi
    # A197 (L6 18 Dec 2026; XO 23:1xZ, L9's trace of #87467 786c9119): the v9 plan counted its one planned test step as covering
    # sample_project-api (no FEATURE-GATE label at --from-head), then the strip emptied that step (STRIP-EMPTY-PREDICTED 22:26:28Z)
    # and nothing was placed, although the signer still refused on FEATURE-GATE. featgate-rows.py --missing on the signer's own
    # record named the row that cleared it (sample_project-api[embedded-frontend], placed by hand). So: when the strip empties the
    # test row and a signer reason still says FEATURE-GATE, ask --missing for the label and place its gated-rows.tsv step (the
    # same step gated() builds), unless a launch record at this head already carries that label (cv9 LAB). Off: AUTOONE_FG_AFTERSTRIP=0.
    if [ -n "$pe" ] && [ "${AUTOONE_FG_AFTERSTRIP:-1}" != 0 ] && grep -q '^WHY .*FEATURE-GATE' "$v9t/why" 2>/dev/null; then
      local fgl fgs
      fgl=$(${AUTOONE_FEATGATE:-python3 -I $RR/featgate-rows.py} "$p" "$H" --missing "${AUTOONE_FGM_JSON:-/var/tmp/lane-nine/feature-gate-missing.json}" 2>/dev/null | sed -n 's/^FG-LABEL //p' | head -n 1)
      if [ ! -e "$RR/PER-PR-GATED-ON" ]; then lg "NOTE #$p $h8 A197: per-PR gated rows off (Captain 21:25 AEDT); T:${fgl:-none} not placed"; fgl=
      elif [ -z "$fgl" ]; then lg "NOTE #$p $h8 A197: the strip emptied the test row; featgate-rows --missing names no label"
      elif grep -qxF "LAB $fgl" "$v9t/carry" 2>/dev/null; then lg "NOTE #$p $h8 A197: T:$fgl is carried at this head (a launch record runs or ran it green)"
      else
        fgs=$(python3 -I -c 'import sys
lab, f = sys.argv[1], sys.argv[2]
for l in open(f):
    c = l.rstrip("\n").split("\t")
    if not l.startswith("#") and len(c) >= 3 and c[1].strip() == lab:
        print("T:" + lab + "|( " + c[2].strip().replace("$TL", "@TL@") + " )"); break' "$fgl" "${AUTOONE_GATED_TSV:-$RR/gated-rows.tsv}" 2>/dev/null)
        if [ -z "$fgs" ]; then lg "NOTE #$p $h8 A197: T:$fgl is not in gated-rows.tsv (hand row)"
        else S=("$fgs"); L6_SAC_LIST=${SAC:-${L6_SAC_LIST:-}} strip_predict "$p" "l6one$p l6one$p #$p" "$H" rows "${S[@]}"
          if [ $? = 3 ]; then S=(); lg "NOTE #$p $h8 A197: the strip would empty the gated step T:$fgl too"
          else pe=; lg "FEATURE-GATE-AFTERSTRIP #$p $h8 T:$fgl: the strip emptied the planned test row and the signer still refuses on FEATURE-GATE; featgate-rows --missing names this gated step: placed in l6one$p"; fi
        fi
      fi
    fi
    # AUTOONE-UNPLACEABLE (L6 15 Dec; observer 14:44 AEDT wording): the strip emptied a row while the signer still refuses, so
    # what the signer wants is a step auto-one cannot place (#86817 85951a7d: sample_project-storage --lib under monoio-storage). Said
    # ONCE per PR head, in auto-one.log and rr/AUTOONE-UNPLACEABLE.log (L6's watcher forwards it to L6 and the lane).
    if [ -n "$pe$ge" ] && [[ "$wl" == "LOOK ok verdict=REFUSE"* || "$(grep -m1 '^LOOK ' "$v9t/why" 2>/dev/null)" == "LOOK ok verdict=REFUSE"* ]] && [ ! -e "$RR/launch/.autoone-unplaceable-$p-$h8" ]; then
      local un; un=$(grep '^WHY ' "$v9t/why" 2>/dev/null | grep -v '^WHY R: still running' | head -n 3 | sed 's/^WHY //' | cut -c1-200 | paste -sd ';' -)
      lg "AUTOONE-UNPLACEABLE #$p $h8: the signer still wants ${un:-a step it does not name} and auto-one has no row for it; a person must place it"
      if [ "$DRY" != 1 ]; then : > "$RR/launch/.autoone-unplaceable-$p-$h8"
        echo "$now AUTOONE-UNPLACEABLE #$p $h8: the signer still wants ${un:-a step it does not name} and auto-one has no row for it; a person must place it" >> "$RR/AUTOONE-UNPLACEABLE.log"; fi
    fi
    rm -rf "$v9t"
    if [ ${#S[@]} = 0 ] && [ ${#GT[@]} = 0 ]; then
      if [ -n "$pe$ge" ]; then skip "$p" "$h8" "${rp}STRIP-EMPTY-PREDICTED: the strip would empty ${pe}${pe:+${ge:+ and }}${ge}: nothing placed"
      else skip "$p" "$h8" "${rp}no step or gate missing (changes need none, or the launched rows carry:${CV:- nothing})"; fi
      [ "$DRY" = 1 ] || [ "$rl" = 1 ] || : > "$RR/launch/.autoone-$p-$h8"; return 1; fi
    [ -z "$pe$ge" ] || lg "STRIP-EMPTY-PREDICTED #$p $h8 ${pe}${pe:+${ge:+ and }}${ge}: that row is not placed"
  fi
  # FIRST-LOOK CAP (v3.3, L6 13 Dec, XO 17:1xZ under the standing ruling; Captain 12 Dec 07:22Z "one build per PR head"). A first
  # look (a new head, or a draft turned READY) used to ignore rows that already ran there (#86355 002730f6: a draft row ran, then the
  # READY first look placed l6one + cover: 3, then a hand row: 4). It now counts them (headrows: launch records at the head whose
  # state.db state is not notrun; unreadable = at the cap) AFTER the signer's still-uncovered steps are known (S, GT above), so a cap
  # never strands a PR silently:
  #   >= AUTOONE_HEAD_CAP (2): nothing placed; the uncovered steps are logged once as "CAP-HIT #<PR> <h8> <steps> :: ..." for the
  #                            owner and L9.
  #   cap-1 (1): ONE row: the test row (or, with no test step missing, the gate row); gates that must wait are logged as CAP-HIT.
  #   0: unchanged (test row + gate row = 2).
  if [ "$rl" != 1 ]; then local fr ftg fc=${AUTOONE_HEAD_CAP:-0} fm; read -r fr ftg <<< "$(headrows "$h8" "$H" "$p")"; [[ "$fr" =~ ^[0-9]+$ ]] || { fr=$fc; ftg=unreadable; }
    if [ "$fc" -gt 0 ] && [ "$fr" -ge "$fc" ]; then fm=$(printf '%s ' "${S[@]%%|*}" "${GT[@]}"); unset AUTOONE_RSJ
      skip -r "$p" "$h8" "CAP-HIT #$p $h8 ${fm% } :: $fr rows ran or wait at this head (cap $fc, Captain: one build per PR head; counted: ${ftg:--}); the owner and L9 decide"; return 1
    elif [ "$fc" -gt 0 ] && [ "$fr" -ge $((fc - 1)) ] && [ ${#S[@]} -gt 0 ] && [ ${#GT[@]} -gt 0 ]; then
      lg "CAP-HIT #$p $h8 ${GT[*]} :: $fr row ran or waits at this head; the test row takes the last place under the cap $fc (Captain: one build per PR head); the owner and L9 decide on these gates"; GT=(); fi; fi
  lab=$(printf '%s ' "${S[@]%%|*}")
  # RELOOK v3 (b, c) (RELOOK-CAP removed): ONE row per re-look, every missing piece of its kind in it; a test step and a gate cannot
  # share a row, so with both missing the test row goes now and the gates wait for the next look. A new stem letter after the PR
  # number (the signer's twin form), unused at this head, per row kind: l6one<PR>r..z, cover<PR>r..zone.
  if [ "$rl" = 1 ]; then local k_ ks_=()
    if [ ${#S[@]} -gt 0 ] && [ ${#GT[@]} -gt 0 ]; then dfr="${GT[*]}"; GT=(); fi
    st=; cs=
    if [ ${#S[@]} -gt 0 ]; then for x in r s t u v w x y z; do compgen -G "$RR/launch/l6one$p$x-$h8-*" > /dev/null || { st=l6one$p$x; break; }; done
      [ -n "$st" ] || { skip "$p" "$h8" "RELOOK-NOTHING: stems l6one${p}r..z all used at this head"; return 1; }; ks_=("${S[@]%%|*}")
    else for x in r s t u v w x y z; do compgen -G "$RR/launch/cover$p${x}one-$h8-*" > /dev/null || { cs=cover$p$x; break; }; done
      [ -n "$cs" ] || { skip "$p" "$h8" "RELOOK-NOTHING: stems cover${p}r..zone all used at this head"; return 1; }; ks_=("${GT[@]}"); st=l6one$p; fi
    rline="RELOOK #$p $h8 ${ks_[*]} :: $(for k_ in "${ks_[@]}"; do awk -F'\t' -v k="RSN $k_" '$1 == k {print $2; exit}' <<< "$rsl"; done | awk 'NF && !s[$0]++ {o = o (n++ ? " | " : "") $0} END {print o}' | cut -c1-600)"
  fi
  if [ "$rl" = 1 ] && [ -n "$rline" ]; then local prv_   # RELOOK v3.2 (2) RELOOK-STUCK
    prv_=$(grep -F " RELOOK #$p $h8 " "$LOG" 2>/dev/null | tail -n 1 | sed -E 's/^[^ ]+ RELOOK #[0-9]+ [0-9a-f]+ //; s/ :: .*//')
    if [ -n "$prv_" ] && [ "$prv_" = "${ks_[*]}" ] && lastrelook_notrun "$p" "$h8"; then
      [ "$DRY" = 1 ] || : > "$RR/launch/.autoone-stuck-$p-$h8"; unset AUTOONE_RSJ
      skip -r "$p" "$h8" "RELOOK-STUCK #$p $h8 ${ks_[*]} :: ${rline#* :: }"; return 1; fi; fi
  unset AUTOONE_RSJ
  if [ "$DRY" = 1 ]; then
    [ -z "$rline" ] || lg "DRY $rline"; [ -z "$dfr" ] || lg "DRY #$p $h8 RELOOK one row per look: gates $dfr wait for the next look"
    [ ${#S[@]} = 0 ] || { lg "DRY #$p $h8 would place $st ($bb): ${lab% }"; printf '  %s\n' "${S[@]}" | cut -c1-2000; }
    [ ${#GT[@]} = 0 ] || lg "DRY #$p $h8 would place ${cs:-cover$p}one ($bb) gates: ${GT[*]}${SAC:+ (L6_SAC_LIST=$SAC)}"
    return 0; fi
  if [ "$rl" = 1 ]; then lg "$rline"; [ -z "$dfr" ] || lg "NOTE #$p $h8 RELOOK one row per look: gates $dfr wait for the next look (a test step and a gate cannot share a row)"; fi
  echo "PLACED $(date +%s) ${lab% }${GT[*]:+ GATES ${GT[*]}}" > "$RR/launch/.autoone-$p-$h8"; rm -f "$RR/launch/.autoone-skip-$p-$h8"   # autocover reads the labels (named-cover skip)
  # L6 13 Dec (Captain 22:45 AEDT 'Yes, build it', XO): critical-row start order. Both rows placed for a PR whose base is main
  # carry SLOTPICK_CRIT=1 in their env (slotdefault records SLOTPICK_* in the launch record, so a mover relaunch keeps it):
  # slotpick ranks the row ahead of ordinary waiters (order only; PACE, the gap, the charge and LOAD-HOLD apply unchanged).
  # L6 13 Dec 12:3xZ (XO YES, within the Captain's start order: rows for NUMBERED int/main reds): a PR listed in rr/crit-prs.txt
  # (one "<PR> # int red #N" per line; the entry comes off when its red closes) is critical too, whatever its base. Missing,
  # empty or unreadable file = no PR listed; a line whose first word is not exactly the PR number never matches.
  local cr=; [ "$bb" = main ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && cr=1   # FILL-DRAFTS: a draft row is never critical (lowest class)
  [ -z "$cr" ] && [ "${AUTOONE_FILL_DRAFT:-0}" != 1 ] && [ -r "$RR/crit-prs.txt" ] && awk -v p="$p" '$1 == p {f = 1} END {exit !f}' "$RR/crit-prs.txt" 2>/dev/null && cr=1
  if [ ${#S[@]} -gt 0 ]; then
  local fdf=; [ "${AUTOONE_FILL_DRAFT:-0}" = 1 ] && fdf="$p:$H"   # L6 23 Dec (observer, narrow flag): headgate l6_draftone passes this filler row only
  SLOTPICK_TAGHINT="$st #$p" SLOTPICK_DB=1 L6_ENV_U=1 env -u L6_FILL_DRAFT ${SAC:+"L6_SAC_LIST=$SAC"} ${cr:+"SLOTPICK_CRIT=1"} ${fdf:+"L6_FILL_DRAFT=$fdf"} setsid bash "$ROWS" "$st" "$H" "${S[@]}" >> "$RR/launch/.autoone-$p-$h8.out" 2>&1 < /dev/null 7>&- 8>&- &
  # v6: 7>&- 8>&-: the row waits hours for a slot; it must not hold the sweep lock (fd 7) or a PR lock (fd 8). v5 left fd 7 open in
  # l6one16313's rows-run (08:48:58Z), so every later sweep's flock -n failed silently.
  lg "PLACED #$p $h8 $st ($bb, pid $!${cr:+, critical}): ${lab% }"; fi
  # v9 the gate row: autocover's own form (queue-X-coversplit.sh, one row cover<PR>one) under autocover's per-PR lock, held by the
  # waiting row as cover_finish holds it, so no autocover pass covers the same gates while it waits; the held marker makes autocover
  # ask again once it ends (gates the arm adds later). A lock already held = autocover is covering this PR: no second row.
  # RELOOK item 1: a token from the signer's "needs a green self-test row" reason (v9_plan CMDL) needs its row labelled
  # T:<name>+self-test with one GATE-CMD line: gaterow does that only with L6_GATEROW_CMDLINE=1 (queue-X-gaterow.sh:341). An arm's
  # own "+--self-test" token (A: arm CB) is not flagged: the flag would relabel its step away from the T:<name> the arm credits.
  for x in $cmt; do [[ " ${GT[*]} " == *" $x "* ]] && cmdl=1; done
  if [ ${#GT[@]} -gt 0 ]; then
    o=$( ( exec 8>"$RR/launch/.autocover-$p.lock"; flock -n 8 || { echo BUSY; exit 0; }; : > "$RR/launch/.autocover-held-$p-$h8"
      L6_TAGSFX="#$p" WCG_CALLER=cover SLOTPICK_HOLD_WAIT_S=${AUTOONE_GATE_WAIT_S:-14400} env ${SAC:+"L6_SAC_LIST=$SAC"} ${cmdl:+"L6_GATEROW_CMDLINE=1"} ${cr:+"SLOTPICK_CRIT=1"} setsid bash "${AUTOONE_COVERSPLIT:-$RR/queue-X-coversplit.sh}" "$p" "$H" "${GT[*]}" ${cs:+"$cs"} >> "$RR/launch/.autoone-gate-$p-$h8.out" 2>&1 < /dev/null 7>&- &
      echo "pid $!" ) 7>&- )
    if [ "$o" = BUSY ]; then lg "GATE-ROW-SKIP #$p $h8: autocover holds launch/.autocover-$p.lock (a cover is launching): its pass places ${GT[*]}"
    else lg "PLACED #$p $h8 ${cs:-cover$p}one ($bb, $o${cr:+, critical}) gates: ${GT[*]}${SAC:+ (L6_SAC_LIST=$SAC)}"; fi; fi
  return 0; }
# FILL-DRAFTS (optimiser 23 Dec 2026, STAGED for L6; the Captain 01:06:50Z "why aren't all the slots full?!" and 01:09:40Z "you need
# to be filling 100% of the slots ... Make it happen"; the observer's conditions 12:14 AEDT). auto-one.sh --fill-drafts (or
# --fill-drafts-list: print the choice, place nothing) places the normal l6one row (and its cover row) for DRAFT heads, only:
#   rr/FILL-DRAFTS exists (absent = off; undo: rm it);
#   no launch is waiting at the picker (rr/slotpick-waiters.tsv: no line seen in the last 180 s), so no READY or CRIT row waits;
#   free slots on worker_b (kept = 32 minus rr/SLOTS-RETIRED, minus the event store's running rows) above the reserve of 4
#   (AUTOONE_FD_RESERVE): at most free-4 drafts, and at most AUTOONE_FD_MAX (4) a pass;
#   a draft head unmoved for AUTOONE_FD_STILL_S (1200 s): launch/.autoone-fdseen-<PR> keeps "<head40> <first seen epoch>";
#   base main or integration/ExampleOrg-agents, and every guard of one() (marker once per head, live-dup-check, guest gate,
#   CONFLICTING, coverage: only what the head's rows lack). AUTOONE_FILL_DRAFT=1 makes one() place the rows NOT critical, so
#   they rank as ordinary rows. Runs under its own lock (launch/.autoone-fd.lock), never the sweep's.
# fdstamp <PR> <head40>: the filler's skip stamp (see the chooser) plus one log line with one()'s own reason for that head.
fdstamp() { echo "$2 $(date +%s)" > "$RR/launch/.autoone-fdskip-$1"; lg "FILL-DRAFTS skip-stamp #$1 ${2:0:8} for ${AUTOONE_FD_SKIP_S:-1800} s: $(head -c 200 "$RR/launch/.autoone-skip-$1-${2:0:8}" 2>/dev/null || echo 'one() returned non-0 (no reason file)')"; }
if [ "${1:-}" = --fill-drafts ] || [ "${1:-}" = --fill-drafts-list ]; then
  [ -e "$RR/FILL-DRAFTS" ] || exit 0
  ls_only=; [ "$1" = --fill-drafts-list ] && ls_only=1
  exec 6> "$RR/launch/.autoone-fd.lock"; flock -n 6 || { lg "FILL-DRAFTS busy: another pass holds launch/.autoone-fd.lock"; exit 0; }
  t0=$(date +%s)
  wt=$(awk -v n="$t0" '{split($0, a, "|"); split(a[2], f, "\t"); if (f[4] ~ /^[0-9]+$/ && n - f[4] <= 180) c++} END {print c + 0}' "$RR/slotpick-waiters.tsv" 2>/dev/null)
  [ "${wt:-1}" = 0 ] || { [ -n "$ls_only" ] && echo "FILL-DRAFTS none: ${wt:-?} launch(es) waiting at the picker"; exit 0; }
  ret=$(sed 's/#.*//' "$RR/SLOTS-RETIRED" 2>/dev/null | wc -w)
  run=$(python3 -I -c 'import sqlite3, sys; c = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True, timeout=10); print(c.execute("select count(*) from rows where state=\"running\" and host=\"worker_b\"").fetchone()[0])' "${AUTOONE_STATE_DB:-$HOME/train-v3/state.db}" 2>/dev/null)
  [[ "$run" =~ ^[0-9]+$ ]] || { lg "FILL-DRAFTS none: the event store could not be read"; exit 0; }
  free=$(( 64 - ret - run )); room=$(( free - ${AUTOONE_FD_RESERVE:-4} )); mx=${AUTOONE_FD_MAX:-8}; [ "$room" -le "$mx" ] || room=$mx
  [ "$room" -ge 1 ] || { [ -n "$ls_only" ] && echo "FILL-DRAFTS none: $free free, reserve ${AUTOONE_FD_RESERVE:-4}"; exit 0; }
  l=$(timeout 90 gh pr list -R ExampleOrg/sample_project --state open --draft --limit 300 --json number,baseRefName,headRefOid,mergeable,mergeStateStatus -q '.[] | "\(.number) \(.baseRefName) \(.headRefOid) \(.mergeable) \(.mergeStateStatus)"' 2>/dev/null)
  [ -e "$RR/FILL-DRAFTS-STACKED" ] && l=$(printf '%s\n' "$l" | sort -n)   # stacked fill: oldest first
  [ -n "$l" ] || { lg "FILL-DRAFTS none: the open draft list could not be read"; exit 0; }
  fpar=; [ -e "$RR/FILL-PAR" ] && [ -z "$ls_only" ] && fpar=1; FC=(); FP=()
  k=0; while read -r p bb H mg ms; do [ -n "$p" ] || continue; [ -n "$fpar" ] || [ "$k" -lt "$room" ] || break
    # L6 24 Dec (XO, the Captain's "spare slots are filled"): with rr/FILL-DRAFTS-STACKED a draft stacked on another branch is filled too
    # (its row tests its head alone; ordinary class, so never ahead of a CRIT or READY row). Undo: rm rr/FILL-DRAFTS-STACKED.
    case "$bb" in main|integration/ExampleOrg-agents) ;; *) [ -e "$RR/FILL-DRAFTS-STACKED" ] || continue;; esac
    [[ "$p" =~ ^[0-9]{3,6}$ ]] && [[ "$H" =~ ^[0-9a-f]{40}$ ]] || continue
    sf="$RR/launch/.autoone-fdseen-$p"; sh=; se=; [ -r "$sf" ] && read -r sh se < "$sf"
    if [ "$sh" != "$H" ] || ! [[ "${se:-}" =~ ^[0-9]+$ ]]; then [ -n "$ls_only" ] || echo "$H $t0" > "$sf"; continue; fi
    [ $(( t0 - se )) -ge "${AUTOONE_FD_STILL_S:-1200}" ] || continue
    [ ! -e "$RR/launch/.autoone-$p-${H:0:8}" ] || continue   # placed (or decided) once per head
    # L6 23 Dec (XO via coordinator, after FILL-PAR picked the same 6 dead heads every minute): a head whose one() returned non-0 has
    # a skip stamp, launch/.autoone-fdskip-<PR> = "<head40> <epoch>"; the chooser passes over it for AUTOONE_FD_SKIP_S (1800 s) or until
    # the head moves. one()'s own reason stays in launch/.autoone-skip-<PR>-<h8> (skip() logs it once per head) and in the stamp's log line.
    kf="$RR/launch/.autoone-fdskip-$p"; ks=; ke=; [ -r "$kf" ] && read -r ks ke < "$kf"
    [ "$ks" = "$H" ] && [[ "${ke:-}" =~ ^[0-9]+$ ]] && [ $(( t0 - ke )) -lt "${AUTOONE_FD_SKIP_S:-1800}" ] && continue
    if [ -n "$ls_only" ]; then echo "FILL-DRAFTS would place #$p ${H:0:8} ($bb), head still $(( t0 - se )) s"; k=$((k + 1)); continue; fi
    if [ -n "$fpar" ]; then FC+=("$p $bb $H ${mg:--} ${ms:--} $(( t0 - se ))"); continue; fi
    lg "FILL-DRAFTS #$p ${H:0:8} ($bb): $free free, $wt waiting, head still $(( t0 - se )) s"
    if AUTOONE_FILL_DRAFT=1 one "$p" "$H" "$bb" "${mg:-}" "${ms:-}" < /dev/null; then k=$((k + 1)); FP+=("$p $H"); else fdstamp "$p" "$H"; fi
  done <<< "$l"
  # L6 23 Dec (optimiser order; installs as built, observer after) FILL-PAR: with rr/FILL-PAR present the pass above only CHOOSES up to
  # room heads (same checks, same order), then: the clone fetches run HERE, serially, once (each head that is missing, then each base,
  # then integration), because one()'s own fetches write refs and FETCH_HEAD in the shared sample_project6 clone and must never run 6 at a
  # time (MEMORY: no hand fetch race in sample_project6); then one() runs for every chosen head at once, each in its own subshell with
  # AUTOONE_FD_NOFETCH=1 (one() skips its fetches) and fds 6/7/8 closed, and the pass waits for all of them. k = the children that
  # returned 0. Absent rr/FILL-PAR = the serial loop above, as before. Undo: rm rr/FILL-PAR.
  # FILL-PAR v2 (L6 23 Dec, XO via coordinator): the chooser above lists EVERY eligible head (stamped heads left out); the pass then
  # starts them in rounds of (room - placed so far), waits for each round, stamps the ones that returned non-0, and starts the next
  # round while room remains and heads remain (so one pass walks past dead heads the way the serial loop did), at most
  # AUTOONE_FD_ROUNDS_S (480 s) after the pass began. k = the children that returned 0.
  if [ -n "$fpar" ] && [ ${#FC[@]} -gt 0 ]; then local_bb=" "; k=0; i=0; st0=0; rd=0
    while [ "$k" -lt "$room" ] && [ "$i" -lt ${#FC[@]} ] && [ $(( $(date +%s) - t0 )) -lt "${AUTOONE_FD_ROUNDS_S:-480}" ]; do
      B=("${FC[@]:i:room-k}"); i=$(( i + ${#B[@]} )); rd=$((rd + 1)); pids=()
      for c in "${B[@]}"; do read -r p bb H mg ms sa <<< "$c"
        git -C "$G" cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C "$G" fetch -q origin "$H" 2>/dev/null
        [[ "$local_bb" == *" $bb "* ]] || { timeout 120 git -C "$G" fetch -q origin "+refs/heads/$bb:refs/remotes/origin/$bb" 2>/dev/null; local_bb+="$bb "; }
        lg "FILL-DRAFTS #$p ${H:0:8} ($bb): $free free, $wt waiting, head still $sa s (FILL-PAR round $rd)"; done
      [[ "$local_bb" == *" integration/ExampleOrg-agents+ "* ]] || { timeout 120 git -C "$G" fetch -q origin "+refs/heads/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents" 2>/dev/null; local_bb+="integration/ExampleOrg-agents+ "; }
      lg "FILL-PAR round $rd starting ${#B[@]} at once: $(for c in "${B[@]}"; do printf '#%s ' "${c%% *}"; done)"
      for c in "${B[@]}"; do read -r p bb H mg ms sa <<< "$c"; [ "$mg" = - ] && mg=; [ "$ms" = - ] && ms=
        ( AUTOONE_FILL_DRAFT=1 AUTOONE_FD_NOFETCH=1 one "$p" "$H" "$bb" "$mg" "$ms" < /dev/null ) 6>&- 7>&- 8>&- & pids+=("$!:$p:$H"); done
      ok=0; for x in "${pids[@]}"; do y=${x#*:}; if wait "${x%%:*}"; then ok=$((ok + 1)); FP+=("${y%%:*} ${y#*:}"); else fdstamp "${y%%:*}" "${y#*:}"; fi; done
      k=$((k + ok)); st0=$((st0 + ${#B[@]})); lg "FILL-PAR round $rd done: ${#B[@]} started, $ok returned 0 ($k of room $room placed; $(( ${#FC[@]} - i )) eligible left)"; done
    lg "FILL-PAR done: $st0 started in $rd round(s), $k returned 0"; fi
  # L6 23 Dec (same order; data: launch/.autoone-18864-24472908 and .autoone-18924-2fcbe66b written at the unit's own Finished minute,
  # 02:28:03Z and 02:21:55Z, .out empty, no state.db row): this pass runs as a oneshot unit with KillMode=control-group, so when the
  # pass exits systemd kills every row launcher it started that had not yet reached DETACHED-LAUNCH (the last head of each pass was
  # lost, and its marker then kept it from ever being placed again). The pass now waits (at most AUTOONE_FD_DETACH_WAIT_S, 420 s; 0 =
  # do not wait) while a row launcher for a head it placed is still running, and logs any it leaves behind.
  dw=${AUTOONE_FD_DETACH_WAIT_S:-420}; dt=$(( $(date +%s) + dw ))
  while [ "$dw" -gt 0 ] && [ ${#FP[@]} -gt 0 ]; do lv=
    for x in "${FP[@]}"; do pgrep -f -- "$(basename "$ROWS") l6one${x%% *}[a-z]* ${x#* }" > /dev/null && lv+="#${x%% *} "; done
    [ -n "$lv" ] || break
    [ "$(date +%s)" -lt "$dt" ] || { lg "FILL-DRAFTS detach wait ended after $dw s with launcher(s) still waiting: $lv(they stop with this pass)"; break; }
    sleep 5; done
  exit 0; fi
if [ "${1:-}" = --sweep ]; then
  l=$(timeout 90 gh pr list -R ExampleOrg/sample_project --state open --limit 1000 --json number,isDraft,baseRefName,headRefOid,mergeable,mergeStateStatus -q '.[] | "\(.number) \(.isDraft) \(.baseRefName) \(.headRefOid) \(.mergeable) \(.mergeStateStatus)"' 2>/dev/null) || { lg "SWEEP could not read the open PR list"; exit 0; }
  # v9 (5) READY: the PRs that were drafts at the previous sweep and are ready now go first (ahead of the cap)
  if [ "${AUTOONE_V9:-1}" = 1 ]; then pf="$RR/launch/.autoone-drafts.prev"; rdy=
    [ -r "$pf" ] && rdy=$(awk 'NR == FNR {d[$1] = 1; next} $2 == "false" && d[$1] {printf "%s ", $1}' "$pf" - <<< "$l")
    [ "$DRY" = 1 ] || { awk '$2 == "true" {print $1}' <<< "$l" > "$pf.new" && mv -f "$pf.new" "$pf"; }
    if [ -n "$rdy" ]; then lg "READY ${rdy% }: a draft at the last sweep, ready now: first in this sweep"
      l=$(awk -v r=" $rdy" 'index(r, " " $1 " ") {print; next} {o[++n] = $0} END {for (i = 1; i <= n; i++) print o[i]}' <<< "$l"); fi; fi
  n=0; while read -r p d bb H mg ms; do [ -n "$p" ] || continue; [ "$d" = false ] || continue   # drafts get nothing (rule 1)
    [ "$n" -lt "${AUTOONE_MAX_PER_SWEEP:-12}" ] || { lg "SWEEP cap ${AUTOONE_MAX_PER_SWEEP:-12} reached: the rest next sweep"; break; }
    draft_unmark "$p" "${H:0:8}" "$H"
    if [ "$DRY" != 1 ] && [ -e "$RR/launch/.autoone-$p-${H:0:8}" ] && ! relook_due "$p" "${H:0:8}"; then continue; fi
    one "$p" "$H" "$bb" "${mg:-}" "${ms:-}" < /dev/null && { [ "$DRY" = 1 ] || n=$((n + 1)); }
  done <<< "$l"; exit 0; fi
[ $# = 3 ] || [ $# = 5 ] || { echo "usage: auto-one.sh --sweep | --fill-drafts[-list] | <PR> <head40> <base-branch> [<mergeable> <mergeStateStatus>]"; exit 2; }
one "$@"
