#!/bin/bash
# old against new named-cover.py on last week's merges to main that edit another crate's src/ than sample_project-api's: head = the merge
# commit, base = its parent. usage: replay.sh <list of commits>. r-base.py and r-named-cover.py are base.py and named-cover.py with
# the sample_project-api crate taken out on both sides: the patch leaves it alone, reading its 2,000 test files takes 40 s a run, and the
# fold helper it calls unpacks 47 MB a commit into lane 6's cache (24 Dec 2026: 11 GB). The helper is off here as well.
P=$(cd "$(dirname "$0")" && pwd); R=/home/reviewer/src/sample_project6; export P R NAMED_COVER_LOG=/dev/null L6_FOLD_TX_SH=/bin/false
one() { s=$1; a=$(timeout 300 python3 -I $P/r-base.py 0 $s $s^ 2>&1; echo rc=$?); b=$(timeout 300 python3 -I $P/r-named-cover.py 0 $s $s^ 2>&1; echo rc=$?)
  case "$a$b" in *Traceback*|*rc=124*|*NAMED-COVER-ERROR*) echo "BROKEN $s"; return;; esac
  if [ "$a" = "$b" ]; then echo "SAME $s"; else echo "DIFF $s $(git -C $R log -1 --format=%s $s | grep -oE '#[0-9]+\)$') :: $(diff <(echo "$a") <(echo "$b") | grep '^>' | cut -c1-230 | tr '\n' ' ')"; fi; }
export -f one; nice -n 15 xargs -P 2 -I{} bash -c 'one {}' < "$1"
