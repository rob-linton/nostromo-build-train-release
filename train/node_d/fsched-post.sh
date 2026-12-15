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

# 2. Coverage inventory, main only. Its own defaults read evidence frozen on 12-13 Dec (a cache built once with --fetch and one
#    whole-suite log), and it knows only worker_b's rows. So this builds fresh evidence for it, in its own input formats:
#    the crall log is this pass's whole.log (the same check-tests-lane --all output); the cache is worker_b's last 4 days of
#    row and gate logs (its --fetch commands, per-PR and pre-cut evidence) plus this pass's step logs and .res rc lines, named
#    crschednode_d-<sha8>-<step> so it counts them as scheduled rows; the crapi folder holds the nextest API step logs.
if [ "$br" = main ]; then
  s8=${sha:0:8}; CC=$ST/cov-$s8; rm -rf "$CC"; mkdir -p "$CC/cache" "$CC/crapi" "$CC/logs"
  rsync -a -e "ssh -i $KEY -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/var/tmp/lane-nine/offload/known_hosts" \
    "$B:fsched/logs/main-$s8/" "$CC/logs/" 2>>"$LOG"
  BH=/var/tmp/lane-fleet/bh.sh; D='cd ~/review_lane/detached && find . -maxdepth 1 -name "*.log" -mtime -4'; GL='cd ~/review_lane/raw/gate-logs && find . -maxdepth 1 -name "*.log" -mtime -4'
  $BH worker_b run "$D -printf \"%f\\t%TY-%Tm-%TdT%TH:%TM:%.2TSZ\\n\"" > "$CC/cache/row-mtimes.tsv" 2>/dev/null
  $BH worker_b run "$D -print0 | xargs -0 grep -HE \"^ *Running |^test result|^== rc=|^DETACHED-END|All tests passed|Some tests failed|FEIT-FILE\" 2>/dev/null" > "$CC/cache/row-lines.txt" 2>/dev/null
  $BH worker_b run "$GL -printf \"%f\\t%TY-%Tm-%TdT%TH:%TM:%.2TSZ\\n\"" > "$CC/cache/gate-mtimes.tsv" 2>/dev/null
  $BH worker_b run "$GL -print0 | xargs -0 grep -HE \"GATEEV-VERDICT|VERDICT=|SCOPE \" 2>/dev/null" > "$CC/cache/gate-lines.txt" 2>/dev/null
  $BH worker_b run "$D -print0 | xargs -0 grep -HE \"^GATEEV-VERDICT \" 2>/dev/null" > "$CC/cache/row-gateev.txt" 2>/dev/null
  python3 -I - "$CC" "$RES" "$s8" <<'PY'
import datetime, os, re, shutil, sys
cc, res, s8 = sys.argv[1:4]; lg = os.path.join(cc, 'logs'); c = os.path.join(cc, 'cache')
def app(f, text):
    with open(os.path.join(c, f), 'a') as fh: fh.write(text)
rowre = re.compile(r'^ *Running |^test result|^DETACHED-END|All tests passed|Some tests failed|FEIT-FILE')
for f in sorted(os.listdir(lg)):
    if not f.endswith('.log'): continue
    p = os.path.join(lg, f); t = f'crschednode_d-{s8}-{f[:-4].rstrip("_")}.log'
    mt = datetime.datetime.fromtimestamp(os.path.getmtime(p), datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    rows, gates = [], []
    for l in open(p, errors='replace'):
        if rowre.search(l): rows.append(f'./{t}:{l}')
        if l.startswith('GATEEV-VERDICT '): gates.append(f'./{t}:{l}')
    app('row-mtimes.tsv', f'{t}\t{mt}\n'); app('row-lines.txt', ''.join(rows)); app('row-gateev.txt', ''.join(gates))
    if gates: app('gate-mtimes.tsv', f'{t}\t{mt}\n'); app('gate-lines.txt', ''.join(gates))
    if re.match(r'api-(cluster|frontend)', f): shutil.copy(p, os.path.join(cc, 'crapi', f'{s8}-{f[:-4]}-api.out'))
lines = []
for l in open(res, errors='replace'):
    x = l.rstrip('\n').split('\t')
    if len(x) >= 2 and x[1].startswith('T:'): lines.append(f'./crschednode_d-{s8}-res.log:== rc={x[0]} {x[1]}\n')
app('row-lines.txt', ''.join(lines))
PY
  shutil_crall=$CC/crall-$s8-gate.log; cp "$CC/logs/whole.log" "$shutil_crall" 2>/dev/null
  C=/home/reviewer/src/sample_project6; G=/var/tmp/example-lane/rr/lintcut/check-coverage-inventory.py; CO=$ST/coverage-$s8
  git -C "$C" fetch -q origin main 2>/dev/null
  timeout 3600 python3 "$G" --git "$C" --out "$CO.tsv" --refs "$sha" --rr /var/tmp/example-lane/rr --lane_six /var/tmp/example-lane/rr \
    --cache "$CC/cache" --crall-log "$shutil_crall" --crapi-dir "$CC/crapi" \
    --worktrees /var/tmp/example-lane/rr/lintcut/state/cov-wt --baseline /var/tmp/example-lane/rr/lintcut/state/coverage-baseline.tsv > "$CO.out" 2>&1
  echo $? > "$CO.rc"; rm -rf "$CC/logs"
  echo "$(date -u +%FT%TZ) COVERAGE-INVENTORY $name sha=$s8 rc=$(cat "$CO.rc") $(head -n 1 "$CO.out" | cut -c1-160) out=$CO.tsv" >> "$LOG"
fi
echo "$name" >> "$LEDGER"
