# fixture.sh: sourced by the tests. mkfix <dir>: a stub build-host fixture in the suites' format under <dir> (no ssh):
#   <dir>/fix/<host>/locks/BUILD-VM-IN-USE-<X>.lock, <dir>/fix/<host>/.slotpick-hostload, <dir>/bh.sh
# and the exports that keep every path of the picker inside <dir>. Nothing outside <dir> is read or written.
# WHICH ENGINE A TEST JUDGES. The shim (train/sched/slotpick.sh) runs the engine named by SCHED_V3_ENGINE and otherwise the
# INSTALLED checkout's file (it has to: the lanes' suites copy the shim alone into a temp folder). Until 8 Dec 2026 five
# scripts here (place-e2e.sh for its first cases, avoidd-engine.sh, gap-boundary.sh, loadweight-ere.sh, timing.sh) never
# set it, so run from a side branch they passed on the installed engine, not on the candidate. Sourcing this file now
# points the shim at the engine of the checkout this file is in, unless the caller named another one on purpose.
# tests/engine-under-test.sh fails if any script here runs an engine from outside its own checkout.
: "${SCHED_V3_ENGINE:=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/pick.py}"; export SCHED_V3_ENGINE
mkfix() { local T=$1 h; mkdir -p "$T"
  for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; echo "HOSTLOAD 20.0 96 2 20.0" > "$T/fix/$h/.slotpick-hostload"; done
  cat > "$T/bh.sh" <<'EOB'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOB
  usefix "$T"; }
# usefix <dir>: only the exports (point the picker at an existing fixture)
usefix() { local T=$1
  export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_LEDGER="$T/ledger" SLOTPICK_ORDERED_FLAG="$T/PICKER-ORDERED" SLOTPICK_WAITERS="$T/w.tsv"
  export SLOTPICK_CLASS_DIR="$T" SLOTPICK_CLASS4_JSON="$T/c4.json" SLOTPICK_PRIO_FILE="$T/PRIO-PRS.txt"
  export SCHED_V3_DECISION_LOG="$T/decisions.jsonl" SCHED_V3_SHADOW_LOG="$T/shadow.jsonl"; }
# hl <dir> <host> <load5>; mk <dir> <host> <slot> <holders|none>
hl() { echo "HOSTLOAD $3 96 2 $3" > "$1/fix/$2/.slotpick-hostload"; }
mk() { mkdir -p "$1/fix/$2/review_lane-$3/remote-target-l6/debug/deps"; rm -f "$1/fix/$2/locks/BUILD-VM-IN-USE-${3^^}.lock"
  [ "$4" = none ] && return; : > "$1/fix/$2/locks/BUILD-VM-IN-USE-${3^^}.lock"; for _ in $(seq "$4"); do echo 'HOLDER {}' >> "$1/fix/$2/locks/BUILD-VM-IN-USE-${3^^}.lock"; done; }
