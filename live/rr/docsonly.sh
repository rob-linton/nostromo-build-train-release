# docsonly.sh (L6 9 Dec; Captain order via XO; observer review 14:44 AEDT). SOURCED. A thin caller of the ONE shared
# definition, rr/docs_no_rows.py (the signer's DOCS_RE docs/ and Documentation/ alternatives; nearest or real base; never a
# commit already on main or an integration branch; never a cut row tag). l6_docsonly <sha40> [pr] [tags] returns 0 only on
# its DOCS-ONLY verdict; every other answer, an error or a timeout, returns 1 and the row launches as before.
l6_docsonly() { local o; o=$(timeout 300 python3 -I /var/tmp/example-lane/rr/docs_no_rows.py "${1:-}" ${2:+--pr "$2"} --tags "${3:-}" 2>/dev/null) || return 1
  case "$o" in DOCS-ONLY*) L6_DOCSONLY_WHY=$o; return 0;; esac; return 1; }
