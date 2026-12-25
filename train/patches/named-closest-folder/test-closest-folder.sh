#!/bin/bash
# test-closest-folder.sh <named-cover.py>: how ties are broken among the 60 chat tests. A throwaway git repo; nothing is run.
set -u; N=$(readlink -f "${1:?named-cover.py}"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0; cd "$T"; git init -q .; git config user.email t@t; git config user.name t
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; fi; }
D=lib/features/agent/trust; mkdir -p chat/$D chat/test/agent/trust chat/test/features/agent chat/test/aaa; echo 'name: sampleci_chat' > chat/pubspec.yaml; for f in a b; do echo "// $f" > chat/$D/$f.dart; done
I() { for f in "${@:2}"; do echo "import 'package:sampleci_chat/features/agent/trust/$f.dart';"; done > "chat/test/$1_test.dart"; }
for i in $(seq -w 1 80); do I aaa/m$i a; done
I agent/trust/z_same_folder a; I agent/z_one_up a; I features/agent/z_features_left_out a; I aaa/z_two_files a b; I aaa/z_far a
git add -A; git commit -qm base; B=$(git rev-parse HEAD); for f in a b; do echo "// x" >> chat/$D/$f.dart; done; echo "// own" > chat/test/aaa/zz_own_test.dart; git add -A; git commit -qm change; H=$(git rev-parse HEAD)
out=$(NAMED_COVER_LOG="$T/log" python3 -I "$N" 1 "$H" "$B" --clone "$T" 2>"$T/err"); tests=$(grep -oE 'test/[a-z/]+/[a-z_0-9]+_test\.dart' <<< "$out" | awk '!s[$0]++')
has() { grep -q "/$1_test.dart$" <<< "$tests"; }; at() { grep -n "/$1_test.dart$" <<< "$tests" | cut -d: -f1; }
ck "the change's own test first, and 60 more" '[ "$(at zz_own)" = 1 ] && [ "$(wc -l <<< "$tests")" = 61 ]'
ck "more changed files still beats a closer folder" '[ "$(at z_two_files)" = 2 ]'
ck "the changed file's own folder comes next" '[ "$(at z_same_folder)" = 3 ]'
ck "then one folder up, with or without \"features\"" 'has z_one_up && has z_features_left_out && [ "$(at z_one_up)" = 4 ] && [ "$(at z_features_left_out)" = 5 ]'
ck "the rest by name" 'has m01 && has m56 && ! has m57 && ! has z_far'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
