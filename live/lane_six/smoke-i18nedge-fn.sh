jtest() {
I18NEDGE_RE='^((chat|frontend)/assets/i18n/[^/]+\.json|scripts/i18n-seed-validate\.py)$'
hv() { [[ " ${AUTOONE_HAVE:-} " == *" $1 "* ]]; }
  # (j) TRANSLATION EDGE (L6 16 Dec, observer 08:55 AEDT, install-first): a change to chat's or the frontend's translation files
  # (<dir>/assets/i18n/*.json) or to scripts/i18n-seed-validate.py owes that dir's per-language checks, the same command the tip
  # check runs (build-train lane-nine/tipcheck/run2.sh: i18n-<dir>-<lang>, every non-en json at the head). An unescaped apostrophe in
  # it.json reached main five times (#86459, #86508, #86509, #86799, #86957), each caught later by hand. About 10 s a language.
  # AUTOONE_I18NEDGE=0 = off.
  if [ "${AUTOONE_I18NEDGE:-1}" != 0 ] && grep -qE "$I18NEDGE_RE" <<< "$fl"; then local d f lg
    for d in chat frontend; do
      grep -qE "^($d/assets/i18n/[^/]+\.json|scripts/i18n-seed-validate\.py)$" <<< "$fl" || continue
      for f in $(git -C "$G" ls-tree --name-only "$H" "$d/assets/i18n/" 2>/dev/null | grep -E '\.json$'); do
        lg=$(basename "$f" .json); [ "$lg" = en ] && continue; hv "i18n-$d-$lg" && continue
        echo "T:i18n-$d-$lg|( cd .. && python3 scripts/i18n-seed-validate.py --en $d/assets/i18n/en.json --target $f --lang $lg )"
      done; done; fi
}
