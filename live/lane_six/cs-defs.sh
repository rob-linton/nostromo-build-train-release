headnow() { [ -n "${COVERSPLIT_HEAD_CMD:-}" ] && { $COVERSPLIT_HEAD_CMD 2>/dev/null | cut -c1-40; return; }
  local f=${COVERSPLIT_HEADCACHE:-/var/tmp/example-lane/rr/pr-heads.tsv} w h
  if [ -r "$f" ]; then w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}')
    if [[ "$w" =~ ^[0-9]+$ ]] && [ $(( $(date +%s) - w )) -le "${COVERSPLIT_HEADCACHE_MAX_AGE_S:-180}" ]; then
      h=$(awk -F'\t' -v p="${P#\#}" '$1==p {print $2; exit}' "$f"); [ ${#h} = 40 ] && { echo "$h"; return; }; fi; fi
  git -C /home/reviewer/src/sample_project6 ls-remote origin refs/pull/$P/head 2>/dev/null | cut -c1-40; }
# L6 16 Dec (observer YES 11:16 AEDT; 7 cover rows in 24 h dropped, #86952 a release blocker): just after a push the head cache can
# still name the OLD head, and "differs" was read as "moved". A differing head is now read again after COVERSPLIT_REREAD_S (5 s),
# straight from the remote, past the cache. It is a move only if that second read also differs, is not an ancestor of our head, and
# was not seen for this PR before our head (first mention in auto-one.log). Unreadable = not moved, as before. Every kept row is
# logged in coverone.log as STALE-HEAD-KEPT. Off: COVERSPLIT_STALEHEAD=0 or the file rr/COVER-STALEHEAD-OFF (old rule).
headfresh() { [ -n "${COVERSPLIT_FRESH_CMD:-${COVERSPLIT_HEAD_CMD:-}}" ] && { ${COVERSPLIT_FRESH_CMD:-$COVERSPLIT_HEAD_CMD} 2>/dev/null | cut -c1-40; return; }
  git -C /home/reviewer/src/sample_project6 ls-remote origin refs/pull/${P#\#}/head 2>/dev/null | cut -c1-40; }
seenbefore() { awk -v p="#${P#\#}" -v n="${1:0:8}" -v o="${H:0:8}" '{for (i = 2; i < NF; i++) if ($i == p) { if ($(i+1) == n) {r = 1; exit}
  if ($(i+1) == o) exit }} END {exit !r}' "${COVERSPLIT_SEEN_LOG:-/var/tmp/example-lane/rr/auto-one.log}" 2>/dev/null; }
stalekept() { echo "$(date -u +%FT%TZ) #${P#\#} ${H:0:8} STALE-HEAD-KEPT read ${1:0:8}: $2" >> "${COVERSPLIT_ONEROW_LOG:-coverone.log}"; }
moved() { local h f; h=$(headnow); [ ${#h} = 40 ] && [ "$h" != "$H" ] || return 1
  if [ "${COVERSPLIT_STALEHEAD:-1}" = 1 ] && [ ! -e "${COVERSPLIT_STALEHEAD_OFF:-/var/tmp/example-lane/rr/COVER-STALEHEAD-OFF}" ]; then
    sleep "${COVERSPLIT_REREAD_S:-5}"; f=$(headfresh)
    [ ${#f} = 40 ] || { stalekept "$h" "second read unreadable"; return 1; }
    [ "$f" = "$H" ] && { stalekept "$h" "second read is our head"; return 1; }
    git -C "${COVERSPLIT_REPO:-/home/reviewer/src/sample_project6}" merge-base --is-ancestor "$f" "$H" 2>/dev/null && { stalekept "$f" "an ancestor of our head"; return 1; }
    seenbefore "$f" && { stalekept "$f" "seen for this PR before our head"; return 1; }
    h=$f; fi
  MOVEDTO=$h; return 0; }
