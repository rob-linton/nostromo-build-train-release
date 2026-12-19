#!/bin/bash
# L6 19 Dec: run the Spark kit's python (uv cpython 3.12.14 venv: pyspark 3.5.5, boto3) under a 6G memory cap, script unchanged.
K=/home/builduser/review_lane/keep/spark-17328
exec systemd-run --user --scope -q -p MemoryMax=6G -p MemorySwapMax=0 $K/venv/bin/python "$@"
