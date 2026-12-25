# api-one-build.sh: SOURCED by queue-X-l1-rows-run.sh (optimiser, 25 Dec 2026, for lane 6; the rule on features is the observer's, 17:28 AEDT).
# In plain English: the API test steps of one row often differ only in a harmless build feature (mostly test-license-injection), and cargo then
# compiles sample_project-api again for each. Here such steps get the harmless features of their neighbours too, so one build serves them.
# The same tests run. L6_AOB_SAFE is the whole list that may ever be ADDED to a step. A feature that leaves out code customers run
# (`not(feature = "...")`: test-hooks, dev-mock-storage, provenance-topology, monoio-storage, cluster-mode) is never added: steps
# that ask for one keep it, and share only with steps that ask for exactly the same ones.
#   l6_aob_scan <sha40> <every step of the row>...  -> once per row: L6_AOB_G, which harmless features each group of steps asks for
#   l6_api_one_build <step>                         -> L6_AOB_STEP: the step, or the step with the added features. Never refuses.
# Left byte-identical: a step that names another package or a $ word in its features, --all-features, --no-default-features, no --test, clippy.
# sample_project-api's default features unreadable at the sha = every step as today. rr/API-ONE-BUILD-OFF = off.
L6_AOB_SAFE="test-license-injection e2e-test-aids test-harness"
L6_AOB_RX='^([^|]+\|.*) -p sample_project-api( --features ([A-Za-z0-9_,-]+))?( --test .*)$'
l6_aob_own() {   # $1 = step; rc 0 when this file may change it: L6_AOB_F = its features, L6_AOB_K = those that are neither default nor harmless
  local s=$1 y f x; [[ "$s" =~ $L6_AOB_RX ]] || return 1; f=${BASH_REMATCH[3]}
  y=${s//-p \$D/}; [ "$(grep -oE -- '(^|[[:space:]])(-p|--package)[ =]' <<< "$y" | wc -l)" = 1 ] || return 1
  [ "$(grep -oE -- '--features|-F |--all-features|--no-default-features|cargo clippy|cargo build' <<< "$s" | wc -l)" = "$([ -n "$f" ] && echo 1 || echo 0)" ] || return 1
  L6_AOB_F=$f; L6_AOB_K=$(for x in ${f//,/ }; do case " $L6_AOB_SAFE $L6_AOB_DEF " in *" $x "*) ;; *) echo "$x";; esac; done | sort -u | paste -sd,)
}
l6_aob_scan() {
  local h=$1 g=${L6_FOLD_GIT:-/home/reviewer/src/sample_project6} s x; shift
  L6_AOB_G=" "
  [ ! -e "${L6_AOB_OFF:-/var/tmp/example-lane/rr/API-ONE-BUILD-OFF}" ] || return 0
  L6_AOB_DEF=$(git -C "$g" show "$h:backend/crates/sample_project-api/Cargo.toml" 2>/dev/null | python3 -I -c 'import sys, tomllib; print(" ".join(tomllib.loads(sys.stdin.read())["features"]["default"]))' 2>/dev/null) || L6_AOB_DEF=
  [ -n "$L6_AOB_DEF" ] || return 0
  for s in "$@"; do l6_aob_own "$s" || continue
    for x in $L6_AOB_SAFE; do [[ ",$L6_AOB_F," == *",$x,"* ]] && [[ "$L6_AOB_G" != *" $L6_AOB_K=$x "* ]] && L6_AOB_G="$L6_AOB_G$L6_AOB_K=$x "; done; done
  return 0
}
l6_api_one_build() {
  local x add=""; L6_AOB_STEP=$1; [ "${L6_AOB_G:- }" != " " ] || return 0
  l6_aob_own "$1" || return 0
  for x in $L6_AOB_SAFE; do [[ "$L6_AOB_G" == *" $L6_AOB_K=$x "* && ",$L6_AOB_F," != *",$x,"* ]] && add="$add${add:+,}$x"; done
  [ -n "$add" ] && [[ "$1" =~ $L6_AOB_RX ]] || return 0
  L6_AOB_STEP="${BASH_REMATCH[1]} -p sample_project-api --features $L6_AOB_F${L6_AOB_F:+,}$add${BASH_REMATCH[4]}"
  echo "API-ONE-BUILD ${1%%|*}: + $add (the row's own sample_project-api build)" >&2
}
