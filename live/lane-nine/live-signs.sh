#!/bin/bash
# L9 9 Dec (interim until the signer writes it, XO/L6): every open PR whose CURRENT head has a gated-ok receipt.
# Read-only on GitHub and gated-ok; writes only /var/tmp/lane-nine/live-signs.tsv (tmp + mv). Line 1: "# written <epoch> <UTC>".
set -u
OUT=/var/tmp/lane-nine/live-signs.tsv; OK=/var/tmp/example-lane/gated-ok
REPO=$(git -C /home/reviewer/src/sample_project remote get-url origin | sed -E 's#.*github.com[:/]##;s#\.git$##')
T=$(mktemp /var/tmp/lane-nine/.live-signs.XXXXXX) || exit 1
L=$(gh pr list -R "$REPO" --state open --limit 500 --json number,headRefOid,baseRefName -q '.[] | "\(.number) \(.headRefOid) \(.baseRefName)"' </dev/null 2>/dev/null); grc=$?
n=$(printf '%s\n' "$L" | grep -c '^[0-9]')
# L9 13 Dec (XO, observer finding): refuse only a failed or near-empty list (gh rc != 0, or under 5 PRs). The old floor of 50
# failed every run once the drafts were disposed (47 open) and left the tsv stale from 21:58 AEDT.
if [ "$grc" -ne 0 ] || [ "$n" -lt 5 ]; then echo "live-signs: gh rc=$grc gave $n PRs: not written" >&2; rm -f "$T"; exit 2; fi
{ echo "# written $(date +%s) $(date -u +%FT%TZ) open=$n"
  printf '%s\n' "$L" | while read -r p h b; do f="$OK/$h"; [ -f "$f" ] && grep -q "^#$p " "$f" && printf '%s\t%s\t%s\t%s\n' "$p" "$h" "$b" "$(stat -c %Y "$f")"; done; true
} > "$T" && chmod 644 "$T" && mv -f "$T" "$OUT"
