#!/bin/bash
# locks-step.sh <step file>: one more step after a package build: no tracked lock file was changed by the build and none was made (the kit driver's cargo-lock gate)
f=$1; grep -q '^T:locks-as-committed|' "$f" && exit 0
echo 'T:locks-as-committed|( cd .. || exit 2; n=$(git ls-files -- ":(glob)**/Cargo.lock" ":(glob)**/pubspec.lock" | wc -l); [ "$n" -gt 10 ] || { echo "NO-LOCKS-SEEN $n"; exit 2; }; c=$(git diff --name-only -- ":(glob)**/Cargo.lock" ":(glob)**/pubspec.lock") || exit 2; u=$(git ls-files --others --exclude-standard -- ":(glob)**/Cargo.lock") || exit 2; echo "LOCKS tracked=$n changed=[$(echo $c)] made=[$(echo $u)]"; [ -z "$c$u" ] )' >> "$f"
