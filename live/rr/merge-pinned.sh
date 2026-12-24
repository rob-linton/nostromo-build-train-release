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
if d["statusCheckRollup"] and not roll: bad.append("no checks after filter")  # L6 12 Dec: the sampleci-train drop must not leave an empty bar passing
for c in roll:
    k=c.get("conclusion") or c.get("state")
    if k not in ("SUCCESS","SKIPPED","NEUTRAL"): bad.append(f"check {c.get('name') or c.get('context')}={k}")
print("checks:",len(roll)); print("BAR-FAIL: "+"; ".join(bad) if bad else "BAR-PASS"); sys.exit(1 if bad else 0)
PY
# L6 24 Dec: GitHub's refs/pull/N/head can lag or be missing (#88992, #89135, #89241). Fetch it as before; when it is not $HEAD and the API says the
# PR's live head IS $HEAD (same repo), fetch the head branch instead. The equality check below is unchanged: only the exact $HEAD goes on.
git fetch -q origin main
git fetch -q origin "+refs/pull/$PR/head:refs/l6/pr$PR" || echo "PULL-REF-MISSING pull/$PR/head"
if [ "$(git rev-parse -q --verify refs/l6/pr$PR || true)" != "$HEAD" ]; then
  l6hv=$(gh pr view "$PR" -R ExampleOrg/sample_project --json headRefOid,headRefName,isCrossRepository -q '[.headRefOid,.headRefName,.isCrossRepository]|@tsv' 2>/dev/null || true)
  IFS=$'\t' read -r l6ho l6hb l6hx <<<"$l6hv" || true
  if [ "$l6ho" = "$HEAD" ] && [ "$l6hx" = false ] && [ -n "$l6hb" ]; then git fetch -q origin "+refs/heads/$l6hb:refs/l6/pr$PR" && echo "PULL-REF-STALE: used head branch $l6hb"; fi
fi
[ "$(git rev-parse refs/l6/pr$PR)" = "$HEAD" ] || { echo "STOP fetched head differs"; exit 1; }
want=$(echo "$FILES" | tr ',' '\n' | sort); got=$(git diff --name-only origin/main..."$HEAD" | sort)
[ "$want" = "$got" ] || { echo "STOP files differ:"; diff <(echo "$want") <(echo "$got") || true; exit 1; }
git merge-tree --write-tree origin/main "$HEAD" >/dev/null || { echo "STOP merge-tree conflict"; exit 1; }
M=$(git ls-remote origin refs/heads/main | cut -f1); [ "$M" = "$MAIN" ] || { echo "STOP main $M != expected $MAIN"; exit 3; }
# XO 1 Dec fix-now (main too): feature-gated rows must be GREEN at this exact head before it merges.
gr=$(python3 /var/tmp/example-lane/rr/gated-rows.py /home/reviewer/src/sample_project6 "$MAIN" "$HEAD" | wc -l)
if [ "$gr" -gt 0 ] && [ ! -s /var/tmp/example-lane/gated-ok/$HEAD ] && [ "${L6_GATED_WAIVE:-}" != "$HEAD" ]; then echo "STOP $gr feature-gated row(s) apply and no GREEN receipt in gated-ok/${HEAD:0:12}"; exit 10; fi
# XO 11 Dec (no-AI-trailer rule; observer YES 12 Dec 09:2x AEDT, delegated, via XO): compose the squash message ourselves instead of GitHub's COMMIT_MESSAGES
# default, which copies every commit's Co-Authored-By / Generated-with lines onto main. squash-msg.py strips them and
# refuses (rc 1) if one survives; test: test-squash-msg.sh. Composed BEFORE the hold re-read so nothing slow runs after it.
TITLE=$(gh pr view "$PR" --json title -q .title); SQS=$(mktemp); SQB=$(mktemp)
python3 -I /var/tmp/example-lane/rr/squash-msg.py --git-dir "$(git rev-parse --git-dir)" --base origin/main --head "$HEAD" \
  --pr "$PR" --title "$TITLE" --subject-out "$SQS" --body-out "$SQB" || { echo "STOP squash message not composed"; exit 7; }
# XO 12 Dec (#86276 preview-hold red; observer YES 12 Dec 09:28, delegated, via XO): a squash touching docs/preview-hold.tsv, a
# preview sidecar or a held page runs check-preview-manual-hold.sh on the TRIAL squash (merge-tree of main + head, parent main,
# the composed subject: the gate reads "(#N)" subjects) and stops on rc!=0. 12 = refused, 13 = could not look (fail closed).
# ~7 s when triggered, ~0.03 s when not. Test: test-premerge-preview-hold.sh.
bash /var/tmp/example-lane/rr/premerge-preview-hold.sh --git-dir "$(git rev-parse --absolute-git-dir)" --base origin/main --head "$HEAD" \
  --pr "$PR" --subject "$(head -n 1 "$SQS")" --main origin/main; ph=$?
[ "$ph" = 0 ] || { echo "STOP preview-hold refused on the trial squash (rc=$ph)"; exit $([ "$ph" = 12 ] && echo 12 || echo 13); }
# L6 13 Dec (XO order, observer ruling): Dart-overlap analyze. #86292 + #86307 each added excludeSemantics to the same
# Semantics widgets; each analyzed clean alone, main broke ("Duplicated named argument"). When this PR and the branch
# both changed a .dart file since their merge-base, dart-overlap.sh analyzes the merged tree and the tip on worker_b;
# an error only the merged tree has = STOP (rc 11); could not run = STOP (rc 12, fail closed); no overlap / rr/DART-OVERLAP-OFF
# = rc 0. One line per verdict in rr/dart-overlap.log. Its run takes ~1 min, so the tip is re-read after it.
# set -e here: the rc is read with && / || so a STOP verdict cannot end this script before its STOP line.
dov=$(bash ${MP_DART_OVERLAP:-/var/tmp/example-lane/rr/dart-overlap.sh} "$PR" main "$MAIN" "$HEAD" </dev/null 2>&1) && drc=0 || drc=$?
printf '%s\n' "$dov"
[ "$drc" = 0 ] || { echo "STOP dart-overlap rc=$drc: $(printf '%s\n' "$dov" | tail -n 1)"; exit 14; }
M=$(git ls-remote origin refs/heads/main | cut -f1 || true); [ "$M" = "$MAIN" ] || { echo "STOP main $M != expected $MAIN (moved during the dart-overlap check)"; exit 3; }
# L6 17 Dec (observer ruling ~00:3xZ, optimiser build-train d97ded32 train/patches/rust-overlap): Rust-overlap check. #87169
# merged onto a main 36 merges past its arm base and main stopped compiling (E0425/E0063). When a .rs file changed on main
# since the PR's arm base is also changed by the PR, rust-overlap.sh runs a narrow cargo check of the merged tree (and the tip)
# on build-2604: an error only the merged tree has = STOP (rc 11) and the PR is re-armed on current main (marker
# rr/autoarm/rust-rearm-<PR>-<h8>, read by autoarm.sh); anything else FAILS OPEN (rc 0). Exit 17 (15 is "gh merge failed").
# One line per verdict in rr/rust-overlap.log; OFF switch rr/RUST-OVERLAP-OFF. It can take minutes, so main is re-read after.
# L6 17 Dec (observer review after install): a head the rust-overlap check already refused is SKIPPED, without running the check,
# while its re-arm is pending: the marker rust-rearm-<PR>-<h8> is there, or the re-arm has started (rust-rearming-<PR>-<h8>, written
# by autoarm.sh) and its arm has not finished (no HOST-CHAIN-DONE after the head's last ARM line, or its l6-aa unit is live).
l6rd=${MP_REARM_DIR:-/var/tmp/example-lane/rr/autoarm}; l6h8=${HEAD:0:8}; l6rskip=
if [ -e "$l6rd/rust-rearm-$PR-$l6h8" ]; then l6rskip="re-arm marker waiting for autoarm"
elif [ -e "$l6rd/rust-rearming-$PR-$l6h8" ]; then
  systemctl --user list-units --state=active --no-legend 2>/dev/null | grep -qE "^ *l6-aa-$PR-$l6h8[0-9]+\.service" && l6rskip="re-arm unit live"
  [ -n "$l6rskip" ] || awk -v re="^$PR ARM $PR head=$l6h8" '$0 ~ re {s=1; d=0; next} s && /HOST-CHAIN-DONE/ {d=1} END {exit !(s && d)}' "${MP_ARM_WORKER_DIR:-/var/tmp/example-lane/arm_worker}/run-$PR-par.log" 2>/dev/null || l6rskip="${l6rskip:-re-arm has not finished}"
fi
if [ -n "$l6rskip" ]; then echo "STOP rust-overlap SKIP #$PR ${HEAD:0:12}: refused head, $l6rskip (check not run)"; exit 17; fi
rov=$(bash ${MP_RUST_OVERLAP:-/var/tmp/example-lane/rr/rust-overlap.sh} "$PR" main "$MAIN" "$HEAD" </dev/null 2>&1) && rrc=0 || rrc=$?
printf '%s\n' "$rov" | tail -n 12
if [ "$rrc" != 0 ]; then
  [ "$rrc" = 11 ] && : > "${MP_REARM_DIR:-/var/tmp/example-lane/rr/autoarm}/rust-rearm-$PR-${HEAD:0:8}"
  echo "STOP rust-overlap rc=$rrc: $(printf '%s\n' "$rov" | tail -n 1)"; exit 17
fi
M=$(git ls-remote origin refs/heads/main | cut -f1 || true); [ "$M" = "$MAIN" ] || { echo "STOP main $M != expected $MAIN (moved during the rust-overlap check)"; exit 3; }
# XO 1 Dec (review M4, MAJOR): re-read the holds IMMEDIATELY before the squash (nothing slow runs after this line), so a
# HOLD-MAIN or HOLD-ALL written while this merge was being checked refuses it.
# L6 18 Dec (XO order ~10:48Z, MAJOR: #87546 merged through rr/HOLD-17546.txt placed during the premerge sim): the re-read
# also covers rr/HOLD-<PR>.txt and any "hold" label on the PR (mp-holdcheck.sh; ~1 s gh call, file re-read after it; labels
# unreadable = STOP). Test: test-mp-holdcheck.sh.
hcout=$(bash ${MP_HOLDCHECK:-/var/tmp/example-lane/rr/mp-holdcheck.sh} "$PR" </dev/null 2>&1) && hcrc=0 || hcrc=$?
# Three short lines: automerge.sh reports tail -n 3 cut to 240 chars, and the loop matches the STOP text in it.
[ "$hcrc" = 0 ] || { echo "HOLD-REREAD #$PR ${HEAD:0:8} rc=$hcrc"; echo "squash-time hold re-read"; echo "${hcout:-STOP hold re-read rc=$hcrc}" | head -c 150; echo; exit 6; }
echo "main == $MAIN; files OK; merge-tree rc0; squash subject: $(head -n 1 "$SQS")"; [ "${DRY:-0}" = 1 ] && { echo "DRY: all guards pass, not merging"; exit 0; }
# L6 15 Dec (XO YES 18:3xZ, diagnostic only; 3rd post-merge exit: #86271, #86542, #86729): from here on, any failing command
# writes one MP-TRACE ERR line (line, rc, command) to stdout and to rr/merge-pinned-trace.log, and stderr is copied there too.
# automerge.sh shows only tail -n 3 | cut -c1-240, which cut the cause off all three times. Exit codes and merges are unchanged.
MPT=/var/tmp/example-lane/rr/merge-pinned-trace.log; echo "MP-TRACE $(date -u +%FT%TZ) #$PR ${HEAD:0:8} main ${MAIN:0:8} gh-pr-merge start" >> "$MPT" || true
exec 2> >(tee -a "$MPT" >&2)
trap 'mprc=$?; echo "MP-TRACE $(date -u +%FT%TZ) #$PR ERR line=$LINENO rc=$mprc cmd=${BASH_COMMAND:0:200}" | tee -a "$MPT"' ERR
# L6 15 Dec (observer ruling 13:1x AEDT; 4th post-merge exit, #86792 01:48:49Z: the post-merge fetch lost a ref race on this
# shared clone, "incorrect old value provided", and the loop took its own merge for a failure). The outcome is read from
# GitHub: state MERGED, the merge commit, and the head it merged must be the checked head. A merged PR is always reported
# MERGED (the loop's own merge). The local fetch is retried and its failure alone never turns a merge into a STOP.
mrc=0; gh pr merge "$PR" --squash --match-head-commit "$HEAD" --subject "$(head -n 1 "$SQS")" --body-file "$SQB" || mrc=$?
st=; B=; mh=
for i in 1 2 3 4 5 6 7 8 9 10; do sleep 3
  if v=$(gh pr view "$PR" --json state,mergeCommit,headRefOid -q '.state+" "+(.mergeCommit.oid // "-")+" "+.headRefOid' 2>/dev/null); then read -r st B mh <<<"$v"; fi
  if [ "$st" = MERGED ] && [[ "$B" =~ ^[0-9a-f]{40}$ ]]; then break; fi
  [ "$mrc" != 0 ] && [ "$i" -ge 3 ] && break; done
if [ "$st" != MERGED ] || ! [[ "$B" =~ ^[0-9a-f]{40}$ ]]; then echo "MP-TRACE $(date -u +%FT%TZ) #$PR NOT-MERGED gh-rc=$mrc state=${st:-unreadable}" >> "$MPT" || true
  echo "STOP #$PR not merged: gh pr merge rc=$mrc, GitHub state=${st:-unreadable} mergeCommit=${B:-none}"; exit 15; fi
[ "$mh" = "$HEAD" ] || { echo "STOP #$PR merged at head ${mh:0:12}, not the checked head ${HEAD:0:12}"; exit 16; }
[ "$mrc" = 0 ] || echo "MP-TRACE $(date -u +%FT%TZ) #$PR gh-rc=$mrc but GitHub says MERGED b=$B at the checked head: recorded as merged" >> "$MPT" || true
got=0; for i in 1 2 3 4 5; do
  if git fetch -q origin main && git cat-file -e "$B^{commit}" 2>/dev/null; then got=1; break; fi
  echo "MP-TRACE $(date -u +%FT%TZ) #$PR post-merge fetch try $i failed (shared clone); retrying" >> "$MPT" || true; sleep 2; done
if [ "$got" = 1 ]; then echo "MERGED b=$B first-parent=$(git rev-parse "$B^") files=$(git diff --name-only "$B^" "$B" | tr '\n' ' ')"
else echo "MERGED b=$B first-parent=unread files=unread (local fetch failed 5 times; GitHub says merged)"; fi
echo "MP-TRACE $(date -u +%FT%TZ) #$PR MERGED b=$B" >> "$MPT" || true
