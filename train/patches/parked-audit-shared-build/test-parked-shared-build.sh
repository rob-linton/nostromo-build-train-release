#!/bin/bash
# test-parked-shared-build.sh <auto-one.sh>: the parked-library audit step auto-one writes for a head. It reads a real head in the product
# clone (default lane 6's; PSB_GIT overrides) and launches nothing. Default head: #89678's merge on main, whose changed files hold a library query.
set -u; A=$(readlink -f "${1:?auto-one.sh}"); GG=${PSB_GIT:-/home/reviewer/src/sample_project6}; W=$(git -C "$GG" log origin/main --first-parent --format=%H --grep='#89678)' -1)
[ ${#W} = 40 ] || { echo "COULD NOT LOOK: no head"; exit 2; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/rr"; echo "exec bash /var/tmp/example-lane/rr/fold-translate.sh \"\$@\"" > "$T/rr/fold-translate.sh"; echo 'print("")' > "$T/rr/named-cover.py"; sed -n '/^FEU=/,/^# why_round /p' "$A" > "$T/plan.sh"
s=$( set +u; G=$GG RR=$T/rr RS=$T/rs SIGNER=/dev/null AUTOONE_READERS=0; . "$T/plan.sh"; steps 1 "$W" "$W^1" 2>/dev/null | grep '^T:edge-parked-library-query-audit|' )
ok=0; bad=0; ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; fi; }
ck "the step is written, once" '[ "$(grep -c . <<< "$s")" = 1 ]'
ck "it runs the audit in the binary the fold map names" 'grep -q -- "--test api_05 -E .binary(=api_05) & test(/^pr_1703_followup_parked_library_query_audit::/)" <<< "$s"'
ck "it asks for no features, so the row's own sample_project-api build serves it" '[ -n "$s" ] && ! grep -q -- "--features" <<< "$s"'
ck "its exit code is still the test's" 'grep -qF "(exit \$l6r)" <<< "$s"'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
