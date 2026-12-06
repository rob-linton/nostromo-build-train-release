#!/bin/bash
# union-post-poll.sh: XO merge-bar order (4). Each merge into integration queued a union check of the NEW TIP (the files that moved);
# its lines are "<tip40> <tree40> <PR> <old-tip40> <head40>" in union/post-int.txt. A RED one writes rr/HOLD-INTEGRATION (nothing merges until a human
# clears it); a PASS one is retired. Prints one line per change.
set -u; U=${UNION_DIR:-/var/tmp/lane-nine/union}; HOLD=${UNION_HOLD:-/var/tmp/example-lane/rr/HOLD-INTEGRATION}; F=$U/post-int.txt
[ -s "$F" ] || exit 0; : > "$F.new"
while read -r tip tree pr a b; do [ -z "$tip" ] && continue
  s=$(UNION_DIR=$U bash "$(dirname "$0")/union-status.sh" "$tree")
  case "$s" in
    PASS*) echo "TIP-OK #$pr tip ${tip:0:8} ($s)";;
    FAIL*|HOLD*) echo "$(date -u +%FT%TZ) post-merge union check RED on integration tip ${tip:0:12} after #$pr: $s" > "$HOLD"; echo "TIP-RED #$pr tip ${tip:0:8}: HOLD written ($s)";;
    NONE*) o=$(bash "$(dirname "$0")/union-check.sh" "$tip" "$a" "$b" "tip$pr" 2>&1 | tail -n 1); echo "TIP-RELAUNCH #$pr tip ${tip:0:8}: $o"; echo "$tip $tree $pr $a $b" >> "$F.new";;
    *) echo "$tip $tree $pr $a $b" >> "$F.new";;
  esac
done < "$F"; mv "$F.new" "$F"
