#!/usr/bin/env bash
# Hand-merge the cut-33 CLAIM (L7, #85544, row 33 git_sha = TIP 5b6201c5; XO option A 3 Dec 22:3xZ: MERGE-GO on the claim bar, pilot gate INFO ONLY). Full bar, pinned head, and main must equal row 29 git_sha (BASE) at squash time. DRY=1 stops before the merge.
set -euo pipefail
cd /home/reviewer/src/sample_project6
PR=${1:?pr}; HEAD=${2:?full head sha}; ROW=a5e1da0b4d076b91700dc3da53c5f72682da8c1a
j=$(gh pr view $PR --json state,isDraft,baseRefName,headRefOid,labels,body,mergeable,statusCheckRollup)
JF=$(mktemp); printf '%s' "$j" > "$JF"
python3 -I - "$HEAD" "$JF" <<'PY'
import json,sys,re
d=json.load(open(sys.argv[2])); head=sys.argv[1]; bad=[]
if d["state"]!="OPEN": bad.append("state "+d["state"])
if d["isDraft"]: bad.append("draft")
if d["baseRefName"]!="main": bad.append("base "+d["baseRefName"])
if d["headRefOid"]!=head: bad.append("head moved to "+d["headRefOid"])
if d["mergeable"]!="MERGEABLE": bad.append("mergeable "+d["mergeable"])
labs={l["name"] for l in d["labels"]}&{"train-hold","operator-hold","operator-gate","do-not-merge","hold"}
if labs: bad.append("labels "+",".join(labs))
if re.search(r"^[ \t]*OPERATOR-(HOLD|GATE):",d["body"],re.M): bad.append("operator body line")
roll=d["statusCheckRollup"]
if not roll: bad.append("no checks")
for c in roll:
    n=c.get("name") or c.get("context"); concl=c.get("conclusion") or c.get("state")
    if concl not in ("SUCCESS","SKIPPED","NEUTRAL"): bad.append(f"check {n}={concl}")
print("checks:",len(roll))
if bad: print("BAR-FAIL:", "; ".join(bad)); sys.exit(1)
print("BAR-PASS")
PY
git fetch -q origin main "+refs/pull/$PR/head:refs/l6/pr-$PR"
[ "$(git rev-parse refs/l6/pr-$PR)" = "$HEAD" ] || { echo "STOP fetched head differs"; exit 1; }
[ "$(git rev-parse "$HEAD^")" = "$ROW" ] || { echo "STOP head parent is not the row git_sha"; exit 1; }
[ -z "$(git diff --name-only "$ROW" "$HEAD" | grep -v '^release/')" ] || { echo "STOP diff outside release/"; exit 1; }
git show origin/main:scripts/secret-scan-staged.sh > /tmp/l6-scan.sh; SECRET_SCAN_RANGE="$ROW...$HEAD" bash /tmp/l6-scan.sh >/tmp/l6-scan-$PR.txt 2>&1 || { echo "STOP secret scan"; tail -n 5 /tmp/l6-scan-$PR.txt; exit 1; }
PG=$(cd /var/tmp/poc-l6-cut/wt && bash scripts/pilot-merge-gate.sh check $PR 2>&1) || true; echo "$PG" | tail -n 4; echo "$PG" | grep -q "^PILOT-GATE PASS pr=$PR head=$HEAD" && echo "PILOT-GATE: PASS" || echo "PILOT-GATE: not PASS (INFO ONLY, XO option A, 22:3xZ: release/ files class as code and no train grades a data-only claim; cuts 28, 29, 32 merged on XO GO + this bar)"
M=$(git ls-remote origin refs/heads/main | cut -f1)
[ "$M" = "$ROW" ] || { echo "STOP: ls-remote main $M != row git_sha $ROW (tell L1 + XO)"; exit 3; }
echo "main == row ($M)"; [ "${DRY:-0}" = 1 ] && { echo "DRY: all guards pass, not merging"; exit 0; }; echo merging
gh pr merge $PR --squash --match-head-commit "$HEAD"
B=$(gh pr view $PR --json mergeCommit -q .mergeCommit.oid); echo "MERGED b=$B"
git fetch -q origin main
echo "first-parent=$(git rev-parse "$B^") tree(b)=$(git rev-parse "$B^{tree}") tree(head)=$(git rev-parse "$HEAD^{tree}") diff=$(git diff --name-only "$B^" "$B" | tr '\n' ' ')"
