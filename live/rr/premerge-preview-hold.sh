#!/usr/bin/env bash
# premerge-preview-hold.sh: before a squash, run check-preview-manual-hold.sh on the TRIAL squash commit
# (git's merge of base+head, parent=base, subject "<title> (#N)"), and refuse on rc!=0 (XO 12 Dec; observer YES 12 Dec 09:28).
# Why: #86276 squashed from a head two int commits behind; no textual conflict, but the merged tree + its own "(#86276)"
# subject failed the gate (27 FAIL lines on int). The gate reads commit subjects, so a tree-only check is not enough.
# Usage: premerge-preview-hold.sh --git-dir G --base B --head H --pr N --subject S --main M
#   B = the branch tip the squash lands on (origin/main or integration tip); M = origin/main sha (the gate's merge-base).
# Exit: 0 PASS or not triggered; 12 gate refused (rc!=0) or trial merge conflicted; 13 could not look (fail closed).
set -uo pipefail
while [ $# -gt 0 ]; do case "$1" in
  --git-dir) GD=$2;; --base) B=$2;; --head) H=$2;; --pr) N=$2;; --subject) S=$2;; --main) M=$2;;
  *) echo "PREMERGE-PH COULD-NOT-LOOK bad arg $1"; exit 13;; esac; shift 2; done
for v in GD B H N S M; do [ -n "${!v:-}" ] || { echo "PREMERGE-PH COULD-NOT-LOOK missing --$v"; exit 13; }; done
g() { git --git-dir="$GD" "$@"; }
B=$(g rev-parse --verify "$B^{commit}") && H=$(g rev-parse --verify "$H^{commit}") && M=$(g rev-parse --verify "$M^{commit}") \
  || { echo "PREMERGE-PH COULD-NOT-LOOK unresolved base/head/main"; exit 13; }
# Trigger: the PR touches docs/preview-hold.tsv, a preview sidecar, or a page the hold file (base or head) lists.
MB=$(g merge-base "$B" "$H") || { echo "PREMERGE-PH COULD-NOT-LOOK no merge-base"; exit 13; }
CH=$(g diff --name-only "$MB" "$H") || { echo "PREMERGE-PH COULD-NOT-LOOK diff"; exit 13; }
HELD=$( { g show "$B:docs/preview-hold.tsv" 2>/dev/null; g show "$H:docs/preview-hold.tsv" 2>/dev/null; } \
  | awk -F'\t' '$1=="served"{print $2; next} $1 ~ /\.md$/ {print $1}' | sort -u)
hit=$(printf '%s\n' "$CH" | awk -v held="$HELD" 'BEGIN{n=split(held,a,"\n"); for(i=1;i<=n;i++) h[a[i]]=1}
  $0=="docs/preview-hold.tsv" || $0 ~ /^docs\/[^/]+\/preview\// || ($0 in h) {print; exit}')
[ -n "$hit" ] || { echo "PREMERGE-PH not triggered (no hold file, sidecar or held page touched)"; exit 0; }
T=$(mktemp -d) || exit 13; trap 'rm -rf "$T"' EXIT
# Throwaway shared clone: the trial merge and commit objects live only in $T (never a ref or object in the train clone).
git clone -q --shared --no-checkout "$GD" "$T/c" 2>/dev/null || { echo "PREMERGE-PH COULD-NOT-LOOK clone"; exit 13; }
git -C "$T/c" merge-tree --write-tree "$B" "$H" > "$T/mt" 2>/dev/null; mt=$?
[ "$mt" = 0 ] || { [ "$mt" = 1 ] && { echo "PREMERGE-PH REFUSE trial merge of $H onto $B conflicts"; exit 12; }; echo "PREMERGE-PH COULD-NOT-LOOK merge-tree rc=$mt"; exit 13; }
TREE=$(head -n 1 "$T/mt")
C=$(GIT_AUTHOR_NAME=premerge GIT_AUTHOR_EMAIL=premerge@local GIT_COMMITTER_NAME=premerge GIT_COMMITTER_EMAIL=premerge@local \
    git -C "$T/c" commit-tree "$TREE" -p "$B" -m "$S") || { echo "PREMERGE-PH COULD-NOT-LOOK commit-tree"; exit 13; }
# The BASE's copy of the gate runs, never the PR's (observer YES 12 Dec 09:3x): this runs in the merge loop, which holds
# the merge credentials, so a PR's own edit to the gate script must never execute here. No gate in the base: fail closed.
# No gate in the base (observer ruling 12 Dec 09:3x, four branches):
#   base has the hold file but no gate -> 13; neither on base nor in the trial -> not applicable, 0;
#   neither on base but the TRIAL has the hold file (#86058's window) -> the gate from the trusted merged ref
#   origin/integration/ExampleOrg-agents (fetched fresh; a failed fetch -> 13) runs against the trial (rc!=0 -> 12; that ref has no gate -> 13); anything else -> 13.
if ! { git -C "$T/c" show "$B:scripts/check-preview-manual-hold.sh" > "$T/gate.sh" 2>/dev/null && [ -s "$T/gate.sh" ]; }; then
  if git -C "$T/c" cat-file -e "$B:docs/preview-hold.tsv" 2>/dev/null; then
    echo "PREMERGE-PH COULD-NOT-LOOK no gate in base $B but the base has docs/preview-hold.tsv"; exit 13
  elif ! git -C "$T/c" cat-file -e "$C:docs/preview-hold.tsv" 2>/dev/null; then
    echo "PREMERGE-PH not applicable: no hold on base or trial (#$N)"; exit 0
  fi
  # A fresh copy of the trusted ref first: a stale local ref could carry an old gate (observer YES 12 Dec 09:34).
  g fetch -q origin "+refs/heads/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents" 2> "$T/fetch.err" \
    || { echo "PREMERGE-PH COULD-NOT-LOOK fetch of origin/integration/ExampleOrg-agents failed (a stale gate is never used): $(head -c 200 "$T/fetch.err" | tr '\n' ' ')"; exit 13; }
  TR=$(g rev-parse --verify -q "refs/remotes/origin/integration/ExampleOrg-agents^{commit}") \
    || { echo "PREMERGE-PH COULD-NOT-LOOK trial has the hold file, base has no gate, no trusted ref origin/integration/ExampleOrg-agents"; exit 13; }
  g show "$TR:scripts/check-preview-manual-hold.sh" > "$T/gate.sh" 2>/dev/null && [ -s "$T/gate.sh" ] \
    || { echo "PREMERGE-PH COULD-NOT-LOOK trial has the hold file, base has no gate, trusted ref ${TR:0:12} has no gate"; exit 13; }
  echo "PREMERGE-PH base has no gate; the trial has the hold file: running the gate from origin/integration/ExampleOrg-agents ${TR:0:12}"
fi
git -C "$T/c" update-ref refs/remotes/origin/main "$M" && git -C "$T/c" checkout -q --detach "$C" \
  || { echo "PREMERGE-PH COULD-NOT-LOOK checkout"; exit 13; }
out=$(cd "$T/c" && bash "$T/gate.sh" 2>&1); rc=$?
printf '%s\n' "$out" | grep -E '^(FAIL|NO DATA)' | head -n 5
printf '%s\n' "$out" | tail -n 1
[ "$rc" = 0 ] || { echo "PREMERGE-PH REFUSE gate rc=$rc on trial squash of #$N ($H onto $B; touched $hit)"; exit 12; }
echo "PREMERGE-PH PASS #$N trial $C"
