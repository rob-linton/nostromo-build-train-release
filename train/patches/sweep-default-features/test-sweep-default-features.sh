#!/bin/bash
# test-sweep-default-features.sh <auto-one.sh>: the chat reads sweep step auto-one writes for a head. It reads a real head in the product
# clone (default lane 6's; PSB_GIT overrides) and launches nothing. Default head: a merge on main that changes the runner's tools.
set -u; A=$(readlink -f "${1:?auto-one.sh}"); GG=${PSB_GIT:-/home/reviewer/src/sample_project6}; W=${PSB_HEAD:-093fb4d517a8c8aff8e4fb2989600a2c26c8d670}
[ ${#W} = 40 ] || { echo "COULD NOT LOOK: no head"; exit 2; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/rr"; echo "exec bash /var/tmp/example-lane/rr/fold-translate.sh \"\$@\"" > "$T/rr/fold-translate.sh"; echo 'print("")' > "$T/rr/named-cover.py"; sed -n '/^FEU=/,/^# why_round /p' "$A" > "$T/plan.sh"
s=$( set +u; G=$GG RR=$T/rr RS=$T/rs SIGNER=/dev/null AUTOONE_READERS=0; . "$T/plan.sh"; steps 1 "$W" "$W^1" 2>/dev/null | grep '^T:edge-chat-reads-level-sweep|' )
ok=0; bad=0; ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; fi; }
ck "the step is written, once" '[ "$(grep -c . <<< "$s")" = 1 ]'
ck "it runs the whole sweep file in the binary the fold map names" 'grep -q -- "--test api_23 -E .binary(=api_23) & test(/^pr_2026_12_16_chat_reads_level_sweep_tests::/)" <<< "$s"'
ck "it asks for no features, so the row's own sample_project-api build serves it" '[ -n "$s" ] && ! grep -q -- "--features" <<< "$s"'
ck "its exit code is still the test's" 'grep -qF "(exit \$l6r)" <<< "$s"'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
