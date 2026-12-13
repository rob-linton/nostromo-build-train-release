#!/bin/bash
# Proves the whole-lint step is in BOTH row specs (crsched v2 and the crall pre-cut template) and that the generated steps cover
# the order's line, ci-nightly's line, every gated-rows.tsv label and every tools/* lockfile, at <sha40> (default: main's tip).
# Launches nothing: sched-lint.sh runs with L6_LINT_DRY=1.
set -u; W=${L6_LINT_W:-/var/tmp/example-lane/rr/lintcut}; C=/home/reviewer/src/sample_project6; pass=0; fail=0
ok() { if eval "$2"; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1"; fi; }
S=${1:-$(git -C $C ls-remote origin refs/heads/main | cut -f1)}
ok "crsched v2 runs sched-lint.sh at main's tip"        "grep -qE '^\( bash '$W'/sched-lint.sh \\\$S crlint ' $W/sched-wholesuite-v2.sh"
ok "crsched v2 runs sched-lint.sh at int's tip"         "grep -qE 'sched-lint.sh \\\$IT crlinti ' $W/sched-wholesuite-v2.sh"
ok "crsched v2 int lint sits above the main skip"       "[ \$(grep -n 'crlinti' $W/sched-wholesuite-v2.sh | head -n1 | cut -d: -f1) -lt \$(grep -n 'SCHED-SKIP main' $W/sched-wholesuite-v2.sh | cut -d: -f1) ]"
ok "crsched v2 main skip waits for children"            "grep -q 'already graded green\"; wait; exit 0' $W/sched-wholesuite-v2.sh"
ok "crall template runs sched-lint.sh at the cut sha"   "grep -qE '^\( bash '$W'/sched-lint.sh \\\$S crlintc ' $W/precut-rows-template.sh"
ok "crall template keeps crall --all"                   "grep -q 'queue-X-gaterow.sh \$S crall scripts/check-tests-lane.sh+--all' $W/precut-rows-template.sh"
ok "both specs parse"                                   "bash -n $W/sched-wholesuite-v2.sh && bash -n $W/precut-rows-template.sh && bash -n $W/sched-lint.sh"
o=$(L6_LINT_DRY=1 bash $W/sched-lint.sh $S crtest 2>&1)
ok "sched-lint dry run lists both rows"                 "grep -qE '^LINT-ROWS ${S:0:8} crtest backend=[0-9]+ crtestt tools=[0-9]+' <<<\"\$o\" && grep -q LINT-DRY <<<\"\$o\""
B=$W/steps/s-lint-backend-${S:0:8}.txt; T=$W/steps/s-lint-tools-${S:0:8}.txt
ok "order's line present (workspace, all-targets, -D warnings)" "grep -qE '^T:clippy-workspace\|\( cargo clippy --locked --workspace --all-targets .*-- -D warnings' $B"
ok "ci-nightly line present (--all --features s3,azure)"        "grep -qE '^T:clippy-workspace-s3-azure\|\( cargo clippy --locked --all --features \"s3,azure\" --all-targets .*-- -D warnings' $B"
ng=$(git -C $C show $S:scripts/buildtrain/rr/gated-rows.tsv | grep -vcE '^#|^\s*$'); nb=$(grep -c '^T:clippy-gated-' $B)
ok "one clippy per gated-rows.tsv label ($ng labels, $nb steps)" "[ $ng -gt 0 ] && [ $ng = $nb ]"
nt=$(git -C $C ls-tree -r --name-only $S tools/ | grep -E '^tools/[^/]+/Cargo\.(lock|toml)$' | sed -E 's#/Cargo\.(lock|toml)$##' | sort | uniq -d | wc -l); ns=$(grep -c '^T:clippy-tools-' $T)
ok "one clippy per tools/* crate with Cargo.toml+Cargo.lock ($nt crates, $ns steps)"  "[ $nt -gt 0 ] && [ $nt = $ns ]"
ok "every step keeps --keep-going and -D warnings"               "! grep -vE -- '--keep-going -- -D warnings' $B $T | grep -q ."
ok "every tools step names an existing Cargo.toml" "! grep -oE \"\\.\\./tools/[^ ]+/Cargo.toml\" $T | sed \"s#^\\.\\./##\" | while read m; do git -C $C cat-file -e $S:\$m 2>/dev/null || echo MISSING; done | grep -q MISSING"
ok "no \$APIF left unexpanded"                                    "! grep -qF '\$APIF' $B"
echo "PASS=$pass FAIL=$fail sha=${S:0:8}"; [ $fail = 0 ]
