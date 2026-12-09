#!/bin/bash
# test-docs-kept.sh [script] (L6 10 Dec): stub test of the docs_no_rows KEPT arm. Builds local-only commits on main (refs/l2sim/*,
# never pushed) and runs the given docs_no_rows copy (default the staged .kept) against synthetic skip caches (L6_SKIP_CACHE).
# --pr 86164 gives a real PR whose base is main (gh baseRefName); the cache is keyed by "16164" with H = the synthetic head.
# Arms: K1 declined docs head -> LAUNCH (rows); K2 credited docs head -> DOCS-ONLY; K3 entry for another head -> DOCS-ONLY;
# K4 no --pr -> DOCS-ONLY; K5 cache unreadable -> DOCS-ONLY; K6 readers-only line -> DOCS-ONLY (unchanged, out of scope);
# K7 mixed head (a .rs too) with the NOT-RUN line -> LAUNCH, same text as with no cache (unchanged); K0 control: no cache -> DOCS-ONLY.
S=${1:-/tmp/lane_six/docs_no_rows.py.kept}
C=/home/reviewer/src/sample_project6; P=16164
M=$(git -C $C ls-remote origin refs/heads/main | cut -f1); [ -n "$M" ] || { echo "FAIL main unreadable"; exit 2; }
git -C $C cat-file -e "$M^{commit}" 2>/dev/null || git -C $C fetch -q origin "$M"
T=$(mktemp -d /tmp/lane_six/tdk.XXXX); trap 'rm -rf "$T"' EXIT
mk() {  # mk <name> <file>... : one commit on M appending a plain line to each file; prints the sha
  local n=$1; shift; local idx=$T/idx.$n f b
  GIT_INDEX_FILE=$idx git -C $C read-tree "$M"
  for f in "$@"; do
    b=$( { git -C $C show "$M:$f"; printf '\nL6 stub line for the docs KEPT-arm test.\n'; } | git -C $C hash-object -w --stdin)
    GIT_INDEX_FILE=$idx git -C $C update-index --cacheinfo 100644,"$b","$f"
  done
  local t; t=$(GIT_INDEX_FILE=$idx git -C $C write-tree)
  local c; c=$(GIT_AUTHOR_NAME=L6 GIT_AUTHOR_EMAIL=l6@local GIT_COMMITTER_NAME=L6 GIT_COMMITTER_EMAIL=l6@local \
               git -C $C commit-tree "$t" -p "$M" -m "L6 local-only stub ($n) for test-docs-kept.sh")
  git -C $C update-ref "refs/l2sim/tdk-$n" "$c"; echo "$c"
}
DOC=docs/user-manual/src/files/locking.md
RS=tools/sampleci-console/src/wizard.rs
HD=$(mk docs $DOC); HX=$(mk mixed $DOC $RS)
NOTRUN='A: arm bad scripts/check-tests-lane.sh rc=NOT-RUN (l6-16164-res-worker_a-par.json)'
READERS='A: docs readers: docs-only head, the tests lane is replaced by its reader tests; not green at this head: sample_project-api --test x'
cache() {  # cache <file> <head> <why-line|-> : one entry for P
  python3 -I -c 'import json,sys,time; w=[] if sys.argv[3]=="-" else [sys.argv[3]]
json.dump({sys.argv[4]: {"H": sys.argv[2], "why": w, "t": time.time()-60, "sig": "x", "gates": []}}, open(sys.argv[1], "w"))' "$1" "$2" "$3" "$P"
}
run() { L6_SKIP_CACHE=$1 timeout 300 python3 -I "$S" "${@:2}" 2>&1; }
pass=0; fail=0
arm() {  # arm <name> <want-word> <output>
  local w=${3%% *}
  if [ "$w" = "$2" ]; then pass=$((pass+1)); echo "PASS $1: $3" | cut -c1-230; else fail=$((fail+1)); echo "FAIL $1 (want $2): $3" | cut -c1-230; fi
}
cache $T/k1 "$HD" "$NOTRUN";  arm K1-declined LAUNCH "$(run $T/k1 $HD --pr $P)"
cache $T/k2 "$HD" -;          arm K2-credited DOCS-ONLY "$(run $T/k2 $HD --pr $P)"
cache $T/k3 "$HX" "$NOTRUN";  arm K3-other-head DOCS-ONLY "$(run $T/k3 $HD --pr $P)"
arm K4-no-pr DOCS-ONLY "$(run $T/k1 $HD)"
echo '{not json' > $T/k5;     arm K5-unreadable DOCS-ONLY "$(run $T/k5 $HD --pr $P)"
cache $T/k6 "$HD" "$READERS"; arm K6-readers-only DOCS-ONLY "$(run $T/k6 $HD --pr $P)"
cache $T/k7 "$HX" "$NOTRUN"; o7=$(run $T/k7 $HX --pr $P); o7n=$(run $T/none $HX --pr $P)
arm K7-mixed LAUNCH "$o7"; [ "$o7" = "$o7n" ] && { pass=$((pass+1)); echo "PASS K7-same-text"; } || { fail=$((fail+1)); echo "FAIL K7-same-text: [$o7] vs [$o7n]"; }
arm K0-no-cache DOCS-ONLY "$(run $T/none $HD --pr $P)"
# K8/K9 (XO 13:44Z: the signer stores why[:12]): 12 stored lines without the lane line -> cannot tell -> LAUNCH; 11 -> DOCS-ONLY.
cutc() { python3 -I -c 'import json,sys,time; n=int(sys.argv[3]); w=["T: unit x%d: no green step" % i for i in range(n)]
json.dump({sys.argv[4]: {"H": sys.argv[2], "why": w, "t": time.time()-60}}, open(sys.argv[1], "w"))' "$1" "$2" "$3" "$P"; }
cutc $T/k8 "$HD" 12; arm K8-cut-at-12 LAUNCH "$(run $T/k8 $HD --pr $P)"
cutc $T/k9 "$HD" 11; arm K9-eleven-lines DOCS-ONLY "$(run $T/k9 $HD --pr $P)"
git -C $C update-ref -d refs/l2sim/tdk-docs; git -C $C update-ref -d refs/l2sim/tdk-mixed
echo "RESULT $pass pass, $fail fail ($(basename "$S"))"; [ $fail -eq 0 ]
