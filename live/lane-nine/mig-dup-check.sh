#!/bin/bash
# L9 10 Dec (XO ruling): a head carrying the same migration SQL under two versions is NOT CLEAN.
# usage: GIT_DIR=... mig-dup-check.sh <head>   -> "MIG-DUP NONE" or "MIG-DUP <blob> <file> <file>..." lines; rc 1 on a dup
h=$1; out=$(git ls-tree $h backend/migrations/ | awk '$4 ~ /\.sql$/ {print $3, $4}' | sort | awk '{c[$1]++; f[$1]=f[$1]" "$2} END {for (b in c) if (c[b]>1) print "MIG-DUP", substr(b,1,12), f[b]}')
[ -z "$out" ] && { echo "MIG-DUP NONE head ${h:0:8}"; exit 0; }; echo "$out"; exit 1
