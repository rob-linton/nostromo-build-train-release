#!/bin/bash
# bar-check.sh <sha40> <stepfile>...: for each step with "bar=N", recount the tests AT <sha> (XO 19 Dec: bar from the
# #[test] count at THAT head, never copied). Count = anchored ^\s*#[(tokio::)?test lines minus ^\s*#[ignore lines in the
# file the step selects: a "pr_..._tests::" filter or a "--test pr_..._tests" target -> backend/crates/*/tests/<name>.rs;
# a "--lib -- <mod>::" filter -> the <mod>.rs under the crate's src; "--exact" with named tests -> number of names.
# Prints BAR-OK / BAR-DIFF / BAR-UNCHECKED per step; exit 1 on any BAR-DIFF.
S=$1; shift; R=/home/reviewer/src/sample_project6; bad=0
cnt() { git -C $R show "$S:$1" 2>/dev/null | awk '/^[[:space:]]*#\[(tokio::)?test/{t++} /^[[:space:]]*#\[ignore/{i++} END{print t-i+0}'; }
for f in "$@"; do while IFS= read -r line; do
  lab=${line%%|*}; bar=$(grep -oE 'bar=[0-9]+' <<<"$line" | head -n 1 | cut -d= -f2); [ -z "$bar" ] && continue
  if grep -q -- '--exact' <<<"$line"; then n=$(grep -oE '[a-z0-9_]+_tests::[a-z0-9_]+' <<<"$line" | wc -l); want=$n
  else
    want=0; files=$(grep -oE -- '--test pr_[a-z0-9_]+_tests' <<<"$line" | awk '{print $2}'); [ -z "$files" ] && files=$(grep -oE 'pr_[a-z0-9_]+_tests::' <<<"$line" | sed 's/:://' | sort -u)
    if [ -n "$files" ]; then for t in $files; do p=$(git -C $R ls-tree -r --name-only $S backend/crates | grep -E "/tests/$t\.rs$" | head -n 1); [ -z "$p" ] && { want=X; break; }; want=$((want + $(cnt $p))); done
    else m=$(grep -oE -- '--lib -- [a-z0-9_]+::' <<<"$line" | awk '{print $3}' | sed 's/:://'); c=$(grep -oE -- '-p [a-z0-9-]+' <<<"$line" | head -n 1 | awk '{print $2}')
      if [ -n "$m" ] && [ -n "$c" ]; then p=$(git -C $R ls-tree -r --name-only $S backend/crates/$c/src | grep -E "/$m\.rs$" | head -n 1); [ -n "$p" ] && want=$(cnt $p) || want=X; else want=X; fi; fi
  fi
  if [ "$want" = X ] || { [ "$want" = 0 ] && ! grep -q -- '--exact' <<<"$line"; }; then echo "BAR-UNCHECKED $f $lab bar=$bar"; elif [ "$want" = "$bar" ]; then echo "BAR-OK $f $lab bar=$bar"; else echo "BAR-DIFF $f $lab bar=$bar counted=$want"; bad=1; fi
done < "$f"; done; exit $bad
