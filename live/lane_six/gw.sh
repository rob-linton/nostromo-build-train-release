#!/bin/bash
# gw.sh (L6 7 Dec; 16:0xZ: + cr-*/crall-*.out tags, hyphenated stems, STEPS ok/failed line after the crcon/crfe-full miss): end-watcher for rows-704 and up, no ceiling (8xx added 09:0xZ after the l6pkgv15952 miss; PRIO-END first line for gw-prio.txt tags) launched tags; prints newly ended (not in gw-graded.txt) with rc lines; exits on first batch.
cd "${GW_DIR:-/tmp/lane_six}"; touch gw-graded.txt
gw_tags() { { awk '$1>="2026-12-09T00:39" && $2=="LAUNCHED" && $3 !~ /^(cover|l9union|l9unionc|garm)/ {print $3"-"$5}' /var/tmp/example-lane/rr/placements.log 2>/dev/null; ls postcut-rows-*.out 2>/dev/null | awk -F'[-.]' '{n=$3+0; if (n>=704) print}' | xargs -r grep -ohE "[a-z0-9][a-zA-Z0-9-]*-[0-9a-f]{8}-[a-z0-9]+ DETACHED-LAUNCH rc=0" 2>/dev/null | awk '{print $1}'; grep -h ' START .*DETACHED-LAUNCH' ${GW_PLACER:-/tmp/lane_six/tlplace/tlplace.out} 2>/dev/null | awk '{print $5}'; grep -h 'DETACHED-LAUNCH' cr-*.out crall-*.out 2>/dev/null | awk '{print $1}'; grep -h '^RUN2 .*DETACHED-LAUNCH rc=0' /tmp/lane_six/run2/rows-*.out /tmp/lane_six/run2/r2vembrag.out 2>/dev/null | awk '{print $2}'; grep -h 'DETACHED-LAUNCH' /tmp/lane_six/after-run2/*.out 2>/dev/null | awk '{print $2}'; } | grep -E '^[a-z0-9][a-zA-Z0-9-]*-[0-9a-f]{8}-[a-z0-9]+$' | sort -u; }   # L6 10:1xZ: + placer START tags (l1tl15971/l2tl15984 ends were missed)   # no upper bound (XO 09:0xZ)
[ "${GW_TAGS_ONLY:-0}" = 1 ] && { gw_tags; exit 0; }
for i in $(seq 1 60); do
  gw_tags > gw-tags.txt
  comm -23 gw-tags.txt <(sort -u gw-graded.txt) > gw-open.txt
  [ -s gw-open.txt ] || { sleep 120; continue; }
  L=$(tr '\n' ' ' < gw-open.txt)
  out=""
  for h in worker_a worker_b; do
    o=$(timeout 90 bash /var/tmp/lane-fleet/bh.sh $h run "for t in $L; do for f in \$(ls ~/nostromo-l*/detached/\$t*.log 2>/dev/null); do grep -aq '^DETACHED-END' \"\$f\" && { echo \"END \$t\"; grep -a '^== rc=\|^DETACHED-END' \"\$f\" | cut -c1-200; echo \"tests-nonzero-lines=\$(grep -ac '^test result: .* [1-9][0-9]* passed' \"\$f\") fail-lines=\$(grep -ac '^test result: FAILED' \"\$f\")\"; grep -a ' Summary .* tests run' \"\$f\" | cut -c1-120; }; done; done" </dev/null 2>/dev/null)
    out="$out$o"$'\n'
  done
  if grep -q "^END " <<< "$out"; then pr=$(grep "^END " <<< "$out" | awk '{print $2}' | grep -E -f gw-prio.txt | tr '\n' ' '); [ -n "$pr" ] && echo "PRIO-END (XO: #85952/#85958/38 candidate/pre-cut; to XO + owner first): $pr"; echo "GW-ENDED $(date -u +%TZ)"; echo "$out" | grep -v '^$' | awk 'function pr(){print "STEPS " t ": ok=" ok " failed=" bad (bad?" FAILING:"f:"")} /^END /{if(t)pr(); t=$2; split("",s); ok=0; bad=0; f=""; print; next} /^== rc=/{if(!s[$0]++){if($2=="rc=0")ok++; else {bad++; f=f" "$3}}; print; next} {print} END{if(t)pr()}'; grep "^END " <<< "$out" | awk '{print $2}' >> gw-graded.txt; exit 0; fi
  sleep 120
done
echo "GW-QUIET $(date -u +%TZ)"
