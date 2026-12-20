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
git commit -q --allow-empty -F - <<'M'
test(z): ported tests

Body.

Co-authored-by: Guest Contributor <contact-a7d3a6@example.invalid>
Co-authored-by: GitHub Copilot <contact-300c8d@example.invalid>
Co-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>
Co-authored-by: nomail
M
git commit -q --allow-empty -F - <<'M'
fix(z): again

co-authored-by:   Guest Contributor   <contact-a7d3a6@example.invalid>
co-authored-by: Someone <s@example.com>
M
H=$(git rev-parse HEAD)
python3 -I "$S" --git-dir "$G" --base "$B" --head "$H" --pr 123 --title 'feat: a title' --subject-out "$T/s" --body-out "$T/b" > "$T/o" 2>&1; rc=$?
[ $rc -eq 0 ] && ok "composes rc=0" || bad "composes rc=$rc $(cat "$T/o")"
grep -qi 'contact-3bbd9e@example.invalid' "$T/b" && bad "the AI Co-Authored-By trailer survived" || ok "AI Co-Authored-By trailer absent"
[ "$(grep -ci '^co-authored-by:' "$T/b")" = 2 ] && ok "two person co-authors kept (deduplicated)" || bad "person co-authors: $(grep -i '^co-authored-by:' "$T/b" | tr '\n' '|')"
[ "$(tail -n 2 "$T/b" | tr '\n' '|')" = 'Co-authored-by: Someone <s@example.com>|Co-authored-by: Guest Contributor <contact-a7d3a6@example.invalid>|' ] && ok "person trailers are the final block, first-seen order, normalised" || bad "trailer block: $(tail -n 3 "$T/b" | tr '\n' '|')"
grep -qi 'copilot' "$T/b" && bad "a bot co-author survived" || ok "bot/AI co-authors by name absent (Copilot, [bot])"
grep -qi 'co-authored-by: nomail' "$T/b" && bad "a malformed co-author line survived" || ok "malformed co-author line dropped"
grep -qi 'generated with' "$T/b" && bad "a Generated-with line survived" || ok "Generated-with line absent"
grep -qF 'A normal body line that must stay.' "$T/b" && ok "normal line kept" || bad "normal line lost"
grep -qF 'Keep me too: co-authored code paths are fine in prose.' "$T/b" && ok "prose mentioning co-authored kept" || bad "prose line lost"
grep -qF '* feat(x): first change' "$T/b" && grep -qF '* fix(y): second change' "$T/b" && ok "both subjects kept, oldest first" || bad "subjects missing"
[ "$(cat "$T/s")" = 'feat: a title (#123)' ] && ok "subject = title (#N)" || bad "subject: $(cat "$T/s")"
grep -q 'kept-coauthors=2' "$T/o" && ok "2 person co-authors counted" || bad "count: $(cat "$T/o")"
# RED arm: a stripper that does nothing must be caught by the fail-closed check (rc 1, no files trusted)
sed 's/^    out = \[l for l in msg.splitlines() if not TRAILER.match(l)\]/    out = msg.splitlines()/' "$S" > "$T/mut.py"
grep -q '^    out = msg.splitlines()' "$T/mut.py" || bad "mutant not built"
python3 -I "$T/mut.py" --git-dir "$G" --base "$B" --head "$H" --pr 1 --title t --subject-out "$T/s2" --body-out "$T/b2" > /dev/null 2>&1; rc=$?
[ $rc -eq 1 ] && ok "RED arm: no-op stripper refused rc=1 (fail closed)" || bad "RED arm: no-op stripper rc=$rc"
# RED arm 2: the OLD behaviour (strip every co-author) must fail the keep check
sed 's/^    hs = humans(messages)$/    hs = []/' "$S" > "$T/mut2.py"; grep -q '^    hs = \[\]$' "$T/mut2.py" || bad "mutant 2 not built"
python3 -I "$T/mut2.py" --git-dir "$G" --base "$B" --head "$H" --pr 1 --title t --subject-out "$T/s4" --body-out "$T/b4" > /dev/null 2>&1
grep -qi 'guest.contributor' "$T/b4" && bad "RED arm 2: person dropped yet found" || ok "RED arm 2: an all-stripping composer loses the person credit (the check above would catch it)"
# RED arm 3: an AI line placed as a person (no AI filter) is refused rc 1
sed 's/^    return not m or bool(AI.search(l))$/    return not m/' "$S" | sed 's/^            if m and not AI.search(l):$/            if m:/' > "$T/mut3.py"
python3 -I "$T/mut3.py" --git-dir "$G" --base "$B" --head "$H" --pr 1 --title t --subject-out "$T/s5" --body-out "$T/b5" > /dev/null 2>&1; rc=$?
grep -qi 'contact-3bbd9e@example.invalid' "$T/b5" 2>/dev/null && ok "RED arm 3: a composer without the AI filter leaks the AI co-author (the AI-absent check above would catch it)" || bad "RED arm 3: mutant did not leak (rc=$rc): the AI check is untested"
# empty range refuses
python3 -I "$S" --git-dir "$G" --base "$H" --head "$H" --pr 1 --title t --subject-out "$T/s3" --body-out "$T/b3" > /dev/null 2>&1; rc=$?
[ $rc -eq 1 ] && ok "empty range refused rc=1" || bad "empty range rc=$rc"
[ $fail -eq 0 ] && echo "TEST-SQUASH-MSG PASS" || echo "TEST-SQUASH-MSG FAIL"; exit $fail
