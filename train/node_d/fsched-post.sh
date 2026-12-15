#!/usr/bin/env bash
# fsched-post.sh: the two fleet-box jobs after an node_d pass (the optimiser, 15 Dec 2026). Run by fsched-sync.sh in the
# background, once per new result file; a ledger keeps it to once.
#   1. CodeQL upload (the Captain 13 Dec, "use the existing token and upload the results"): the pass's buildcheck-codeql step
#      log on buildnode_a names "artefacts=<host>:<dir>"; its codeql/*.sarif are copied here (0700) and POSTed to
#      repos/ExampleOrg/sample_project/code-scanning/sarifs with the fleet box's own gh login (no token on a command line or in a log).
#   2. Coverage inventory (main only): L4's check-coverage-inventory.py at the pass's sha, as the old scheduled fire ran it.
# Report-only: it never changes a result file. Usage: fsched-post.sh <res file>
set -uo pipefail
RES=$1
K=$(umask 077; mktemp -d /var/tmp/fsched-post-k.XXXXXX); trap 'shred -u "$K"/* 2>/dev/null; rmdir "$K"' EXIT
/nonexistent/review/credential-helper-disabled get /example/disabled --out "$K/b1" >/dev/null 2>&1; KEY=$K/b1
ST=/var/tmp/example-lane/rr/lintcut/state/node_d; LOG=$ST/post.log; LEDGER=$ST/post.done
B=contact-489077@example.invalid; REPO=ExampleOrg/sample_project
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes
     -o UserKnownHostsFile=/var/tmp/lane-nine/offload/known_hosts "$B")
name=$(basename "$RES" .res); br=$(echo "$name" | cut -d- -f2)
sha=$(grep -m1 -oE '^END .* sha=[0-9a-f]{40}' "$RES" | grep -oE '[0-9a-f]{40}$')
[ -n "$sha" ] || { echo "$(date -u +%FT%TZ) $name no END sha: nothing done" >> "$LOG"; exit 0; }
grep -qx "$name" "$LEDGER" 2>/dev/null && exit 0
exec 8>"$ST/post.lock"; flock -n 8 || exit 0   # one post job at a time; the next sync tick retries
ref=refs/heads/main; [ "$br" = int ] && ref=refs/heads/integration/ExampleOrg-agents

# 1. CodeQL
cl=$(awk -F'\t' '$2=="T:buildcheck-codeql"{print $1"\t"$5}' "$RES" | tail -n 1)
if [ -z "$cl" ]; then echo "$(date -u +%FT%TZ) CODEQL-UPLOAD $name sha=${sha:0:8} uploaded=0 reason=no-buildcheck-codeql-step" >> "$LOG"
else
  rc=${cl%%$'\t'*}; slog=${cl#*$'\t'}
  art=$("${SSH[@]}" "grep -aoE 'artefacts=[^ ]+' '$slog' | tail -n 1" 2>/dev/null | sed 's/^artefacts=//; s/^[^:]*://')
  W=$(umask 077; mktemp -d /var/tmp/fsched-codeql.XXXXXX); n=0; ids=""
  for f in $("${SSH[@]}" "cd '$art/codeql' 2>/dev/null && ls -1 *.sarif" 2>/dev/null | grep -E '^(rust(-[0-9]+)?|javascript-typescript)\.sarif$'); do
    "${SSH[@]}" "cat '$art/codeql/$f'" > "$W/$f" 2>/dev/null || continue
    python3 -I - "$W/$f" "$sha" "$ref" > "$W/body.json" <<'PY'
import base64, gzip, json, sys
p, sha, ref = sys.argv[1:4]
json.dump({"commit_sha": sha, "ref": ref, "sarif": base64.b64encode(gzip.compress(open(p, "rb").read())).decode()}, sys.stdout)
PY
    id=$(gh api -X POST "repos/$REPO/code-scanning/sarifs" --input "$W/body.json" -q .id 2>>"$LOG") && { n=$((n+1)); ids="$ids${ids:+,}$id"; }
  done
  rm -rf "$W"
  echo "$(date -u +%FT%TZ) CODEQL-UPLOAD $name sha=${sha:0:8} ref=$ref step-rc=$rc uploaded=$n ids=${ids:--}${art:+ art=$art}" >> "$LOG"
fi

# 2. Coverage inventory, main only
if [ "$br" = main ]; then
  C=/home/reviewer/src/sample_project6; G=/var/tmp/example-lane/rr/lintcut/check-coverage-inventory.py; CO=$ST/coverage-${sha:0:8}
  git -C "$C" fetch -q origin main 2>/dev/null
  timeout 3600 python3 "$G" --git "$C" --out "$CO.tsv" --refs "$sha" --rr /var/tmp/example-lane/rr --lane_six /var/tmp/example-lane/rr \
    --worktrees /var/tmp/example-lane/rr/lintcut/state/cov-wt --baseline /var/tmp/example-lane/rr/lintcut/state/coverage-baseline.tsv > "$CO.out" 2>&1
  echo $? > "$CO.rc"
  echo "$(date -u +%FT%TZ) COVERAGE-INVENTORY $name sha=${sha:0:8} rc=$(cat "$CO.rc") out=$CO.tsv (1 = a new gap against the baseline)" >> "$LOG"
fi
echo "$name" >> "$LEDGER"
