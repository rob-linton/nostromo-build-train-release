# rowsrun-gateev.sh: sourced by queue-X-l1-rows-run.sh (L9 10 Dec; observer ruling via XO, wrong-verdict class).
# A rows-run step "T:<label>|<cmd>" whose <cmd> is a BARE gate run, exactly one of
#     bash ../scripts/<x>.sh      python3 ../scripts/<x>.py
#     env -C .. bash scripts/<x>.sh      env -C .. python3 scripts/<x>.py
# (no arguments, no prefix) and whose <label> is that gate's own row label (<x> for a .sh, <x>.py for a .py: the signer's
# gate_row_label) is rewritten into the SAME step shape queue-X-gaterow builds: output to a file, the rc kept, the output
# printed, then l6-gateev.snip's GATEEV-BAD / GATEEV-STRICT / GATEEV-VERDICT lines, rc returned. The signer's existing
# strict reader (collect @@G/@@GS/@@GF/@@GI, gate_evidence, arm_notrun_covered) then grades it exactly as a gate row.
# Every other step is returned unchanged (no GATEEV, so the signer credits it no more than today). Nothing is widened.
# L6_GATEEV_SNIP overrides the snippet path (tests only).
l9_rowsrun_gateev() {   # $1 = one step "T:<label>|<cmd>"; prints the step to launch
  local s=$1 lb c g re snip
  lb=${s%%|*}; c=${s#*|}
  re='^(bash \.\./(scripts/[A-Za-z0-9_.-]+\.sh)|python3 \.\./(scripts/[A-Za-z0-9_.-]+\.py)|env -C \.\. bash (scripts/[A-Za-z0-9_.-]+\.sh)|env -C \.\. python3 (scripts/[A-Za-z0-9_.-]+\.py))$'
  if [[ "$s" != T:*'|'* ]] || ! [[ "$c" =~ $re ]]; then printf '%s' "$s"; return 0; fi
  g=${BASH_REMATCH[2]}${BASH_REMATCH[3]}${BASH_REMATCH[4]}${BASH_REMATCH[5]}
  case "$g" in *.sh) [ "$lb" = "T:$(basename "$g" .sh)" ] ;; *) [ "$lb" = "T:$(basename "$g")" ] ;; esac || { printf '%s' "$s"; return 0; }
  snip=${L6_GATEEV_SNIP:-/var/tmp/example-lane/rr/l6-gateev.snip}
  [ -r "$snip" ] || { printf '%s' "$s"; return 0; }
  printf '%s' "$lb|( o=\$(mktemp); $c > \$o 2>&1; r=\$?; cat \$o; G=$g; $(cat "$snip"); rm -f \$o; exit \$r )"
}
