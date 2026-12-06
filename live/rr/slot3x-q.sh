# slot3x on worker_c: RETIRED (L6 2 Dec, Captain order 21:36 AEDT). Sourcing this file defines only a refusing q().
# Original kept in rr/bak-i3term/slot3x-q.sh.
echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it (slot 3x)" >&2
q() { echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it (slot 3x, tag ${1:-?})" >&2; return 3; }
