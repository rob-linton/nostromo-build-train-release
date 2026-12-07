# tl-base.sh (L6 6 Dec, XO + observer 21:57 AEDT; STAGED, not live until the observer reads the diff). Sourced by
# queue-X-gaterow.sh and /tmp/lane_six/queue-X-l1-rows-run.sh. A tests-lane step (any step naming scripts/check-tests-lane.sh)
# diffs from its PR's OWN base, not from main: a chat-branch change measured against main ran the whole backend.
# Contract (L5 #85927 main / #85928 integration): CHECK_TESTS_LANE_BASE=<baseRefName> (main, integration/ExampleOrg-agents,
# PR/<x>); the script resolves refs/remotes/origin/<name> and never fetches; unset or empty = origin/main, as today.
# The build hosts cannot fetch GitHub, so the base is resolved HERE, at launch: exactly one open PR whose head is the sha
# (gh, never a caller's argument), then origin/<base> is fetched FRESH into the fleet clone and the fetched sha printed
# (-54: a stale base widened #85851), and mb = merge-base(head, fetched origin/<base>). mb is in the head's own history, so the
# slot clone has it. Each slot is its own clone with its own refs (~/review_lane-<slot>/remote-clone), one row at a time.
# The step prefix prints the slot clone's prior origin/<base> (TL-BASE-PRIOR: a killed step's un-restored ref shows on the
# next step), points it at mb and exports the variable; the suffix restores the prior ref. merge-base(HEAD, mb) = mb = the
# scope against the real tip.
# base main is set the same way (XO Q1 22:16: the slot rows run build_train.py from the fleet clone's working tree, which does
# NOT ship origin/main with each run, so a slot's origin/main can be stale: #85851 diffed from 47a10ee9).
# ORDER GUARD (XO 22:2x, L5 review M2): nothing is set until L9's base guard (signer checks branch= against the PR's base) is
# LIVE, shown by the flag file L9 writes, $L6_TLB_FLAG. Without it the line reads "TL-BASE armed-off ... would set ..." and the
# step runs as today. The value is set ONLY when the head's scripts/check-tests-lane.sh
# greps positive for CHECK_TESTS_LANE_BASE (the same grep as the TEST_THREADS fix); an older head runs as today. Unknown base,
# failed fetch, no merge-base: nothing set, runs as today. Never a refusal or a drop.
#   l6_tl_base <head40>  -> prints one "TL-BASE ..." line; sets L6_TLB_PRE / L6_TLB_POST (step prefix / suffix; empty when none).
L6_TLB_VAR=CHECK_TESTS_LANE_BASE
L6_TLB_FLAG=${L6_TLB_FLAG_OVERRIDE_TEST_ONLY:-/var/tmp/example-lane/rr/TL-BASE-GUARD-LIVE}   # written by L9 when its base guard is live
l6_tl_base() {
  local H=$1 C6=${L6_TLB_CLONE:-/home/reviewer/src/sample_project6} R=ExampleOrg/sample_project prs n base tip mb
  L6_TLB_PRE=""; L6_TLB_POST=""; L6_TLB_BASE=""   # L6 7 Dec (L9/observer MED): L6_TLB_BASE=<base> only when a base is SET; recorded in the launch env
  git -C $C6 cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C $C6 fetch -q origin "$H" 2>/dev/null
  git -C $C6 show "$H:scripts/check-tests-lane.sh" 2>/dev/null | grep -q "$L6_TLB_VAR" \
    || { echo "TL-BASE none ${H:0:8}: head's check-tests-lane.sh lacks $L6_TLB_VAR (runs as today)"; return 0; }
  prs=$(timeout 30 ${L6_TLB_GH:-gh} api "repos/$R/commits/$H/pulls" -q "[.[]|select(.state==\"open\" and .head.sha==\"$H\")|.base.ref]|unique|.[]" 2>/dev/null)
  n=$(printf '%s\n' "$prs" | grep -c .)
  [ "$n" = 1 ] || { echo "TL-BASE none ${H:0:8}: $n open PR bases for this head (need exactly 1; origin/main, as today)"; return 0; }
  base=$prs
  { [[ "$base" =~ ^[A-Za-z0-9._/-]+$ ]] && [[ "$base" != *..* ]] && git check-ref-format "refs/heads/$base"; } \
    || { echo "TL-BASE none ${H:0:8}: base name refused"; return 0; }
  tip=; timeout 60 git -C $C6 fetch -q origin "+refs/heads/$base:refs/remotes/origin/$base" 2>/dev/null && tip=$(git -C $C6 rev-parse -q --verify "refs/remotes/origin/$base^{commit}" 2>/dev/null)
  [ -n "$tip" ] || { echo "TL-BASE none ${H:0:8}: fresh fetch of origin/$base FAILED (origin/main, as today)"; return 0; }
  mb=$(git -C $C6 merge-base "$tip" "$H" 2>/dev/null)
  [[ "$mb" =~ ^[0-9a-f]{40}$ ]] || { echo "TL-BASE none ${H:0:8}: no merge-base with origin/$base ${tip:0:10} (origin/main, as today)"; return 0; }
  [ "$mb" = "$H" ] && { echo "TL-BASE none ${H:0:8}: head is already in origin/$base (origin/main, as today)"; return 0; }
  [ -f "$L6_TLB_FLAG" ] || { echo "TL-BASE armed-off ${H:0:8}: would set base=$base fetched=${tip:0:10} merge-base=${mb:0:10}; L9 base guard not live ($L6_TLB_FLAG absent), nothing set"; return 0; }
  # L5 caution: the slot clone's own origin/<base> is restored right after the tests-lane command, so no other step sees mb.
  L6_TLB_PRE='l6tlo=$(git rev-parse -q --verify refs/remotes/origin/'"$base"' 2>/dev/null); echo TL-BASE-PRIOR origin/'"$base"'=${l6tlo:-none}; git update-ref refs/remotes/origin/'"$base $mb"' && export '"$L6_TLB_VAR=$base"' && echo TL-BASE-SET '"$L6_TLB_VAR=$base fetched=$tip mb=$mb"'; '
  L6_TLB_POST='unset '"$L6_TLB_VAR"'; if [ -n "$l6tlo" ]; then git update-ref refs/remotes/origin/'"$base"' $l6tlo; else git update-ref -d refs/remotes/origin/'"$base"'; fi; echo TL-BASE-RESTORED '"$base"' ${l6tlo:-deleted}; '
  L6_TLB_BASE=$base
  echo "TL-BASE ${H:0:8} base=$base fetched=${tip:0:10} merge-base=${mb:0:10}"; }
