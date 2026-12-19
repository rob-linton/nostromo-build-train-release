#!/bin/bash
# tli-guard.sh <step-file>...: refuse any step that runs `-p sample_project-api --test` without --features ...test-license-injection.
# L6 19 Dec: lhr17697 (17 NO DATA) and l7rg api_10 (13 NO DATA) were featureless hand steps; memory hand-api-test-steps-need-tli.
rc=0
for f in "$@"; do
  n=0
  while IFS= read -r l; do
    n=$((n+1))
    case "$l" in *"-p sample_project-api --test"*) ;; *) continue;; esac
    case "$l" in *test-license-injection*) ;; *) echo "TLI-MISSING $f:$n ${l%%|*}"; rc=1;; esac
  done < "$f"
done
[ $rc = 0 ] && echo "TLI-OK $*"
exit $rc
