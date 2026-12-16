#!/usr/bin/env bash
# symbols.sh <target dir> ...: every full-run build has debug symbols off (the Captain, 16 Dec 2026). Reads the built
# programs' section tables: debug info (.debug_info) in one fails the job; a plain name table (.symtab) is counted only.
bad=0 n=0 names=0
while IFS= read -r -d '' f; do
  s=$(readelf -SW "$f" 2>/dev/null) || continue
  n=$((n + 1))
  grep -qF ' .symtab ' <<< "$s" && names=$((names + 1))
  if grep -qF ' .debug_info ' <<< "$s"; then bad=$((bad + 1)); [ $bad -le 5 ] && echo "::error::built with debug symbols: $f"; fi
done < <(for t in "$@"; do [ -d "$t" ] && find "$t" -path '*/deps/*' -type f -perm -u+x ! -name '*.so' ! -name '*.rlib' ! -path '*/build/*' -print0; done)
echo "SYMBOLS-CHECK programs=$n with_debug_symbols=$bad name_tables_kept=$names"
[ "$bad" -eq 0 ]
