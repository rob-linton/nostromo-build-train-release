#!/bin/bash
# window-priority-write.sh <PR> <head40>: L6 15 Dec (Captain 15 Dec via the observer: "give the chat branch priority to merge
# once a day"). The window owner's script calls this when the window's final head is declared. It writes rr/WINDOW-PRIORITY
# (pr, head, written-at, expiry at most 180 min later), which the main merge loop reads through rr/window-priority.py.
# Refuses (exit 1, one REFUSE line, nothing written) unless: PR is 4-6 digits; head is 40 lowercase hex and is the PR's
# head on GitHub now (git ls-remote refs/pull/<PR>/head); the TTL is 60..10800 s; no live WINDOW-PRIORITY file is present
# (a window from before local midnight still running counts); and this calendar day in Australia/Sydney (the Captain's
# day; observer 15 Dec) has no line in the day ledger rr/window-priority-days.txt (one use per local day: a second write the
# same day refuses, even after a lapse). Writes atomically (temp file in rr/ + mv), then appends the ledger line, one line
# to automerge.log, and calls window-arm-note.sh head <PR> <head40> (the signer's window-arm record, both rr dirs).
# In plain English: one priority window a day (Sydney time), 3 hours at most, for a head that really is the PR's head.
# Second write (L6 15 Dec, XO on the observer's 18:06 AEDT re-arm ruling): with WP_SECOND_REASON set (one line, 10..300
# chars) a day that already has ONE ledger line takes one more, with the reason appended to its ledger line; never a third.
# 3-HOUR WINDOW (L6 15 Dec; the Captain's answer ~19:22 AEDT "Until it merges, max 3 h (Recommended)", observer's design):
#   the cap is 180 min (TTL 60..10800 s, default 10800) from the write; the loop still lapses the file when the window merges.
#   RE-PIN: while the file is LIVE for the SAME PR, a write for that PR's new head re-pins it: head changes, written_at and the
#   expiry stay the ORIGINAL ones (repinned_at / repinned_from record the move), no ledger line is used, one automerge.log line
#   and the arm note are written. A live file for ANOTHER PR refuses. The same head again: nothing written (exit 0). A second
#   write with WP_SECOND_REASON is only for a day whose window has already lapsed (absent or expired file), on a named ruling.
# Test hooks (fixture only): WP_RR, WP_FILE, WP_LEDGER, WP_LOG, WP_NOW, WP_TTL_S, WP_REPO, WP_ARMNOTE, WP_DAY_TZ.
set -uo pipefail
RR=${WP_RR:-/var/tmp/example-lane/rr}; F=${WP_FILE:-$RR/WINDOW-PRIORITY}; L=${WP_LEDGER:-$RR/window-priority-days.txt}
LOG=${WP_LOG:-$RR/automerge.log}; G=${WP_REPO:-/home/reviewer/src/sample_project6}; TTL=${WP_TTL_S:-10800}
P=${1:-}; H=${2:-}; now=${WP_NOW:-$(date -u +%s)}
iso() { date -u -d "@$1" +%Y-%m-%dT%H:%M:%SZ; }
refuse() { echo "WINDOW-PRIORITY-WRITE REFUSE #${P:-?}: $*"; exit 1; }
[[ "$P" =~ ^[0-9]{4,6}$ ]] || refuse "usage: window-priority-write.sh <PR 4-6 digits> <head40>"
[[ "$H" =~ ^[0-9a-f]{40}$ ]] || refuse "head must be the full 40-hex sha (got '${H:0:50}')"
[[ "$TTL" =~ ^[0-9]+$ ]] && [ "$TTL" -ge 60 ] && [ "$TTL" -le 10800 ] || refuse "TTL $TTL s outside 60..10800 (180 min cap)"
[[ "$now" =~ ^[0-9]+$ ]] || refuse "bad clock '$now'"
gh_head=$(timeout 60 git -C "$G" ls-remote origin "refs/pull/$P/head" 2>/dev/null | cut -f1)
[ ${#gh_head} = 40 ] || refuse "could not read the PR's head (git ls-remote refs/pull/$P/head); nothing written, the day is not used"
[ "$gh_head" = "$H" ] || refuse "head ${H:0:8} is not the PR's head on GitHub (${gh_head:0:8}); nothing written"
day=$(TZ=${WP_DAY_TZ:-Australia/Sydney} date -d "@$now" +%F)   # observer 15 Dec: the Captain's local day, not UTC
exec 9>>"$L.lock" || refuse "ledger lock $L.lock not writable"
flock -w 30 9 || refuse "ledger lock busy for 30 s"
touch "$L" 2>/dev/null || refuse "ledger $L not writable"
kv() { sed -n "s/^$1=\\(.*\\)\$/\\1/p" "$F" 2>/dev/null | head -n 1; }
if [ -e "$F" ]; then
  fe=$(kv expires_at_epoch); fw=$(kv written_at_epoch); fp=$(kv pr); fh=$(kv head)
  [[ "$fe" =~ ^[0-9]+$ && "$fw" =~ ^[0-9]+$ ]] || refuse "a WINDOW-PRIORITY file is present and unreadable; the loop or a person must lapse it first"
  if [ "$fe" -gt "$now" ]; then   # LIVE: a re-pin for the same PR keeps the original expiry and uses no ledger line
    [ "$fp" = "$P" ] || refuse "a live window for #$fp is present (expiry $(iso "$fe")); a different PR is refused"
    [ "$fh" != "$H" ] || { echo "WINDOW-PRIORITY-SAME #$P ${H:0:8}: already the window head (expiry $(iso "$fe")); nothing written"; exit 0; }
    tmp=$(mktemp "$F.tmp.XXXXXX") || refuse "temp file in $(dirname "$F") not writable"
    printf 'pr=%s\nhead=%s\nwritten_at=%s\nwritten_at_epoch=%s\nexpires_at=%s\nexpires_at_epoch=%s\nrepinned_at=%s\nrepinned_from=%s\n' \
      "$P" "$H" "$(iso "$fw")" "$fw" "$(iso "$fe")" "$fe" "$(iso "$now")" "$fh" > "$tmp" && chmod 0644 "$tmp" && mv -f "$tmp" "$F" || { rm -f "$tmp"; refuse "re-pin write failed"; }
    echo "$(iso "$now") WINDOW-PRIORITY: re-pinned: window #$P ${fh:0:8} -> ${H:0:8}, expiry kept $(iso "$fe") (no ledger use; day $day, Sydney)" >> "$LOG" 2>/dev/null
    echo "WINDOW-PRIORITY-REPINNED #$P ${fh:0:8} -> ${H:0:8} expires $(iso "$fe") (kept; no ledger use)"
    exec 9>&-
    an=$(WAN_NOW=$now bash "${WP_ARMNOTE:-$(dirname "$0")/window-arm-note.sh}" head "$P" "$H" 2>&1 </dev/null); anc=$?
    echo "$an" | sed 's/^/  /'
    [ $anc = 0 ] || echo "WINDOW-ARM-NOTE FAILED rc=$anc (the window is re-pinned; record the head by hand: window-arm-note.sh head $P $H)"
    exit 0
  fi
fi
used=$(grep -m 1 "^$day " "$L" 2>/dev/null); second=
if [ -n "$used" ]; then   # L6 15 Dec (XO, observer re-arm 18:06 AEDT): one second write a day, only with its reason written in
  [ -n "${WP_SECOND_REASON:-}" ] || refuse "one use per local day (${WP_DAY_TZ:-Australia/Sydney}): $day is already used ($used); a ruled second write needs WP_SECOND_REASON"
  [ "$(grep -c "^$day " "$L" 2>/dev/null)" -lt 2 ] || refuse "$day already has its second use; no third write"
  [[ "$WP_SECOND_REASON" != *$'\n'* && "$WP_SECOND_REASON" != *$'\t'* && ${#WP_SECOND_REASON} -ge 10 && ${#WP_SECOND_REASON} -le 300 ]] || refuse "WP_SECOND_REASON must be one line, 10..300 chars"
  second=" second: $WP_SECOND_REASON"
fi
exp=$(( now + TTL )); tmp=$(mktemp "$F.tmp.XXXXXX") || refuse "temp file in $(dirname "$F") not writable"
printf 'pr=%s\nhead=%s\nwritten_at=%s\nwritten_at_epoch=%s\nexpires_at=%s\nexpires_at_epoch=%s\n' \
  "$P" "$H" "$(iso "$now")" "$now" "$(iso "$exp")" "$exp" > "$tmp" && chmod 0644 "$tmp" && mv -f "$tmp" "$F" || { rm -f "$tmp"; refuse "write failed"; }
echo "$day $P $H $(iso "$now") expires $(iso "$exp")$second" >> "$L" || { rm -f "$F"; refuse "ledger append failed; file removed"; }
echo "$(iso "$now") WINDOW-PRIORITY: written: window #$P ${H:0:8} until $(iso "$exp") ($([ -n "$second" ] && echo second || echo one) use for $day, Sydney${second:+; reason:${second# second:}})" >> "$LOG" 2>/dev/null
echo "WINDOW-PRIORITY-WRITTEN #$P ${H:0:8} written $(iso "$now") expires $(iso "$exp") (day $day Sydney)"
exec 9>&-   # the ledger lock is not held across the note
an=$(WAN_NOW=$now bash "${WP_ARMNOTE:-$(dirname "$0")/window-arm-note.sh}" head "$P" "$H" 2>&1 </dev/null); anc=$?
echo "$an" | sed 's/^/  /'
[ $anc = 0 ] || echo "WINDOW-ARM-NOTE FAILED rc=$anc (the window is written; record the head by hand: window-arm-note.sh head $P $H)"
