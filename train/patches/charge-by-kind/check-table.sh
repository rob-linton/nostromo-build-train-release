#!/bin/bash
# check-table.sh <table> : prints the charge each sample hint gets, with the picker's own matching expression
# (slotpick.sh: [[ " $SLOTPICK_TAGHINT ${SLOTPICK_KIND:+kind:$SLOTPICK_KIND} " =~ $re ]], first match wins, no match = 10).
# Reads hints on stdin, one per line; a hint may end with "|kind:<k>" to set SLOTPICK_KIND.
set -u; T=$1
while IFS= read -r line; do
  hint=${line%%|kind:*}; kind=; [[ "$line" == *"|kind:"* ]] && kind=${line##*|kind:}
  chg=10; hit=
  while read -r kc kre _; do
    case "$kc" in ''|'#'*|revert-over) continue;; esac
    [[ "$kc" =~ ^[0-9]+$ ]] || continue
    [ -z "$hit" ] && [[ " $hint ${kind:+kind:$kind} " =~ $kre ]] && { chg=$kc; hit=1; }
  done < "$T"
  printf '%2s  %s%s\n' "$chg" "$hint" "${kind:+  (kind:$kind)}"
done
