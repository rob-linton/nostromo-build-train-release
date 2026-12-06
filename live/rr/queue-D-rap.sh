#!/bin/bash
# L6 29 Nov for XO (RED-AT-PARENT, L3 coverage de38ee28): named test targets only. Usage queue-D-rap.sh <pr> <red|green> <sha>.
# red = refs/l6-probe/rap-<pr> (parent tree + head test side); green = PR head. Raw ~/review_lane/raw/rap/<pr>-<arm>-<step>.out
(
set -u; cd /var/tmp/example-lane/rr
RAPPR=${1:?pr}; ARM=${2:?red|green}; H=${3:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slotd-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"; L6_NEED=60; L6_CAP=200
FL='export PATH=$HOME/flutter/bin:$PATH'
TE="l6d=\$(mktemp -d /tmp/l6rap.XXXXXX) && export TMPDIR=\$l6d PGHOSTADDR=\${SAMPLECI_TEST_PG_HOST:-127.0.0.2} && $TL"
CT="cargo test --locked --no-fail-fast"
st(){ local t=$1; shift; echo "T:$t|bash -o pipefail -c '$FL; mkdir -p \$HOME/review_lane/raw/rap; R=\$HOME/review_lane/raw/rap/$RAPPR-$ARM-$t.out; ( $* ) > \$R 2>&1; r=\$?; echo $t-RC=\$r; grep -E \"^test .* (ok|FAILED)\$|^test result|panicked at|^error(\\[|:)|could not compile|SELF-SKIP|OPT-IN|\\[E\\]\$|All tests passed|Some tests failed|Error: \" \$R | cut -c1-240 | head -n 80; exit \$r'"; }
case $RAPPR in
14801) A=("$(st s3 "$TE $CT -p sample_storage-api --test pr_2026_11_28_s3_label_mfa_key_fail_closed_tests")" "$(st pol "$TE $CT -p sample_project-policy --lib g3_a_key_caller_fails_a_label_that_requires_mfa")");;
14811) A=("$(st redis "$TE $CT -p sample_project-redis --test single_node_requirepass_url")");;
14798) A=("$(st api "$TE $CT $A4 --test pr_2026_11_28_personal_library_admin_override_tests")");;
14822) A=("$(st api "$TE $CT $A4 --test pr_2026_11_29_personal_library_search_default_tests")");;
14779) A=("$(st mcp "$TE $CT -p sampleci-mcp --features mcp-server --test option_f_lineage")");;
14790) A=("$(st api "$TE $CT $A4 --lib packages_pull_reads_the_status_line_sampleci_ctl_writes")" "$(st console "$CT --manifest-path ../tools/sampleci-console/Cargo.toml status_shows_the_last_packages_pull")");;
14823) A=("$(st chat "cd ../chat && flutter pub get --enforce-lockfile && flutter test --reporter expanded test/llm/governed_round_shape_test.dart test/vector/collection_context_test.dart")");;
14808) A=("$(st chat "cd ../chat && flutter pub get --enforce-lockfile && flutter test --reporter expanded test/chat/named_file_resolve_test.dart")");;
14810) A=("$(st fe "cd ../frontend && flutter pub get --enforce-lockfile && flutter test --reporter expanded test/features/admin/inference/inference_models_test.dart")");;
14801p) A=("$(st pol "$TE $CT -p sample_project-policy --lib g3_")");;
*) echo "NO-SUCH-PR RAPPR=$RAPPR"; exit 2;;
esac
q rap-$RAPPR-$ARM-${H:0:8}-d $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|NO-SUCH'
)
