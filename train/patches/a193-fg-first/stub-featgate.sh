#!/bin/bash
# stub featgate-rows.py: records its call, answers by the mode and FIXTURE_FG
echo "$*" >> "$FIXTURE_CALLS"
case " $* " in
  *" --from-head "*) pl=$(awk '{print}' "${@: -1}"); case "$FIXTURE_FG" in label) echo "FG-LABEL sample_project-api[embedded-frontend]";; *) echo "FG-NONE #$1 ${2:0:8}: the change touches no feature-gated file (from the head)";; esac
     printf '%s\n' "$pl" > "$FIXTURE_CALLS.planned";;
  *" --missing "*) echo "FG-LABEL sample_project-api[embedded-frontend]";;
esac
