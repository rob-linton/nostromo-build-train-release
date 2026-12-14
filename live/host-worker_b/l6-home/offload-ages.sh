#!/bin/sh
# L6 10 Dec (observer + XO ask): after the du of offload ends, one niced idle-IO find of ~/offload: per top-level entry
# the file count, oldest and newest mtime. Read-only.
while kill -0 3377395 2>/dev/null; do sleep 30; done
nice -n 19 ionice -c3 find /home/builduser/offload -mindepth 1 -xdev -printf "%T@ %P\n" 2>/dev/null | awk '{split($2,a,"/"); k=a[1]; t=int($1); n[k]++; if(!(k in lo)||t<lo[k])lo[k]=t; if(t>hi[k])hi[k]=t} END{for(k in n) printf "%s files=%d oldest=%s newest=%s\n", k, n[k], strftime("%Y-%m-%dT%H:%MZ",lo[k],1), strftime("%Y-%m-%dT%H:%MZ",hi[k],1)}' | sort
echo AGES-DONE $(date -u +%TZ)
