#!/bin/bash
# union-chain.sh [--dry]: XO/Captain 2 Dec 07:25 (c), CUMULATIVE unions for the integration queue.
# Qk's union runs on the tree of merging Q1..Qk, in queue order, onto the integration tip: S0 = tip, Sk = a sim commit whose
# tree is `git merge-tree --write-tree S(k-1) Hk` and whose parents are what the real merge will have: S(k-1) alone for a
# feature PR (it lands --squash), S(k-1) + Hk for a main->integration sync (merge-int-l9.sh's title rule: it lands --merge).
# So after Q1..Q(k-1) really land, the runner's real merge of Hk has the same tree as Sk, and its union/<tree> PASS is already
# there: it merges without a relaunch. The merge step is UNCHANGED (it still merges only on a PASS of its REAL merge tree);
# if a chained tree ever differs from the real one, the real tree has no PASS and the runner refuses (fail closed), and
# automerge-l9.sh logs CHAIN-MISMATCH in union/chain-mismatch.log.
# A member breaks the chain only behind itself: it is left OUT of the chain (later members chain without it) when its chained
# tree's union is FAIL/HOLD, its merge onto the chain conflicts, or the runner refused it for a non-union reason in the last
# 15 min (union/chain-skip.txt, written by automerge-loop-l9.sh). Writes union/chain-integration.txt ("<PR> <head> <tree> <sim>").
# Launches the union of every chained tree with no status yet (or CANCELLED / NONE). At most UNION_CHAIN_MAX (10) members.
set -u; exec </dev/null
G=${UNION_G:-/home/reviewer/src/sample_project}; U=${UNION_DIR:-/var/tmp/lane-nine/union}; RR=${UNION_RR:-/var/tmp/example-lane/rr}
UC=${UNION_CHECK:-/var/tmp/lane-nine/union-check.sh}; US=${UNION_STATUS:-/var/tmp/lane-nine/union-status.sh}
# XO 3 Dec 01:5x (S8.9, Captain's): main's merge queue on the chain too. UNION_CHAIN_BRANCH=main chains rr/automerge-queue.txt onto
# origin/main, one union per member (K0, Captain 5 Dec 21:39: batched up to 4 only while rr/MAIN-BATCH-ON exists; see below), into union/chain-main.txt, its own
# conflict/skip/log files (chain-conflict-main.txt, chain-skip-main.txt written by main's loop, chain-main.log). Default: integration.
BRN=${UNION_CHAIN_BRANCH:-integration}
case "$BRN" in integration) T=integration/ExampleOrg-agents; QD=$RR/automerge-queue-int.txt; CF=chain-integration.txt; XF=chain-conflict.txt; SKF=chain-skip.txt; LOGN=chain.log;;
  main) T=main; QD=$RR/automerge-queue.txt; CF=chain-main.txt; XF=chain-conflict-main.txt; SKF=chain-skip-main.txt; LOGN=chain-main.log;;
  *) echo "CHAIN-ERROR unknown UNION_CHAIN_BRANCH $BRN (integration or main)"; exit 2;; esac
Q=${UNION_CHAIN_QUEUE:-$QD}; MAX=${UNION_CHAIN_MAX:-10}
DRY=0; [ "${1:-}" = --dry ] && DRY=1; now=$(date +%s); LOG=$U/$LOGN
exec 6>"$U/.chain.lock"; flock -n 6 || { echo CHAIN-BUSY; exit 0; }
# review HIGH 1+2 (switch order): the main chain stays OFF until main's runner stops launching its own unions (automerge.sh:85)
# AND main's loop writes chain-skip-main.txt (with its in-order timeout). L6 creates rr/MAIN-CHAIN-ON only after BOTH are live.
# While off, a real run writes an EMPTY chain-main.txt (so union-prune keeps main's per-change trees exactly as before) and
# launches nothing. --dry still runs (the proof). Revert = remove the flag file.
MF=${UNION_MAIN_FLAG:-$RR/MAIN-CHAIN-ON}
if [ "$BRN" = main ] && [ $DRY = 0 ] && [ ! -e "$MF" ]; then : > "$U/$CF.$$" && mv "$U/$CF.$$" "$U/$CF"; echo "CHAIN members=0 launched=0 (main chain OFF: no $MF)"; exit 0; fi
cd "$G" || exit 2
# L9 6 Dec (review H1): snapshot the queue BEFORE the base is read and walk the snapshot. The runner drops a merged line right
# after AUTOMERGED; reading the live queue late, a member merged after S was read and already dropped would never be seen, and
# every member behind it would be simmed on a base without it. In the snapshot it is still there, reads not OPEN, and meets the
# remote-tip check below.
QS=$(mktemp "$U/.chainq.$BRN.XXXXXX") && cp "$Q" "$QS" || { rm -f "${QS:-}"; echo "CHAIN-ERROR cannot snapshot the queue $Q: no chain written"; exit 2; }
trap 'rm -f "$QS"' EXIT
if [ -z "${UNION_NOFETCH:-}" ]; then git fetch -q origin "$T" main || { echo "CHAIN-ERROR fetch: no chain written"; exit 2; }; fi
S=$(git rev-parse -q --verify "${UNION_TIP:-origin/$T}^{commit}") || { echo "CHAIN-ERROR no tip"; exit 2; }
S0=$S   # L9 6 Dec: the base as read (S advances to each member's sim below); the not-OPEN check compares the remote tip to it
# a fixed date makes each sim commit's sha a function of (tree, parents) only, so a re-run rebuilds the same commits
export GIT_AUTHOR_NAME=l9-chain GIT_AUTHOR_EMAIL=l9-chain@nostromo.invalid GIT_COMMITTER_NAME=l9-chain GIT_COMMITTER_EMAIL=l9-chain@nostromo.invalid
export GIT_AUTHOR_DATE="$(git log -1 --format=%ct "$S") +0000" GIT_COMMITTER_DATE="$(git log -1 --format=%ct "$S") +0000"
title() {   # the PR title (cached per PR+head); tests give UNION_TITLES ("<PR> <title>" lines)
  if [ -n "${UNION_TITLES:-}" ]; then awk -v p="$1" '$1 == p {sub(/^[^ ]+ /, ""); print; exit}' "$UNION_TITLES"; return; fi
  local c=$U/.title-$1-${2:0:12}; [ -s "$c" ] || gh pr view "$1" --json title -q .title > "$c" 2>/dev/null; cat "$c" 2>/dev/null; }
is_sync() { local t; t=$(title "$1" "$2"); [[ "$t" =~ ^merge:\ main\ ([0-9a-f]{7,40})\ into\ integration/ExampleOrg-agents ]] || return 1
  git merge-base --is-ancestor "${BASH_REMATCH[1]}" "$2" 2>/dev/null && git merge-base --is-ancestor "${BASH_REMATCH[1]}" "${UNION_MAIN:-origin/main}" 2>/dev/null; }
out=$U/$CF.$$; : > "$out"; k=0; launched=0
# per-run launch cap (XO 2 Dec 22:4xZ stagger): 3 on integration; 2 on main, L6's two-unions-in-flight stopgap (XO 3 Dec 01:5x)
# XO 3 Dec 02:3x AEDT ruling: UNION_MAIN_INFLIGHT=3 main unions in flight (the first 3 chain members at once; the next starts as
# one merges). On main a launch waits while live main unions + this run's launches reach it. Integration is unchanged.
# review HIGH 1+2: the count is EVERY live main union row (union-status PENDING = running or queued, status file touched in the
# last 12 h), taken BEFORE the walk, so a left-out member's row, a superseded tree's row and a row later in the queue all count.
# A non-numeric value fails closed to 1 (review LOW). A dead member rewritten CANCELLED below still counts this run (relaunch next run).
MIF=${UNION_MAIN_INFLIGHT:-3};   # L6 5 Dec 13:1xZ XO GO (cut-36 window): 6 so #85823 (rider) runs beside the five; back to 3 once #85823 merges or the cut starts. WAS: XO 3 Dec 02:4xZ (observer 11:52, MASTER_PLAN §2; CHANGES #389): 6 until the cut-33 set has merged, then back to 3. Back to 3 at 13:1xZ (set merged 13:05:36Z; XO, L6)
 [[ "$MIF" =~ ^[0-9]+$ ]] || MIF=1
LCAP=${UNION_CHAIN_LAUNCH_MAX:-3}; [ "$BRN" = main ] && LCAP=${UNION_CHAIN_LAUNCH_MAX:-$MIF}
INFL=0; LIVEM=
if [ "$BRN" = main ]; then for f in $(grep -l '^PENDING .* branch=main' "$U"/* 2>/dev/null); do b=${f##*/}
    [[ "$b" =~ ^[0-9a-f]{40}$ ]] && [ -n "$(find "$f" -mmin -720 2>/dev/null)" ] || continue
    s1=$(UNION_DIR=$U bash "$US" "$b" 2>/dev/null | head -n 1); [[ "$s1" == PENDING* ]] && { INFL=$((INFL + 1)); LIVEM="$LIVEM ${b:0:8}"; }
  done; [ $INFL -gt 0 ] && echo "MAIN-INFLIGHT $INFL live main union(s):$LIVEM (cap $MIF)"; fi
# XO 3 Dec (Captain's top priority, throughput): BATCHED train, UNION_BATCH_N (default 4; 0 = one union per member, as before).
# One union runs on the tree of the first N not-yet-passed chain members together (the batch tail's chained tree). On PASS every
# prefix tree of that batch is credited "PASS-BATCH <tag> of <tail tree>", so the runner merges them in order, each real squash
# still checked to equal its chained tree (unchanged, fail closed): the tree that lands at the end of the batch is the tested
# tree. A red tree is pinned on a member only when the tree before it is known good (PASS*, or the tip); otherwise the batch is
# split back to singles (L9 6 Dec, no bisect on either branch) until the culprit is the first not-good member, which is then left out.
# L9 6 Dec 05:3xZ (XO URGENT, -54 finding: a batch union plans only its tail member under NARROW): integration batching OFF by default
# (singles only) until the base fix is live and ruled. Was: BN=${UNION_BATCH_N:-4}. UNION_BATCH_N=<n> still overrides (tests).
BN=${UNION_BATCH_N:-0}; [[ "$BN" =~ ^[0-9]+$ ]] || BN=0; [ "$BN" -gt 4 ] && BN=4   # the brief: N up to 4 (review LOW)
# K0 (Captain 5 Dec 21:39, XO 6 Dec): main batches up to 4 queued changes in ONE union, but only while rr/MAIN-BATCH-ON exists
# (revert = remove the flag: main is then one union per member, exactly as before). Size UNION_MAIN_BATCH_N (default 4, at most 4;
# non-numeric, 0 or 1 = one union per member). A red main batch splits back to SINGLES (below, not the integration bisect), and a
# main batch union runs every member's own plan (UNION_PLAN_PAIRS to union-check.sh), so no check is lighter than the singles.
if [ "$BRN" = main ]; then BN=0; if [ -e "${UNION_MAIN_BATCH_FLAG:-$RR/MAIN-BATCH-ON}" ]; then BN=${UNION_MAIN_BATCH_N:-4}
  [[ "$BN" =~ ^[0-9]+$ ]] || BN=0; [ "$BN" -gt 4 ] && BN=4; [ "$BN" -le 1 ] && BN=0; fi; fi
# review HIGH 1: a batch whose first prefix landed (runner wrote batch-inflight-<tail12>) and made no progress for
# UNION_BATCH_STALL_S (45 min) leaves an untested prefix on the tip: hold integration until a person or a tip union clears it.
TIPTREE=$(git rev-parse "$S^{tree}")
for f in "$U"/batch-inflight-*; do [ "$BRN" = integration ] || break; [ -e "$f" ] || continue; tt=${f##*-}
  case "$TIPTREE" in "$tt"*) [ $DRY = 1 ] || rm -f "$f"; echo "BATCH-DONE tail $tt is the tip"; continue;; esac
  age=$(( now - $(stat -c %Y "$f") ))
  if [ "$age" -gt "${UNION_BATCH_STALL_S:-2700}" ]; then echo "$(date -u +%TZ) BATCH-STALLED tail $tt: no progress for $((age / 60)) min; the tip ${S:0:8} is an untested prefix" | tee -a "$LOG"
    [ $DRY = 1 ] || [ -e "$RR/HOLD-INTEGRATION" ] || echo "$(date -u +%FT%TZ) batch $tt stalled $((age / 60)) min after its first prefix landed: tip ${S:0:8} is an untested prefix (union-chain.sh); clear after a union PASS on the tip" > "$RR/HOLD-INTEGRATION"; fi
done
# K0 stall guard (main): the chain records every main prefix it credits from a batch (union/batch-main.txt, "<prefix> <tested>
# <epoch>"). When the main tip's tree is such a prefix, the tip is a tree no union ran on by itself; if the tip stays on an
# untested prefix for UNION_BATCH_STALL_S (45 min), write rr/HOLD-MAIN (fail closed, as integration's HOLD-INTEGRATION): a person
# or a union PASS on the tip clears it. "Since" = when the chain first saw THIS tip tree as a prefix (union/batch-main-tip), so any
# progress (a new tip) restarts the clock. Lines older than 24 h are dropped. Runs with the flag on or off (credits stop when off).
if [ "$BRN" = main ] && [ -s "$U/batch-main.txt" ]; then BMT=$U/batch-main-tip
  if awk -v t="$TIPTREE" '$1 == t {f=1} END {exit !f}' "$U/batch-main.txt"; then
    since=$(awk -v t="$TIPTREE" '$1 == t {print $2}' "$BMT" 2>/dev/null); [[ "${since:-}" =~ ^[0-9]+$ ]] || { since=$now; [ $DRY = 1 ] || echo "$TIPTREE $now" > "$BMT"; }
    # K0 review MED-2: the guard wrote HOLD-MAIN ("held" marker) and a person has since removed it: that is the clear; restart the clock
    if awk -v t="$TIPTREE" '$1 == t && $3 == "held" {f=1} END {exit !f}' "$BMT" 2>/dev/null && [ ! -e "$RR/HOLD-MAIN" ]; then since=$now
      [ $DRY = 1 ] || { echo "$TIPTREE $now" > "$BMT"; echo "$(date -u +%TZ) BATCH-HOLD-CLEARED main: HOLD-MAIN removed by hand; the prefix clock restarts" >> "$LOG"; }; fi
    age=$((now - since)); echo "BATCH-PREFIX main tip ${S:0:8} (tree ${TIPTREE:0:8}) is an untested batch prefix, $((age / 60)) min"
    if [ "$age" -gt "${UNION_BATCH_STALL_S:-2700}" ]; then echo "$(date -u +%TZ) BATCH-STALLED main: tip ${S:0:8} has been an untested batch prefix for $((age / 60)) min"
      [ $DRY = 1 ] || { echo "$(date -u +%TZ) BATCH-STALLED main: tip ${S:0:8} untested batch prefix $((age / 60)) min" >> "$LOG"
        [ -e "$RR/HOLD-MAIN" ] || { echo "$(date -u +%FT%TZ) main tip ${S:0:8} has been an untested batch prefix for $((age / 60)) min (union-chain.sh K0); clear after a union PASS on the tip (removing this file restarts the 45-min clock)" > "$RR/HOLD-MAIN"; echo "$TIPTREE $since held" > "$BMT"; }; }; fi
  elif [ $DRY = 0 ]; then rm -f "$BMT"; fi
  [ $DRY = 1 ] || { awk -v n="$now" 'n - $3 < 86400' "$U/batch-main.txt" > "$U/batch-main.txt.$$" && mv "$U/batch-main.txt.$$" "$U/batch-main.txt"; }
  [ $DRY = 1 ] || [ ! -s "$U/batch-covers.txt" ] || { awk -v n="$now" 'n - $2 < 86400' "$U/batch-covers.txt" > "$U/batch-covers.txt.$$" && mv "$U/batch-covers.txt.$$" "$U/batch-covers.txt"; }
fi
# XO 3 Dec 01:2xZ (MAJOR under main cap 6; CHANGES #394): a queued PR carrying the train-hold or hold label is left out BEFORE
# launch (the runner refuses it anyway; launching it threw away 1+N unions when it dropped out). One label read per run.
# UNION_HELD=<file of PR numbers> (tests) replaces the read. Unreadable labels: HELD-UNKNOWN, behaviour as before (no skip).
# L9 4 Dec (XO GO, #85378 MAJOR): the same read lists every OPEN PR. A queued member whose PR is not OPEN (merged by hand,
# closed) is left out BEFORE any sim is built: a merged member changes nothing, so its chained tree is the next member's and
# its smaller union passed that tree for #85378. Open list unreadable, empty or truncated (>= the limit): CHAIN-ERROR, no chain
# written (fail closed; the held list alone still degrades to HELD-UNKNOWN). Tests: UNION_HELD / UNION_OPEN=<file of PR numbers>.
po=; if [ -z "${UNION_HELD:-}" ] || [ -z "${UNION_OPEN:-}" ]; then po=$(timeout 60 gh pr list --state open --limit 1000 --json number,labels -q '.[] | "\(.number) \(if any(.labels[]; .name == "train-hold" or .name == "hold") then "H" else "-" end)"' 2>/dev/null) || po=; fi
if [ -n "${UNION_HELD:-}" ]; then HELD=" $(tr '\n' ' ' < "$UNION_HELD" 2>/dev/null) "
elif [ -n "$po" ]; then HELD=" $(awk '$2 == "H" {print $1}' <<< "$po" | tr '\n' ' ') "
else HELD=; echo "HELD-UNKNOWN: cannot read the hold labels this run; a held PR may still launch (the runner refuses it)"; fi
if [ -n "${UNION_OPEN:-}" ]; then OPN=$(cat "$UNION_OPEN" 2>/dev/null); else OPN=$(awk '{print $1}' <<< "$po"); fi
OPEN=" $(tr '\n' ' ' <<< "$OPN") "; nopen=$(wc -w <<< "$OPN")
if [ "$nopen" -lt 1 ] || [ "$nopen" -ge 1000 ]; then echo "CHAIN-ERROR cannot read the open PR list ($nopen read): no chain written (fail closed)"; rm -f "$out"; exit 2; fi
AP=(); AH=(); ATR=(); ASIM=(); ABASE=(); AST=(); prev_good=1
# XO 3 Dec ~15:1x AEDT (MAJOR): every helper inside this loop gets </dev/null: ec2-cancel-queued.sh's ssh read the rest of
# "$Q" from stdin at 03:49:33Z and cut the main chain to ONE member that round (#85412's live union was then pruned).
while read -r p h t _; do
  [[ "$p" =~ ^[0-9]+$ && "$h" =~ ^[0-9a-f]{40}$ && "${t:-}" = "$T" ]] || continue; [ $k -ge "$MAX" ] && break
  case "$HELD" in *" $p "*) echo "CHAIN-SKIP #$p carries train-hold/hold: left out before launch, the chain goes on without it"; continue;; esac
  # L9 6 Dec (XO, cut 36; CONFIRMED 13:43:52Z): "not OPEN" is read AFTER the base S, so a member GitHub merged in between is not
  # OPEN yet not in S; leaving it out re-simmed every member behind it on a base without it, and the prune then cancelled their
  # live unions. A not-OPEN member makes the chain read the remote tip once: tip != S means the base moved mid-run -> CHAIN-ERROR,
  # no chain written (the old chain file stays, so the prune keeps the live trees); the loop retries on the next pass.
  # UNION_REMOTE_TIP (tests) replaces the read; "none" = unreadable.
  case "$OPEN" in *" $p "*) ;; *)
    if [ -z "${RTIP:-}" ]; then
      if [ -n "${UNION_REMOTE_TIP:-}" ]; then RTIP=$UNION_REMOTE_TIP
      else RTIP=$(timeout 60 git ls-remote origin "refs/heads/$T" </dev/null 2>/dev/null | awk 'NR == 1 {print $1}'); fi
      [[ "$RTIP" =~ ^[0-9a-f]{40}$ ]] || { echo "CHAIN-ERROR cannot read the remote tip of $T (#$p is not OPEN): no chain written (fail closed)"; rm -f "$out"; exit 2; }
      [ "$RTIP" = "$S0" ] || { echo "CHAIN-ERROR base moved during the run: #$p is not OPEN but the remote tip ${RTIP:0:8} != base ${S0:0:8} (merged after the base was read): no chain written, retried next pass"; rm -f "$out"; exit 2; }
    fi
    echo "CHAIN-SKIP #$p is not OPEN (merged or closed): left out before any sim, the chain goes on without it"; continue;; esac
  git cat-file -e "$h^{commit}" 2>/dev/null || git fetch -q origin "+refs/pull/$p/head:refs/l9/pr$p" 2>/dev/null
  git cat-file -e "$h^{commit}" 2>/dev/null || { echo "CHAIN-SKIP #$p head ${h:0:8} unreadable"; continue; }
  if awk -v p="$p" -v h="$h" -v n="$now" '$1 == p && $2 == h && n - $3 < 900 {f=1} END {exit !f}' "$U/$SKF" 2>/dev/null; then
    echo "CHAIN-SKIP #$p runner refused it in the last 15 min ($SKF): left out, the chain goes on without it"; continue; fi
  # (review HIGH-2) deterministic, item-specific conditions the runner would refuse on, read here so the chain never includes
  # a member that cannot land: no signing receipt for this head, or a chain-order parent (rr/chain-order.txt "A P") that is not
  # already ahead of it in the chain and not merged.
  [ -s "${UNION_OK_DIR:-$RR/../gated-ok}/$h" ] || { echo "CHAIN-SKIP #$p no grading receipt for ${h:0:12}: left out"; continue; }
  par=$(awk -v p="$p" '$2 == p {print $1}' "$RR/chain-order.txt" 2>/dev/null); blk=
  for a in $par; do grep -q "^$a " "$out" && continue
    st_a=$(if [ -n "${UNION_MERGED:-}" ]; then grep -qx "$a" "$UNION_MERGED" && echo MERGED || echo OPEN; else gh pr view "$a" --json state -q .state </dev/null 2>/dev/null; fi)
    [ "$st_a" = MERGED ] || blk="$blk #$a"; done
  [ -z "$blk" ] || { echo "CHAIN-SKIP #$p chain-order parent$blk not ahead in the chain and not merged: left out"; continue; }
  mo=$(git merge-tree --write-tree "$S" "$h" 2>/dev/null); rc=$?; tr=${mo%%$'\n'*}
  [[ "$tr" =~ ^[0-9a-f]{40}$ ]] && [ "$rc" = 0 ] || { echo "CHAIN-SKIP #$p conflicts on the chain (merge-tree rc=$rc): left out"; echo "$p $h" >> "$out.conflict"; continue; }
  # L9 6 Dec (XO + observer GO; #85548's union PASSED 04:03Z, then the runner refused it on stack carry): the runner's own check
  # (automerge-l9.sh :121-127, same parents, same ancestor rule, same stack-carry.sh) run on the chain base S and the chained tree
  # (= the real merge tree), so a stacked member whose own code diff moved is left out before its union. Parent head: a member
  # ahead in this chain, else GitHub (UNION_HEADS=<file of "PR head"> in tests); unreadable = no check, as the runner.
  scx=; for a in $(awk -v p="$p" '$2 == p {print $1}' "$RR/chain-order.txt" 2>/dev/null); do ah=$(awk -v a="$a" '$1 == a {print $2; exit}' "$out")
    [ -n "$ah" ] || ah=$(if [ -n "${UNION_HEADS:-}" ]; then awk -v a="$a" '$1 == a {print $2; exit}' "$UNION_HEADS"; else gh pr view "$a" --json headRefOid -q .headRefOid </dev/null 2>/dev/null; fi)
    [[ "$ah" =~ ^[0-9a-f]{40}$ ]] || continue; git cat-file -e "$ah^{commit}" 2>/dev/null || [ -n "${UNION_NOFETCH:-}" ] || git fetch -q origin "+refs/pull/$a/head:refs/l9/pr$a" </dev/null 2>/dev/null
    git merge-base --is-ancestor "$ah" "$h" 2>/dev/null || continue
    sc=$(bash "${UNION_STACKCARRY:-$RR/stack-carry.sh}" "$ah" "$h" "$S" "$tr" </dev/null 2>/dev/null) || { scx="$a ${sc:-? ?}"; break; }; done
  [ -z "$scx" ] || { read -r sca scb scc _ <<< "$scx"; echo "CHAIN-SKIP #$p stack carry after #$sca: own code patch-id $scb on its head != ${scc:-?} on chain base ${S:0:8}: left out (the runner refuses it; owner rebases)"; continue; }
  st=$(UNION_DIR=$U UNION_FOR=$p bash "$US" "$tr" </dev/null 2>/dev/null | head -n 1)   # L9 4 Dec: bound to #$p (a FOREIGN PASS is no pass)
  case "$st" in FAIL*|HOLD*)
    if [ "$BN" -gt 0 ] && [ "$prev_good" = 0 ]; then echo "CHAIN-KEEP #$p chained tree ${tr:0:8} union ${st%% *}, but the tree before it is not known good: splitting to singles, not left out"
    else echo "CHAIN-SKIP #$p chained tree ${tr:0:8} union ${st%% *}: left out, the chain goes on without it"; continue; fi;; esac
  [[ "$st" == WAITING* ]] && ! systemctl --user is-active -q "l9-uwait-${tr:0:12}" && st="NONE (stale WAITING: its waiter unit is gone)"   # L6 6 Dec: a dead waiter never parks a member
  # XO ruling on review M2: a DEAD PENDING row is RELAUNCHED, never skipped (the sync stays first). Dead = no live process on its
  # host (union-dead.sh) once older than 30 min, or older than the cap: 2 x the measured normal union run (p90 45.5 min, 40 rows,
  # 2 Dec 21:5xZ) = 92 min. An over-cap live row is stopped (or cancelled if still queued) first. UNKNOWN (host unreadable) waits.
  if [[ "$st" == PENDING* ]]; then age=$(( now - $(stat -c %Y "$U/$tr" 2>/dev/null || echo "$now") )); tg=$(awk '{print $2}' "$U/$tr" 2>/dev/null)
    if [ "$age" -gt "${UNION_DEADCHK_S:-1800}" ] && [ -n "$tg" ]; then dl=$(bash "${UNION_DEAD:-/var/tmp/lane-nine/union-dead.sh}" "$tg" </dev/null)
      # L9 2 Dec 16:5xZ (XO MAJOR): NOLOG is never proof of death (a wrong host read NOLOG and stopped 3 live unions): log only.
      [ "$dl" = NOLOG ] && echo "$(date -u +%TZ) DEAD-CHECK #$p $tg (NOLOG on its host, age $((age / 60)) min): NOT relaunched, no proof of death" | tee -a "$LOG"
      # XO 3 Dec ~15:0x AEDT (MAJOR: the cap killed two LIVE chain unions mid-run, #85387 after 31 min and #85412 after 47 min,
      # because it measured from LAUNCH, queue wait included): a LIVE row is over the cap only when it has a REMOTE-RUN START and
      # has RUN longer than the cap since that START (union-started.sh); a LIVE row still queued, or whose start cannot be read,
      # is never stopped by the cap (a visible queue wait is not dead). A not-LIVE row: exactly as before.
      ovr=0; if [ "$dl" = LIVE ] && [ "$age" -gt "${UNION_PENDCAP_S:-5520}" ]; then sa=$(bash "${UNION_STARTED:-/var/tmp/lane-nine/union-started.sh}" "$tg" </dev/null 2>/dev/null)
        case "$sa" in "STARTED "*) ra=$(( now - ${sa#STARTED } )); if [ "$ra" -gt "${UNION_PENDCAP_S:-5520}" ]; then ovr=1
            else echo "$(date -u +%TZ) CAP-KEEP #$p $tg (LIVE, launched $((age / 60)) min ago, running $((ra / 60)) min): under the cap since its start, kept" | tee -a "$LOG"; fi;;
          *) echo "$(date -u +%TZ) CAP-KEEP #$p $tg (LIVE, launched $((age / 60)) min ago, ${sa:-UNKNOWN}): not started or start unreadable, kept" | tee -a "$LOG";; esac; fi
      if [ "$dl" = DEAD ] || [ "$ovr" = 1 ]; then
        if [ $DRY = 0 ]; then
          if [ "$dl" = LIVE ]; then r=$(L6_CANCEL_REASON=dead-pending-cap bash "$RR/ec2-cancel-queued.sh" "$tg" </dev/null 2>&1 | tail -n 1)
            case "$r" in *"already started"*) r=$(bash "$RR/ec2-stop-started.sh" "$tg" dead-pending-cap </dev/null 2>&1 | tail -n 1);; esac; fi
          echo "CANCELLED $tg dead-pending $dl age=${age}s $(date -u +%FT%TZ)" > "$U/$tr"; fi
        echo "$(date -u +%TZ) DEAD-PENDING #$p $tg ($dl, age $((age / 60)) min): $([ $DRY = 1 ] && echo '(dry: would relaunch)' || echo 'relaunched'), not skipped${r:+ [$r]}" | tee -a "$LOG"; st=CANCELLED; r=; fi; fi; fi
  if is_sync "$p" "$h"; then sim=$(git commit-tree "$tr" -p "$S" -p "$h" -m "l9 chain sim: #$p (--merge) on ${S:0:8}")
  else sim=$(git commit-tree "$tr" -p "$S" -m "l9 chain sim: #$p (squash) on ${S:0:8}"); fi
  AP+=("$p"); AH+=("$h"); ATR+=("$tr"); ASIM+=("$sim"); ABASE+=("$S"); AST+=("${st:-NONE}"); [[ "$st" == PASS* ]] && prev_good=1 || prev_good=0
  [ "$BN" -gt 0 ] || case "$st" in PASS*|PENDING*|WAITING*) ;; *)   # L6 6 Dec: WAITING = union-check's waiter asks for it (keeps its place)
    if [ $DRY = 1 ]; then echo "WOULD-LAUNCH #$p chained tree $tr (k=$((k + 1)), status ${st:-NONE})"
    # XO 2 Dec 22:4xZ (worker_b RAM PG full x4, stampede hypothesis): at most UNION_CHAIN_LAUNCH_MAX (3) launches per run, chain
    # front first; the rest stay NONE/CANCELLED and the prune loop's next chain run (>= 10 min later) launches the next batch.
    elif [ "$BRN" = main ] && [ $((INFL + launched)) -ge "$MIF" ]; then echo "$(date -u +%TZ) DEFER #$p k=$((k + 1)) chained tree ${tr:0:8}: main in-flight cap $MIF ($INFL pending + $launched launched this run)" | tee -a "$LOG"
    elif [ "$launched" -ge "$LCAP" ]; then echo "$(date -u +%TZ) DEFER #$p k=$((k + 1)) chained tree ${tr:0:8}: launch cap $LCAP reached this run (stagger)" | tee -a "$LOG"
    else lo=$(UNION_DIR=$U UNION_BRANCH=$BRN UNION_HOLD_FALLBACK=$([ "$BRN" = main ] && echo 1 || echo 0) bash "$UC" "$sim" "$S" "$h" "c$p" </dev/null 2>&1 | tail -n 1); launched=$((launched + 1))
      echo "$(date -u +%TZ) LAUNCH #$p k=$((k + 1)) chained tree $tr sim ${sim:0:8} on ${S:0:8}: $lo" | tee -a "$LOG"; fi;; esac
  echo "$p $h $tr $sim" >> "$out"; S=$sim; k=$((k + 1))
done < "$QS"
if [ "$BN" -gt 0 ]; then
  # K0: launch_i <i> <why> [<first member index of the batch>]: on main, a batch launch passes every member's own (base, head)
  # pair, so union-check plans the union of their single plans; a single (no 3rd arg) plans its own pair only, as before.
  # Main batch launches also respect the main in-flight cap (a batch union is ONE row in flight, whatever its size).
  # L9 6 Dec (XO/observer, -54 finding 05:31Z): a batch launch passes the batch's OWN base, the tree before its FIRST member
  # (ABASE[$3]), as union-check's A, so the narrow A..M plan holds every member's change; a single (no $3) passes its own base as before.
  launch_i() { local i=$1 why=$2 pp= j; case "${AST[$i]}" in PASS*|PENDING*|WAITING*|FAIL*|HOLD*) return;; esac
    if [ "$BRN" = main ] && [ -n "${3:-}" ]; then for ((j = $3; j <= i; j++)); do pp="$pp ${ABASE[$j]}:${AH[$j]}"; done; pp=${pp# }; fi
    # K0 review LOW-1: the caps are checked before the dry print, so a dry run reports what a real run would launch
    if [ "$BRN" = main ] && [ $((INFL + launched)) -ge "$MIF" ]; then echo "$(date -u +%TZ) DEFER #${AP[$i]} batch tree ${ATR[$i]:0:8}: main in-flight cap $MIF ($INFL pending + $launched launched this run)"; [ $DRY = 1 ] || echo "$(date -u +%TZ) DEFER #${AP[$i]} batch tree ${ATR[$i]:0:8}: main in-flight cap $MIF" >> "$LOG"; return; fi
    [ "$launched" -ge "$LCAP" ] && { echo "$(date -u +%TZ) DEFER #${AP[$i]} batch tree ${ATR[$i]:0:8}: launch cap"; [ $DRY = 1 ] || echo "$(date -u +%TZ) DEFER #${AP[$i]} batch tree ${ATR[$i]:0:8}: launch cap" >> "$LOG"; return; }
    if [ $DRY = 1 ]; then echo "WOULD-LAUNCH #${AP[$i]} batch tree ${ATR[$i]} ($why)${pp:+ plan-pairs=$(wc -w <<< "$pp")}"; launched=$((launched + 1)); return; fi
    lo=$(UNION_PLAN_PAIRS="$pp" UNION_DIR=$U UNION_BRANCH=$BRN UNION_HOLD_FALLBACK=$([ "$BRN" = main ] && echo 1 || echo 0) bash "$UC" "${ASIM[$i]}" "${ABASE[${3:-$i}]}" "${AH[$i]}" "c${AP[$i]}" 2>&1 | tail -n 1); launched=$((launched + 1))
    # K0 MED-4 (XO 6 Dec): a main BATCH launch that fails (UNION-ERROR, no row) falls back to SINGLES for every member at once,
    # and the batch's tail tree is recorded (union/batch-error-main.txt, 24 h) so later runs go singles for it, never retrying
    # the same batch. No cover record is written for a failed batch (its tail's own single must never credit the prefix).
    if [ -n "$pp" ] && [[ "$lo" == UNION-ERROR* ]]; then echo "${ATR[$i]} $now ${lo:0:160}" >> "$U/batch-error-main.txt"
      echo "$(date -u +%TZ) BATCH-LAUNCH-ERROR #${AP[$i]} batch tree ${ATR[$i]:0:8} ($why): $lo: back to singles" | tee -a "$LOG"
      launched=$((launched - 1))   # a failed launch put no row in flight: it does not use up a cap slot
      for ((j = $3; j <= i; j++)); do launch_i $j "fallback single: the batch launch on ${ATR[$i]:0:8} failed"; done; return; fi
    # K0 review HIGH-2: record which member trees this batch union planned (credits on main come only from such a record);
    # LOW-3: a batch launched with pairs whose PENDING line lacks plan-pairs= ran a union-check that ignores them: say so loudly.
    # L9 6 Dec (XO/observer 16:54, -54 LOW-2): an INTEGRATION batch launched now (UNION-TREE; its A is the batch's own base, so A..M
    # planned every member) records its cover too, and integration credits need it as main's do. A held/waiting or failed launch
    # records none: its members are never credited from the tail and get their own unions instead.
    if [ -n "$pp" ] || { [ -n "${3:-}" ] && [[ "$lo" == UNION-TREE* ]]; }; then cov=; for ((j = $3; j <= i; j++)); do cov="$cov ${ATR[$j]}"; done; echo "${ATR[$i]} $now$cov" >> "$U/batch-covers.txt"; fi
    if [ -n "$pp" ]; then
      grep -q ' plan-pairs=' "$U/${ATR[$i]}" 2>/dev/null || echo "$(date -u +%TZ) PLAN-PAIRS-MISSING #${AP[$i]} batch tree ${ATR[$i]:0:8}: union-check did not record plan-pairs (old union-check.sh?); this batch must not be credited" | tee -a "$LOG"; fi
    echo "$(date -u +%TZ) LAUNCH #${AP[$i]} k=$((i + 1)) BATCH tree ${ATR[$i]} ($why) sim ${ASIM[$i]:0:8}: $lo" | tee -a "$LOG"; }
  n=${#AP[@]}; g=-1
  # K0 MED-3 (XO 6 Dec): a route-B member (its receipt DEFERRED check-consumer-workspaces-test to the union; the runner then
  # needs its own union to print that step, union-cwt-check.sh) always keeps its own SINGLE: never in a batch window, never
  # credited from one. K0 MED-1: a batch the runner's preflight broke is listed in union/batch-revoked-main.txt and is never
  # credited again; its members go to singles.
  CW=(); for ((j = 0; j < n; j++)); do CW[$j]=0; [ "$BRN" = main ] && grep -q '^ *DEFERRED-TO-UNION: check-consumer-workspaces-test' "${UNION_OK_DIR:-$RR/../gated-ok}/${AH[$j]}" 2>/dev/null && CW[$j]=1; done
  while :; do
    while [ $((g + 1)) -lt $n ] && [[ "${AST[$((g + 1))]}" == PASS* ]]; do g=$((g + 1)); done
    [ $((g + 1)) -ge $n ] && break
    w=$((g + BN)); [ $w -ge $n ] && w=$((n - 1)); pk=-1; fk=-1; pend=0; solo=0
    if [ "$BRN" = main ]; then if [ "${CW[$((g + 1))]}" = 1 ]; then w=$((g + 1)); solo=1   # K0 MED-3: route B goes alone
      else for ((j = g + 2; j <= w; j++)); do [ "${CW[$j]}" = 1 ] && { w=$((j - 1)); break; }; done; fi; fi
    for ((j = g + 1; j <= w; j++)); do case "${AST[$j]}" in PASS*) pk=$j;; FAIL*|HOLD*) [ $fk -lt 0 ] && fk=$j;; PENDING*) pend=1;; esac; done
    if [ $pk -ge 0 ] && { [ $fk -lt 0 ] || [ $pk -lt $fk ]; }; then
      # review HIGH (pipelined batch): a member below a still-PENDING one is NOT credited, so it cannot land before that member's
      # own verdict (else a later FAIL leaves an untested prefix on the tip); the members above it may be credited, then stop.
      lpp=-1; for ((j = g + 1; j < pk; j++)); do [[ "${AST[$j]}" == PENDING* ]] && lpp=$j; done; nocred=-1
      for ((j = g + 1; j < pk; j++)); do [[ "${AST[$j]}" == PASS* ]] && continue; [ $j -lt $lpp ] && continue
        [[ "${AST[$j]}" == PENDING* ]] && continue   # review MED: a live row on this exact tree gives its own verdict
        # K0 review HIGH-2: on main a member is credited only from a BATCH union whose plan pairs covered it (union/batch-covers.txt,
        # written at launch: "<tail tree> <epoch> <member trees...>"). A single (a split single, a pre-switch-on single, any union
        # launched without pairs) never planned the members in front of it: no credit; that member gets its own union instead
        # (a dead/NONE row is relaunched, as the M2 rule says), and the walk stops here (g does not advance past it).
        # L9 6 Dec (XO/observer 16:54, -54 finding 1 by the bisect route): the cover check below runs on BOTH branches now, so an
        # integration member too is credited only from a batch union whose recorded plan held it, never from a single.
        if [[ "${AST[$pk]}" == PASS-BATCH* ]]; then srct=$(awk '{for (i = 1; i < NF; i++) if ($i == "of") {print $(i + 1); exit}}' <<< "${AST[$pk]}"); else srct=${ATR[$pk]}; fi
        if [ "$BRN" = main ]; then
          if awk -v s="$srct" 'index(s, $1) == 1 || index($1, s) == 1 {f=1} END {exit !f}' "$U/batch-revoked-main.txt" 2>/dev/null; then
            echo "BATCH-REVOKED #${AP[$pk]} batch tree ${ATR[$pk]:0:8}: the runner's preflight broke this batch; its members go to singles"
            for ((jj = j; jj < pk; jj++)); do launch_i $jj "split: batch ${ATR[$pk]:0:8} revoked by the runner's preflight, back to singles"; done; nocred=-2; break; fi
          if [ "${CW[$j]}" = 1 ]; then echo "NO-CREDIT #${AP[$j]} tree ${ATR[$j]:0:8}: route B (deferred check-consumer-workspaces-test) keeps its own single"; nocred=$j; break; fi; fi
        if ! awk -v s="$srct" -v t="${ATR[$j]}" 'index($1, s) == 1 {for (i = 3; i <= NF; i++) if ($i == t) f = 1} END {exit !f}' "$U/batch-covers.txt" 2>/dev/null; then
            echo "NO-CREDIT #${AP[$j]} tree ${ATR[$j]:0:8}: the passing union on ${ATR[$pk]:0:8} (#${AP[$pk]}) did not plan this member (credits only from a batch that covered it): own union"
            nocred=$j; break; fi
        if [[ "${AST[$pk]}" == PASS-BATCH* ]]; then line="PASS-BATCH $(awk '{print $2, $3, $4}' <<< "${AST[$pk]}") (prefix of a prefix) for=#${AP[$j]}"
        else src=$(sed -E 's/ for=#[0-9]+//g' <<< "${AST[$pk]#PASS }"); line="PASS-BATCH $src of ${ATR[$pk]:0:12} (prefix $((j - g)) of $((pk - g))) for=#${AP[$j]}"; fi
        # K0 review HIGH-1: the source's own " for=#<tail>" (a nothing-to-compile PASS carries one) is stripped above; union-status
        # binds to the FIRST for=#, so a copied tail binding would read FOREIGN for this member and refuse it.
        if [ $DRY = 1 ]; then echo "WOULD-CREDIT #${AP[$j]} ${ATR[$j]:0:8}: $line"; else echo "$line" > "$U/${ATR[$j]}"; echo "$(date -u +%TZ) CREDIT #${AP[$j]} tree ${ATR[$j]:0:8}: $line" | tee -a "$LOG"
          # K0: main has no runner-written batch-inflight; record "<prefix tree> <tested tree> <epoch>" for the stall guard above
          [ "$BRN" = main ] && echo "${ATR[$j]} ${ATR[$pk]} $now" >> "$U/batch-main.txt"; fi
        AST[$j]=$line; done; [ $nocred = -2 ] && break; [ $nocred -ge 0 ] && { launch_i $nocred "own union: no batch covered it"; break; }; [ $lpp -ge 0 ] && break; g=$pk; continue; fi
    if [ $fk -ge 0 ]; then
      [ $fk = $((g + 1)) ] && break   # attributable: the next chain run leaves that member out (the tree before it is good)
      # K0 (Captain 5 Dec 21:39): on main a red batch splits back to SINGLES: every member in front of the red tree gets its own
      # union on its own chained tree (its own plan, front first, under the caps); the first red single, once the tree before it
      # is good, is left out by the walk above (its usual rule), and the chain re-sims behind it. No bisect on main.
      # L9 6 Dec (XO/observer 16:54): the same on the chat branch (integration). The old bisect launched member m as a SINGLE
      # (own base, own plan) and its PASS credited g+1..m-1 unplanned (-54 finding 1, bisect route). No bisect on either branch.
      for ((j = g + 1; j < fk; j++)); do launch_i $j "split: batch tree $((fk - g)) is ${AST[$fk]%% *}, back to singles"; done; break; fi
    # XO 3 Dec throughput (pipelined batch): a member signed while an earlier window member's union is PENDING no longer waits
    # ~30 min for it: the window tail (a superset of the pending tree) is launched now unless the tail itself is the PENDING one.
    # Credits stay keyed to exact trees, and a PENDING prefix still gets only its own verdict (review MED), so the bar is unchanged.
    lp=-1; for ((j = g + 1; j <= w; j++)); do [[ "${AST[$j]}" == PENDING* ]] && lp=$j; done
    if [ $solo = 1 ]; then launch_i $w "route B (deferred check-consumer-workspaces-test): own single"; break; fi
    if [ "$BRN" = main ] && awk -v t="${ATR[$w]}" -v n="$now" '$1 == t && n - $2 < 86400 {f=1} END {exit !f}' "$U/batch-error-main.txt" 2>/dev/null; then
      for ((j = g + 1; j <= w; j++)); do launch_i $j "fallback single: the batch launch on ${ATR[$w]:0:8} failed earlier (UNION-ERROR)"; done; break; fi
    if [ $pend = 0 ]; then launch_i $w "batch of $((w - g)): members $((g + 2))..$((w + 1))" $((g + 1))
    elif [ $lp -lt $w ]; then launch_i $w "pipelined batch of $((w - g)): members $((g + 2))..$((w + 1)), behind PENDING #${AP[$lp]}" $((g + 1)); fi; break
  done
fi
[ $DRY = 1 ] && { cat "$out"; rm -f "$out" "$out.conflict"; echo "CHAIN (dry) members=$k"; exit 0; }
# XO 2 Dec 08:25 (1): the members left out for a conflict; the runner neither merges nor launches for them while the chain head is PENDING
touch "$out.conflict"; mv "$out.conflict" "$U/$XF"; mv "$out" "$U/$CF"; echo "CHAIN members=$k launched=$launched"
