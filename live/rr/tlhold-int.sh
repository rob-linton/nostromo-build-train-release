# tlhold-int.sh (L6 2 Dec, L9 request under the XO trio-hold rule 10:2xZ): sourced by autocover.sh. tlhold_filter <PR> <gate list>
# prints the gate list to launch. While $RR/TL-HOLD-INT exists, an integration/ExampleOrg-agents PR loses scripts/check-tests-lane.sh
# (logs "TL-HOLD-INT: tests-lane deferred"). Main PRs keep it. A base that cannot be read while the flag exists is deferred too
# (logged; the arm's NOT-RUN line keeps it visible). TLHOLD_BASE=<branch> overrides the gh lookup (fixture).
tlhold_filter() {
  local p=$1 k=$2 b
  if [ ! -e "${TLHOLD_FLAG:-$RR/TL-HOLD-INT}" ] || [[ " $k " != *" scripts/check-tests-lane.sh "* ]]; then echo "$k"; return; fi
  b=${TLHOLD_BASE-$(gh pr view "$p" -R ExampleOrg/sample_project --json baseRefName -q .baseRefName 2>/dev/null)}
  case "$b" in
    main) echo "$k"; return;;
    integration/ExampleOrg-agents) echo "${now:-} TL-HOLD-INT: tests-lane deferred #$p (base $b)" >> "${LOG:-/dev/stderr}";;
    *) echo "${now:-} TL-HOLD-INT: tests-lane deferred #$p (base '${b}' unread or other)" >> "${LOG:-/dev/stderr}";;
  esac
  k=" $k "; k=${k// scripts\/check-tests-lane.sh / }; k=${k# }; echo "${k% }"
}
