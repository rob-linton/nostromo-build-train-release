#!/usr/bin/env bash
# merge-pinned.sh <PR> <full head> <expected main sha> <file1,file2,...>: hand squash under the usual bar. DRY=1 stops before the merge.
# Bar: OPEN, not draft, base main, head unmoved, MERGEABLE, every check SUCCESS/SKIPPED/NEUTRAL, the diff vs main is EXACTLY the file list,
# merge-tree rc 0, no closing keyword or OPERATOR line in the body, ls-remote main == expected. Then gh pr merge --squash --match-head-commit.
set -euo pipefail
cd /home/reviewer/src/sample_project6
PR=${1:?pr}; HEAD=${2:?head}; MAIN=${3:?expected main}; FILES=${4:?files}
[ ${#HEAD} = 40 ] && [ ${#MAIN} = 40 ] || { echo "STOP need full shas"; exit 2; }
JF=$(mktemp); gh pr view "$PR" --json state,isDraft,baseRefName,headRefOid,mergeable,body,statusCheckRollup > "$JF"
python3 -I - "$HEAD" "$JF" <<'PY'
import json,sys,re
d=json.load(open(sys.argv[2])); h=sys.argv[1]; bad=[]
if d["state"]!="OPEN": bad.append("state "+d["state"])
if d["isDraft"]: bad.append("draft")
if d["baseRefName"]!="main": bad.append("base "+d["baseRefName"])
if d["headRefOid"]!=h: bad.append("head moved to "+d["headRefOid"])
if d["mergeable"]!="MERGEABLE": bad.append("mergeable "+d["mergeable"])
if re.search(r"\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b\s*:?\s*#\d+|must-fix #\d+",d["body"] or "",re.I): bad.append("closing keyword in body")
if re.search(r"^[ \t]*OPERATOR-(HOLD|GATE):",d["body"] or "",re.M): bad.append("operator line")
roll=d["statusCheckRollup"] or []
if not roll: bad.append("no checks")
sys.path.insert(0,"/var/tmp/example-lane/rr"); from merge_bar import live_checks; roll=live_checks(roll)  # L6 1 Dec: drop cancelled duplicates
for c in roll:
    k=c.get("conclusion") or c.get("state")
    if k not in ("SUCCESS","SKIPPED","NEUTRAL"): bad.append(f"check {c.get('name') or c.get('context')}={k}")
print("checks:",len(roll)); print("BAR-FAIL: "+"; ".join(bad) if bad else "BAR-PASS"); sys.exit(1 if bad else 0)
PY
git fetch -q origin main "+refs/pull/$PR/head:refs/l6/pr$PR"
[ "$(git rev-parse refs/l6/pr$PR)" = "$HEAD" ] || { echo "STOP fetched head differs"; exit 1; }
want=$(echo "$FILES" | tr ',' '\n' | sort); got=$(git diff --name-only origin/main..."$HEAD" | sort)
[ "$want" = "$got" ] || { echo "STOP files differ:"; diff <(echo "$want") <(echo "$got") || true; exit 1; }
git merge-tree --write-tree origin/main "$HEAD" >/dev/null || { echo "STOP merge-tree conflict"; exit 1; }
M=$(git ls-remote origin refs/heads/main | cut -f1); [ "$M" = "$MAIN" ] || { echo "STOP main $M != expected $MAIN"; exit 3; }
# XO 1 Dec fix-now (main too): feature-gated rows must be GREEN at this exact head before it merges.
gr=$(python3 /var/tmp/example-lane/rr/gated-rows.py /home/reviewer/src/sample_project6 "$MAIN" "$HEAD" | wc -l)
if [ "$gr" -gt 0 ] && [ ! -s /var/tmp/example-lane/gated-ok/$HEAD ] && [ "${L6_GATED_WAIVE:-}" != "$HEAD" ]; then echo "STOP $gr feature-gated row(s) apply and no GREEN receipt in gated-ok/${HEAD:0:12}"; exit 10; fi
# XO 1 Dec (review M4, MAJOR): re-read the holds IMMEDIATELY before the squash (nothing slow runs after this line), so a
# HOLD-MAIN or HOLD-ALL written while this merge was being checked refuses it.
for hf in HOLD-ALL HOLD-MAIN; do [ -e /var/tmp/example-lane/rr/$hf ] && { echo "STOP $hf present at squash time: $(head -c 120 /var/tmp/example-lane/rr/$hf)"; exit 6; }; done
echo "main == $MAIN; files OK; merge-tree rc0"; [ "${DRY:-0}" = 1 ] && { echo "DRY: all guards pass, not merging"; exit 0; }
gh pr merge "$PR" --squash --match-head-commit "$HEAD"
sleep 3; B=$(gh pr view "$PR" --json mergeCommit -q .mergeCommit.oid); git fetch -q origin main
echo "MERGED b=$B first-parent=$(git rev-parse "$B^") files=$(git diff --name-only "$B^" "$B" | tr '\n' ' ')"
