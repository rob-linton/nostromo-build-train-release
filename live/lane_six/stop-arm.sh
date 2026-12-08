kids() { local k; for k in $(cat /proc/$1/task/*/children 2>/dev/null); do echo $k; kids $k; done; }
a=$(tr '\0' ' ' < /proc/$ROOT/cmdline 2>/dev/null)
case "$a" in "bash -s -- $PR "*) ;; *) echo "REFUSED: $ROOT is '$a'"; exit 0;; esac
all="$ROOT $(kids $ROOT)"; gs=$(for p in $all; do ps -o pgid= -p $p; done 2>/dev/null | tr -d ' ' | sort -un)
for g in $gs; do case " $(echo $all) " in *" $g "*) ;; *) echo "SKIP group $g: leader not in the tree"; continue;; esac; kill -TERM -- -$g && echo "TERM group $g"; done
sleep 8; n=0; for p in /proc/[0-9]*; do c=$(readlink $p/cwd 2>/dev/null); case $c in */gatearm/wt-$PR-par*) n=$((n+1)); echo "left ${p#/proc/} $(tr '\0' ' ' < $p/cmdline | cut -c1-100)";; esac; done
echo "root-alive=$([ -d /proc/$ROOT ] && echo yes || echo no) in-worktree=$n"; ls -la --time-sort=yes /tmp/l6-$PR-res-par.json 2>/dev/null || ls -la /tmp/l6-$PR-res-par.json 2>/dev/null; echo ARM-STOP-OK
