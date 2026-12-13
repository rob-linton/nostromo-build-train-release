# source me AFTER a launcher's own `eval "$(declare -f q | sed ...)"`: q's step filter gains the failure-detail block
# (q_faildetail.py). A passing step's filtered log is unchanged; a failing one keeps its panics and [test-lane] lines.
eval "$(declare -f q | python3 "$(dirname "${BASH_SOURCE[0]}")/q_faildetail.py")"
# L6 13 Dec (XO MAJOR, install-first; 16 rows lost silently since 1 Dec, among them l6one16058 at 49448be2 and a4740b88):
# q() launched every row as `nohup python3 detached-rr.py ... -- "$c"`, so the whole row command was ONE exec argument; over
# Linux's MAX_ARG_STRLEN (131,072 bytes per argument) the exec failed ("nohup: Argument list too long"), detached-rr.py never
# ran, and nothing was stamped. q now calls l6_nohup_rr instead: a shell FUNCTION (no exec, so no argument limit) that hands a
# command over L6_Q_STDIN_BYTES (default 32768, detached-rr.py's own auto-.in trigger) to detached-rr.py on STDIN with
# --stdin-input, and runs the same cat-then-bash command detached-rr.py's auto path runs (L9 ruling, shape (a)), so the row log
# and the signer's collect are what a smaller row gives. A command at or under the limit goes in as before, byte for byte.
# A launch whose output has no DETACHED-LAUNCH line (exec failed, python died) appends
# "DETACHED-END rc=<n> utc=<ts> reason=launch-failed: <first line>" to ~/review_lane/detached/<tag>.log, never silent.
l6_nohup_rr() {
  local t=$1 n=$# c=${!#} dd=$(( $# - 1 )) rc
  local LC_ALL=C; local nb=${#c}; unset LC_ALL
  if [ "$n" -ge 3 ] && [ "${!dd}" = "--" ] && [ "$nb" -gt "${L6_Q_STDIN_BYTES:-32768}" ]; then
    local inf="\"\$HOME/review_lane/detached/$t.in\""
    local cmd="if grep -qE \"^== rc=[0-9]+ \" $inf; then echo \"DETACHED-IN-HEADER-SKIPPED tag=$t: the input has a step-result line\"; else cat $inf; echo; fi; bash $inf"
    echo "Q-STDIN tag=$t: the $nb-byte row command goes in on stdin (over ${L6_Q_STDIN_BYTES:-32768})" >&2
    printf '%s' "$c" | nohup python3 detached-rr.py "${@:1:$(( n - 2 ))}" --stdin-input -- "$cmd"; rc=$?
  else
    nohup python3 detached-rr.py "$@"; rc=$?
  fi
  if [ -f "$t.launch.out" ] && ! grep -q 'DETACHED-LAUNCH' "$t.launch.out" 2>/dev/null; then
    mkdir -p "$HOME/review_lane/detached"
    echo "DETACHED-END rc=$rc utc=$(date -u +%FT%TZ) reason=launch-failed: $(head -n 1 "$t.launch.out" | cut -c1-200)" >> "$HOME/review_lane/detached/$t.log"
  fi
  return $rc; }
l6qfd=$(declare -f q)
if [ "$(grep -o 'nohup python3 detached-rr.py ' <<< "$l6qfd" | wc -l)" = 1 ]; then eval "${l6qfd/nohup python3 detached-rr.py /l6_nohup_rr }"; else echo "Q-STDIN-NOT-APPLIED: q has no single 'nohup python3 detached-rr.py' launch; q left unchanged" >&2; fi
unset l6qfd
