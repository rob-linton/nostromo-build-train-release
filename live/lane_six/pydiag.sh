#!/bin/bash
# L6 17 Dec: as pycap.sh (same venv, same 6G cap), but shows Spark's whole reason for a failed save: runs a copy of the
# script whose "save failed" line prints every cause, and keeps stderr. Nothing else in the script changes.
K=/home/builduser/review_lane/keep/spark-17328; W=$(mktemp -d -p $K/diag XXXXXX) || exit 2
a=(); for x in "$@"; do case "$x" in */spark_save.py) sed 's/str(e)\.splitlines()\[0\]\[:300\]/" \/\/ ".join(l.strip() for l in str(e).splitlines() if not l.strip().startswith("at "))[:3000]/' "$x" > $W/spark_save.py; cmp -s "$x" $W/spark_save.py && { echo "HARNESS: pydiag changed nothing"; exit 2; }; x=$W/spark_save.py;; esac; a+=("$x"); done
echo "DIAG $W"
systemd-run --user --scope -q -p MemoryMax=6G -p MemorySwapMax=0 $K/venv/bin/python "${a[@]}" 2> >(tee $W/stderr.log >&2)
