#!/bin/bash
# test-wide-edges.sh <auto-one.sh> [product clone]: which wide-test steps the launcher plans, on real merged changes. Launches nothing: it
# loads only the launcher's step planner (everything before why_round) with stub helpers in a scratch rr/. Exit 0 = all pass.
set -u; F=$(readlink -f "${1:?auto-one.sh}"); GG=${2:-/home/reviewer/src/sample_project6}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
mkdir -p "$T/rr"; printf '%s\n' 'import os; print(os.environ.get("STUB_NAMED", ""))' > "$T/rr/named-cover.py"; echo 'exit 0' > "$T/rr/fold-translate.sh"; echo pass > "$T/rr/readers-place.py"
sed -n '/^FEU=/,/^# why_round /p' "$F" > "$T/plan.sh"; grep -q '^steps() {' "$T/plan.sh" || { echo "FAIL the launcher has no steps() where expected"; exit 1; }
plan() { ( set +u; G=$GG RR=$T/rr RS=$T/rs SIGNER=/dev/null AUTOONE_READERS=0; . "$T/plan.sh"; steps 1 "$1" "${2:-$1^1}" 2>/dev/null ); }
st() { plan "$@" | grep "^T:$S|"; }
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; fi; }
WORDS=7bff3f113c48dbd374f08f2fe7f71c46f1b63e7f   # #89494: word files and chat/lib; broke s28_6a_sign_in_code_words_test
LAKE=6b4c351950c255f8d7ca89ce884ed58cf66f12f0    # #89306: broke the lake-name scanner
LADDER=7f3032a12a036a113242a3038358941633f7a230  # #89094: broke the device-trust scanner
MCP=2d419e492420fd2e5b44b9e1a4ca97b2edf5ae0c     # #89512: sampleci-mcp source or its chat mirror
S=edge-chat-wide-tests; w=$(st $WORDS)
ck "#89494 (word files) plans the test it broke" '[[ "$w" == *" test/s28_6a_sign_in_code_words_test.dart "* ]]'
ck "#89494 plans the German word tests" '[[ "$w" == *test/i18n_de_addresses_sie_test.dart* && "$w" == *test/i18n_de_level_is_stufe_test.dart* ]]'
ck "#89494 plans one step, not one a file" '[ "$(grep -c . <<< "$w")" = 1 ]'
ck "no file is named twice" '[ -z "$(grep -oE "test/[A-Za-z0-9_./-]+_test\.dart" <<< "$w" | sort | uniq -d)" ]'
ck "the step holds one | outside its quotes" '[ "$(sed "s/'"'"'[^'"'"']*'"'"'//g" <<< "$w" | tr -cd "|" | wc -c)" = 1 ]'
ck "its shell text parses" 'bash -n <<< "${w#*|}"'
export STUB_NAMED='T:chat-named-tests|(x flutter test test/s28_6a_sign_in_code_words_test.dart 2>&1 | tail -n 60)'
w2=$(st $WORDS); ck "a file the chat named step holds is not run twice" '[ -n "$w2" ] && [[ "$w2" != *s28_6a_sign_in_code_words* ]]'; unset STUB_NAMED
ck "a label already at the head is not planned again" '[ -z "$(AUTOONE_HAVE=edge-chat-wide-tests st $WORDS)" ]'
ck "not on a draft fill" '[ -z "$(AUTOONE_FILL_DRAFT=1 st $WORDS)" ]'
ck "the switch turns it off" '[ -z "$(AUTOONE_CHATWIDE=0 st $WORDS)" ]'
mk() { local i t c; i=$T/i$RANDOM; GIT_INDEX_FILE=$i git -C "$GG" read-tree "$1"; b=$(echo x | git -C "$GG" hash-object -w --stdin 2>/dev/null); GIT_INDEX_FILE=$i git -C "$GG" update-index --add --cacheinfo 100644,"${3:-$b}","$2"
  t=$(GIT_INDEX_FILE=$i git -C "$GG" write-tree); GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid git -C "$GG" commit-tree "$t" -p "$1" -m t; }
# single-file changes made in a throwaway object store beside the clone, so the clone itself gets nothing
export GIT_OBJECT_DIRECTORY=$T/obj GIT_ALTERNATE_OBJECT_DIRECTORIES=$(git -C "$GG" rev-parse --path-format=absolute --git-common-dir)/objects; mkdir -p "$T/obj"
m=$(st "$(mk $MCP backend/crates/sampleci-mcp/src/zz_new.rs)"); ck "a sampleci-mcp source file plans its two chat tests and no other" '[ "$(grep -oE "test/[A-Za-z0-9_./-]+_test\.dart" <<< "$m" | sort | tr "\n" " ")" = "test/mcp/mcp_error_code_emission_test.dart test/mcp/pr_2026_12_21_manual_page_decode_test.dart " ]'
l=$(st "$(mk $MCP chat/lib/zz_new.dart)"); ck "a chat/lib file plans the lint tests and the seven walkers, not the word tests" '[[ "$l" == *test/lint/no_raw_modal_test.dart* && "$l" == *test/design_docs_lint_test.dart* && "$l" == *test/transport/no_bare_dio_to_sampleci_origin_test.dart* && "$l" == *test/work/pr_2026_12_24_no_hand_over_while_a_card_waits_test.dart* && "$l" != *i18n_de_addresses* ]] && [ "$(grep -oE "test/[A-Za-z0-9_./-]+_test\.dart" <<< "$l" | wc -l)" -ge 18 ]'
d=$(mk $MCP docs/zz.md); ck "a docs change plans neither step" '[ -z "$(st $d)$(S=edge-backend-scanners; st $d)" ]'
S=edge-backend-scanners; k=$(st $LAKE)
ck "#89306 plans the lake-name scanner it broke" '[[ "$k" == *" -p sample_project-db "* && "$k" == *" --test pr_2026_12_09_iceberg_name_collation_tests "* ]]'
ck "#89094 plans the device-trust scanner it broke" '[[ "$(st $LADDER)" == *" --test pr_2026_12_19_device_trust_floor_one_rule_source_tests "* ]]'
ck "only the always lines: no API test" '[ -n "$k" ] && [[ "$k" != *"-p sample_project-api"* ]] && [ "$(grep -oE -- "--test [a-z]" <<< "$k" | wc -l)" = 7 ]'
ck "a crate is named once" '[ -z "$(grep -oE -- "-p [a-z-]+" <<< "$k" | sort | uniq -d)" ] && [ -n "$k" ]'
ck "its shell text parses, one |" 'bash -n <<< "$(sed "s/@TL@/env/" <<< "${k#*|}")" && [ "$(tr -cd "|" <<< "$k" | wc -c)" = 1 ]'
e=$(printf 'sample_project-acl\tshare_cap_guard\talways\nsample_project-db\tx; touch /tmp/pwned\talways\nsample_project-db\tgone_tests\talways\nsample_project-api\tclassification_label_write_invalidation_audit\tif-built\n' | git -C "$GG" hash-object -w --stdin)
q=$(mk $LAKE scripts/check-tests-lane-scanners.tsv $e); q=$(st $q $LAKE^1); ck "a line with shell text, a missing test and an if-built line are left out" '[ "$q" = "T:edge-backend-scanners|( @TL@ cargo test --locked --no-fail-fast -p sample_project-acl --test share_cap_guard -- --test-threads=4 )" ]'
ck "a chat-only change plans no scanner" '[ -z "$(st "$(mk $MCP chat/lib/zz_new.dart)")" ]'
ck "not on a draft fill, not twice, and off by its switch" '[ -z "$(AUTOONE_FILL_DRAFT=1 st $LAKE)$(AUTOONE_HAVE=edge-backend-scanners st $LAKE)$(AUTOONE_SCANNERS=0 st $LAKE)" ]'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
