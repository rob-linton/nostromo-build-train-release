# source me AFTER a launcher's own `eval "$(declare -f q | sed ...)"`: q's step filter gains the failure-detail block
# (q_faildetail.py). A passing step's filtered log is unchanged; a failing one keeps its panics and [test-lane] lines.
eval "$(declare -f q | python3 "$(dirname "${BASH_SOURCE[0]}")/q_faildetail.py")"
