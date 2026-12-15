#!/bin/bash
# STAGED (L6 12 Dec 07:2xZ): the PRE-CUT FULL RUN template (the 2538 form, XO 11 Dec 08:4xZ) + LINT AT CUT (Captain 12 Dec 07:11Z
# "option 1"; LINT-AT-CUT-ORDER.md step 3; observer YES before use). Usage: precut-rows-template.sh <cut-sha40> <release-tag e.g. r42>
#  crall          : scripts/check-tests-lane.sh --all (queue-X-gaterow.sh, tests-lane kind; the CAPTAIN-NO-WHOLECRATE crall exception)
#  crapi<rel>     : queue-X-cut33pp.sh, the whole sample_project-api suite with ci.yml's FEATURES (dropped once #86304/16962ffb is on main)
#  crfi           : queue-X-feit.sh with L6_CUT_FULL=1
#  crlintc/crlintct: sched-lint.sh, whole-workspace clippy + every gated-rows.tsv feature set + tools/*, steps generated AT the cut sha
#                   (the cut's only lint once CLIPPY-AT-CUT is live; before this, the cut linted tools/sampleci-ctl alone)
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34):
#  crg34/crg34c   : the gates that left the per-PR rows (rr/lintcut/gates34-sched.sh: vector security suites, governance battery,
#                   retrieval eval, API-only build, package manifest +--build; bin-target tests and the three union compile gates)
#                   in two gaterow rows at the cut sha, the per-PR gate-row form. The cut is REFUSED while any of them is red or
#                   missing at the cut sha, and while a zero-leak test is red or absent: precut-grade.sh <cut-sha40> <release-tag>.
#  gatedcrcutv    : the feature variants (every gated-rows.tsv row, queue-X-gated.sh --all with L6_CUT_FULL=1), graded the same way
#  cranch         : check-anchors (Documentation/verification/check-anchors.py, its scripts/local-gates.tsv command at the cut sha) in
#                   one non-DB gaterow row; CHECK ONLY, never fix-anchors --apply (Captain 12 Dec 09:06:40Z; the re-point is its own
#                   docs-only PR merged before the cut sha is chosen: optimiser, #86328 b5875e30 LaneRules)
# Picks through slotpick's default lists (worker_a is stopped; no pinned letters).
# L6 12 Dec (precutstruct: the observer's shape, XO order): the tags above are ONE list, rr/lintcut/precut-tags.sh (precut_tags <rel>),
#   which precut-grade.sh grades tag by tag. This template launches ONLY through the dispatch between the PRECUT-DISPATCH markers:
#   precut_unit maps each listed tag to its launch unit (lint = crlintc + crlintct, sched-lint.sh <sha> crlintc; g34 = crg34 +
#   crg34c, g34_rows), and a listed tag with no case stops the template before anything is launched (PRECUT-ERROR, exit 2).
#   PRECUT_DRY=1 launches nothing and prints "LAUNCH <tag>" for every row each unit would launch (test-precutstruct.sh compares that
#   set, and the set a stubbed run really launches, with precut-grade.sh --list-tags; it also fails on any launch word outside the
#   dispatch). In plain English: one list says which checks a cut runs; launching and grading both read it.
# L6 12 Dec (zlfloor v3.1; XO 10:2xZ item 3): + the cut-ready non-backend rows (precut-tags.sh CUTREADY_GROUPS, tags cr<group>, the
#   frontend one crfe-full), one launch unit "cutready" = rr/cutready-nonbackend.sh <sha> with CUTREADY_PFX=cr and exactly those
#   groups (all 14; crfi is its own unit above), and "buildcheck" = gates34-sched.sh buildcheck_launch (L4's CI security jobs row).
# L6 16 Dec (OBSERVER RULING, PG backstop): while worker_b's PG2 127.0.0.2 still has max_connections = 300 (read it:
#   psql -h 127.0.0.2 -U postgres -Atc 'show max_connections' on worker_b), NO cut launches its database-heavy rows (crall, crapi<rel>/crapir,
#   the shipped-set api-full) on worker_b: they go to node_d buildnode_a (PG already 1000). r43's crall/crapir/l6af43 on worker_b failed
#   ~395 tests on 'too many clients' (three cut rows held ~230 sessions at once). The raise to 1000 waits for a builder-free moment
#   (unit l6-pg2-raise-i2, log /tmp/lane_six/pg2-raise-i2.log); delete this note once show max_connections reads 1000.
set -u; S=${1:?cut sha40}; REL=${2:?release tag}; [[ "$S" =~ ^[0-9a-f]{40}$ ]] || { echo NEED-FULL-SHA; exit 2; }
[[ "$REL" =~ ^[a-z0-9]+$ ]] || { echo "PRECUT-ERROR release tag '$REL' is not [a-z0-9]+"; exit 2; }
cd /var/tmp/example-lane/rr; DRY=${PRECUT_DRY:-0}
. /var/tmp/example-lane/rr/lintcut/precut-tags.sh
. /var/tmp/example-lane/rr/lintcut/gates34-sched.sh
# >>> PRECUT-DISPATCH (the ONLY place a pre-cut row is launched)
pickrun() { local tag=$1 i s; shift; for i in $(seq 1 480); do
  s=$(SLOTPICK_KIND=tests-lane SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="$tag-${S:0:8} $S" bash slotpick.sh </dev/null 2>/dev/null)
  if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) PICK $tag $s"; L6_SLOT=$s "$@" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|NOFULL' | cut -c1-200
    echo "$(date -u +%FT%TZ) L6 launched $tag-${S:0:8}-$s (pre-cut full run $REL at ${S:0:8})" >> CHANGES; return 0; fi
  sleep 30; done; echo "$tag NO-PICK"; }
precut_unit() {  # precut_unit <tag>: the launch unit of a listed tag; empty = no launch case
  case "$1" in
    crall) echo crall;;
    "crapi$REL") echo crapi;;
    crfi) echo crfi;;
    crlintc|crlintct) echo lint;;
    crg34|crg34c) echo g34;;
    gatedcrcutv) echo variants;;
    cranch) echo anchors;;
    buildcheck) echo buildcheck;;
    *) case " $(cutready_tags cr | tr '\n' ' ') " in *" $1 "*) echo cutready;; *) echo "";; esac;;
  esac; }
precut_launch() {  # precut_launch <unit>: launch the unit's rows in the background (PRECUT_DRY=1: print "LAUNCH <tag>" per row instead)
  case "$1" in
    # KMIP: never place crall together with crsched/crschedi on one host (start.sh stop has no user count; MINOR L6 15 Dec)
    crall) if [ "$DRY" = 1 ]; then echo "LAUNCH crall"
      else ( pickrun crall bash queue-X-gaterow.sh $S crall scripts/check-tests-lane.sh+--all ) & fi;;
    crapi) if [ "$DRY" = 1 ]; then echo "LAUNCH crapi$REL"
      else ( L6_PPTAG=crapi$REL pickrun crapi$REL env L6_PPTAG=crapi$REL bash queue-X-cut33pp.sh $S ) & fi;;
    crfi) if [ "$DRY" = 1 ]; then echo "LAUNCH crfi"
      else ( L6_CUT_FULL=1 bash queue-X-feit.sh $S crfi 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|HELD|NOFULL|NOT-LAUNCHED' | cut -c1-200; echo "$(date -u +%FT%TZ) L6 crfi queued at ${S:0:8} (pre-cut $REL)" >> CHANGES ) & fi;;
    lint) if [ "$DRY" = 1 ]; then echo "LAUNCH crlintc"; echo "LAUNCH crlintct"   # sched-lint.sh <sha> <stem>: rows <stem> and <stem>t
      else ( bash /var/tmp/example-lane/rr/lintcut/sched-lint.sh $S crlintc 2>&1 | grep -E 'LINT-|DETACHED-LAUNCH|ERROR|SKIP' | cut -c1-200 ) & fi;;
    g34) if [ "$DRY" = 1 ]; then echo "LAUNCH crg34"; echo "LAUNCH crg34c"   # g34_rows <tag>: rows <tag> (DB) and <tag>c (non-DB)
      else g34_rows crg34 $S "pre-cut gates $REL at ${S:0:8}"; fi;;
    variants) if [ "$DRY" = 1 ]; then echo "LAUNCH gatedcrcutv"   # g34_variants <sfx>: row gated<sfx>
      else g34_variants crcutv $S "pre-cut variants $REL at ${S:0:8}"; fi;;
    anchors) if [ "$DRY" = 1 ]; then echo "LAUNCH cranch"   # check-anchors only (no fix step in the pre-cut set)
      else ( g34_pick cranch $S 0 "$(g34_tokens $S Documentation/verification/check-anchors.py)" "pre-cut check-anchors $REL at ${S:0:8}" ) & fi;;
    buildcheck) if [ "$DRY" = 1 ]; then echo "LAUNCH buildcheck"   # L4's CI security jobs row (steps file; none = nothing launched, graded MISSING)
      else buildcheck_launch buildcheck $S "pre-cut CI security jobs $REL at ${S:0:8}" || true   # no steps: the grade refuses (buildcheck MISSING); the other units still launch
        systemd-run --user -q --collect --unit l6-cqup-buildcheck-${S:0:8} /usr/bin/bash /var/tmp/example-lane/rr/lintcut/codeql-upload.sh --prefix buildcheck --sha $S --ref refs/heads/main --wait </dev/null >/dev/null 2>&1 || true; fi;;   # L7 13 Dec (Captain 09:37, XO GO): CodeQL SARIF to code scanning; own unit so it outlives this launcher
    cutready) if [ "$DRY" = 1 ]; then cutready_tags cr | sed 's/^/LAUNCH /'   # one row per CUTREADY_GROUPS group
      else ( CUTREADY_PFX=cr CUTREADY_GROUPS="$CUTREADY_GROUPS" bash /var/tmp/example-lane/rr/cutready-nonbackend.sh $S 2>&1 | cut -c1-200
        echo "$(date -u +%FT%TZ) L6 cut-ready rows queued at ${S:0:8} (pre-cut $REL; zlfloor v3.1)" >> CHANGES ) & fi;;
    *) echo "PRECUT-ERROR no launch case for unit '$1'"; return 2;;
  esac; }
# <<< PRECUT-DISPATCH
# every listed tag must have a launch case BEFORE anything is launched; each unit launches once
units=" "; while read -r t k; do u=$(precut_unit "$t")
  [ -n "$u" ] || { echo "PRECUT-ERROR tag '$t' (kind $k) in precut-tags.sh has no launch case: nothing launched"; exit 2; }
  case "$units" in *" $u "*) ;; *) units="$units$u ";; esac; done < <(precut_tags "$REL")
for u in $units; do precut_launch "$u" || exit 2; done
wait
[ "$DRY" = 1 ] && { echo "PRECUT-DRY $REL ${S:0:8}: nothing launched"; exit 0; }
echo "PRECUT $REL DONE $(date -u +%TZ) sha=$S (rows placed; the cut waits for CUT-OK from: bash /var/tmp/example-lane/rr/lintcut/precut-grade.sh $S $REL)"
