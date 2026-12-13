# guest-host.sh (L6 12 Dec; optimiser YES 04:1xZ): sourced by rr/autoarm/autoarm.sh for its guest branch.
# After the Captain stopped worker_a (02:22Z), autoarm still armed #86307 onto worker_a at 03:20:04Z: its guest loop tried
# worker_a first and checked only the LOCAL guest lock file, never SLOTPICK-AVOID or HOST-STOPPED; and a marker or run-log
# ARM line naming the stopped host counted as "armed" for good. In plain English: a guest's tests are never sent to a
# switched-off machine, and an arm that ran on one does not count, so the head is armed again on a live machine.
GH_STOPPED_DIR=${GUEST_HOST_STOPPED_DIR:-/var/tmp/lane-nine}
GH_AVOID=${GUEST_HOST_AVOID:-/var/tmp/example-lane/rr/SLOTPICK-AVOID}
guest_host_stopped() { [ -n "${1:-}" ] && [ -e "$GH_STOPPED_DIR/HOST-STOPPED-$1" ]; }
guest_host_ok() { ! guest_host_stopped "$1" && ! grep -qxF "$1" "$GH_AVOID" 2>/dev/null; }
# 0 = the run log holds an ARM line for this head on a host that is NOT stopped (or with no host field: counted as before).
guest_runlog_armed() { local l hh any=1
  while IFS= read -r l; do hh=$(sed -nE 's/.*host=worker-([0-9]+).*/interim\1/p' <<< "$l")
    { [ -z "$hh" ] || ! guest_host_stopped "$hh"; } && any=0
  done < <(grep -E "^$1 ARM $1 head=$2" "$3" 2>/dev/null); return $any; }   # L6 12 Dec: run-log lines carry a "<PR> " prefix
