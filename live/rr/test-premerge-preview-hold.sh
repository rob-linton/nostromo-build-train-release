#!/usr/bin/env bash
# test-premerge-preview-hold.sh: premerge-preview-hold.sh on a fixture repo whose stub gate reads what the real one reads
# (the trial commit's subject and tree). Arms: not triggered, GREEN, RED by subject, RED by tree, conflict, could-not-look x2,
# and the source repo gains no ref or object.
set -uo pipefail
P=${PREMERGE_PH:-$(cd "$(dirname "$0")" && pwd)/premerge-preview-hold.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fail=0
ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
git init -q "$T/r"; cd "$T/r"; git config user.email t@t; git config user.name t
mkdir -p scripts docs/m/src docs/m/preview
cat > scripts/check-preview-manual-hold.sh <<'G'
#!/usr/bin/env bash
git rev-parse -q --verify origin/main >/dev/null || { echo "NO DATA: no origin/main"; exit 2; }
s=$(git log -1 --format=%s); n=$(printf '%s' "$s" | grep -oE '\(#[0-9]+\)$' | tr -dc 0-9)
if [ -n "$n" ] && ! grep -qx "exempt	$n	x" docs/preview-hold.tsv; then echo "FAIL: row #$n edited it"; echo "PREVIEW-MANUAL-HOLD FAIL"; exit 1; fi
if grep -q BROKEN docs/m/src/p.md; then echo "FAIL: served page carries integration words"; echo "PREVIEW-MANUAL-HOLD FAIL"; exit 1; fi
echo "PREVIEW-MANUAL-HOLD PASS"
G
printf 'docs/m/src/p.md\tedited\t1:G-S1\t-\n' > docs/preview-hold.tsv; echo base > docs/m/src/p.md; echo code > code.txt
git add -A; git commit -qm base; B=$(git rev-parse HEAD); git update-ref refs/remotes/origin/main "$B"
br() { git checkout -q --detach "$B"; "$@"; git add -A; git commit -qm "$1" >/dev/null; git rev-parse HEAD; }
CODE=$(br sh -c 'echo more >> code.txt'); GREEN=$(br sh -c 'printf "exempt\t42\tx\n" >> docs/preview-hold.tsv; echo new > docs/m/src/p.md')
NOSELF=$(br sh -c 'echo new > docs/m/src/p.md'); BROKE=$(br sh -c 'printf "exempt\t42\tx\n" >> docs/preview-hold.tsv; echo BROKEN > docs/m/src/p.md')
CONF=$(br sh -c 'echo other > docs/m/src/p.md'); git checkout -q --detach "$B"
NOGATE=$(br sh -c 'git rm -q scripts/check-preview-manual-hold.sh; echo n > docs/m/src/p.md')
before=$(git for-each-ref | md5sum; git count-objects -v | grep -E '^(count|in-pack)' | md5sum)
run() { bash "$P" --git-dir "$T/r/.git" --base "${BASE:-$B}" --head "$1" --pr "$2" --subject "x (#$2)" --main "$B" > "$T/out" 2>&1; echo $?; }
r=$(run "$CODE" 42); [ "$r" = 0 ] && grep -q 'not triggered' "$T/out" && ok "code-only: not triggered rc 0" || bad "code-only rc=$r"
r=$(run "$GREEN" 42); [ "$r" = 0 ] && grep -q 'PREMERGE-PH PASS #42' "$T/out" && ok "GREEN: self-exempt page change passes rc 0" || bad "GREEN rc=$r"
r=$(run "$NOSELF" 42); [ "$r" = 12 ] && grep -q 'row #42' "$T/out" && ok "RED by subject: (#42) not exempt refused rc 12" || bad "RED subject rc=$r"
r=$(run "$GREEN" 43); [ "$r" = 12 ] && ok "RED by subject: the same tree squashed as (#43) refused rc 12 (the subject reaches the gate)" || bad "RED subject-43 rc=$r"
r=$(run "$BROKE" 42); [ "$r" = 12 ] && grep -q 'integration words' "$T/out" && ok "RED by tree: broken served page refused rc 12" || bad "RED tree rc=$r"
r=$(BASE=$CONF run "$GREEN" 42); [ "$r" = 12 ] && grep -q 'conflicts' "$T/out" && ok "trial merge conflict refused rc 12" || bad "conflict rc=$r"
r=$(run deadbeef 42); [ "$r" = 13 ] && ok "unresolvable head: could not look rc 13" || bad "bad head rc=$r"
r=$(run "$NOGATE" 42); [ "$r" = 13 ] && grep -q 'no gate' "$T/out" && ok "no gate in trial tree: could not look rc 13" || bad "no gate rc=$r"
after=$(git for-each-ref | md5sum; git count-objects -v | grep -E '^(count|in-pack)' | md5sum)
[ "$before" = "$after" ] && ok "source repo: no new ref or object" || bad "source repo changed"
[ "$fail" = 0 ] && echo "TEST-PREMERGE-PREVIEW-HOLD PASS" || { echo "TEST-PREMERGE-PREVIEW-HOLD FAIL"; exit 1; }
