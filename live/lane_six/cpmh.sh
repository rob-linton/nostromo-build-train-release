#!/usr/bin/env bash
# check-preview-manual-hold.sh: the Program B manual-page hold (design: L9's PREVIEW-SETTING.md section 4; rule B-4:
# a row on the integration tip is RELEASED or DARK before a chat window).
#
# For each page in docs/preview-hold.tsv whose rows have not all passed their stage gates
# (docs/preview-gates-passed.txt):
#   edited  the served page (under docs/<book>/src/) is byte-equal to main's copy at BASE, and the integration text
#           is in the sidecar docs/<book>/preview/<same path>;
#   new     the page is not under src/, its book's SUMMARY.md does not list it, and the sidecar exists.
# Two oracles from git, not from the manifest:
#   row to pages  each held row's own commit (subject ending "(#N)", or "Merge pull request #N "): every book page it
#                 touched must be held here;
#   page to rows  every commit since BASE on HEAD's first-parent chain (merges skipped) that touched a held page and
#                 names a PR "(#N)" must be one of that page's rows or co_rows, or an "exempt" line.
# A "served <TAB> page <TAB> reason" line (an XO decision to keep serving a page that held rows edited, e.g. because
# the product links to it) lets the row-to-pages oracle skip that one page; the page is not held, and every other
# page those rows touched still must be.
#
# Modes, decided from git: INTEGRATION when the held rows' commits are in HEAD's history (all checks); MAIN when none
# of them are, as after a squash window lands the manifest on main. On main, main's text is the truth, so edited pages
# and the two oracles are not checked; new pages must still be unserved and every sidecar must exist. Some rows found
# and others not is NO DATA.
#
# BASE defaults to `git merge-base HEAD origin/main` (main's text at the last sync into the branch).
# Usage: check-preview-manual-hold.sh [--base REF]
# Exit: 0 PASS; 1 FAIL; 2 could not look (no manifest, no base, no page, or rows only partly found). 2 is never a pass.
set -uo pipefail
BASE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --base) BASE="${2:?--base needs a ref}"; shift 2 ;;
    -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
    *) echo "check-preview-manual-hold: unknown argument $1" >&2; exit 2 ;;
  esac
done
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "NO DATA: not in a git work tree"; exit 2; }
cd "$ROOT" || exit 2
MAN=docs/preview-hold.tsv; PASSED=docs/preview-gates-passed.txt
[ -f "$MAN" ] || { echo "NO DATA: $MAN missing"; exit 2; }
[ -f "$PASSED" ] || { echo "NO DATA: $PASSED missing"; exit 2; }
if [ -z "$BASE" ]; then
  BASE="$(git merge-base HEAD origin/main 2>/dev/null)" || { echo "NO DATA: no merge-base with origin/main (fetch it, or pass --base)"; exit 2; }
fi
git rev-parse -q --verify "$BASE^{commit}" >/dev/null || { echo "NO DATA: base $BASE is not a commit"; exit 2; }

declare -A GATE_OK=() PAGE=() EXEMPT=() ROWC=() SERVED=()
while IFS= read -r g; do g="${g%%#*}"; g="${g//[[:space:]]/}"; [ -n "$g" ] && GATE_OK["$g"]=1; done < "$PASSED"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
git log --format='%H %s' HEAD > "$TMP/log" || { echo "NO DATA: git log failed"; exit 2; }
fail=0; n=0; held_n=0
bad() { echo "FAIL: $*"; fail=1; }
prnum() { sed -nE 's/.*\(#([0-9]+)\)$/\1/p; s/^Merge pull request #([0-9]+) .*/\1/p' | head -1; }
rowcommit() { awk -v n="$1" '{s=$0; sub(/^[0-9a-f]+ /,"",s)} s ~ ("\\(#" n "\\)$") || index(s, "Merge pull request #" n " ")==1 {print $1; exit}' "$TMP/log"; }

# pass 1: pages, exempt lines, and each held row's commit (decides the mode)
found=0; missing=0
while IFS=$'\t' read -r page kind rows co; do
  case "$page" in
    ''|'#'*) continue ;;
    exempt) if [[ "${kind:-}" =~ ^[0-9]+$ ]]; then EXEMPT["$kind"]=1; else bad "exempt line needs a PR number"; fi; continue ;;
    served) if [[ "${kind:-}" =~ ^docs/[a-z-]+/src/.+\.md$ ]] && [ -n "${rows:-}" ]; then SERVED["$kind"]=1
            else bad "served line needs docs/<book>/src/<path>.md and a reason"; fi; continue ;;
  esac
  PAGE["$page"]=1
  IFS=',' read -r -a rp <<< "${rows:-}"
  for pg in "${rp[@]}"; do
    pr="${pg%%:*}"; [[ "$pr" =~ ^[0-9]+$ ]] || continue; [ -n "${ROWC[$pr]+x}" ] && continue
    ROWC["$pr"]="$(rowcommit "$pr")"
    if [ -n "${ROWC[$pr]}" ]; then found=$((found+1)); else missing=$((missing+1)); fi
  done
done < "$MAN"
if [ "$found" -gt 0 ] && [ "$missing" -gt 0 ]; then
  for pr in "${!ROWC[@]}"; do [ -z "${ROWC[$pr]}" ] && echo "NO DATA: row #$pr has no commit in HEAD's history"; done
  echo "PREVIEW-MANUAL-HOLD NO DATA ($found row(s) found, $missing not)"; exit 2
fi
MODE=integration; [ "$found" = 0 ] && MODE=main

# pass 2: each page
while IFS=$'\t' read -r page kind rows co; do
  case "$page" in ''|'#'*|exempt|served) continue ;; esac
  [ -n "${SERVED[$page]:-}" ] && bad "$page: both held and served"
  n=$((n+1))
  if [[ ! "$page" =~ ^docs/[a-z-]+/src/.+\.md$ ]] || [ -z "${rows:-}" ] || [ -z "${co:-}" ]; then
    bad "manifest line for '$page': expected docs/<book>/src/<path>.md, kind, rows, co_rows ('-' for none)"; continue
  fi
  book="${page#docs/}"; book="${book%%/*}"; rel="${page#docs/"$book"/src/}"
  side="docs/$book/preview/$rel"
  held=0; all="$rows"; [ "$co" != "-" ] && all="$all,$co"
  declare -A LISTED=()
  IFS=',' read -r -a pairs <<< "$all"
  for pg in "${pairs[@]}"; do
    [[ "$pg" =~ ^[0-9]+:G-[A-Z0-9.]+$ ]] || { bad "$page: '$pg' is not PR:GATE"; continue; }
    LISTED["${pg%%:*}"]=1
    [ -n "${GATE_OK[${pg#*:}]:-}" ] || held=1
  done
  if [ "$held" = 1 ]; then
    held_n=$((held_n+1))
    [ -f "$side" ] || bad "$page: no sidecar $side"
    case "$kind" in
      edited)
        if [ "$MODE" = integration ]; then
          if ! git cat-file -e "$BASE:$page" 2>/dev/null; then bad "$page: not on main at ${BASE:0:12} (kind should be new)"
          elif ! git show "$BASE:$page" | cmp -s - "$page"; then bad "$page: served text differs from main at ${BASE:0:12} (put the integration text in $side)"
          fi
        fi ;;
      new)
        if [ "$MODE" = integration ] && git cat-file -e "$BASE:$page" 2>/dev/null; then bad "$page: is on main at ${BASE:0:12} (kind should be edited)"; fi
        [ -e "$page" ] && bad "$page: a held new page is under src/ (keep it in $side)"
        if grep -qF -e "($rel)" -e "(./$rel)" -e "($rel#" -e "(./$rel#" "docs/$book/src/SUMMARY.md" 2>/dev/null; then bad "$page: listed in docs/$book/src/SUMMARY.md"; fi ;;
      *) bad "$page: kind '$kind' is not edited or new" ;;
    esac
    if [ "$MODE" = integration ]; then
      # page to rows: every PR commit since BASE that touched this page is listed or exempt
      git log --first-parent --no-merges --format='%H %s' "$BASE..HEAD" -- "$page" > "$TMP/pc" 2>/dev/null \
        || { echo "NO DATA: git log of $page failed"; exit 2; }
      while read -r h s; do
        pr="$(printf '%s\n' "$s" | prnum)"; [ -n "$pr" ] || continue
        [ -n "${LISTED[$pr]:-}" ] || [ -n "${EXEMPT[$pr]:-}" ] || bad "$page: row #$pr (${h:0:12}) edited it but is not in its rows or co_rows"
      done < "$TMP/pc"
    fi
  fi
  unset LISTED
done < "$MAN"

if [ "$MODE" = integration ]; then
  # row to pages: each held row's own commit touched only held book pages
  for pr in "${!ROWC[@]}"; do
    c="${ROWC[$pr]}"
    git diff --name-only "$c^1" "$c" -- 'docs/*/src/*.md' > "$TMP/rf" 2>/dev/null || { echo "NO DATA: cannot diff row #$pr (${c:0:12})"; exit 2; }
    while IFS= read -r f; do
      case "$f" in */SUMMARY.md) continue ;; esac
      [ -n "${PAGE[$f]:-}" ] || [ -n "${SERVED[$f]:-}" ] || bad "row #$pr (${c:0:12}) edited $f, which docs/preview-hold.tsv does not hold"
    done < "$TMP/rf"
  done
fi

[ "$n" -ge 1 ] || { echo "NO DATA: $MAN lists no page"; exit 2; }
echo "preview-manual-hold: mode $MODE, $n page(s) listed, $held_n held, base ${BASE:0:12}"
[ "$fail" = 1 ] && { echo "PREVIEW-MANUAL-HOLD FAIL"; exit 1; }
echo "PREVIEW-MANUAL-HOLD PASS"; exit 0
