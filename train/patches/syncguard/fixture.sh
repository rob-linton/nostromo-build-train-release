#!/bin/bash
# Fixture for the sync guard: runs the staged script's OWN method block (from 'how=--squash' to 'method $how') with gh/git stubbed.
S=${1:?script}; D=$(cd "$(dirname "$0")" && pwd); blk=$(mktemp); a=$(grep -n 'how=--squash; ' "$S" | cut -d: -f1); b=$(grep -n 'echo "  method \$how"' "$S" | cut -d: -f1)
[ -n "$a" ] && [ -n "$b" ] && [ "$a" -lt "$b" ] || { echo "FIXTURE-COULD-NOT-LOOK"; exit 2; }
sed -n "${a},${b}p" "$S" > $blk; pass=0; fail=0
run() { # name expect-rc expect-how br title anc ghfail
  local CALLS=$(mktemp) out rc
  out=$(PATH="$D/fx/bin:$PATH" FX_CALLS=$CALLS FX_BR="$4" FX_TITLE="$5" FX_ANC="$6" FX_GH_FAIL="$7" bash -c 'p=16447; LOG=/dev/null; '"source $blk"'; echo "REACHED-MERGE-CALL how=$how"' 2>&1); rc=$?
  local ngh=$(grep -c '^gh ' $CALLS); local how=$(printf '%s\n' "$out" | sed -n 's/^REACHED-MERGE-CALL how=//p')
  if [ "$rc" = "$2" ] && [ "$how" = "$3" ] && [ "$ngh" = 1 ]; then pass=$((pass+1)); echo "PASS $1 rc=$rc how=${how:-none} gh-calls=$ngh"; else fail=$((fail+1)); echo "FAIL $1 rc=$rc (want $2) how=${how:-none} (want ${3:-none}) gh-calls=$ngh :: $out"; fi; rm -f $CALLS; }
T='merge: main 6008256d8e0c into integration/ExampleOrg-agents'
run sync-wrong-title        15 ''        PR/l1-sync-main-into-int 'Sync main into int' 0 ''
run sync-right-title        0  --merge   PR/l1-sync-main-into-int "$T" 0 ''
run sync-sha-not-in-history 15 ''        PR/l1-sync-main-into-int "$T" 1 ''
run feature-branch          0  --squash  PR/l5-chat-idle-lock-cover 'test(chat): idle-lock cover' 1 ''
run feature-empty-title     0  --squash  PR/l2-x '' 1 ''
run feature-with-sync-title 0  --merge   PR/l2-x "$T" 0 ''
run gh-unreadable           15 ''        '' '' 0 1
echo "FIXTURE pass=$pass fail=$fail"; rm -f $blk; [ $fail = 0 ]
