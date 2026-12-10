reader_gate_features() {
  local c="$1" b f line x out=()
  for b in ${READER_BINS[$c]}; do
    for f in "backend/crates/$c/tests/$b.rs" "backend/crates/$c/tests/$b/main.rs"; do
      [ -f "$f" ] || continue
      while IFS= read -r line; do
        case "$line" in *"not("*) echo "  readers($c): $b gate '$line' has not(...): no feature added" >&2; continue ;; esac
        for x in $(grep -oE 'feature[[:space:]]*=[[:space:]]*"[^"]+"' <<< "$line" | sed -E 's/.*"([^"]+)"/\1/'); do
          if crate_defines "$c" "$x"; then
            case " ${out[*]:-} " in *" $x "*) ;; *) out+=("$x") ;; esac
          else echo "  readers($c): $b is gated on feature '$x', which $c does not define: it stays compiled out" >&2; fi
        done
      done < <(grep -E '^[[:space:]]*#!\[cfg\(' "$f")
    done
  done
  local IFS=,
  echo "${out[*]:-}"
}

# run_readers: the reader binaries of a crate the change does not otherwise touch (integration only: no lib step,
# since no source of the crate changed). A crate already in CRATES runs whole and needs nothing here.
