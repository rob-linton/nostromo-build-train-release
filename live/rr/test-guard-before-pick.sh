#!/bin/bash
# test-guard-before-pick.sh <seam file>...  (L6 12 Dec; XO B second finding; rule-2 cases added 12 Dec for the Captain's 02:29 order)
# The rule-4 guard must refuse an over-budget row BEFORE slotdefault.sh asks the picker, so it never takes a pick or a PACE start.
# Each seam is copied to a temp dir with its slotdefault.sh source pointed at a stub that writes PICK-ASKED to a record file and
# exits 0 (so nothing past the pick ever runs: no launch, no host). Live launch counts are read from state.db, read-only.
# Expect: #85679 (n=138, no allow line) -> rc 3, NO pick asked; #86216 (under 40) and a no-PR tag -> the pick IS asked.
# The pre-12-Dec seams ask the pick first and refuse after it, so the over-budget case FAILS on them.
# RULE 2 (wiring, helper stubbed): rr/rule2.sh is pointed at a stub l6_rule2 that records its 3 arguments and refuses (prints
# RULE2-REFUSE, returns 3) a lane hand row (l<digit><letters>99999...) of the made-up draft #99999; rr/rule2-tok.sh is
# R2TOK (default the staged /tmp/lane_six/r2/rule2-tok.sh). Expect: r2-refuse (l6zz99999) -> rc 3 NO pick, and the tokens the seam
# passed are the expected ones; r2-allow (l6zz99998) and r2-auto (cover99999g1) -> pick asked; r2-nohelper (rule2.sh missing,
# l6zz99998) -> rc 3 NO pick (fail closed). Seams without the rule-2 hook FAIL r2-refuse and r2-nohelper.
# Follow-ups 12 Dec: chatfull passes "all" (a draft hand row is refused outright); gated-nx r2-nxwide (L6_GATED_MODE=--transitive,
# L6_TAGSFX=99999g1, automatic tag) -> rc 3 NO pick; r2-nxwide-ready (#99998) -> pick asked.
# In plain English: proves a change that has used its 40 jobs, or a lane's hand row on an unfinished pull request that tests
# more than the change, is turned away before it can take a build slot.
set -u
W=$(mktemp -d /tmp/l6-gbp.XXXXXX); trap 'rm -rf "$W"' EXIT
R2TOK=${R2TOK:-/tmp/lane_six/r2/rule2-tok.sh}
printf 'echo PICK-ASKED >> "%s/rec"; exit 0\n' "$W" > "$W/slotdefault-stub.sh"
cat > "$W/rule2-stub.sh" <<S
l6_rule2() { printf '%s\n' "\$3" > "$W/r2tok"; local t=\${2%% *}; if [[ "\$t" =~ ^l[0-9][a-z]+99999 ]]; then echo "RULE2-REFUSE #99999 stub"; return 3; fi; return 0; }
S
H=952e2f8d5ecf82c5e86b577b5811f3740e39423b; pass=0; fail=0
ok() { if [ "$2" = "$3" ]; then echo "PASS $1: $3"; pass=$((pass+1)); else echo "FAIL $1: want $2 got $3"; fail=$((fail+1)); fi; }
for f in "$@"; do
  b=$(basename "$f")
  mk() { sed -e "s#/var/tmp/example-lane/rr/slotdefault.sh#$W/slotdefault-stub.sh#" -e "s#/var/tmp/example-lane/rr/rule2-tok.sh#$R2TOK#" \
             -e "s#/var/tmp/example-lane/rr/rule2.sh#$1#" "$f" > "$W/$b"; }
  case "$b" in
    queue-X-gaterow*)  args() { A=("$H" "$1" scripts/check-share-cap-guard.sh); }; want="scripts/check-share-cap-guard.sh" ;;
    queue-X-chatfull*) args() { A=("$H"); }; want="all" ;;
    queue-X-fe*)       args() { A=(file "$H"); }; want="frontend/" ;;
    queue-X-gated-nx*) args() { A=("$H" "$H"); }; want="T:sampleci-mcp[mcp-server] T:sampleci-agent[runner]" ;;
    *)                 args() { A=("$1" "$H" "T:x|true" "T:y|( cargo test -p outcrate --test t1 )" "T:z|cd ../chat/ && flutter analyze"); }; want="T:x outcrate chat/" ;;
  esac
  mk "$W/rule2-stub.sh"
  for c in "over-budget:cover15679g517c:" "under-budget:l1fb16216c:" "no-PR:gatedr36:" "over-budget-env-only:gatedd1:15679"; do
    IFS=: read -r name tag pr <<< "$c"; : > "$W/rec"; args "$tag"
    nx=; case "$b" in queue-X-gated-nx*) case "$name" in over-budget) nx=L6_TAGSFX=15679g1;; under-budget) nx=L6_TAGSFX=16216g1;; esac;; esac   # gated-nx: the PR comes from L6_TAGSFX
    ( cd /var/tmp/example-lane/rr && env $nx ${pr:+L6_PLACE_PR=$pr} L6_CHATTAG="$tag" L6_FETAG="$tag" SLOTPICK_TAGHINT="$tag" timeout 30 bash "$W/$b" "${A[@]}" </dev/null >/dev/null 2>&1 ); rc=$?
    asked=$([ -s "$W/rec" ] && echo asked || echo not-asked)
    case "$name" in over-budget*) ok "$b $name ($tag${pr:+ PR=$pr})" "rc=3 not-asked" "rc=$rc $asked";;
                    *)            ok "$b $name ($tag)" "asked" "$asked";; esac
  done
  cases="r2-refuse:l6zz99999 r2-allow:l6zz99998 r2-auto:cover99999g1 r2-nohelper:l6zz99998"
  case "$b" in queue-X-gated-nx*) cases="$cases r2-nxwide:gatednx99999g1 r2-nxwide-ready:gatednx99998g1";; esac   # follow-up (a)
  for c in $cases; do
    IFS=: read -r name tag <<< "$c"; : > "$W/rec"; : > "$W/r2tok"
    if [ $name = r2-nohelper ]; then mk "$W/no-such-rule2.sh"; else mk "$W/rule2-stub.sh"; fi
    nx=; case "$b" in queue-X-gated-nx*) nx="L6_NX_TAGPFX=${tag%%[0-9]*} L6_TAGSFX=${tag#${tag%%[0-9]*}}";; esac
    case "$name" in r2-nxwide*) nx="L6_TAGSFX=${tag#gatednx} L6_GATED_MODE=--transitive";; esac
    args "$tag"; ( cd /var/tmp/example-lane/rr && env $nx L6_GATED_ONLY='^T:(sampleci-mcp\[mcp-server\]|sampleci-agent\[runner\])$' L6_CHATTAG="$tag" L6_FETAG="$tag" SLOTPICK_TAGHINT="$tag" timeout 30 bash "$W/$b" "${A[@]}" </dev/null >/dev/null 2>&1 ); rc=$?
    asked=$([ -s "$W/rec" ] && echo asked || echo not-asked)
    case "$name" in
      r2-refuse)   ok "$b $name ($tag)" "rc=3 not-asked tokens=[$want]" "rc=$rc $asked tokens=[$(sed -E "s/ +$//" "$W/r2tok")]";;
      r2-nohelper|r2-nxwide) ok "$b $name ($tag)" "rc=3 not-asked" "rc=$rc $asked";;
      *)           ok "$b $name ($tag)" "asked" "$asked";; esac
  done
done
echo "GUARD-BEFORE-PICK-TEST pass=$pass fail=$fail ($*)"; [ $fail = 0 ]
