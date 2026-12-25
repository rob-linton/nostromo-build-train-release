#!/bin/bash
# many.sh <script>: 100 waiters on 64 taken places for 10 s: processor time and new processes
S=$(readlink -f "$1"); W=$(mktemp -d); export RUSTC_SEM_BASE=$W RUSTC_SEM_MIN_GB=0; mkdir $W/rustc-sem
( for i in $(seq 0 63); do exec {x}>>$W/rustc-sem/t$i; flock -n $x; done; exec sleep 25 ) & h=$!; sleep 1
f(){ awk '/^processes/{print $2}' /proc/stat; }; a=$(f); TIMEFORMAT="$1: user %U s, system %S s in 10 s"
time { for i in $(seq 100); do timeout 10 bash $S true & p+=($!); done; wait ${p[@]}; }
b=$(f); echo "new processes a second on this machine meanwhile: $(( (b-a)/10 ))"; kill $h; wait 2>/dev/null; rm -rf "${W:?}"
