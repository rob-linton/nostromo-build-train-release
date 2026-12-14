#!/bin/bash
# L6 read-only disk budget (XO MAJOR 17 Nov 13:4xZ): du of every target + top dirs vs df.
o=$HOME/review_lane/disk-budget.txt; exec > $o.tmp 2>&1
date -u +%FT%TZ; df -B1G --output=size,used,avail / | tail -1
echo "--- targets"; for t in $(ls -d $HOME/*/remote-target* $HOME/*/*target* $HOME/*/*/target 2>/dev/null | sort -u); do echo "$(du -sxBG "$t" 2>/dev/null | cut -f1) $t"; done
echo "--- home top"; du -sxBG $HOME/* $HOME/.cargo $HOME/.rustup 2>/dev/null | sort -h | tail -n 16
echo "--- other"; du -sxBG /tmp $HOME/l6-pg2/data 2>/dev/null
echo "--- C target"; du -sxBG $HOME/review_lane-c/remote-target-l6/* $HOME/review_lane-c/remote-target-l6/debug/* 2>/dev/null | sort -h | tail -n 8
echo "--- C deps by kind"; cd $HOME/review_lane-c/remote-target-l6/debug/deps 2>/dev/null && { find . -maxdepth 1 -type f -perm -u+x ! -name '*.so' ! -name '*.d' -printf '%s %f\n' | awk '{n++; s+=$1} END{printf "exec-binaries n=%d total=%.1fG\n", n, s/2^30}'; find . -maxdepth 1 -type f -name '*.rlib' -printf '%s\n' | awk '{n++; s+=$1} END{printf "rlibs n=%d total=%.1fG\n", n, s/2^30}'; find . -maxdepth 1 -type f -perm -u+x -name 'pr_*' -printf '%s %TY-%Tm-%TdT%TH:%TM %f\n' | sort -k2 | awk '{split($3,a,"-"); k=a[1]; c[k]++} END{print "pr_* test binaries distinct names:", length(c)}'; }
echo DONE; mv $o.tmp $o
