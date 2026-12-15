#!/bin/bash
# main-tip-guard.sh: L6 2 Dec (XO, Captain's observer direction 07:50; trigger: #85176 hand-merged at 19:59:57Z as a1df12c9 with no
# line in rr/automerge.log, caught by a person, not the loop). Run at the start of every automerge-loop2.sh round.
# A main tip this loop did not merge itself is UNVERIFIED: the guard writes rr/HOLD-MAIN (FOREIGN-TIP <sha>), launches the
# union steps on that tip (L9's union-check.sh over every file changed since the last verified tip), and releases its own hold
# only when union-status on the tip's tree is PASS. It never overwrites or removes a HOLD-MAIN it did not write.
# Records: rr/main-tips-verified.txt (one sha per line; own merges from automerge.log are added as seen).
# Prints one GUARD line. Exit: 0 = ok or still holding; 7 = a foreign tip seen for the FIRST time now (the loop exits so the
# operator relays it to the XO); 3 = could not look (the loop treats it as a hold for that round).
# Test hooks (fixture only): GUARD_TIP, RR, GUARD_G, UNION_STATUS, UNION_CHECK.
set -u
RR=${RR:-/var/tmp/example-lane/rr}; G=${GUARD_G:-/home/reviewer/src/sample_project6}
V=$RR/main-tips-verified.txt; LOG=$RR/automerge.log; ST=$RR/main-tip-guard.state; HM=$RR/HOLD-MAIN
US=${UNION_STATUS:-/var/tmp/lane-nine/union-status.sh}; UC=${UNION_CHECK:-/var/tmp/lane-nine/union-check.sh}
now() { date -u +%TZ; }
tip=${GUARD_TIP:-$(timeout 60 git -C "$G" ls-remote origin refs/heads/main 2>/dev/null | cut -f1)}
[ ${#tip} = 40 ] || { echo "$(now) GUARD COULD-NOT-LOOK: no main tip read"; exit 3; }
touch "$V"
grep -qx "$tip" "$V" && { echo "$(now) GUARD OK ${tip:0:8} verified"; exit 0; }
own() { grep -qE "AUTOMERGED #[0-9]+ [0-9a-f]+ -> main $1( |$)" "$LOG" 2>/dev/null; }
# XO 3 Dec 03:3xZ standing rule: an XO merge to main from a PR/buildtrain-* branch (build-train tooling and skill) is
# pre-accepted: logged, never held. Read from GitHub per commit (GUARD_PRREF=<cmd> overrides for the fixture); could-not-look = not accepted.
xo_bt() { local ref; ref=$(${GUARD_PRREF:-timeout 30 gh api repos/ExampleOrg/sample_project/commits/$1/pulls -q '.[0].head.ref'} 2>/dev/null | head -n 1)
  case "$ref" in PR/buildtrain-*) echo "$(now) GUARD PRE-ACCEPTED ${1:0:8} XO merge from $ref (XO 3 Dec standing rule)" >> "$RR/CHANGES.md"; echo "$(now) GUARD PRE-ACCEPTED ${1:0:8} ($ref)" >&2; return 0;; esac; return 1; }
last=$(grep -E '^[0-9a-f]{40}$' "$V" | tail -n 1)
[ -n "$last" ] || { echo "$(now) GUARD COULD-NOT-LOOK: no verified tip recorded in $V to diff from"; exit 3; }
# L6 15 Dec (observer, post-merge race): this fetch shares the clone with other fetchers. Retry it; a tip that is still not
# local is COULD-NOT-LOOK (hold this round, look again next pass), never FOREIGN: merge-base on a missing commit fails, which
# used to make the tip itself "foreign" and stop the loop on a merge it had recorded.
for gf in 1 2 3; do git -C "$G" cat-file -e "$tip^{commit}" 2>/dev/null && break; timeout 120 git -C "$G" fetch -q origin main 2>/dev/null; sleep 2; done
git -C "$G" cat-file -e "$tip^{commit}" 2>/dev/null || { echo "$(now) GUARD COULD-NOT-LOOK: main tip ${tip:0:8} not in the local clone after 3 fetches"; exit 3; }
# XO 2 Dec (review MED, the hole option B must close): EVERY first-parent commit from the last verified tip to this tip must
# carry its own AUTOMERGED line. A hand merge with one of our merges on top is FOREIGN at the first commit that has none.
# A last-verified tip that is not an ancestor (force-push, rewrite) makes the tip itself foreign.
first=""; n=0
if git -C "$G" merge-base --is-ancestor "$last" "$tip" 2>/dev/null; then
  cs=$(git -C "$G" rev-list --first-parent --reverse "$last..$tip" 2>/dev/null) || { echo "$(now) GUARD COULD-NOT-LOOK: rev-list ${last:0:8}..${tip:0:8} failed"; exit 3; }
  for c in $cs; do if own "$c" || xo_bt "$c"; then n=$((n + 1)); else first=$c; break; fi; done
  [ -n "$cs" ] || first=$tip
else first=$tip; fi
if [ -z "$first" ]; then printf '%s\n' $cs >> "$V"; echo "$(now) GUARD OK ${tip:0:8} own merge (automerge.log; $n first-parent commit(s) since ${last:0:8}, each with its own AUTOMERGED line)"; exit 0; fi
# foreign: $first is the first commit with no AUTOMERGED line (may be under our own merges)
new=0
if [ "$(cut -d' ' -f1 "$ST" 2>/dev/null)" != "$tip" ]; then echo "$tip $last $(date -u +%FT%TZ)" > "$ST.new" && mv "$ST.new" "$ST"; new=1; fi
mine=0; [ -e "$HM" ] && head -c 12 "$HM" | grep -q '^FOREIGN-TIP ' && mine=1
if [ ! -e "$HM" ] || [ $mine = 1 ]; then
  printf 'FOREIGN-TIP %s: main tip not merged by the L6 loop (first unrecorded first-parent commit %s); held until the union steps PASS on it (last verified %s)\n' "$tip" "$first" "$last" > "$HM.new" && mv "$HM.new" "$HM"; mine=1; fi
T=$(git -C "$G" rev-parse "$tip^{tree}" 2>/dev/null) || { echo "$(now) GUARD HOLD ${tip:0:8} FOREIGN-TIP (could not read its tree yet)"; exit $([ $new = 1 ] && echo 7 || echo 0); }
st=$(bash "$US" "$T" 2>/dev/null </dev/null | head -n 1)
case "$st" in
  PASS*) echo "$tip" >> "$V"; rm -f "$ST"
         if [ $mine = 1 ] && head -c 60 "$HM" 2>/dev/null | grep -q "^FOREIGN-TIP $tip"; then rm -f "$HM"; r="HOLD-MAIN released"; else r="HOLD-MAIN not ours, left"; fi
         echo "$(now) GUARD RELEASED ${tip:0:8} union PASS on tree ${T:0:8} ($st); $r"; exit 0;;
  # review HIGH: union-status prints HOLD for a red step with no green control yet ("held, never passed"). It is red, not
  # pending: never relaunch it (a flaky re-run could PASS and release a tip seen red); it stays held like FAIL.
  FAIL*|HOLD*) echo "$(now) GUARD FOREIGN-TIP-RED ${tip:0:8} union ${st%% *} on tree ${T:0:8} ($st); HOLD-MAIN stays"; exit $([ $new = 1 ] && echo 7 || echo 0);;
  PENDING*) echo "$(now) GUARD HOLD ${tip:0:8} FOREIGN-TIP union pending ($st)"; exit $([ $new = 1 ] && echo 7 || echo 0);;
  *) o=$(UNION_G="$G" UNION_BRANCH=main bash "$UC" "$tip" "$last" "$tip" "foreign-${tip:0:8}" 2>&1 </dev/null | tail -n 1)
     echo "$(now) GUARD HOLD ${tip:0:8} FOREIGN-TIP (last verified ${last:0:8}); union launched: $o"; exit $([ $new = 1 ] && echo 7 || echo 0);;
esac
