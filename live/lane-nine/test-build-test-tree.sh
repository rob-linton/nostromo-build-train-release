#!/bin/bash
# test-build-test-tree.sh: fixture for build-test-tree.sh (XO MAJOR 3 Dec: a tree with conflict markers must never launch rows).
# BT=<builder> to test another copy; BT=old runs the 3 Dec builder (first line hex = accepted), which must FAIL C and D.
set -u; BTS=${BT:-/var/tmp/lane-nine/build-test-tree.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok(){ if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
R=$T/r; git init -q -b main $R; g(){ git -C $R "$@"; }; g config user.email t@t; g config user.name t
printf 'a\nb\nc\n' > $R/f.txt; g add -A; g commit -qm base; BASE=$(g rev-parse HEAD)
g checkout -q -b h1; printf 'a\nB1\nc\n' > $R/f.txt; g commit -qam h1; H1=$(g rev-parse HEAD)
g checkout -q -b h2 $BASE; printf 'a\nB2\nc\n' > $R/f.txt; g commit -qam h2; H2=$(g rev-parse HEAD)
g checkout -q -b h3 $BASE; echo new > $R/g.txt; g add -A; g commit -qm h3; H3=$(g rev-parse HEAD)
old(){ C=$1; shift; for x in "$@"; do h=${x#*:}; t=$(git -C $R merge-tree --write-tree $C $h 2>/dev/null | head -1); [[ "$t" =~ ^[0-9a-f]{40}$ ]] || { echo "CONFLICT"; return 1; }; C=$(GIT_AUTHOR_NAME=x GIT_AUTHOR_EMAIL=x GIT_COMMITTER_NAME=x GIT_COMMITTER_EMAIL=x git -C $R commit-tree $t -p $C -p $h -m m); done; echo "TREE $C"; }
bt(){ if [ "$BTS" = old ]; then old "$@"; else BT_GIT=$R bash $BTS "$@"; fi; }
ok "A clean merges -> TREE, both heads ancestors" 'o=$(bt $BASE 1:$H1 3:$H3); c=${o#TREE }; [[ "$o" =~ ^TREE\ [0-9a-f]{40}$ ]] && g merge-base --is-ancestor $H1 $c && g merge-base --is-ancestor $H3 $c'
ok "B the result has no markers and holds both changes" 'o=$(bt $BASE 1:$H1 3:$H3); c=${o#TREE }; [ "$(g show $c:f.txt | sed -n 2p)" = B1 ] && [ "$(g show $c:g.txt)" = new ]'
ok "C a conflicting second head -> REFUSE, exit 1, no TREE line" 'o=$(bt $BASE 1:$H1 2:$H2); r=$?; [ $r = 1 ] && ! grep -q "^TREE" <<< "$o" && grep -q "REFUSE #2" <<< "$o"'
ok "D no commit with markers is ever printed for a conflict" 'o=$(bt $BASE 1:$H1 2:$H2); c=$(sed -n "s/^TREE //p" <<< "$o"); [ -z "$c" ] || ! g show $c:f.txt | grep -q "^<<<<<<<"'
ok "E an unknown head -> REFUSE exit 2" 'o=$(bt $BASE 9:deadbeefdeadbeefdeadbeefdeadbeefdeadbeef); [ $? = 2 ] || [ "$BTS" = old ]'
echo "TEST-BUILD-TEST-TREE pass=$pass fail=$fail"; [ $fail = 0 ]
