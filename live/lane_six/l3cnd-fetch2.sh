# l3cnd-fetch2.sh: wait for l3cndb16139 to LAUNCH (placements.log gives host + slot), then for its DETACHED-END; if every step is rc 0,
# copy ONLY the *.deb files to /var/tmp/l3-b9/lab-debs-c64083e4/ (base64 over the pinned builder ssh), sha256 checked on both ends.
P=/var/tmp/example-lane/rr/placements.log; BH=/var/tmp/lane-fleet/bh.sh; O=/var/tmp/l3-b9/lab-debs-c64083e4
for i in $(seq 1 180); do l=$(grep -E ' LAUNCHED l3cndb16139-c64083e4 ' $P | tail -1); [ -n "$l" ] && break; sleep 20; done
[ -n "$l" ] || { echo "NOT LAUNCHED in 60 min"; exit 1; }; echo "LAUNCH: $l"
ip=$(awk '{print $4}' <<< "$l"); s=$(awk '{print $5}' <<< "$l"); case "$ip" in 198.51.100.66) h=worker_a;; 198.51.100.15) h=worker_b;; *) echo "unknown host $ip"; exit 1;; esac
L="~/review_lane/detached/l3cndb16139-c64083e4-$s.log"
for i in $(seq 1 120); do e=$(timeout 60 bash $BH $h run "grep -a ^DETACHED-END $L | tail -1" 2>/dev/null | grep DETACHED-END); [ -n "$e" ] && break; sleep 30; done
echo "END: ${e:-none} on $h slot $s at $(date -u +%TZ)"
st=$(timeout 60 bash $BH $h run "grep -a '^== rc=' $L | sort -u" 2>&1); echo "$st"
timeout 60 bash $BH $h run "grep -aE '^[0-9a-f]{64}  /' $L | sort -u; grep -aE '^(Package|Version|Architecture|Depends):' $L | head -8; grep -aE 'FATAL' $L | head -3" 2>&1
grep -q 'rc=[1-9]' <<< "$st" && { echo "NOT COPIED: a step is red"; exit 1; }; grep -q 'rc=0' <<< "$st" || { echo "NOT COPIED: no step results"; exit 1; }
mkdir -p "$O"; for f in $(timeout 60 bash $BH $h run 'ls /home/builduser/l3cn-deb-c64083e4/*.deb' 2>/dev/null | grep '\.deb$'); do
  b=$(basename "$f"); rs=$(timeout 60 bash $BH $h run "sha256sum $f" 2>/dev/null | awk '{print $1}')
  timeout 600 bash $BH $h run "base64 -w0 $f" 2>/dev/null | base64 -d > "$O/$b.part" && mv "$O/$b.part" "$O/$b"
  ls_=$(sha256sum "$O/$b" | awk '{print $1}'); [ "$rs" = "$ls_" ] && echo "COPIED-OK $b $ls_" || { echo "SHA-MISMATCH $b remote=$rs local=$ls_"; rm -f "$O/$b"; }
done; ls -la "$O"
