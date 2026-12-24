#!/bin/bash
# test-nearest-sixty.sh <named-cover.py>: which chat tests are named when over 60 import the changed files. A throwaway git repo; nothing is run.
set -u; N=$(readlink -f "${1:?named-cover.py}"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0; cd "$T"; git init -q .; git config user.email t@t; git config user.name t
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; fi; }
mkdir -p chat/lib chat/test; echo 'name: sampleci_chat' > chat/pubspec.yaml; for f in a b c; do echo "// $f" > chat/lib/$f.dart; done
for i in $(seq -w 1 80); do echo "import 'package:sampleci_chat/a.dart';" > chat/test/m${i}_test.dart; done
printf "import 'package:sampleci_chat/%s.dart';\n" a b c > chat/test/z_all_test.dart; printf "import 'package:sampleci_chat/%s.dart';\n" a b > chat/test/z_two_test.dart
printf "import 'package:sampleci_chat/%s.dart';\n" a a a > chat/test/z_same_test.dart; echo "import 'package:sampleci_chat/other.dart';" > chat/test/z_none_test.dart; echo "import 'package:sampleci_chat/a.dart';" > chat/test/z_helper.dart
git add -A; git commit -qm base; B=$(git rev-parse HEAD); for f in a b c; do echo "// x" >> chat/lib/$f.dart; done; echo "// own" > chat/test/zz_own_test.dart; git add -A; git commit -qm change; H=$(git rev-parse HEAD)
out=$(NAMED_COVER_LOG="$T/log" python3 -I "$N" 1 "$H" "$B" --clone "$T" 2>"$T/err"); tests=$(grep -oE '(m[0-9]+|z[a-z_]*)_test\.dart' <<< "$out" | sort -u)
has() { grep -qx "$1_test.dart" <<< "$tests"; }
ck "a chat step is named" '[ -n "$tests" ]'
ck "the change's own test, and 60 more" 'has zz_own && [ "$(wc -l <<< "$tests")" = 61 ]'
ck "a test that imports all three changed files is in" 'has z_all'
ck "a test that imports two of them is in" 'has z_two'
ck "one that imports the same file three times counts once" '! has z_same'
ck "a test that imports none, and a helper, are out" '! has z_none && ! grep -q z_helper <<< "$out"'
ck "the rest by name" 'has m01 && has m58 && ! has m59'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
