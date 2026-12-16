#!/usr/bin/env bash
# L6 16 Dec (cut-over leftover, XO 14:2xZ): the TRAIN's view of a host name. Since the 13:39:45Z cut-over the train name
# worker_b builds on build-2604 (rr/ssh-interim.sh), while /var/tmp/lane-fleet/bh.sh worker_b stays L9's pin to the OLD box
# (never re-point it: the signer reads build-2604 by its own name). Train tools that read slot state for PLACING rows
# (slotpick.sh) must read the box the rows run on, so they call this: worker_b -> build-2604; any other name unchanged.
h=${1:?host}; shift
[ "$h" = worker_b ] && h=build-2604
exec bash /var/tmp/lane-fleet/bh.sh "$h" "$@"
