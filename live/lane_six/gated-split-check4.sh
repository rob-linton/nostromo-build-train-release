#!/bin/bash
# gated-split-check.sh <base40> <head40>: every gated-rows.py label must match EXACTLY ONE of the parts A/B/C (memory gated-split-count-labels).
set -u; cd /var/tmp/example-lane/rr
A='^T:(sampleci-mcp|sampleci-inference|sampleci-nas|sampleci-gss|sample_project-arrow-flight)\['
B='^T:(sample_project-classify|sample_project-classify-bound|sample_project-embed-registry|sample_project-storage)\['
C='^T:(ExampleOrg-support-gateway-broker|vectordrop-api|sample_project-inference|sample_project-api|sampleci-ner-sidecar)\['
D='^T:(sampleci-agent)\['
bad=0; n=0; na=0; nb=0; nc=0; nd=0
while read -r l; do [ -z "$l" ] && continue; n=$((n+1)); k=0
  [[ "$l" =~ $A ]] && { k=$((k+1)); na=$((na+1)); }; [[ "$l" =~ $B ]] && { k=$((k+1)); nb=$((nb+1)); }; [[ "$l" =~ $C ]] && { k=$((k+1)); nc=$((nc+1)); }; [[ "$l" =~ $D ]] && { k=$((k+1)); nd=$((nd+1)); }
  [ $k = 1 ] || { echo "SPLIT-BAD $l matches $k parts"; bad=1; }
done < <(python3 gated-rows.py /home/reviewer/src/sample_project6 "$1" "$2" 2>/dev/null | cut -d'|' -f1)
echo "SPLIT-CHECK ${2:0:8} labels=$n A=$na B=$nb C=$nc D=$nd $([ $bad = 0 ] && echo OK || echo BAD)"; [ $bad = 0 ] && [ $n -gt 0 ]
