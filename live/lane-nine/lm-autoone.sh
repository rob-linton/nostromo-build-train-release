# L9 12 Dec (optimiser PR-hour cut, install-first ruling): launch-missing stands down where auto-one already owns the label.
# lm_autoone <RR> <PR> <h8> <label>: prints a SKIP reason and returns 0 when (a) auto-one's marker for this head
# (rr/launch/.autoone-<PR>-<h8>) has a PLACED line naming T:<label>, or (b) auto-one marked the head no-row
# (rr/launch/.autoone-skip-<PR>-<h8>, e.g. CONFLICTING). Returns 1 (launch as before) otherwise: no marker yet, or a
# marker that does not name the label (the gap launch-missing still fills).
lm_autoone() {
  local rr=$1 p=$2 h8=$3 lab=$4 mk sk
  mk="$rr/launch/.autoone-$p-$h8"; sk="$rr/launch/.autoone-skip-$p-$h8"
  if [ -s "$mk" ] && awk '$1 == "PLACED"' "$mk" | tr ' ' '\n' | grep -qxF "T:$lab"; then
    echo "SKIP-AUTOONE #$p $h8: T:$lab already placed by auto-one ($mk)"; return 0; fi
  if [ -s "$sk" ]; then echo "SKIP-AUTOONE #$p $h8: auto-one marked this head no-row ($(head -c 80 "$sk"))"; return 0; fi
  return 1
}
