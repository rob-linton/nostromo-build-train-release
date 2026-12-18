#!/bin/bash
# L9 copy (handover 2 Dec 13:36Z): cd/gated-rows -> L9 clone, own log. Source: merge-int.sh
# L6 1 Dec: merge-b1.sh for integration/ExampleOrg-agents (Program B): same bar (merge_bar.py), squash --match-head-commit,
# read back tip == merge commit and parent == expected. Never #84801, never --admin. Stops at the first problem.
set -uo pipefail
cd /home/reviewer/src/sample_project
EXP=${1:?expected integration sha}; shift
LOG=/var/tmp/example-lane/merge-int-l9-$(date -u +%Y%m%dT%H%M%SZ).log
for e in "$@"; do p=${e%%:*}; h=${e#*:}
  # #84801: refused unless L6_ALLOW_14801 names this exact head (XO B8 GO; its hold labels must still be off: merge_bar.py + the bar line below).
  [ "$p" = 14801 ] && [ "${L6_ALLOW_14801:-}" != "$h" ] && { echo "REFUSE #84801 (hold; L6_ALLOW_14801 must equal its head)" | tee -a $LOG; exit 9; }
  m=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1)
  [ "$m" = "$EXP" ] || { echo "STOP #$p: integration $m != expected $EXP" | tee -a $LOG; exit 3; }
  # The bar's facts come from merge_bar.py (self-tested): closing keywords in the title, body AND every commit message, all forms.
  v=$(gh pr view $p -R ExampleOrg/sample_project --json headRefOid,isDraft,state,labels,statusCheckRollup,title,body,commits | python3 /var/tmp/example-lane/rr/merge_bar.py)
  [ -n "$v" ] || { echo "STOP #$p: could not read the PR facts" | tee -a $LOG; exit 4; }
  set -- $v; [ "$1" = "$h" ] && [ "$2" = False ] && [ "$3" = OPEN ] && { [ "$4" -gt 0 ] || [ -e /var/tmp/example-lane/rr/CI-OFF ]; } && [ "$5" = - ] && [ "$6" = - ] && [ "$7" = - ] || { echo "STOP #$p: bar $v" | tee -a $LOG; exit 4; }
  # XO 1 Dec fix-now: feature-gated rows (gated-rows.py, direct crates) must be GREEN at this exact head before it merges.
  # L9 12 Dec (fold review R1, fail-open): a gated-rows.py failure printed nothing, so gr=0 skipped the receipt STOP. Check its rc.
  gro=$(python3 ${MI_GATED_ROWS:-/var/tmp/example-lane/rr/gated-rows.py} /home/reviewer/src/sample_project $EXP $h); grc=$?
  [ "$grc" = 0 ] || { echo "STOP #$p: gated-rows.py failed (rc=$grc): no gated-row answer, not merging" | tee -a $LOG; exit 4; }
  gr=$(printf '%s\n' "$gro" | grep -c .)
  if [ "$gr" -gt 0 ] && [ ! -s /var/tmp/example-lane/gated-ok/$h ] && [ "${L6_GATED_WAIVE:-}" != "$h" ]; then echo "STOP #$p: $gr feature-gated row(s) apply and no GREEN receipt in gated-ok/${h:0:12} (python3 rr/gated-rows.py <clone> $EXP $h --labels)" | tee -a $LOG; exit 10; fi
  [ "$gr" -gt 0 ] && echo "  gated rows=$gr receipt: $(head -n1 /var/tmp/example-lane/gated-ok/$h 2>/dev/null || echo WAIVED-by-XO)" | tee -a $LOG
  # L9 9 Dec (observer ruling P=A, via XO): a head whose receipt deferred checks to the union merges only when its own union of
  # the merged tree (merge-tree EXP h) printed "== rc=0 T:<check>" for each (union-defer-gate.sh; DEFER-NONE = nothing deferred).
  dg=$(bash ${MI_DEFER_GATE:-/var/tmp/lane-nine/union-defer-gate.sh} "$p" "$h" --base "$EXP" 2>&1 | tail -n 1)
  case "$dg" in DEFER-OK*|DEFER-NONE*) echo "  $dg" | tee -a $LOG;; *) echo "STOP #$p: $dg" | tee -a $LOG; exit 10;; esac
  # L6 13 Dec (XO order, observer ruling): Dart-overlap analyze. #86292 + #86307 each added excludeSemantics to the same
  # Semantics widgets; each analyzed clean alone, main broke ("Duplicated named argument"). When this PR and the branch
  # both changed a .dart file since their merge-base, dart-overlap.sh analyzes the merged tree and the tip on worker_b;
  # an error only the merged tree has = STOP (rc 11); could not run = STOP (rc 12, fail closed); no overlap / rr/DART-OVERLAP-OFF
  # = rc 0. One line per verdict in rr/dart-overlap.log. Its run takes ~1 min, so the tip is re-read after it.
  dov=$(bash ${MI_DART_OVERLAP:-/var/tmp/example-lane/rr/dart-overlap.sh} "$p" integration/ExampleOrg-agents "$EXP" "$h" </dev/null 2>&1); drc=$?
  printf '%s\n' "$dov" | sed 's/^/  /' | tee -a $LOG
  [ "$drc" = 0 ] || { echo "STOP #$p: dart-overlap rc=$drc: $(printf '%s\n' "$dov" | tail -n 1)" | tee -a $LOG; exit 14; }
  m=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1)
  [ "$m" = "$EXP" ] || { echo "STOP #$p: integration $m != expected $EXP (moved during the dart-overlap check)" | tee -a $LOG; exit 3; }
  # L6 17 Dec (observer ruling ~00:3xZ, optimiser d97ded32): Rust-overlap check, as in merge-pinned.sh. rc 11 = STOP and re-arm
  # marker rr/autoarm/rust-rearm-<PR>-<h8>; anything else fails open. Exit 17. The tip is re-read after it.
  # L6 17 Dec (observer review after install): a head the rust-overlap check already refused is SKIPPED, without running the check,
  # while its re-arm is pending: the marker rust-rearm-<PR>-<h8> is there, or the re-arm has started (rust-rearming-<PR>-<h8>, written
  # by autoarm.sh) and its arm has not finished (no HOST-CHAIN-DONE after the head's last ARM line, or its l6-aa unit is live).
  l6rd=${MI_REARM_DIR:-/var/tmp/example-lane/rr/autoarm}; l6h8=${h:0:8}; l6rskip=
  if [ -e "$l6rd/rust-rearm-$p-$l6h8" ]; then l6rskip="re-arm marker waiting for autoarm"
  elif [ -e "$l6rd/rust-rearming-$p-$l6h8" ]; then
    systemctl --user list-units --state=active --no-legend 2>/dev/null | grep -qE "^ *l6-aa-$p-$l6h8[0-9]+\.service" && l6rskip="re-arm unit live"
    [ -n "$l6rskip" ] || awk -v re="^$p ARM $p head=$l6h8" '$0 ~ re {s=1; d=0; next} s && /HOST-CHAIN-DONE/ {d=1} END {exit !(s && d)}' "${MI_ARM_WORKER_DIR:-/var/tmp/example-lane/arm_worker}/run-$p-par.log" 2>/dev/null || l6rskip="${l6rskip:-re-arm has not finished}"
  fi
  if [ -n "$l6rskip" ]; then echo "STOP #$p: rust-overlap SKIP ${h:0:12}: refused head, $l6rskip (check not run)" | tee -a $LOG; exit 17; fi
  rov=$(bash ${MI_RUST_OVERLAP:-/var/tmp/example-lane/rr/rust-overlap.sh} "$p" integration/ExampleOrg-agents "$EXP" "$h" </dev/null 2>&1) && rrc=0 || rrc=$?
  printf '%s\n' "$rov" | tail -n 12 | sed 's/^/  /' | tee -a $LOG
  if [ "$rrc" != 0 ]; then
    [ "$rrc" = 11 ] && : > "${MI_REARM_DIR:-/var/tmp/example-lane/rr/autoarm}/rust-rearm-$p-${h:0:8}"
    echo "STOP #$p: rust-overlap rc=$rrc: $(printf '%s\n' "$rov" | tail -n 1)" | tee -a $LOG; exit 17
  fi
  m=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1)
  [ "$m" = "$EXP" ] || { echo "STOP #$p: integration $m != expected $EXP (moved during the rust-overlap check)" | tee -a $LOG; exit 3; }
  echo "$(date -u +%TZ) MERGE #$p head ${h:0:12} integration ${EXP:0:12} checks=$4" | tee -a $LOG
  # XO 2 Dec: a sync FROM main lands as a MERGE COMMIT (so the merge-base moves; the next sync carries only new commits);
  # feature PRs stay squash. A sync = title "merge: main <sha> into integration/ExampleOrg-agents" AND that sha is in the head's
  # history AND on origin/main. Anything else = squash, EXCEPT (L6 14 Dec; observer OK 09:02 AEDT; XO yes): a head branch
  # PR/l1-sync-* that did not qualify, or a PR whose title/branch could not be read (one gh call), = STOP exit 15, never squash.
  # Known and NOT covered by the guard (old behaviour, observer 09:03 AEDT): a non-sync branch whose title is the sync form and
  # whose sha is in its history and on main lands with --merge (fixture case feature-with-sync-title).
  how=--squash; pj=$(gh pr view $p --json title,headRefName -q '.headRefName+" "+.title' 2>/dev/null); hb=${pj%% *}; t=${pj#"$hb"}; t=${t# }
  if [[ "$t" =~ ^merge:\ main\ ([0-9a-f]{7,40})\ into\ integration/ExampleOrg-agents ]]; then ms=${BASH_REMATCH[1]}
    git fetch -q origin main "+refs/pull/$p/head:refs/l9m/pr$p" 2>/dev/null
    git merge-base --is-ancestor "$ms" "refs/l9m/pr$p" 2>/dev/null && git merge-base --is-ancestor "$ms" origin/main 2>/dev/null && how=--merge; fi
  if [ "$how" = --squash ] && { [ -z "$hb" ] || [[ "$hb" == PR/l1-sync-* ]]; }; then
    echo "STOP #$p: sync branch '${hb:-UNREADABLE}' would squash (title '$t' did not qualify for --merge); retitle 'merge: main <sha> into integration/ExampleOrg-agents'" | tee -a $LOG; exit 15; fi
  echo "  method $how" | tee -a $LOG
  # XO 11 Dec (no-AI-trailer rule; observer YES 12 Dec 09:2x AEDT, delegated, via XO): a SQUASH composes its own message (squash-msg.py: subject "<title> (#N)",
  # body = the PR's commit messages with Co-Authored-By / Generated-with lines stripped; rc 1 if one survives) instead of
  # GitHub's COMMIT_MESSAGES default. A sync --merge keeps its merge commit as before.
  sq=()
  if [ "$how" = --squash ]; then
    git fetch -q origin integration/ExampleOrg-agents main "+refs/pull/$p/head:refs/l9m/pr$p" 2>/dev/null
    [ "$(git rev-parse "refs/l9m/pr$p" 2>/dev/null)" = "$h" ] || { echo "STOP #$p: fetched head != $h (squash message)" | tee -a $LOG; exit 11; }
    SQS=$(mktemp); SQB=$(mktemp)
    python3 -I /var/tmp/example-lane/rr/squash-msg.py --git-dir "$(git rev-parse --git-dir)" --base "$EXP" --head "$h" --pr "$p" \
      --title "$t" --subject-out "$SQS" --body-out "$SQB" >> $LOG 2>&1 || { echo "STOP #$p: squash message not composed" | tee -a $LOG; exit 11; }
    sq=(--subject "$(head -n 1 "$SQS")" --body-file "$SQB"); echo "  squash subject: $(head -n 1 "$SQS")" | tee -a $LOG
    # XO 12 Dec (#86276 preview-hold red; observer YES 12 Dec 09:28, delegated, via XO): check-preview-manual-hold.sh on the
    # TRIAL squash (merge-tree of $EXP + head, parent $EXP, the composed subject); stop on rc!=0 (12 refused, 13 could not look).
    bash /var/tmp/example-lane/rr/premerge-preview-hold.sh --git-dir "$(git rev-parse --absolute-git-dir)" --base "$EXP" --head "$h" \
      --pr "$p" --subject "$(head -n 1 "$SQS")" --main origin/main >> $LOG 2>&1; ph=$?
    [ "$ph" = 0 ] || { echo "STOP #$p: preview-hold refused on the trial squash (rc=$ph; see $LOG)" | tee -a $LOG; exit $([ "$ph" = 12 ] && echo 12 || echo 13); }
  fi
  # L6 18 Dec (observer: same rule on main and integration; this merger had NO squash-time hold re-read): HOLD-ALL,
  # HOLD-INTEGRATION (EXEMPT line honoured), rr/HOLD-<PR>.txt and any "hold" label, re-read right before the squash (mp-holdcheck.sh).
  hcout=$(bash ${MP_HOLDCHECK:-/var/tmp/example-lane/rr/mp-holdcheck.sh} "$p" integration </dev/null 2>&1) && hcrc=0 || hcrc=$?
  [ "$hcrc" = 0 ] || { echo "STOP #$p: ${hcout:-hold re-read rc=$hcrc}" | tee -a $LOG; exit 6; }
  out=$(gh pr merge $p $how --match-head-commit $h "${sq[@]}" 2>&1); rc=$?
  echo "  rc=$rc $out" | tee -a $LOG; [ $rc = 0 ] || exit 5
  for i in $(seq 1 20); do s=$(gh pr view $p --json state,mergeCommit -q '.state+" "+(.mergeCommit.oid // "")'); [ "${s%% *}" = MERGED ] && break; sleep 3; done
  [ "${s%% *}" = MERGED ] || { echo "STOP #$p: state $s" | tee -a $LOG; exit 6; }
  mc=${s#* }; for i in $(seq 1 20); do m=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1); [ "$m" = "$mc" ] && break; sleep 3; done
  [ "$m" = "$mc" ] || { echo "STOP #$p: integration $m != merge commit $mc" | tee -a $LOG; exit 7; }
  p1=$(gh api repos/ExampleOrg/sample_project/commits/$mc -q '.parents[0].sha'); [ "$p1" = "$EXP" ] || { echo "STOP #$p: merge parent $p1 != $EXP" | tee -a $LOG; exit 8; }
  echo "  MERGED #$p -> integration ${mc:0:12} (parent ${EXP:0:12})" | tee -a $LOG; EXP=$mc
done
echo "DONE integration=$EXP log=$LOG" | tee -a $LOG
