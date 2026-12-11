#!/bin/bash
# union-check.sh <merged40> <base-side40> <head-side40> [label]: XO merge-bar order (2 Dec). Launch the compile-level UNION check of a
# MERGED tree: the files EITHER side changed since their merge-base (merge-base..base and merge-base..head) decide the steps:
# touched backend crates -> cargo check --locked --tests (-p each; --workspace when Cargo.lock / a root manifest moved),
# own-workspace tools/<x> crates -> cargo check --manifest-path, chat/ and frontend/ -> flutter analyze + the touched *_test.dart.
# Prints "UNION-TREE <tree> TAG <tag>" (or UNION-NOTHING). Status: /var/tmp/lane-nine/union/<tree> = "PENDING <tag>" | PASS | FAIL.
exec </dev/null   # review HIGH: a caller's while-read loop must keep its input
set -u; G=${UNION_G:-/home/reviewer/src/sample_project}; R6=/home/reviewer/src/sample_project6; U=${UNION_DIR:-/var/tmp/lane-nine/union}; mkdir -p $U
M=$1 A=$2 B=$3 LAB=${4:-x}; cd $G
# L6 3 Dec (XO, observer 10:33 as the Captain's): a MAIN chain union launch picks a slot even when every host is over
# rr/LOAD-HOLD (union rows only; the chain caps them at 3 in flight). union-chain.sh sets UNION_HOLD_FALLBACK=1 for main only.
# Reverse if a timed test fails beside a union on a host over 115 load5.
[ "${UNION_HOLD_FALLBACK:-0}" = 1 ] && export SLOTPICK_HOLD_FALLBACK=1
# XO/Captain 2 Dec 06:24: no global control flag. The branch (main | integration) is recorded so union-status grades each red
# step against that branch's per-step control ledger (union-ctl.sh): proven step red = FAIL, unproven step red = HOLD.
br=${UNION_BRANCH:-}; case "$br" in main) ;; integration*) br=integration;; *) git merge-base --is-ancestor "$A" origin/main 2>/dev/null && br=main || br=integration;; esac
mb=$(git merge-base "$A" "$B") || { echo "UNION-ERROR merge-base $A $B"; exit 2; }
T=$(git rev-parse "$M^{tree}") || { echo "UNION-ERROR no tree for $M"; exit 2; }
# L9 6 Dec (XO, basefix review MED-2): the two-sided set (UNION_NARROW=0) also holds A..M, so a batch launched with its own
# base (union-chain ABASE[$3]) keeps every member's change on the rollback path too; for a single A..M adds nothing new.
files=$( { git diff --name-only "$mb" "$A"; git diff --name-only "$mb" "$B"; git diff --name-only "$A" "$M"; } | sort -u)
# NARROW (the Captain's "Narrow only", 6 Dec 10:03 AEDT; L5): the file set is the change's own net effect on its base,
# `git diff A M`. union-chain.sh builds M with A as its first parent (a squash sim has A only; a sync sim has A and the
# head), so A..M is exactly what this merge adds to the branch: a sync's A..M is everything main brought, so its union
# stays as wide as its merged tree needs. The other side's own work since the merge-base (main's commits on an
# integration union) no longer widens it. The gated selection uses the same base (A). UNION_NARROW=0 restores the
# two-sided set (rollback without a file swap).
NARROW=${UNION_NARROW:-1}
# Fail CLOSED (observer, 6 Dec 10:10 AEDT): under the narrow rule an empty set is a passing answer ("compiles nothing"), so
# an unreadable A or M, or a diff git could not finish, is an ERROR (exit 2, no status file written), never an empty set.
if [ "$NARROW" = 1 ]; then
  git cat-file -e "$A^{commit}" 2>/dev/null || { echo "UNION-ERROR narrow: base $A is not a readable commit"; exit 2; }
  git cat-file -e "$M^{commit}" 2>/dev/null || { echo "UNION-ERROR narrow: merged $M is not a readable commit"; exit 2; }
  files=$(git diff --name-only "$A" "$M") || { echo "UNION-ERROR narrow: git diff $A $M failed"; exit 2; }
  files=$(sort -u <<< "$files")
fi
# K0 (Captain 5 Dec 21:39, "every check stays as heavy"): a MAIN batch union gets UNION_PLAN_PAIRS="<base>:<head> ..." from
# union-chain.sh, one pair per batch member (that member's own base side and head side, exactly what its single union would get).
# Each pair's files join the file set, and each pair's merge-base gets its own gated selection below, so the batch plan holds
# every member's single plan. Unset (every single, every integration union): the plan is exactly as before.
MBS=$mb; [ "$NARROW" = 1 ] && MBS=$A; NPP=0; for pp_ in ${UNION_PLAN_PAIRS:-}; do a_=${pp_%%:*}; b_=${pp_##*:}
  m_=$(git merge-base "$a_" "$b_") || { echo "UNION-ERROR merge-base plan pair $pp_"; exit 2; }; NPP=$((NPP + 1))
  # NARROW: a batch's A..M already holds every member's net change, so a pair adds no files and no second gated base.
  [ "$NARROW" = 1 ] && continue
  files=$(printf '%s\n%s\n%s\n' "$files" "$(git diff --name-only "$m_" "$a_")" "$(git diff --name-only "$m_" "$b_")" | sed '/^$/d' | sort -u)
  case " $MBS " in *" $m_ "*) ;; *) MBS="$MBS $m_";; esac; done
cr=; tools=; chat=0; fe=0; ct=; ft=
# L9 9 Dec (the Captain's order via XO: "changed crates only ... never __ALL__ per change"): CRATES NARROW, on while
# $U/CRATES-NARROW-ON exists (rm it = exactly as before; UNION_CRATES_NARROW=0|1 overrides, for tests). A file of a backend
# crate checks ONLY that package (its reverse dependencies are NOT checked: the cut's full run is where they compile):
# lib + bins in the test profile (their unit tests), plus the changed integration-test targets (tests/<x>.rs, tests/<x>/main.rs);
# a test helper (any other tests/** file), the crate's Cargo.toml or build.rs -> every test target of that package. A [patch]
# vendor crate -> `cargo check -p <name>@<version>` (lib). backend/migrations/* -> sample_project-db (it embeds them: pool.rs
# sqlx::migrate!). Cargo.lock -> `cargo metadata --locked` (the lock still matches every manifest). A workspace-level file
# that no package builds (clippy.toml, deny.toml, .config/, supply-chain/, ...) -> `cargo metadata --locked` too. Still whole
# workspace (flagged, the only ones): the root backend/Cargo.toml, backend/.cargo/, a rust-toolchain file, .cargo/. Fail
# closed: a crate or vendor file whose package cannot be read -> __ALL__.
NC=${UNION_CRATES_NARROW:-}; [ -z "$NC" ] && { [ -e "$U/CRATES-NARROW-ON" ] && NC=1 || NC=0; }
pk=; pst=; pall=; vend=; lock=0; wsl=0; nwhy=
pkgof() {  # <dir> <stop>: "<name> <dir>" of the nearest Cargo.toml with a [package] name at M, from <dir> up to below <stop>
  local d=$1 n; while [ "$d" != "$2" ] && [ "$d" != . ] && [ -n "$d" ]; do
    if git cat-file -e "$M:$d/Cargo.toml" 2>/dev/null; then
      n=$(git show "$M:$d/Cargo.toml" 2>/dev/null | awk '/^[[:space:]]*\[/{s=($0 ~ /^[[:space:]]*\[package\][[:space:]]*(#.*)?$/)} s && /^[[:space:]]*name[[:space:]]*=/{sub(/^[^=]*=[[:space:]]*"/,""); sub(/".*/,""); print; exit}')
      [[ "$n" =~ ^[A-Za-z0-9_-]+$ ]] && { echo "$n $d"; return 0; }; return 1; fi
    d=$(dirname "$d"); done; return 1; }
while read -r f; do [ -z "$f" ] && continue
  if [ "$NC" = 1 ]; then case "$f" in
    backend/Cargo.lock) wsl=1; continue;;   # observer 9 Dec: the workspace lock moves every crate's dependencies -> cargo check --locked --workspace
    Cargo.lock) lock=1; continue;;
    backend/Cargo.toml|backend/.cargo/*|backend/rust-toolchain*|rust-toolchain*|.cargo/*) cr=__ALL__; nwhy="$nwhy ws:$f"; continue;;
    backend/crates/*) r=$(pkgof "$(dirname "$f")" backend/crates) || { cr=__ALL__; nwhy="$nwhy nopkg:$f"; continue; }
      n=${r%% *}; rel=${f#"${r#* }"/}; pk="$pk $n"
      case "$rel" in
        tests/*/main.rs) s=${rel#tests/}; s=${s%/main.rs}; git cat-file -e "$M:$f" 2>/dev/null && pst="$pst $n:$s";;
        tests/*/*) hd=${rel#tests/}; hd=${hd%%/*}; us=   # a helper folder: the test targets that name it, else every test target
          [[ "$hd" =~ ^[A-Za-z0-9_]+$ ]] && us=$(git grep -lE "(^|[^A-Za-z0-9_])$hd([[:space:]]*[{;]|/|::)" "$M" -- ":(glob)${r#* }/tests/*.rs" 2>/dev/null | sed 's|.*/tests/||; s|\.rs$||' | sort -u)
          if [ -n "$us" ] && [ "$(wc -w <<< "$us")" -le "${UNION_HELPER_MAX:-20}" ]; then for s in $us; do pst="$pst $n:$s"; done; else pall="$pall $n"; fi;;
        tests/*.rs) s=${rel#tests/}; s=${s%.rs}; git cat-file -e "$M:$f" 2>/dev/null && pst="$pst $n:$s";;
        Cargo.toml|build.rs) pall="$pall $n";;
      esac; continue;;
    backend/vendor/*) r=$(pkgof "$(dirname "$f")" backend/vendor) && v=$(git show "$M:${r#* }/Cargo.toml" 2>/dev/null | awk '/^[[:space:]]*\[/{s=($0 ~ /^[[:space:]]*\[package\][[:space:]]*(#.*)?$/)} s && /^[[:space:]]*version[[:space:]]*=[[:space:]]*"/{sub(/^[^=]*=[[:space:]]*"/,""); sub(/".*/,""); print; exit}') && [[ "$v" =~ ^[0-9A-Za-z.+-]+$ ]] && { vend="$vend ${r%% *}@$v"; continue; }
      cr=__ALL__; nwhy="$nwhy novendor:$f"; continue;;
    backend/migrations/*) pk="$pk sample_project-db"; continue;;
    *.md|Documentation/*|docs/*|.github/*) continue;;
    backend/*) d=$(dirname "$f"); mf=; while [ "$d" != backend ] && [ "$d" != . ]; do git cat-file -e "$M:$d/Cargo.toml" 2>/dev/null && { mf=$d; break; }; d=$(dirname "$d"); done
      if [ -z "$mf" ]; then lock=1
      elif git show "$M:$mf/Cargo.toml" 2>/dev/null | grep -q '^\[workspace\]'; then tools="$tools $mf"
      elif r=$(pkgof "$mf" backend); then pk="$pk ${r%% *}"; else cr=__ALL__; nwhy="$nwhy nopkg:$f"; fi; continue;;
  esac; fi
  case "$f" in
    Cargo.lock|backend/Cargo.lock|backend/Cargo.toml) cr=__ALL__;;
    backend/crates/*) cr=__ALL__;;  # XO 2 Dec: a crate change checks the whole workspace (reverse deps) + --all-features
    tools/*) d=$(echo "$f" | cut -d/ -f1-2); git cat-file -e "$M:$d/Cargo.toml" 2>/dev/null && tools="$tools $d";;
    chat/*) chat=1; case "$f" in chat/test/*_test.dart|chat/integration_test/*_test.dart) git cat-file -e "$M:$f" 2>/dev/null && ct="$ct ${f#chat/}";; esac;;
    frontend/*) fe=1; case "$f" in frontend/test/*_test.dart) git cat-file -e "$M:$f" 2>/dev/null && ft="$ft ${f#frontend/}";; esac;;
    # review HIGH 2: what the backend workspace builds from outside backend/crates (the [patch] vendor crates, embedded
    # migrations, cargo config, toolchain) -> the whole workspace; shared Dart packages and the pub cache -> both apps.
    backend/vendor/*|backend/migrations/*|backend/.cargo/*|backend/rust-toolchain*|rust-toolchain*|.cargo/*) cr=__ALL__;;
    packages/*|.flutter-pub-cache/*) chat=1; fe=1;;
    *.md|Documentation/*|docs/*|.github/*) ;;
    # any other file under a Rust manifest (keyservice/, portal-auth/, SampleCompany/*, backend/fuzz): check that manifest, the
    # top-level workspace when its first folder has one. A manifest-less, unknown path compiles nothing and is ignored.
    *) d=$(dirname "$f"); top=${f%%/*}; mf=
      if [ "$top" != "$f" ] && git show "$M:$top/Cargo.toml" 2>/dev/null | grep -q '^\[workspace\]'; then mf=$top
      else while [ "$d" != . ] && [ -n "$d" ]; do git cat-file -e "$M:$d/Cargo.toml" 2>/dev/null && { mf=$d; break; }; d=$(dirname "$d"); done; fi
      case "$mf" in "") ;; backend) cr=__ALL__;; *) tools="$tools $mf";; esac;;
  esac
done <<< "$files"
cr=$(echo $cr | tr ' ' '\n' | sort -u | tr '\n' ' '); case "$cr" in *__ALL__*) cr=__ALL__;; esac
# CRATES NARROW: the package list becomes the crate set (unless something above made it __ALL__); rsteps = the Rust steps
# queue-X-l9union.sh plans for it (one per package, the API feature set when sample_project-api is in it, vendor, metadata), written
# to the PENDING line so union-status.sh waits for exactly those.
rsteps=; if [ "$NC" = 1 ] && [ "$cr" != __ALL__ ]; then
  cr=$(echo $pk | tr ' ' '\n' | sort -u | tr '\n' ' '); pst=$(echo $pst | tr ' ' '\n' | sort -u | tr '\n' ' '); pall=$(echo $pall | tr ' ' '\n' | sort -u | tr '\n' ' ')
  vend=$(echo $vend | tr ' ' '\n' | sort -u | tr '\n' ' ')
  rsteps=$(( $(wc -w <<< "$cr") + $(grep -cx sample_project-api <<< "$(tr ' ' '\n' <<< "$cr")") + $([ -n "${vend// }" ] && echo 1 || echo 0) + lock + wsl ))
elif [ "$NC" = 1 ]; then echo "UNION-NARROW-ALL ${nwhy# }" >&2; fi
tools=$(echo $tools | tr ' ' '\n' | sort -u | tr '\n' ' ')
# L9 9 Dec (observer ruling P=A, delegated, via XO ~00:26Z): every change that is not docs-only gets the three checks
# (check-integration-targets-compile, check-consumer-workspaces-compile, check-consumer-workspaces-test) exactly once, HERE, on
# its landing tree; the signer no longer requires them per head. ONE predicate (three-checks-need.py, also read by the signer)
# on A..M (what this merge adds); fail closed (unreadable = NEED). NEED plans cg=2 + cwt=1 below and never writes
# nothing-to-compile, so a Dart-only or scripts-only change gets a union with the three. UNION_THREE_NEED (tests) overrides.
tnl=${UNION_THREE_NEED:-$(THREE_OFF_FILE=$U/THREE-OFF python3 ${UNION_THREE_PRED:-/var/tmp/lane-nine/three-checks-need.py} "$G" "$(git rev-parse "$A" 2>/dev/null)" "$(git rev-parse "$M" 2>/dev/null)" 2>/dev/null | head -n 1)}
case "$tnl" in THREE-NONE*) TNEED=0;; *) TNEED=1;; esac
[ $TNEED = 0 ] && [ -z "${cr// }${tools// }${vend// }" ] && [ "$lock" = 0 ] && [ "$wsl" = 0 ] && [ $chat = 0 ] && [ $fe = 0 ] && { [ "${UNION_DRY:-0}" = 1 ] || echo "PASS nothing-to-compile $(date -u +%TZ)$(lp=$(sed -nE 's/^(tip|c)?([0-9]+).*/\2/p' <<< "$LAB"); [ -n "$lp" ] && echo " for=#$lp")" > $U/$T; echo "UNION-NOTHING tree $T"; exit 0; }
# XO 2 Dec 05:2x: the feature-gated sets this merged change needs, by the same selector the gated rows use (merge-base..merged).
# L9 9 Dec (XO + observer, #86108): under CRATES NARROW the selector is also asked when only a tool workspace moved; gated-rows.py
# selects by changed files, so only that tool's own feature rows are planned (an unchanged tool gets none).
gl=; if [ -n "${cr// }" ] || { [ "$NC" = 1 ] && [ -n "${tools// }" ]; }; then for m_ in $MBS; do go=$(python3 ${UNION_GATED_ROWS:-/var/tmp/example-lane/rr/gated-rows.py} "$G" "$m_" "$M" --labels 2>&1) || { echo "UNION-ERROR gated-rows: $(echo "$go" | tail -n 1)"; exit 2; }
  echo "$go" | head -n 1 | grep -q '^GATED ' || { echo "UNION-ERROR gated-rows: no GATED header"; exit 2; }
  gl="$gl${gl:+;}$(echo "$go" | sed -n 's/^   //p' | paste -sd';')"; done
  # K0: one merge-base (no pairs) keeps the old string exactly; several = the union of their sets, first-seen order
  [ "$MBS" = "$mb" ] || gl=$(tr ';' '\n' <<< "$gl" | sed '/^$/d' | awk '!s[$0]++' | paste -sd';'); fi
[ "${UNION_DRY:-0}" = 1 ] && { echo "UNION-DRY tree=$T crates=[${cr% }] gated=[$gl] tools=[${tools% }] chat=$chat:${ct# } fe=$fe:${ft# } three=$TNEED ($tnl)$([ -n "$rsteps" ] && echo " narrow: tests=[${pst% }] alltests=[${pall% }] vendor=[${vend% }] lock=$lock wslock=$wsl rsteps=$rsteps")$([ "$NC" = 1 ] && [ -n "${nwhy// }" ] && echo " narrow-all:${nwhy}") cg=$([ -e "$U/THREE-OFF" ] && echo off || echo on)"; exit 0; }
[ -n "${UNION_QUEUE:-}" ] || { git update-ref "refs/l9union/$M" "$M" && git -C $R6 fetch -q "$G" "+refs/l9union/$M:refs/l9union/$M" || { echo "UNION-ERROR cannot place $M in $R6"; exit 2; }; }
hv=0; [ "$cr" = __ALL__ ] && hv=1
# XO 2 Dec ~20:0xZ: spread union launches by host LOAD. XO/Captain 07:50 (review: 5 unions queued 20-31 min behind running
# holders on a 93%-busy worker_a while worker_b had 7 EMPTY slots): a union row never queues behind a running holder while any
# slot is empty on either host. The pick offers slotpick EVERY slot of every host not in rr/SLOTPICK-AVOID, the lower-load
# host's slots first; slotpick scores an empty slot 0 and a held one by its queue, so an empty slot anywhere wins, and among
# empties the lower-load host's wins (list order). Union rows are compile-only (cargo check --tests, flutter analyze + unit
# tests: no test binary is linked), so the disk ruling's heavy-slot list (full test-linking builds only on named slots) no
# longer confines them: they pick as light rows. An unreadable host's slots come last. UNION_QUEUE (tests) = no live pick.
# XO 2 Dec 08:4x (review M3, ruled by DATA): a whole-workspace (__ALL__) union may take a LIGHT slot only when that slot's free
# space is at least the measured peak footprint of an __ALL__ union plus a margin. Measured 2 Dec 21:5xZ on both hosts: target
# growth across 46 completed union rows (the next row's DISK-AT-START target minus the union's), max 5G, p90 3G, median 1G.
# Slot free = min(host avail, slot cap 175G - the slot's last DISK-AT-START target). Heavy-list slots stay allowed as before.
upick() { local RRp=${UPICK_RR:-/var/tmp/example-lane/rr} BHp=${UPICK_BH:-/var/tmp/lane-fleet/bh.sh} h l r x y o ord= hvy= pk=${UNION_PEAK_G:-5} mg=${UNION_MARGIN_G:-10} need=$(( ${UNION_PEAK_G:-5} + ${UNION_MARGIN_G:-10} )); declare -A FR
  hvy=" $(sed -n 's/^HEAVY=(${SLOTPICK_HEAVY_SLOTS:-\([^}]*\)}).*/\1/p' $RRp/slotpick.sh) $(sed -n 's/^HEAVY_OK=(${SLOTPICK_HEAVY_OK:-\([^}]*\)}).*/\1/p' $RRp/slotpick.sh) "
  for h in worker_a worker_b; do grep -qx "$h" $RRp/SLOTPICK-AVOID 2>/dev/null && continue   # hard avoid only: a union has no DB step, so SLOTPICK-AVOID-DB(.d) never applies (XO/L6 22:5xZ)
    o=$(timeout 40 bash $BHp $h run 'read a b c < /proc/loadavg; echo LOAD $a $(nproc); echo AVAIL $(df -BG --output=avail $HOME | tail -n 1 | tr -dc 0-9)
      for d in $HOME/review_lane-*/; do x=${d%/}; x=${x##*review_lane-}; l=$(ls -t $HOME/review_lane/detached/*-$x.log 2>/dev/null | head -n 1)
        t=0; [ -n "$l" ] && t=$(grep -m1 -o "DISK-AT-START avail=[0-9]*G target=[0-9]*G" "$l" | sed "s/.*target=//; s/G//"); echo TGT $x ${t:-0}; done' 2>/dev/null </dev/null)   # review HIGH: never read the caller's stdin
    l=$(grep -m1 '^LOAD ' <<< "$o"); r=$(echo "$l" | awk '$3 > 0 {printf "%d", 1000 * $2 / $3}'); ord="$ord${r:-999999} $h"$'\n'
    av=$(awk '$1 == "AVAIL" {print $2}' <<< "$o"); while read -r _ y t; do [ -n "$y" ] && FR[$y]=$(( ${av:-0} < 175 - ${t:-0} ? ${av:-0} : 175 - ${t:-0} )); done < <(grep '^TGT ' <<< "$o"); done
  [ -n "$ord" ] || return 0
  x=; for h in $(sort -n <<< "${ord%$'\n'}" | awk '{print $2}'); do for y in $(cd $RRp && ls slot*-q.sh | sed 's/^slot//; s/-q\.sh$//'); do
    grep -qs "env-$h\.sh" $RRp/slot$y-q.sh || continue
    if [ "$cr" = __ALL__ ] && [[ "$hvy" != *" $y "* ]] && [ "${FR[$y]:--1}" -lt "$need" ]; then echo "UPICK skip light $y: free ${FR[$y]:-unread}G < ${need}G (__ALL__ peak ${pk}G + ${mg}G)" >&2; continue; fi
    x="$x$y "; done; done
  [ -n "$x" ] || return 0
  # L9 6 Dec (L6 review M2, XO GO): the probe carries the union hint, so it classes 0 like the launch ask (was "nohint", class 5)
  SLOTPICK_TAGHINT="queue-X-l9union.sh $M $LAB" SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash $RRp/slotpick.sh $x </dev/null; echo "UPICK order=$(sort -n <<< "${ord%$'\n'}" | tr '\n' ' ')" >&2; }
us=; [ -n "${UNION_QUEUE:-}" ] || us=$(upick 2>>$U/upick.log | grep -m1 -xE '[a-z0-9]{1,2}'); if [ -n "$us" ]; then export L6_SLOT=$us; else unset L6_SLOT; fi
hv=0   # union rows pick as light rows (above); the queue's slotdefault/mover see them as light too
# XO 2 Dec 23:4xZ: the two train2-skipped COMPILE gates run by name, as the real scripts, on the merged tree whenever Rust moved
# (the other three of the five execute tests and stay per-head gate rows). cg = their count, written to the PENDING plan.
# OFF until the control run on the integration tip is green (a red never-run gate would HOLD every Rust union): ON = $U/CG-ON exists.
cg=0; [ -e "$U/CG-ON" ] && { [ -n "${cr// }" ] || [ -n "${tools// }" ]; } && cg=2
[ $TNEED = 1 ] && cg=2   # P=A (above): the predicate plans both compile checks, independent of CG-ON
# XO 2 Dec 11:28 local (route B, cut-33): check-consumer-workspaces-test runs on the merged tree of a MAIN-target union where Rust
# moved, once #85195 (the sampleci-ctl 0770 test port) has merged; independent of CG-ON. Self-activating: the first main union after
# the merge writes $U/CWT-ON-main (the gh read is skipped once it exists). cwt goes into the PENDING plan, so union-status counts it.
# XO 3 Dec 05:5xZ: the CWT fix lands via #85212 (its own commit; #85195 may stay open), and integration gets it by the sync. So the
# switch is per branch: $U/CWT-ON-<br> is written when PR #85195 OR #85212 is MERGED and its merge commit is an ancestor of that
# branch's tip (main: origin/main; integration: origin/integration/ExampleOrg-agents, fetched once when a PR reads MERGED). Fail closed:
# a gh timeout/error or an unreadable tip leaves cwt=0 for this union (logged) and the next union re-reads. Seams: UNION_CWT_PRS,
# UNION_CWT_INFO ("<pr>:<state>:<sha> ..."), UNION_CWT_TIP (tip sha), UNION_CWT_STATE (legacy: every PR in that state, merged at the tip).
cwt=0; if { [ -n "${cr// }" ] || [ -n "${tools// }" ]; }; then
  CWTF="$U/CWT-ON-$br"; [ "$br" = main ] && tref=main || tref=integration/ExampleOrg-agents
  if [ ! -e "$CWTF" ]; then
    if [ -n "${UNION_CWT_TIP:-}" ]; then tip=$UNION_CWT_TIP; elif [ -n "${UNION_CWT_STATE:-}" ]; then tip=$(git rev-parse HEAD 2>/dev/null); else tip=; fi
    for pr in ${UNION_CWT_PRS:-15195 15212}; do
      if [ -n "${UNION_CWT_INFO:-}" ]; then inf=$(tr ' ' '\n' <<< "$UNION_CWT_INFO" | awk -F: -v p="$pr" '$1 == p {print $2, $3}')
      elif [ -n "${UNION_CWT_STATE:-}" ]; then inf="$UNION_CWT_STATE $tip"
      else inf=$(timeout "${UNION_GH_TIMEOUT:-20}" ${UNION_GH:-gh} pr view "$pr" --json state,mergeCommit -q '.state+" "+(.mergeCommit.oid // "")' 2>/dev/null); fi
      read -r cst cmc <<< "$inf"
      case "$cst" in
        MERGED)
          if [ -z "$tip" ]; then timeout 60 git fetch -q origin "+refs/heads/$tref:refs/remotes/origin/$tref" 2>/dev/null; tip=$(git rev-parse "refs/remotes/origin/$tref" 2>/dev/null); fi
          if [ -n "$tip" ] && [ -n "$cmc" ] && git merge-base --is-ancestor "$cmc" "$tip" 2>/dev/null; then
            echo "#$pr merged (${cmc:0:8}), an ancestor of $tref ${tip:0:8}; on since $(date -u +%FT%TZ)" > "$CWTF"; break
          else echo "$(date -u +%TZ) CWT-NOT-YET #$pr merged (${cmc:0:8}) but not an ancestor of $tref ${tip:0:8}: cwt=0 for ${T:0:12}" >> "$U/cwt.log"; fi;;
        OPEN|CLOSED) ;;
        *) echo "$(date -u +%TZ) CWT-STATE-UNKNOWN #$pr (gh timeout/error, ${UNION_GH_TIMEOUT:-20}s): cwt=0 for ${T:0:12}, re-read next union" | tee -a "$U/cwt.log" >&2;;
      esac; done; fi
  [ -e "$CWTF" ] && cwt=1; fi
[ $TNEED = 1 ] && cwt=1   # P=A: and check-consumer-workspaces-test (the CWT fix is in both branches; the merge name-checks it)
# L9 9 Dec (the Captain's order via XO: drop the three per change): while $U/THREE-OFF exists no union plans them (cg=0, cwt=0),
# three-checks-need.py answers THREE-NONE (so the signer defers nothing) and union-defer-gate.sh clears an older receipt's
# deferral. rm the file = exactly as before.
[ -e "$U/THREE-OFF" ] && { cg=0; cwt=0; }
# L6 6 Dec (observer 11:25 AEDT, XO): UNION WAITER, INTEGRATION ONLY, on while $U/UNION-WAIT-ON exists (rm it = exactly as before).
# A held integration launch is not dropped: its tree is marked "WAITING <id> ..." in $U/<tree> (union-status prints it as it is;
# union-chain.sh keeps the member in its place and launches nothing beside it), and ONE detached child, its own user unit
# l9-uwait-<tree12> started by systemd-run (no lock fd: outside union/.chain.lock and the prune loop's 900 s timeout), re-runs
# this same check every UNION_WAIT_EVERY_S (60) s with UNION_WAIT_CHILD=1 until a slot is picked (PENDING), its mark is no
# longer its own, or UNION_WAIT_MAX_S (3600) passes. Every ask is the ordinary immediate pick below (SLOTPICK_HOLD_WAIT_S=0, no
# hold fallback): the gap, charge, hold and cap decide exactly as now. A caller that finds a live waiter asks nothing.
UW=0; [ "$br" = integration ] && [ -e "$U/UNION-WAIT-ON" ] && [ "${UNION_WAIT_CHILD:-0}" != 1 ] && UW=1; UWU=l9-uwait-${T:0:12}
if [ "$UW" = 1 ]; then ws=; wid=; { read -r ws wid _ < "$U/$T"; } 2>/dev/null
  [ "$ws" = PENDING ] && { echo "UNION-TREE $T TAG $wid (already PENDING: nothing asked)"; exit 0; }
  [ "$ws" = WAITING ] && systemctl --user is-active -q "$UWU" && { echo "UNION-WAITING $T child $UWU is asking (mark $wid): nothing asked here"; exit 2; }; fi
# L9 2 Dec (XO load hold; L6 notice): the runner calls this in the FOREGROUND, so the launch never waits on a HOLD (slotdefault would wait
# up to 4 h): a held launch prints HELD-NOT-LAUNCHED -> "UNION-ERROR launch: HELD-NOT-LAUNCHED ..." -> chain-skip 15 min -> retried next round.
# L9 8 Dec (XO + observer 17:54, the relaunch fault: since detached-rr.py's placement line (05:31:16Z) the queue printed no launch
# line, this reader saw none, no PENDING was written and the waiter and the chain launched the same union again, up to 7 copies):
# (1) THE GUARD: a copy of this exact label+sim LAUNCHED in rr/placements.log in the last UNION_GUARD_S (21600) s whose own log has
#     union-dead.sh reads LIVE is adopted (the newest 3 such lines are read): its PENDING is written below and nothing launches.
#     ENDED, DEAD, NOLOG or UNKNOWN adopts nothing.
# (2) THE READER: the launch line is found anywhere in THIS launch's own launch output (rr/<label>-<sim8>-<slot>.launch.out written
#     during this call), not only where the queue prints it.
# (3) THE WARNING: a label+sim LAUNCHED 3 or more times in the last hour is flagged in union-wait.log and on stderr.
PLF=${UNION_PLACEMENTS:-/var/tmp/example-lane/rr/placements.log}; LDIR=${UNION_LAUNCH_DIR:-/var/tmp/example-lane/rr}; key=l9union$LAB-${M:0:8}
tag=; adopt=; o=
if [ -r "$PLF" ]; then gcut=$(date -ud "@$(( $(date +%s) - ${UNION_GUARD_S:-21600} ))" +%FT%TZ)
  for t_ in $(awk -v k="$key" -v c="$gcut" '$2 == "LAUNCHED" && $3 == k && $1 >= c {print k "-" $5}' "$PLF" | tac | head -n 3); do
    # XO/observer 8 Dec (v2): adopt ONLY on positive proof of life: union-dead.sh says LIVE (a process on its host holds the row's
    # log as fd1, the queue waiter included, or the log grew in the last 600 s). ENDED, DEAD, NOLOG and UNKNOWN (host unread, an
    # ssh error) adopt nothing, so a corpse or an unreadable host leads to a fresh launch, never a wait.
    [ "$(bash "${UNION_DEAD:-/var/tmp/lane-nine/union-dead.sh}" "$t_" 2>/dev/null </dev/null)" = LIVE ] || continue
    tag=$t_; adopt=1; echo "UNION-ADOPT $T: live copy $t_ (launched, not ended): nothing launched" >&2; break; done; fi
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L9 mirror of L6's launch guard, XO item): a change past 40 launched train jobs gets no new
# union row until the XO decides (rr/OVER-BUDGET-ALLOW). L6's l6_overbudget reads the PR from the tag (l9union<PR>-..., c/tip prefixes
# included); class-release lines and tags with no PR are exempt. A refusal is UNION-ERROR (could not look: never a pass, never a red).
if [ -z "$adopt" ] && [ -z "${UNION_QUEUE:-}" ] && [ -r /var/tmp/example-lane/rr/overbudget.sh ]; then . /var/tmp/example-lane/rr/overbudget.sh
  if ob_=$(l6_overbudget "" "l9union$LAB-${M:0:8}" 2>&1); then echo "UNION-ERROR ${ob_:-OVER-BUDGET}: no union row launched (Captain rule 4: past 40 train jobs, the XO decides)"; exit 2; fi; fi
if [ -z "$adopt" ]; then ts0=$(( $(date +%s) - 1 ))
  o=$(cd /var/tmp/example-lane/rr && env SLOTPICK_HOLD_WAIT_S=0 U_CWT=$cwt U_CG=$cg SLOTPICK_DB=0 L6_SHM_FLOOR=${UNION_SHM_FLOOR:-101} SLOTPICK_HEAVY=$hv U_TAG=l9union$LAB U_CRATES="${cr% }" U_NARROW=$([ -n "$rsteps" ] && echo 1 || echo 0) U_PKG_TESTS="${pst% }" U_PKG_ALLTESTS="${pall% }" U_VENDOR="${vend% }" U_LOCK=$lock U_WSLOCK=$wsl U_GATED="$gl" U_TOOLS="${tools% }" U_CHAT=$chat U_CHAT_TESTS="${ct# }" U_FE=$fe U_FE_TESTS="${ft# }" bash ${UNION_QUEUE:-queue-X-l9union.sh} "$M" 2>&1)
  tag=$(echo "$o" | awk '/DETACHED-LAUNCH rc=0/{print $1; exit}')   # the FULL tag is field 1 (the tag= field is truncated by the launcher)
  case "$tag" in *-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]-[0-9a-z]*) ;; *) tag=;; esac
  if [ -z "$tag" ]; then lo=$(find "$LDIR" -maxdepth 1 -name "$key-*.launch.out" -newermt "@$ts0" -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n 1 | cut -d' ' -f2-)
    [ -n "$lo" ] && tag=$(sed -nE 's/^DETACHED-LAUNCH rc=0 tag=([^ ]+).*/\1/p' "$lo" | head -n 1)
    case "$tag" in "$key"-[0-9a-z]*) ;; *) tag=;; esac; fi
  if [ -n "$tag" ] && [ -r "$PLF" ]; then hc=$(date -ud "@$(( $(date +%s) - 3600 ))" +%FT%TZ)
    n_=$(awk -v k="$key" -v c="$hc" '$2 == "LAUNCHED" && $3 == k && $1 >= c' "$PLF" | wc -l)
    [ "$n_" -ge 3 ] && { echo "$(date -u +%TZ) UNION-RELAUNCH-WARN $key launched $n_ times in the last hour (latest $tag)" >> "$U/union-wait.log"; echo "UNION-RELAUNCH-WARN $key launched $n_ times in the last hour (latest $tag)" >&2; }; fi
fi
# XO 2 Dec 09:3x: an empty UNION-ERROR hid #85120's E2BIG for 20 min (the queue's output filter drops a launcher traceback).
# When the queue printed nothing, quote the row's own launch output (rr/<tag>.launch.out, newest for this label + sim).
if [ -z "$tag" ]; then why=$(echo "$o" | tail -n 2 | tr '\n' ' ')
  if [ -z "${why// }" ]; then lo=$(ls -t ${UNION_LAUNCH_DIR:-/var/tmp/example-lane/rr}/l9union$LAB-${M:0:8}-*.launch.out 2>/dev/null | head -n 1)
    why="queue printed nothing; ${lo:+${lo##*/}: }$( [ -n "$lo" ] && grep -v '^ *[~^]*$' "$lo" | tail -n 1 | cut -c1-200 || echo 'no launch output file')"; fi
  if [ "$UW" = 1 ] && grep -q 'HELD-NOT-LAUNCHED' <<< "$o"; then
    # compare-and-swap under $U/<tree>.lock (L9/XO): a PENDING another caller or a child wrote since our read is never overwritten
    wid=$(date +%s)-$$; cas=$( { flock -w 10 9 || { echo "lock busy"; exit 0; }; cur=$(head -c 40 "$U/$T" 2>/dev/null)
      case "$cur" in ""|WAITING*|CANCELLED*) echo "WAITING $wid $M branch=$br label=$LAB since=$(date -u +%FT%TZ)" > "$U/$T.w$$" && mv -f "$U/$T.w$$" "$U/$T" && echo OK;;
        *) echo "status ${cur%% *}";; esac; } 9>"$U/$T.lock")
    [ "$cas" = OK ] || { echo "UNION-ERROR launch: $why (no waiter: ${cas:-mark not written})"; exit 2; }
    ea=(); for v in $(compgen -e | grep -E '^UNION_' | grep -v -E '^UNION_(WAIT_CHILD|PLAN_PAIRS|HOLD_FALLBACK)$') ${UNION_WAIT_PASSENV:-}; do ea+=(-E "$v=${!v}"); done
    if systemd-run --user --quiet --collect --unit "$UWU" -p RuntimeMaxSec=$(( ${UNION_WAIT_MAX_S:-3600} + 600 )) "${ea[@]}" -E UNION_G="$G" -E UNION_DIR="$U" \
         /bin/bash "${UNION_WAIT_CHILD_SH:-/var/tmp/lane-nine/union-wait-child.sh}" "$T" "$wid" "$M" "$A" "$B" "$LAB" </dev/null >/dev/null 2>&1; then
      echo "$(date -u +%TZ) WAIT-ARMED $T $LAB $UWU mark $wid: ${why:0:200}" >> "$U/union-wait.log"
      echo "UNION-WAITING $T child $UWU armed (asks every ${UNION_WAIT_EVERY_S:-60} s, max ${UNION_WAIT_MAX_S:-3600} s): $why"; exit 2; fi
    { flock -w 10 9; { read -r ws w2 _ < "$U/$T"; } 2>/dev/null; [ "$ws $w2" = "WAITING $wid" ] && rm -f "$U/$T"; } 9>"$U/$T.lock"
    echo "UNION-ERROR launch: $why (waiter not armed: systemd-run failed)"; exit 2; fi
  echo "UNION-ERROR launch: $why"; exit 2; fi
{ flock -w 10 9; echo "PENDING $tag $M branch=$br crates=[${cr% }] gated=[$gl] tools=[${tools% }] chat=$chat:${ct# } fe=$fe:${ft# } cg=$cg cwt=$cwt$([ "$NPP" -gt 0 ] && echo " plan-pairs=$NPP")$([ -n "$rsteps" ] && echo " rsteps=$rsteps")" > $U/$T; } 9>"$U/$T.lock"; echo "UNION-TREE $T TAG $tag"
