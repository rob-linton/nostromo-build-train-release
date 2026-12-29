#!/bin/bash
# getb.sh <sha10> : fetch that id from its bundle into refs/l6o/in-<sha8>
G=~/src/sample_project6; s=$1; B=$(ls /var/tmp/xo-handoff/*$s*.bundle 2>/dev/null | grep -v RED | head -1); [ -z "$B" ] && { echo "$s no bundle"; exit 1; }
r=$(git -C $G bundle list-heads "$B" </dev/null | awk -v s=$s '$1 ~ "^"s {print $2;exit}'); [ -z "$r" ] && { echo "$s not in $B"; exit 1; }
timeout 40 git -C $G fetch -q "$B" "+$r:refs/l6o/in-${s:0:8}" </dev/null 2>&1 | tail -2; git -C $G log --format='%h %p | %s' refs/l6o/mainnow..refs/l6o/in-${s:0:8} | head -5
