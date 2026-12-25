#!/bin/bash
# L6 25 Dec: st.sh: state of the front rows, compact
cd /tmp/lane_six; bash rows3.sh "$1" | sed -E 's/DETACHED-END rc=0 utc=2026-12-25T/END /' | cut -c1-210; grep -a AUTOMERGED /var/tmp/example-lane/rr/automerge.log | tail -2 | cut -c1-100
