#!/usr/bin/env bash
# codeql-upload.sh (L7; Captain 09:37 AEDT 13 Dec "use the existing token and upload the results", XO GO 13 Dec): after a buildcheck row
# ends, upload its CodeQL SARIF to ExampleOrg/sample_project code scanning FROM THIS BOX with gh's own login (gh reads its own hosts.yml: no
# token on a command line or in a log). CodeQL only (no Trivy). REPORT-ONLY: it never fails or changes a row; exit 0 always (2 = usage).
# The buildcheck step bodies are L4's (buildcheck-steps.txt); the launchers are L6's (precut-rows-template.sh, sched-wholesuite-v2.sh call this).
#
#   codeql-upload.sh --prefix <row tag prefix> --sha <commit40> --ref <refs/heads/...> [--wait] [--dry-run] [--tag <row tag>]
#
# 1. The row: --tag, else the newest rr/launch/<prefix>-<sha8>-*.json made after this call started (--wait: waits up to 3 h for it).
# 2. Its host: rr/<tag>.launch.out's "requesting builder@<ip>" -> the bh.sh host whose pinned ip file holds that ip.
# 3. --wait: until the row log on the host (~/review_lane/detached/<tag>.log) has DETACHED-END (checked every 120 s, at most 10 h).
# 4. The artefacts folder: that log's "buildcheck codeql* head=<sha40> artefacts=<host>:<dir>" line; its codeql/*.sarif files.
# 5. Each file: copied read-only with bh.sh (cat) into a 0700 folder, its sha256 checked against the host's. One whose sha256, commit
#    and ref are already in state/codeql-uploaded.tsv is UNCHANGED (not sent again). Otherwise gzip+base64 into a 0600 JSON body,
#    POST repos/ExampleOrg/sample_project/code-scanning/sarifs, then GET until processing_status is complete (at most 5 min), and the id goes
#    into the ledger. --dry-run sends nothing and says what it would send.
# 6. One line, also in state/codeql-upload.log:
#    CODEQL-UPLOAD tag=<tag> sha=<sha8> ref=<ref> uploaded=<n> unchanged=<n> failed=<n> ids=<id,...> [reason=...]
set -uo pipefail
RR=/var/tmp/example-lane/rr; ST=$RR/lintcut/state; BH=/var/tmp/lane-fleet/bh.sh; FLEET=/var/tmp/lane-fleet; REPO=ExampleOrg/sample_project
LEDGER=$ST/codeql-uploaded.tsv; LOG=$ST/codeql-upload.log
PREFIX="" SHA="" REF="" TAG="" WAIT=0 DRY=0 T0=$(date +%s)
while [ $# -gt 0 ]; do case "$1" in
  --prefix) PREFIX=${2:-}; shift 2;; --sha) SHA=${2:-}; shift 2;; --ref) REF=${2:-}; shift 2;; --tag) TAG=${2:-}; shift 2;;
  --wait) WAIT=1; shift;; --dry-run) DRY=1; shift;; *) echo "usage: $0 --prefix P --sha SHA40 --ref refs/heads/X [--wait] [--dry-run] [--tag T]" >&2; exit 2;;
esac; done
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] && [[ "$REF" =~ ^refs/heads/[A-Za-z0-9._/-]+$ ]] && { [ -n "$TAG" ] || [[ "$PREFIX" =~ ^[a-z0-9]+$ ]]; } \
  || { echo "usage: $0 --prefix P --sha SHA40 --ref refs/heads/X [--wait] [--dry-run] [--tag T]" >&2; exit 2; }
mkdir -p "$ST"; S8=${SHA:0:8}
say() { echo "$*"; echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
fin() { local d=""; [ "$DRY" = 1 ] && d=" dry-run=1"
  say "CODEQL-UPLOAD tag=${TAG:-?} sha=$S8 ref=$REF uploaded=${UP:-0} unchanged=${UNCH:-0} failed=${FAILED:-0} ids=${IDS:--}${1:+ reason=$1}$d"
  [ -n "${W:-}" ] && rm -rf -- "$W"; exit 0; }
UP=0 UNCH=0 FAILED=0 IDS=""
# 1. the row
if [ -z "$TAG" ]; then
  end=$(( T0 + (WAIT == 1 ? 10800 : 0) ))
  while :; do
    TAG=$(for j in "$RR"/launch/"$PREFIX"-"$S8"-*.json; do [ -f "$j" ] || continue
            python3 -I -c 'import json,sys; j=json.load(open(sys.argv[1])); print(j.get("t",0), j.get("tag",""), j.get("sha",""))' "$j" 2>/dev/null; done \
          | awk -v s="$SHA" -v t0="$(( WAIT == 1 ? T0 - 120 : 0 ))" '$3 == s && $1 >= t0' | sort -n | tail -n 1 | awk '{print $2}')
    [ -n "$TAG" ] && break; [ "$(date +%s)" -lt "$end" ] || { TAG=""; fin "no-row-for-$PREFIX-$S8"; }; sleep 120
  done
fi
[[ "$TAG" =~ ^[a-z0-9]+-[0-9a-f]{8}-[0-9a-z]+$ ]] || fin "bad-tag"
# 2. the host
IP=$(grep -aoE 'requesting builder@[0-9.]+' "$RR/$TAG.launch.out" 2>/dev/null | tail -n 1 | sed 's/.*@//')
H=""; for d in "$FLEET"/*/ip; do [ -s "$d" ] && [ "$(cat "$d")" = "$IP" ] && H=$(basename "$(dirname "$d")"); done
[ -n "$IP" ] && [ -n "$H" ] || fin "host-not-found(ip=${IP:-none})"
bhr() { bash "$BH" "$H" run "$1"; }
# 3. the row's end
RL="\$HOME/review_lane/detached/$TAG.log"; end=$(( $(date +%s) + 36000 ))
while ! bhr "grep -aq '^DETACHED-END ' $RL" 2>/dev/null; do
  [ "$WAIT" = 1 ] && [ "$(date +%s)" -lt "$end" ] || fin "row-not-ended"; sleep 120
done
# 4. the artefacts folder (from the row's own log, for this sha)
ART=$(bhr "grep -aoE '^buildcheck codeql[a-z]* head=$SHA artefacts=[^ ]+' $RL | tail -n 1" 2>/dev/null | sed 's/.*artefacts=[^:]*://')
[[ "$ART" =~ ^/home/builduser/[A-Za-z0-9._/-]+$ ]] || fin "no-artefacts-line"
FILES=$(bhr "cd '$ART/codeql' 2>/dev/null && ls -1 *.sarif 2>/dev/null" | grep -E '^(rust(-[0-9]+)?|javascript-typescript)\.sarif$')
[ -n "$FILES" ] || fin "no-codeql-sarif"
# 5. each file
W=$(umask 077; mktemp -d /var/tmp/codeql-upload.XXXXXX) || fin "no-work-folder"
bhr "cd '$ART/codeql' && sha256sum $(echo $FILES)" > "$W/remote.sha" 2>/dev/null || fin "remote-sha256-failed"
for f in $FILES; do
  bhr "cat '$ART/codeql/$f'" > "$W/$f" 2>/dev/null; h=$(sha256sum < "$W/$f" | cut -c1-64)
  [ "$h" = "$(awk -v f="$f" '$2 == f {print $1}' "$W/remote.sha")" ] || { FAILED=$((FAILED+1)); say "codeql-upload $TAG $f: copy sha256 differs from the host's: not sent"; continue; }
  if awk -F'\t' -v h="$h" -v s="$SHA" -v r="$REF" '$1 == h && $2 == s && $3 == r {f=1} END {exit !f}' "$LEDGER" 2>/dev/null; then
    UNCH=$((UNCH+1)); say "codeql-upload $TAG $f: UNCHANGED (already uploaded: $(awk -F'\t' -v h="$h" -v s="$SHA" -v r="$REF" '$1 == h && $2 == s && $3 == r {print $4}' "$LEDGER" | tail -n 1))"; continue; fi
  if [ "$DRY" = 1 ]; then say "codeql-upload $TAG $f: WOULD UPLOAD sha256 ${h:0:16} to $REPO commit $S8 $REF"; continue; fi
  python3 -I - "$W/$f" "$SHA" "$REF" > "$W/$f.body.json" <<'PY' || { FAILED=$((FAILED+1)); say "codeql-upload $TAG $f: body not built"; continue; }
import base64, gzip, json, sys
p, sha, ref = sys.argv[1:4]
json.dump({"commit_sha": sha, "ref": ref, "tool_name": "CodeQL",
           "sarif": base64.b64encode(gzip.compress(open(p, "rb").read())).decode()}, sys.stdout)
PY
  id=$(gh api -X POST "repos/$REPO/code-scanning/sarifs" --input "$W/$f.body.json" --jq '.id' 2>"$W/$f.err")
  [[ "$id" =~ ^[0-9a-f-]{36}$ ]] || { FAILED=$((FAILED+1)); say "codeql-upload $TAG $f: POST refused: $(tr -cd '[:print:]' < "$W/$f.err" | cut -c1-160)"; continue; }
  st=""; for i in $(seq 1 30); do st=$(gh api "repos/$REPO/code-scanning/sarifs/$id" --jq '.processing_status' 2>/dev/null); [ "$st" = pending ] || break; sleep 10; done
  if [ "$st" = complete ]; then UP=$((UP+1)); IDS="${IDS:+$IDS,}$id"; printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$h" "$SHA" "$REF" "$id" "$f" "$(date -u +%FT%TZ)" >> "$LEDGER"
    say "codeql-upload $TAG $f: uploaded id=$id processing_status=complete"
  else FAILED=$((FAILED+1)); say "codeql-upload $TAG $f: id=$id processing_status=${st:-unknown}"; fi
done
fin
