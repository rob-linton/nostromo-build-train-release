#!/bin/bash
# L6 1 Dec (XO disk order): list (DRY=1, default) or remove my clone's /var/tmp worktrees that are: clean (no tracked/untracked
# changes), whose HEAD is found elsewhere (on origin/main, any remote branch, or a MERGED PR's head), whose PR is MERGED/none
# with the remote branch gone, not a cwd/arg of any running process, and not named in any script or text under /var/tmp/poc-l6-*/.
set -u; G=/home/reviewer/src/sample_project6; cd $G; DRY=${DRY:-1}
procs=$( (for p in /proc/[0-9]*; do readlink $p/cwd 2>/dev/null; tr '\0' ' ' < $p/cmdline 2>/dev/null; echo; done) 2>/dev/null )
NAMED=/tmp/l6-wtprune-named.txt; find /var/tmp/poc-l6-* /var/tmp/l6-* -maxdepth 2 -type f \( -name '*.sh' -o -name '*.py' -o -name '*.txt' -o -name '*.json' -o -name '*.md' \) -size -4M 2>/dev/null | xargs -r grep -ohsE '/var/tmp/poc-l6-[A-Za-z0-9._-]+' 2>/dev/null | sort -u > $NAMED
git worktree list --porcelain | awk '/^worktree /{w=$2} /^HEAD /{h=$2} /^branch /{b=$2} /^$/{print w, h, (b?b:"-"); w=h=b=""}' | grep "^/var/tmp/" | while read -r w h b; do
  [ -d "$w" ] || { echo "KEEP-MISSING $w"; continue; }
  sz=$(du -sm "$w" 2>/dev/null | cut -f1)
  [ -n "$(git -C "$w" status --porcelain 2>/dev/null | head -n1)" ] && { echo "KEEP-DIRTY $sz $w"; continue; }
  echo "$procs" | grep -qF "$w" && { echo "KEEP-INUSE $sz $w"; continue; }
  grep -qxF "$(echo "$w" | sed -E 's|^(/var/tmp/poc-l6-[^/]+).*|\1|')" $NAMED && { echo "KEEP-NAMED $sz $w"; continue; }
  br=${b#refs/heads/}; found=0
  git merge-base --is-ancestor $h origin/main 2>/dev/null && found=1
  [ $found = 0 ] && [ -n "$(git for-each-ref --contains $h refs/remotes 2>/dev/null | head -n1)" ] && found=1
  if [ "$br" != "-" ]; then
    [ -n "$(git ls-remote --heads origin "$br" 2>/dev/null)" ] && { echo "KEEP-REMOTE-BRANCH $sz $w $br"; continue; }
    st=$(gh pr list --state all --head "$br" --json state,headRefOid -q '.[0].state+" "+.[0].headRefOid' 2>/dev/null)
    case "$st" in MERGED*) [ "${st#MERGED }" = "$h" ] && found=1;; OPEN*) echo "KEEP-OPEN-PR $sz $w $br"; continue;; esac
  fi
  [ $found = 1 ] || { echo "KEEP-UNIQUE $sz $w $br"; continue; }
  if [ "$DRY" = 1 ]; then echo "WOULD-REMOVE $sz $w $br"; else git worktree remove "$w" && echo "REMOVED $sz $w $br" || echo "REMOVE-FAILED $w"; fi
done
