#!/bin/bash
# precut-tags.sh (sourced; NEW, installs as rr/lintcut/precut-tags.sh). L6 12 Dec (precutstruct: the observer's shape, XO order).
# ONE list of the rows the pre-cut run launches at the cut sha. BOTH readers dispatch over it:
#   precut-rows-template.sh : one launch case per tag (a launch unit may cover two tags); a tag with no launch case stops the
#                             template before anything is launched (PRECUT-ERROR, exit 2)
#   precut-grade.sh         : one grade case per kind; a tag whose kind has no grade case refuses the cut (NO-GRADE-CASE)
# test-precutstruct.sh fails when the set the template launches differs from the set the grade grades.
# Kinds:
#   whole     a whole test suite: graded against scripts/ci-baselines/*-failing.tsv at the cut sha, plus the zero-leak check
#   g34db     the GATES34 DB gate row (gates34-sched.sh G34_DB, g34_grade)
#   g34nd     the GATES34 non-DB gate row (G34_ND, g34_grade)
#   variants  the feature-variants row (every gated-rows.tsv row, g34_vgrade)
#   steps     a step row: ended, at least one "== rc=N T:" step, every step rc 0, no step that ran 0 tests
#   anchors   the check-anchors gate row (Documentation/verification/check-anchors.py, gaterow, step T:check-anchors.py): CHECK ONLY.
#             The pre-cut set never runs fix-anchors --apply: the citation re-point is its own docs-only PR, merged before the cut
#             sha is chosen (Captain 12 Dec 09:06:40Z "generate them at the cut"; optimiser, #86328 b5875e30 LaneRules)
# L6 12 Dec (v2.1; observer condition via XO, it blocks the R41 cut): precut_required_gates names the gates that MUST be in the
#   crg34 (db) / crg34c (nd) rows and GREEN at the cut: the 4 NOT-ARM gates the signer stopped requiring per PR at 08:34Z, and
#   check-anchors (premerge-sim MOVED-TO-CUT 09:26:14Z). precut-grade.sh refuses the cut when one is not in gates34-sched.sh's
#   G34_DB / G34_ND (REQUIRED-GATE ... not launched); a red, NOT-RUN or missing one refuses through the g34 grade as before.
# L6 12 Dec (v2.2, fspartial (b), XO): the full-surface required gate is the lane itself (both arms), not the --debug-only wrapper,
#   which can only end PARTIAL (RED since gates34-sched.sh fspartial).
# L6 12 Dec (zlfloor v3.1; XO 10:2xZ item 3 + observer condition item 4): the cut-ready NON-BACKEND rows (rr/cutready-nonbackend.sh)
#   are pre-cut tags of kind steps, so precut-grade.sh grades them, and they run in the twice-daily scheduled set too (prefix crsched
#   at main, crschedi at int; sched-wholesuite-v2.sh launches them, sched-wholesuite-grade.sh grades them). CUTREADY_GROUPS is that
#   list; cutready_tag <prefix> <group> is the row tag (queue-X-fe.sh names the frontend row <L6_FETAG>-full). All 14 rows (XO final
#   scope (b), 10:4xZ; crfi keeps its own tag above). precut_tags spells the tags out (L4's check-coverage-inventory.py reads them
#   literally); test-precutstruct-v31.sh fails if that list and cutready_tags cr differ.
#   buildcheck (XO final scope (d)): L4's row of the CI security jobs, launched from the steps L4 writes to rr/lintcut/buildcheck-steps.txt
#   (gates34-sched.sh buildcheck_launch). Until that file exists nothing is launched and the grade reads buildcheck MISSING: the cut is refused.
# In plain English: the one list of checks a release cut runs, so what is launched and what is graded cannot drift apart.
CUTREADY_GROUPS="con 3bin ctl ks img scr lkh tools chat ssf hooks zstd s3 fe"
cutready_tag() { case "$2" in fe) echo "${1}fe-full";; *) echo "$1$2";; esac; }
cutready_tags() { local g; for g in $CUTREADY_GROUPS; do cutready_tag "$1" "$g"; done; }
# precut_tags <rel>: one "<tag> <kind>" line per pre-cut row, for release tag <rel> (e.g. r42)
precut_tags() { local rel=${1:?release tag}
  printf '%s\n' "crall whole" "crapi$rel whole" "crfi steps" "crlintc steps" "crlintct steps" "crg34 g34db" "crg34c g34nd" "gatedcrcutv variants" "cranch anchors"
  printf '%s\n' "crcon steps" "cr3bin steps" "crctl steps" "crks steps" "crimg steps" "crscr steps" "crlkh steps" "crtools steps" "crchat steps" \
    "crssf steps" "crhooks steps" "crzstd steps" "crs3 steps" "crfe-full steps" "buildcheck steps"; }
# precut_required_gates: one "<gate script> <db|nd>" line per gate that must run in the crg34 (db) or crg34c (nd) row at the cut
precut_required_gates() {
  printf '%s\n' "scripts/full-surface-classification-lane.sh db" "scripts/check-vector-wire-conformance.sh db" "scripts/milvus-pymilvus-e2e.sh db" \
    "scripts/test-sampleci-memory-dropin.sh db" "Documentation/verification/check-anchors.py nd" \
    "scripts/check-chat-design-citations.py nd"; }   # L6 15 Dec (XO): citations moved to the cut like check-anchors
