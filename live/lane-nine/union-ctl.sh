#!/bin/bash
# union-ctl.sh (L9, XO/Captain 2 Dec 06:24): the per-BRANCH, per-STEP control ledger for the union merge gate.
#   record <main|integration> <tag>   read a bare-tip control row's steps into the ledger (union/controls.tsv)
#   state  <main|integration> <step>  print GREEN | RED | OUT | NONE for that step on that branch
#   need   <main|integration>         print the control env for every step this branch's bare tip needs that is not GREEN
# A step green on a branch's bare tip gates that branch from then on; controls are per branch, not per tip sha. A step that
# was GREEN and then goes RED on a later bare tip is marked OUT (comes back out until explained), never silently re-greened.
set -u; U=${UNION_DIR:-/var/tmp/lane-nine/union}; L=$U/controls.tsv; touch "$L"
POLL=${UNION_POLL:-/var/tmp/example-lane/rr/poll-detached.sh}; G=${UNION_G:-/home/reviewer/src/sample_project}
cmd=${1:?record|state|need}; br=${2:?branch}; case "$br" in main|integration) ;; *) echo "bad branch $br"; exit 2;; esac
get() { awk -F'\t' -v B="$1" -v S="$2" '$1 == B && $2 == S {s=$3} END {print (s == "" ? "NONE" : s)}' "$L"; }
case "$cmd" in
record)
  tag=${3:?tag}; o=$(bash "$POLL" "$tag" 8000 2>/dev/null </dev/null)
  echo "$o" | grep -q '^DETACHED-END' || { echo "NOT-ENDED $tag"; exit 3; }
  echo "$o" | grep -E '^== rc=[0-9]+ T:union-' | while read -r _ rc st; do rc=${rc#rc=}; old=$(get "$br" "$st")
    if [ "$rc" = 0 ]; then new=GREEN; [ "$old" = OUT ] && new=OUT; else new=RED; [ "$old" = GREEN ] && new=OUT; fi
    printf '%s\t%s\t%s\t%s\t%s\n' "$br" "$st" "$new" "$tag" "$(date -u +%FT%TZ)" >> "$L"; echo "$br $st $old -> $new ($tag rc=$rc)"; done;;
state) get "$br" "${3:?step}";;
need)
  ref=origin/main; [ "$br" = integration ] && ref=origin/integration/ExampleOrg-agents
  git -C "$G" fetch -q origin "${ref#origin/}" 2>/dev/null; t=$(git -C "$G" rev-parse "$ref") || exit 2
  ex=$(python3 - <<'PY'
import ast
for l in open('/var/tmp/example-lane/rr/gated-rows.py'):
    if l.startswith('PER_PR_EXCLUDE ='):
        v = ast.literal_eval(l.split('=', 1)[1].strip()); print(' '.join(sorted(v | {x[:-1] + '-doc]' for x in v if x.endswith(']')})))
PY
)
  gl=; for g in $(python3 /var/tmp/example-lane/rr/gated-rows.py "$G" "$t~1" "$t" --labels --all | sed -n 's/^   //p'); do
    case " $ex " in *" $g "*) continue;; esac; [ "$(get "$br" "T:union-feat-$g")" = GREEN ] || gl="$gl;$g"; done
  ws=0; for s in T:union-cargo-check-workspace T:union-cargo-check-api-apif; do [ "$(get "$br" "$s")" = GREEN ] || ws=1; done
  cr=; { [ $ws = 1 ] || [ -n "${gl#;}" ]; } && cr=__ALL__   # U_WS=0: the already-green workspace/API steps are not re-run
  tl=; for d in $(git -C "$G" ls-tree --name-only "$t" tools/ keyservice portal-auth SampleCompany/); do
    git -C "$G" cat-file -e "$t:$d/Cargo.toml" 2>/dev/null || continue; [ "$(get "$br" "T:union-check-${d##*/}")" = GREEN ] || tl="$tl $d"; done
  ch=0; [ "$(get "$br" T:union-chat)" = GREEN ] || ch=1; fe=0; [ "$(get "$br" T:union-frontend)" = GREEN ] || fe=1
  echo "TIP=$t U_WS=$ws U_CRATES=$cr U_GATED=${gl#;} U_TOOLS=${tl# } U_CHAT=$ch U_FE=$fe";;
esac
