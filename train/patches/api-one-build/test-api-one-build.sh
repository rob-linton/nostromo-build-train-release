#!/bin/bash
# Fixture (A270): bash test-api-one-build.sh   A scratch git repo stands for the product. The step texts are the launcher's own forms.
D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
chk() { if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; echo "  got  $2"; echo "  want $3"; fi; }
git init -q "$T/g"; cd "$T/g" || exit 2; mkdir -p backend/crates/{sample_storage-api,sample_project-api}/tests .github/workflows; A=backend/crates/sample_project-api
touch backend/crates/sample_storage-api/tests/{s3_one_tests,both_tests,prog_tests}.rs $A/tests/{api_one_tests,both_tests}.rs
printf '[package]\nname = "sample_project-api"\n[features]\ndefault = ["s3", "azure"]\ntest-hooks = []\n[[test]]\nname = "prog_tests"\n' > $A/Cargo.toml
c() { git add -A; git -c user.name=t -c user.email=t@t commit -qm t; git rev-parse HEAD; }; H=$(c); sed -i 's/^default.*//' $A/Cargo.toml; H2=$(c)
export L6_FOLD_GIT=$T/g L6_AOB_OFF=$T/aoff; . "$D/api-one-build.sh"
N() { echo "T:${2:-sample_project-api-named}|( D=\$HOME/review_lane/raw/named; mkdir -p \$D; R=\$(mktemp -p \$D x-XXXXXX.out) || exit 2; ( ../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked -p sample_project-api$1 --test api_01 -E 'binary(=api_01)' --no-fail-fast ) > \$R 2>&1; (exit \$l6r) )"; }
R() { echo "T:reader-x|( @TL@ cargo test --locked --no-fail-fast -p sample_project-api$1 --test api_one_tests -- --test-threads=1 )"; }
row() { local h=$1 s; shift; l6_aob_scan "$h" "$@"; for s in "$@"; do l6_api_one_build "$s"; echo "$L6_AOB_STEP"; done 2>/dev/null; }
F=' --features '; t=test-license-injection
h=test-harness; k=test-hooks
chk "a plain step beside one with the licence feature gets it" "$(row $H "$(N "$F$t")" "$(N '' e)")" "$(N "$F$t"; N "$F$t" e)"
chk "the cargo form too" "$(row $H "$(N "$F$t")" "$(R '')")" "$(N "$F$t"; R "$F$t")"
chk "two harmless ones: both steps end with both" "$(row $H "$(N "$F$t")" "$(R "$F$h")")" "$(N "$F$t,$h"; R "$F$h,$t")"
chk "default features written out count as none" "$(row $H "$(N "$F$t")" "$(R "${F}s3,azure")")" "$(N "$F$t"; R "${F}s3,azure,$t")"
chk "one set only, or a lone step: unchanged" "$(row $H "$(N "$F$t")" "$(R "$F$t")" 'T:rustfmt|cargo fmt')" "$(N "$F$t"; R "$F$t"; echo 'T:rustfmt|cargo fmt')"
for q in test-hooks dev-mock-storage provenance-topology monoio-storage cluster-mode brand-new-feature; do
  chk "$q is never added, and its step gets nothing from the others" "$(row $H "$(N "$F$q")" "$(R '')" "$(N "$F$t" e)")" "$(N "$F$q"; R "$F$t"; N "$F$t" e)"; done
chk "steps that ask for the same hooks share with each other" "$(row $H "$(N "$F$k")" "$(R "$F$t,$k")" "$(N '' e)")" "$(N "$F$k,$t"; R "$F$t,$k"; N '' e)"
for x in "T:a|cargo clippy --locked -p sample_project-api --all-targets --test x" 'T:a|( @TL@ cargo test -p sample_project-api $APIF --test x )' 'T:a|( @TL@ cargo test -p sample_project-api -p sampleci-mcp --test x )' 'T:a|( @TL@ cargo test -p sample_project-api --test x --all-features )' 'T:a|( @TL@ cargo test -p sample_project-api --lib )' 'T:a|( @TL@ cargo test -p sample_project-api-verify --test x )'; do
  chk "not touched: ${x#*|}" "$(row $H "$x" "$(N "$F$t")" | head -1)" "$x"; done
chk "default features unreadable: unchanged" "$(row $H2 "$(N "$F$t")" "$(R '')")" "$(N "$F$t"; R '')"
chk "unknown commit: unchanged" "$(row 0000000000000000000000000000000000000000 "$(N "$F$t")" "$(R '')")" "$(N "$F$t"; R '')"
touch "$T/aoff"; chk "API-ONE-BUILD-OFF: unchanged" "$(row $H "$(N "$F$t")" "$(R '')")" "$(N "$F$t"; R '')"; rm "$T/aoff"
q=$D/queue-X-l1-rows-run.sh
chk "the launcher: scan once, then each step before the fold translator, no storage share" "$(grep -oE '^l6aob=0|l6_api_one_build "\$s"|^  l6_fold_tx |l6_sample_storage_share' "$q" | tr '\n' '/')" 'l6aob=0/l6_api_one_build "$s"/  l6_fold_tx /'
chk "the launcher keeps the message" "$(tail -3 "$q" | grep -c "|^API-ONE-BUILD '")" 1
echo "$ok ok, $bad failed"; [ $bad = 0 ]
