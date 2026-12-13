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
    local l6f1 l6sha= l6i
    l6f1=$(head -n 1 "$t.launch.out" | tr '\t\n' '  ' | cut -c1-200)
    echo "DETACHED-END rc=$rc utc=$(date -u +%FT%TZ) reason=launch-failed: $l6f1" >> "$HOME/review_lane/detached/$t.log"
    # XO/observer 13 Dec follow-up (2): the watchdog reads rr/placements.log (it pages on why=error); detached-rr.py never ran, so
    # nothing else writes this row's line. Same format as rr/placed.sh: one printf >> under 4,096 bytes.
    for (( l6i = 1; l6i < n; l6i++ )); do [ "${!l6i}" = "--sha" ] && { l6i=$((l6i + 1)); l6sha=${!l6i}; break; }; done
    printf '%s NOT-LAUNCHED %s pr=- head=%s why=error :: q launch failed rc=%s: %s\n' "$(date -u +%FT%TZ)" "${t%-*}" "${l6sha:0:8}" "$rc" "$l6f1" >> "${L6_PLACEMENTS_LOG:-/var/tmp/example-lane/rr/placements.log}"
  fi
  return $rc; }
l6qfd=$(declare -f q)
if [ "$(grep -o 'nohup python3 detached-rr.py ' <<< "$l6qfd" | wc -l)" = 1 ]; then eval "${l6qfd/nohup python3 detached-rr.py /l6_nohup_rr }"; else echo "Q-STDIN-NOT-APPLIED: q has no single 'nohup python3 detached-rr.py' launch; q left unchanged" >&2
  # XO/observer 13 Dec follow-up (3): never stderr only. One line per launch to rr/q-stdin-not-applied.log, and at most one rr/CHANGES
  # line per hour (the log's own mtime gates it), so a launcher whose q has another shape is seen where people read.
  l6qa=${L6_QSTDIN_ALERT_LOG:-/var/tmp/example-lane/rr/q-stdin-not-applied.log}
  if [ ! -e "$l6qa" ] || [ -n "$(find "$l6qa" -mmin +60 2>/dev/null)" ]; then echo "$(date -u +%FT%TZ) L6 ALERT Q-STDIN-NOT-APPLIED: a launcher sourced q-faildetail.sh with a q() that has no single 'nohup python3 detached-rr.py' launch ($0); its rows launch by argv, without the argv-size fix; see $l6qa" >> "${L6_QSTDIN_CHANGES:-/var/tmp/example-lane/rr/CHANGES}"; fi
  echo "$(date -u +%FT%TZ) Q-STDIN-NOT-APPLIED launcher=$0 pwd=$PWD" >> "$l6qa"; unset l6qa; fi
unset l6qfd
