#!/bin/bash
# window-migexempt.sh <gitdir> <PR> <head40> <base-commitish>: the WINDOW-ONLY MIGRATION-ORDER exemption
# (XO minute 12 Dec ~20:4xZ, observer direction, delegated; install-first).
# A release window carries integration's older migration stamps by design, and sqlx applies them out of order (proven
# 11 Dec, l9migp). So for the window PR only, a migration that sorts at or below the base's highest stamp is allowed
# when that SAME file (same name, byte-identical blob) is already on origin/integration/ExampleOrg-agents.
# Rules:
#   - only the window PRs: #86058, #86761, #86833 plus every PR declared in rr/window-priority-days.txt (WX_PRS overrides; #86761 = window 2, XO 14 Dec; #86833 = window 3, observer 15 Dec 19:17 AEDT); any other PR -> exit 1, no exemption;
#   - BAD = a backend/migrations/ file the head adds (name absent from the base tree) whose 14-digit stamp is <= the
#     base's highest stamp;
#   - every BAD file must exist at the int ref (WX_INT, default origin/integration/ExampleOrg-agents) with the same blob id,
#     OR (XO (b) 12 Dec, observer Option A) exist at the int ref under the same name with its head blob pinned in
#     rr/window-migexempt-edits.txt (WX_EDITS);
#   - any BAD file that fails -> exit 1 and the refusal names it; a git read that fails -> exit 2 (never a pass).
# Prints one line, starting "MIGRATION-ORDER WINDOW-EXEMPT" (exit 0), "MIGRATION-ORDER WINDOW-REFUSE" (exit 1) or
# "MIGRATION-ORDER WINDOW-COULD-NOT-LOOK" (exit 2). Callers: rr/auto-one.sh, /tmp/lane_six/pc-base.sh, rr/automerge.sh.
# In plain English: the release window may bring integration's own older database migrations along, but nothing new.
set -u
G=${1:?gitdir} P=${2:?pr} H=${3:?head} B=${4:?base}
INT=${WX_INT:-origin/integration/ExampleOrg-agents}
# L6 15 Dec (observer 19:17 AEDT backlog, XO): the window list is read from the DECLARED windows, not a hand list. Every window
#   declaration writes a line "<day> <PR> <head> ..." to rr/window-priority-days.txt (window-priority-write.sh), so a PR named there
#   on any day is a window PR. WX_PRS, when set, replaces the whole list (fixtures); the three PRs below predate the ledger.
#   An unreadable ledger leaves the historical list (a window then refuses here as before: no wider exemption).
WXL=${WX_LEDGER:-$(dirname "$0")/window-priority-days.txt}
wxp=${WX_PRS:-"16058 16761 16833 $(awk '$2 ~ /^[0-9][0-9][0-9][0-9][0-9]?[0-9]?$/ {print $2}' "$WXL" 2>/dev/null | sort -u | tr '\n' ' ')"}
case " $wxp " in *" $P "*) ;; *) echo "MIGRATION-ORDER WINDOW-REFUSE #$P is not a window PR (no exemption; declared: ${wxp% })"; exit 1;; esac
g() { git -C "$G" "$@"; }
bt=$(g ls-tree --name-only "$B" backend/migrations/ 2>/dev/null) || { echo "MIGRATION-ORDER WINDOW-COULD-NOT-LOOK base $B unreadable"; exit 2; }
ht=$(g ls-tree --name-only "$H" backend/migrations/ 2>/dev/null) || { echo "MIGRATION-ORDER WINDOW-COULD-NOT-LOOK head ${H:0:8} unreadable"; exit 2; }
g rev-parse -q --verify "$INT^{commit}" >/dev/null 2>&1 || { echo "MIGRATION-ORDER WINDOW-COULD-NOT-LOOK int ref $INT unreadable"; exit 2; }
bm=$(printf '%s\n' "$bt" | sed 's#.*/##' | grep -oE '^[0-9]{14}' | sort | tail -n 1)
[ -n "$bm" ] || { echo "MIGRATION-ORDER WINDOW-COULD-NOT-LOOK base max unreadable"; exit 2; }
bad=(); while IFS= read -r f; do
  [ -n "$f" ] || continue; s=$(basename "$f" | grep -oE '^[0-9]{14}') || continue
  [ "$s" \> "$bm" ] || bad+=("$f")
done < <(comm -13 <(printf '%s\n' "$bt" | sort) <(printf '%s\n' "$ht" | sort))
[ ${#bad[@]} -gt 0 ] || { echo "MIGRATION-ORDER WINDOW-EXEMPT #$P ${H:0:8}: no BAD stamp (nothing to exempt; base max $bm)"; exit 0; }
EDITS=${WX_EDITS:-/var/tmp/example-lane/rr/window-migexempt-edits.txt}; ed=()
# XO 12 Dec: "at its head": the exemption holds only at a head pinned as "HEAD <head40>" in the edits file (re-pin at a new head
# after checking the pinned blobs are unchanged)
awk -v h="$H" '$1=="HEAD" && $2==h {f=1} END {exit !f}' "$EDITS" 2>/dev/null || { echo "MIGRATION-ORDER WINDOW-REFUSE #$P ${H:0:8}: head not pinned (HEAD line) in $EDITS"; exit 1; }
miss=(); for f in "${bad[@]}"; do
  hb=$(g rev-parse -q --verify "$H:$f" 2>/dev/null) || { echo "MIGRATION-ORDER WINDOW-COULD-NOT-LOOK blob $f at ${H:0:8}"; exit 2; }
  ib=$(g rev-parse -q --verify "$INT:$f" 2>/dev/null) || ib=
  if [ -n "$ib" ] && [ "$ib" = "$hb" ]; then continue; fi
  # XO (b) 12 Dec: a deliberate window edit passes only at its pinned blob (rr/window-migexempt-edits.txt)
  if [ -n "$ib" ] && awk -v n="$(basename "$f")" -v b="$hb" '$1==n && $2==b {f=1} END {exit !f}' "$EDITS" 2>/dev/null; then ed+=("$(basename "$f")"); continue; fi
  miss+=("$(basename "$f")")
done
ish=$(g rev-parse --short=8 "$INT")
[ ${#miss[@]} = 0 ] && { echo "MIGRATION-ORDER WINDOW-EXEMPT #$P ${H:0:8}: ${#bad[@]} BAD stamp(s) <= base max $bm, byte-identical on $INT ($ish)${ed[0]:+, ${#ed[@]} pinned window edit(s): ${ed[*]}}"; exit 0; }
echo "MIGRATION-ORDER WINDOW-REFUSE #$P ${H:0:8}: ${#miss[@]} of ${#bad[@]} BAD stamp(s) not on $INT ($ish) byte-identical: ${miss[*]:0:5}"; exit 1
