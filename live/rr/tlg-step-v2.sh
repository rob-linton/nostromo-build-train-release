# tlg-step-v2.sh (L6 9 Dec, from tlg-step.sh 8 Dec 07:5xZ; v2: the gate output is the LAST thing before the GATEEV lines, as in
# queue-X-gaterow.sh:210 (TL-PRIV-after now before cat, GATE-LOG-KEPT after the snip), and no L6_TLG_GATE override)
# was: tlg-step.sh (L6 8 Dec 07:5xZ): the SCOPED tests-lane step (tlpriv-step.txt: private GIT_DIR, origin/main = B, an ancestor of
# HEAD) with the gate-row evidence wrapper of queue-X-gaterow.sh:208 around it: the gate output goes to a file, the row keeps it
# (cat), the full output is kept on the host in ~/review_lane/raw/gate-logs/, and l6-gateev.snip (the SAME bytes the gate-row
# launcher uses, read at launch) prints GATEEV-STRICT / GATEEV-VERDICT script=scripts/check-tests-lane.sh as the LAST lines, so
# the row log's 8-line tail carries them. Scope and base are byte-for-byte the tlpriv form's; nothing else changes.
# usage: tlg_step <B40> <tag> <h8>   (prints the step "T:check-tests-lane|( ... )")
tlg_step() { local B=$1 TP=$2 H8=$3 SN
  [[ "$B" =~ ^[0-9a-f]{40}$ ]] && [[ "$TP" =~ ^[a-z0-9]+$ ]] && [[ "$H8" =~ ^[0-9a-f]{8}$ ]] || { echo "TLG-STEP-REFUSED B/tag/h8 malformed" >&2; return 2; }
  SN=$(cat /var/tmp/example-lane/rr/l6-gateev.snip) || return 2
  printf '%s' 'T:check-tests-lane|( B='"$B"'; P=$(mktemp -d); o=$(mktemp); trap "rm -rf \"$P\" \"$o\"" EXIT; W=$(cd .. && pwd); GD=$(git rev-parse --absolute-git-dir); C=$(cd "$(git rev-parse --git-common-dir)" && pwd); git init -q --bare "$P" && git --git-dir="$P" config core.bare false && echo "$C/objects" > "$P/objects/info/alternates" && git rev-parse HEAD > "$P/HEAD" && cp "$GD/index" "$P/index" && git --git-dir="$P" update-ref refs/remotes/origin/main $B || exit 2; echo "TL-PRIV real-origin/main-before=$(git rev-parse -q --verify refs/remotes/origin/main) private-origin/main=$(git --git-dir="$P" rev-parse origin/main) head=$(git --git-dir="$P" rev-parse HEAD)"; echo LOAD-START $(cut -d" " -f1-3 /proc/loadavg); t0=$(date +%s); ( cd "$W" && GIT_DIR="$P" GIT_WORK_TREE="$W" bash scripts/check-tests-lane.sh ) > "$o" 2>&1; r=$?; echo "TL-PRIV real-origin/main-after=$(git rev-parse -q --verify refs/remotes/origin/main) rc=$r"; cat "$o"; G=scripts/check-tests-lane.sh; '"$SN"'; mkdir -p $HOME/review_lane/raw/gate-logs; cp "$o" $HOME/review_lane/raw/gate-logs/'"$TP-$H8"'-check-tests-lane-$(date -u +%H%M%S).log 2>/dev/null; echo GATE-LOG-KEPT $HOME/review_lane/raw/gate-logs/'"$TP-$H8"'-check-tests-lane STEPSECS=$(( $(date +%s)-t0 )); exit $r )'
}
