#!/usr/bin/env bash
# Reclaim the aborted U12 chunk's unstaged test binaries (L6, XO GO 2026-11-01 ~00:2xZ). Runs ON ec2-buildnode_a as builder.
# Scope: test executables in the warm target's deps dir whose mtime falls in the aborted chunk's compile window
# (after b8 was built and staged at 23:00:41Z, before builder END rc 143 at 23:11:48Z). Keeps the dependency libraries
# (.rlib/.rmeta/.so/.d are never candidates) and every binary of a ready or staged batch (link count > 1, the same inode
# as a staged copy in /home/builduser/ucheck-*/bin, or named as a target path in a ready chunk's manifest). In-use guard:
# no candidate may appear in any readable /proc/*/cmdline, be under any process cwd, or be open as an fd; and no
# cargo/rustc may be using this target at all. MODE=dry (default) lists; MODE=delete removes by exact path.
set -u
T=/home/builduser/review_lane-c/remote-target-ucheck-c/debug/deps
FROM=${FROM:-'2026-10-31 23:00:42 UTC'}; TO=${TO:-'2026-10-31 23:12:00 UTC'}
MODE=${MODE:-dry}; LIST=/home/builduser/l6-reclaim-u12-aborted.list
[ -d "$T" ] || { echo "RECLAIM NODATA: no $T"; exit 2; }
busy=$(for p in /proc/[0-9]*; do tr '\0' ' ' < "$p/cmdline" 2>/dev/null | grep -E '(^|/)(cargo|rustc)( |$)' | grep -q 'remote-target-ucheck-c' && echo "${p#/proc/}"; done | tr '\n' ' ')
[ -n "$busy" ] && { echo "RECLAIM REFUSED: cargo/rustc using the target: pids $busy"; exit 3; }
mapfile -t cand < <(find "$T" -maxdepth 1 -type f -perm -u+x ! -name '*.so' ! -name '*.rlib' ! -name '*.rmeta' ! -name '*.d' \
  -newermt "$FROM" ! -newermt "$TO" | sort)
declare -A staged_ino=() ready_tp=()
while IFS= read -r f; do staged_ino["$(stat -c '%d:%i' "$f")"]=1; done < <(find /home/builduser/ucheck-*/bin -type f 2>/dev/null)
while IFS=$'\t' read -r _ _ tp _; do [ -n "$tp" ] && ready_tp["$tp"]=1; done < <(cat /home/builduser/ucheck-*/chunks/*.tsv 2>/dev/null)
declare -A inuse=()
for p in /proc/[0-9]*; do
  c=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null); w=$(readlink "$p/cwd" 2>/dev/null)
  case "$w" in "$T"*) inuse["cwd:$w"]=1;; esac
  for f in "$p"/fd/*; do l=$(readlink "$f" 2>/dev/null) || continue; case "$l" in "$T"/*) inuse["$l"]=1;; esac; done
  for x in "${cand[@]}"; do case "$c" in *"$x"*|*"$(basename "$x")"*) inuse["$x"]=1;; esac; done
done
[ "${#inuse[@]}" -gt 0 ] && printf 'in-use: %s\n' "${!inuse[@]}" | head -5
: > "$LIST"; keep_link=0; keep_staged=0; keep_ready=0; keep_use=0; bytes=0
for x in "${cand[@]}"; do
  if [ "$(stat -c %h "$x")" -gt 1 ]; then keep_link=$((keep_link + 1)); continue; fi
  if [ -n "${staged_ino[$(stat -c '%d:%i' "$x")]:-}" ]; then keep_staged=$((keep_staged + 1)); continue; fi
  if [ -n "${ready_tp[$x]:-}" ]; then keep_ready=$((keep_ready + 1)); continue; fi
  if [ -n "${inuse[$x]:-}" ]; then keep_use=$((keep_use + 1)); continue; fi
  echo "$x" >> "$LIST"; bytes=$((bytes + $(stat -c %s "$x")))
done
n=$(wc -l < "$LIST")
echo "window $FROM .. $TO: candidates ${#cand[@]}; kept link>1 $keep_link, staged inode $keep_staged, ready manifest $keep_ready, in use $keep_use; to delete $n files, $((bytes / 1048576)) MiB"
echo "exec files outside window (untouched): $(find "$T" -maxdepth 1 -type f -perm -u+x ! -name '*.so' ! -name '*.rlib' ! -name '*.rmeta' ! -name '*.d' \( ! -newermt "$FROM" -o -newermt "$TO" \) | wc -l)"
head -3 "$LIST" | sed 's#.*/#  e.g. #'
[ "$MODE" = delete ] || { echo "RECLAIM DRY $(df -BG --output=avail / | tail -1 | tr -d ' ') free"; exit 0; }
before=$(df -B1 --output=avail / | tail -1); d=0
while IFS= read -r x; do [ -f "$x" ] && rm -f -- "$x" && d=$((d + 1)); done < "$LIST"
after=$(df -B1 --output=avail / | tail -1)
echo "RECLAIM DONE deleted $d files; freed $(( (after - before) / 1073741824 ))G ($(( (after - before) / 1048576 )) MiB); now $(df -BG --output=avail / | tail -1 | tr -d ' ') free"
