#!/bin/bash
# union-carry.sh <PR> <tree40-new> <head40>: the docs-only union CARRY (XO + observer, 9 Dec ~16:2xZ; staged by L9).
# A union PASS that this PR's OWN union row earned on merged tree T_old is credited at the newer merged tree T_new when
#   (a) both trees are readable and `git diff --name-only T_old T_new` succeeds;
#   (b) every listed path is dropped by union-check.sh's own drop arm (read from union-check.sh at run time, never copied:
#       the case pattern on its "...|Documentation/*|...) continue;;" line; both arms must be identical, else no carry);
#   (c) union-check.sh's own planner, run dry on exactly that diff, plans nothing ("UNION-NOTHING"), so a dropped-looking
#       path that an earlier arm claims (backend/crates/**.md, frontend/**.md) still blocks the carry;
#   (d) the PASS was built from <head40>: its row's sim commit (rr/launch/<tag>.json "sha", tree == T_old) has the head as
#       its second parent, or (a squash sim, one parent) `git merge-tree --write-tree <sim parent> <head40>` == T_old.
# Prints "PASS <tag> CARRY from <T_old8> (docs-only main move: N paths)" and exits 0 on a carry; prints nothing and exits 1
# otherwise (every error fails closed: no carry). Read-only on every repo: merge-tree and the two synthetic commits for the
# dry planner go to a private object dir that is removed on exit.
set -u; P=${1:-} TN=${2:-} HD=${3:-}
U=${UNION_DIR:-/var/tmp/lane-nine/union}; G=${UNION_CARRY_GIT:-/home/reviewer/src/sample_project6}
UC=${UNION_CARRY_CHECK:-/var/tmp/lane-nine/union-check.sh}; LD=${UNION_CARRY_LAUNCH:-/var/tmp/example-lane/rr/launch}
[[ "$P" =~ ^[0-9]+$ ]] && [[ "$TN" =~ ^[0-9a-f]{40}$ ]] && [[ "$HD" =~ ^[0-9a-f]{40}$ ]] || exit 1
why() { [ -n "${UNION_CARRY_DEBUG:-}" ] && echo "NO-CARRY $*" >&2; return 0; }
GD=$(git -C "$G" rev-parse --absolute-git-dir 2>/dev/null) || { why "no repo $G"; exit 1; }
X=$(mktemp -d "${TMPDIR:-/tmp}/ucarry.XXXXXX") || exit 1; trap 'rm -rf "$X"' EXIT
mkdir -p "$X/obj/info" "$X/obj/pack"
alt="$GD/objects"; [ -s "$GD/objects/info/alternates" ] && alt="$alt:$(paste -sd: "$GD/objects/info/alternates")"
export GIT_OBJECT_DIRECTORY="$X/obj" GIT_ALTERNATE_OBJECT_DIRECTORIES="$alt${GIT_ALTERNATE_OBJECT_DIRECTORIES:+:$GIT_ALTERNATE_OBJECT_DIRECTORIES}"
g() { git -C "$G" "$@"; }
g cat-file -e "$TN^{tree}" 2>/dev/null || { why "T_new $TN unreadable"; exit 1; }
# (b) the drop arm, read from union-check.sh: the case pattern before ") continue;;" / ") ;;" that names Documentation/*
arms=$(grep -oE '^[[:space:]]*[^()#[:space:]]*Documentation/\*[^()[:space:]]*\)' "$UC" 2>/dev/null | sed -E 's/^[[:space:]]*//; s/\)$//' | sort -u)
[ "$(grep -c . <<< "$arms")" = 1 ] || { why "drop arm not found exactly once in $UC: [$arms]"; exit 1; }
[[ "$arms" =~ ^[A-Za-z0-9_./*|-]+$ ]] || { why "drop arm has unexpected characters: $arms"; exit 1; }
shopt -s extglob; DROP="@($arms)"
# candidates: this PR's own PASS files (tag l9union[c|tip]<P>- or for=#P), newest first; never PASS-BATCH, never FOREIGN
for f in $(ls -t "$U" 2>/dev/null | grep -xE '[0-9a-f]{40}'); do
  [ "$f" = "$TN" ] && continue
  st=$(head -n 1 "$U/$f" 2>/dev/null) || continue
  case "$st" in "PASS l9union"*) ;; *) continue;; esac
  tag=$(awk '{print $2}' <<< "$st")
  [[ "$tag" =~ ^l9union(c|tip)?([0-9]+)-([0-9a-f]{8})-[a-z0-9]+$ ]] || continue
  [ "${BASH_REMATCH[2]}" = "$P" ] || continue
  sim8=${BASH_REMATCH[3]}
  # (d) the head: the row's own launch record names the full sim; its tree must be T_old
  sim=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("sha",""))' "$LD/$tag.json" 2>/dev/null)
  [[ "$sim" =~ ^[0-9a-f]{40}$ ]] && [ "${sim:0:8}" = "$sim8" ] || { why "$tag: no launch record sha"; continue; }
  [ "$(g rev-parse -q --verify "$sim^{tree}" 2>/dev/null)" = "$f" ] || { why "$tag: sim tree != $f"; continue; }
  par=$(g rev-list --parents -n 1 "$sim" 2>/dev/null) || { why "$tag: sim parents unreadable"; continue; }
  set -- $par
  if [ $# = 3 ]; then [ "$3" = "$HD" ] || { why "$tag: head moved (${3:0:8} != ${HD:0:8})"; continue; }
  elif [ $# = 2 ]; then mt=$(g merge-tree --write-tree "$2" "$HD" 2>/dev/null | head -n 1)
    [ "$mt" = "$f" ] || { why "$tag: merge-tree(${2:0:8}, ${HD:0:8})=${mt:0:8} != ${f:0:8}"; continue; }
  else why "$tag: sim has $(( $# - 1 )) parents"; continue; fi
  # (a) the move between the two merged trees
  d=$(g diff --name-only --no-renames "$f" "$TN" 2>/dev/null) || { why "$tag: diff $f $TN failed"; continue; }
  n=0; bad=; while IFS= read -r p; do [ -z "$p" ] && continue; n=$((n + 1)); case "$p" in $DROP) ;; *) bad=$p; break;; esac; done <<< "$d"
  [ -z "$bad" ] || { why "$tag: $bad is not dropped by the arm"; continue; }
  # (c) union-check's own planner, dry, on exactly that diff (two synthetic commits in the private object dir)
  if [ "$n" -gt 0 ]; then
    ca=$(GIT_AUTHOR_NAME=c GIT_AUTHOR_EMAIL=c@x GIT_COMMITTER_NAME=c GIT_COMMITTER_EMAIL=c@x GIT_AUTHOR_DATE='@1 +0000' GIT_COMMITTER_DATE='@1 +0000' g commit-tree "$f" -m carry-old </dev/null 2>/dev/null) || { why "$tag: commit-tree old"; continue; }
    cm=$(GIT_AUTHOR_NAME=c GIT_AUTHOR_EMAIL=c@x GIT_COMMITTER_NAME=c GIT_COMMITTER_EMAIL=c@x GIT_AUTHOR_DATE='@1 +0000' GIT_COMMITTER_DATE='@1 +0000' g commit-tree "$TN" -p "$ca" -m carry-new </dev/null 2>/dev/null) || { why "$tag: commit-tree new"; continue; }
    mkdir -p "$X/u"; [ -e "$U/THREE-OFF" ] && : > "$X/u/THREE-OFF"; nc=0; [ -e "$U/CRATES-NARROW-ON" ] && nc=1
    pl=$(UNION_DRY=1 UNION_G="$G" UNION_DIR="$X/u" UNION_BRANCH=main UNION_CRATES_NARROW=$nc bash "$UC" "$cm" "$ca" "$cm" "c$P" 2>/dev/null </dev/null | tail -n 1)
    [ "$pl" = "UNION-NOTHING tree $TN" ] || { why "$tag: planner says [$pl]"; continue; }
  fi
  echo "PASS $tag CARRY from ${f:0:8} (docs-only main move: $n paths)"; exit 0
done
why "no carriable PASS for #$P"; exit 1
