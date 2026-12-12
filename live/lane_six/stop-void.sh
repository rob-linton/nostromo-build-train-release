# kept-v1 (L6 13 Dec, staged): this one-shot list names each group by pgid, slot and sha only, with no row tag, so a group in a KEPT
# worktree (remote-wt/kept-<12 hex>, no sha in the path, switched in place between rows) cannot be tied to its row here. Such an
# entry is REFUSED, never signalled, with the line "kept slot: use rr/reap-pgid.sh", and the script exits 3 after the read-back.
# In plain English: a kept slot has no sha in its folder name, so this tool will not guess; reap-pgid.sh stops it by its tag.
rc=0
for x in 1084324:w:aaf2c2d8 1184341:m:d67f3239 1316237:4:27b2c310; do g=${x%%:*}; r=${x#*:}; sl=${r%%:*}; s=${r#*:}
  cwd=$(readlink /proc/$g/cwd); comm=$(ps -o comm= -p $g); pg=$(ps -o pgid= -p $g | tr -d ' ')
  case "$cwd" in /home/builduser/review_lane-$sl/remote-wt/kept-*) echo "REFUSE $g: cwd '$cwd' is a kept worktree (slot $sl; no sha in the path)"; echo "kept slot: use rr/reap-pgid.sh"; rc=3; continue;; esac
  case "$cwd" in /home/builduser/review_lane-$sl/remote-wt/$s*) ;; *) echo "REFUSE $g: cwd '$cwd' not slot $sl sha $s"; continue;; esac
  [ "$comm" = timeout ] && [ "$pg" = "$g" ] || { echo "REFUSE $g: comm=$comm pgid=$pg"; continue; }
  echo "READ $g comm=$comm pgid=$pg cwd=$cwd"; kill -TERM -- -$pg; echo "TERM -$pg slot=$sl sha=$s rc=$?"; done
sleep 8; for g in 1084324 1184341 1316237; do echo "pgid $g left=$(ps -eo pgid= | awk -v g=$g '$1==g' | wc -l)"; done
exit $rc
