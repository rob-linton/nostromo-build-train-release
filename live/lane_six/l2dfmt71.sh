set -u; export PATH=$HOME/flutter/bin:$PATH
H=$(git rev-parse HEAD); D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/l2dfmt71b-${H:0:8}.out; : > $R
v=$(dart --version 2>&1 | head -n 1); echo "$v" | tee -a $R
echo "$v" | grep -q 'Dart SDK version: 3\.12\.2 ' || { echo "NO-DART-3.12.2 (CI pin, Flutter 3.44.2): NO DATA" | tee -a $R; exit 7; }
cd ../frontend; n=0
for f in lib/features/classification/screens/classification_engine_screen.dart lib/features/classification/screens/simulation_report_screen.dart test/features/s23_b71_test.dart; do
  [ -f "$f" ] || { echo "MISSING $f" | tee -a $R; exit 8; }
  t=$(mktemp); dart format -o show --summary=none "$f" > "$t" 2>/dev/null || { echo "FORMAT-ERROR $f" | tee -a $R; rm -f "$t"; exit 9; }
  tail -n 1 "$t" | grep -q "^Formatted " && { echo "SUMMARY-LEAK $f: dart format printed its summary into the output; NO DATA" | tee -a $R; rm -f "$t"; exit 10; }
  if cmp -s "$f" "$t"; then echo "CLEAN frontend/$f" | tee -a $R
  else n=$((n+1)); c=$(diff -u "$f" "$t" | grep -cE '^[-+][^-+]'); echo "CHANGED frontend/$f changed_lines=$c" | tee -a $R; diff -u --label a/frontend/$f --label b/frontend/$f "$f" "$t" | tee -a $R; fi
  rm -f "$t"
done
echo "DFMT-SUMMARY sha=${H:0:8} dart=3.12.2 changed_files=$n RAW=$R" | tee -a $R; exit 0
