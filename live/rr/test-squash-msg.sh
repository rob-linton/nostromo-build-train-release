#!/usr/bin/env bash
# test-squash-msg.sh: squash-msg.py both ways (XO 11 Dec): a trailer in a commit is ABSENT from the composed body; a normal line is KEPT.
set -uo pipefail
S=${SQUASH_MSG:-$(cd "$(dirname "$0")" && pwd)/squash-msg.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fail=0
ok() { echo "ok   $1"; }; bad() { echo "FAIL $1"; fail=1; }
git init -q "$T/r"; G="$T/r/.git"; cd "$T/r"; git config user.email t@t; git config user.name t
git commit -q --allow-empty -m base; B=$(git rev-parse HEAD)
git commit -q --allow-empty -F - <<'M'
feat(x): first change

A normal body line that must stay.
Co-Authored-By: Claude Opus 5.5 <contact-3bbd9e@example.invalid>
M
git commit -q --allow-empty -F - <<'M'
fix(y): second change

Keep me too: co-authored code paths are fine in prose.
🤖 Generated with [Claude Code](https://claude.com/claude-code)
co-authored-by: Someone <s@example.com>
M
H=$(git rev-parse HEAD)
python3 -I "$S" --git-dir "$G" --base "$B" --head "$H" --pr 123 --title 'feat: a title' --subject-out "$T/s" --body-out "$T/b" > "$T/o" 2>&1; rc=$?
[ $rc -eq 0 ] && ok "composes rc=0" || bad "composes rc=$rc $(cat "$T/o")"
grep -qi 'co-authored-by:' "$T/b" && bad "a Co-Authored-By trailer survived" || ok "Co-Authored-By trailers absent (both cases)"
grep -qi 'generated with' "$T/b" && bad "a Generated-with line survived" || ok "Generated-with line absent"
grep -qF 'A normal body line that must stay.' "$T/b" && ok "normal line kept" || bad "normal line lost"
grep -qF 'Keep me too: co-authored code paths are fine in prose.' "$T/b" && ok "prose mentioning co-authored kept" || bad "prose line lost"
grep -qF '* feat(x): first change' "$T/b" && grep -qF '* fix(y): second change' "$T/b" && ok "both subjects kept, oldest first" || bad "subjects missing"
[ "$(cat "$T/s")" = 'feat: a title (#123)' ] && ok "subject = title (#N)" || bad "subject: $(cat "$T/s")"
grep -q 'stripped=3' "$T/o" && ok "3 trailer lines counted" || bad "count: $(cat "$T/o")"
# RED arm: a stripper that does nothing must be caught by the fail-closed check (rc 1, no files trusted)
sed 's/^    out = \[l for l in msg.splitlines() if not TRAILER.match(l)\]/    out = msg.splitlines()/' "$S" > "$T/mut.py"
grep -q '^    out = msg.splitlines()' "$T/mut.py" || bad "mutant not built"
python3 -I "$T/mut.py" --git-dir "$G" --base "$B" --head "$H" --pr 1 --title t --subject-out "$T/s2" --body-out "$T/b2" > /dev/null 2>&1; rc=$?
[ $rc -eq 1 ] && ok "RED arm: no-op stripper refused rc=1 (fail closed)" || bad "RED arm: no-op stripper rc=$rc"
# empty range refuses
python3 -I "$S" --git-dir "$G" --base "$H" --head "$H" --pr 1 --title t --subject-out "$T/s3" --body-out "$T/b3" > /dev/null 2>&1; rc=$?
[ $rc -eq 1 ] && ok "empty range refused rc=1" || bad "empty range rc=$rc"
[ $fail -eq 0 ] && echo "TEST-SQUASH-MSG PASS" || echo "TEST-SQUASH-MSG FAIL"; exit $fail
