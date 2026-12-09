#!/bin/bash
# old-giveup.sh: one pass (XO 15:3xZ, on the observer's YES). Re-places a row from a launcher older than 1731 ONLY after it has given up.
# Source: the census of 9 Dec 15:28Z, one pair per row in /tmp/lane_six/oldrows: <tag>.stmt (the statement, verbatim, head pinned) and <tag>.meta
# (tag pr head launcher pid ppid census). A row has given up when its pick-loop PID AND its statement subshell (ppid) are both gone and no
# launch of <tag>-<head8> exists since the census (placements.log LAUNCHED line or a launch record). Then, and only then:
#   PR open at the same head, head not in the live-sign list  -> a one-row stay-in-line launcher with that statement, started as a unit;
#   otherwise                                                  -> dropped, with the reason.
# Every row is handled once (<tag>.done); each outcome is one line in rr/old-giveup.log. No process is stopped; no PID is touched.
D=${OGR_DIR:-/tmp/lane_six/oldrows}; L=${OGR_LOG:-/var/tmp/example-lane/rr/old-giveup.log}; PL=${OGR_PLACED:-/var/tmp/example-lane/rr/placements.log}
LD=${OGR_LAUNCH_DIR:-/var/tmp/example-lane/rr/launch}; SG=${OGR_SIGNS:-/var/tmp/lane-nine/live-signs.tsv}; HD=${OGR_HDR:-/tmp/lane_six/postcut-hdr-live.sh}
OUT=${OGR_OUT:-/tmp/lane_six}
cur() { if [ -n "${OGR_CUR_CMD:-}" ]; then $OGR_CUR_CMD "$1"; else (cd /home/reviewer/src/sample_project6 && timeout 60 gh pr view "$1" --json headRefOid,state -q '.headRefOid+" "+.state' 2>/dev/null); fi; }
signed() { local w; [ -r "$SG" ] || return 1; w=$(head -n 1 "$SG" | awk '$1=="#" && $2=="written" {print $3}'); [[ "$w" =~ ^[0-9]+$ ]] || return 1
  [ $(( $(date +%s) - w )) -le 600 ] || return 1; awk -F'\t' -v p="$1" -v h="$2" 'NR > 1 && $1 == p && $2 == h {f = 1} END {exit !f}' "$SG"; }
alive() { [[ "$1" =~ ^[0-9]+$ ]] && kill -0 "$1" 2>/dev/null; }
n=0; for m in "$D"/*.meta; do [ -e "$m" ] || continue; t=$(basename "$m" .meta); [ -e "$D/$t.done" ] && continue
  unset tag pr head launcher pid ppid census; . "$m"; h8=${head:0:8}; ts=$(date -u +%Y%m%dT%H%M%SZ)
  { alive "$pid" || alive "$ppid"; } && continue                                    # still waiting, or launching
  ci=$(date -u -d "@$census" +%FT%TZ)
  if [ -n "$(awk -v t="$tag-$h8" -v c="$ci" '$2=="LAUNCHED" && $3==t && $1 >= c {print; exit}' "$PL" 2>/dev/null)" ] \
     || [ -n "$(find "$LD" -maxdepth 1 -name "$tag-$h8-*.json" -newermt "@$census" 2>/dev/null | head -n 1)" ]; then
    echo "$(date -u +%FT%TZ) SEEN-LAUNCHED $tag #$pr $h8 (launcher $launcher)" >> "$L"; date -u +%FT%TZ > "$D/$t.done"; continue; fi
  read -r ch cs <<< "$(cur "$pr")"
  [[ "${ch:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "$(date -u +%FT%TZ) KEPT $tag #$pr: PR unreadable; next pass" >> "$L"; continue; }
  if [ "$cs" != OPEN ] || [ "$ch" != "$head" ]; then why="#$pr now ${ch:0:8} $cs (was $h8)"
  elif signed "$pr" "$head"; then why="#$pr $h8 holds a live sign"; else why=; fi
  if [ -n "$why" ]; then echo "$(date -u +%FT%TZ) DROPPED $tag (launcher $launcher): gave up; $why" >> "$L"; date -u +%FT%TZ > "$D/$t.done"; continue; fi
  lf=$OUT/postcut-rows-ogr-$tag-$ts.sh; { cat "$HD"; echo "# old-giveup re-place of $tag #$pr from launcher $launcher (gave up; census 15:28Z), verbatim, head $h8"; cat "$D/$t.stmt"; echo wait; } > "$lf"
  bash -n "$lf" || { echo "$(date -u +%FT%TZ) KEPT $tag: launcher fails bash -n; next pass" >> "$L"; continue; }
  if [ "${OGR_DRY:-0}" = 1 ]; then echo "$(date -u +%FT%TZ) REPLACED(dry) $tag #$pr $h8 (launcher $launcher) -> $lf" >> "$L"
  else systemd-run --user --unit="l6-rows-ogr-$tag-$ts" --collect bash -c "bash $lf > ${lf%.sh}.out 2>&1" >/dev/null 2>&1 \
       && echo "$(date -u +%FT%TZ) REPLACED $tag #$pr $h8 (launcher $launcher) -> unit l6-rows-ogr-$tag-$ts" >> "$L" \
       || { echo "$(date -u +%FT%TZ) KEPT $tag: systemd-run failed; next pass" >> "$L"; continue; }; fi
  date -u +%FT%TZ > "$D/$t.done"; n=$((n + 1))
done
echo "old-giveup pass $(date -u +%TZ): re-placed $n"
