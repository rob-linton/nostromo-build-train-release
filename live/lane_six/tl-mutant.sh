#!/bin/bash
# tl-mutant.sh <head40> (L6 10 Dec; XO's A87 bar for #86208): a real-crate mutation proof that the tests-lane narrow
# selector never drops a program that covers the changed code.
#
# In plain English: put a panic marker into one plain sample_project-api handler (create_tag_handler), ask the head's own
# selector which integration programs it would run for that change, then run programs it DROPS against the mutant.
# A dropped program that fails with the marker covers the change and was dropped: that is MAJOR. The programs to run
# are chosen by an oracle independent of the selector: every program whose text reaches the tags routes by URL
# (or names the handler), plus a fixed-seed random sample of the other dropped programs. A positive control runs the
# selected programs that reach the routes; at least one must fail with the marker, or the run proves nothing and the
# verdict is INCONCLUSIVE (never PASS).
#
# 1. A throwaway `git clone --shared` at <head40> (never the live worktree); the marker is committed there.
# 2. The selector is the head's scripts/check-tests-lane-select.py (--base <head40> --head <mutant> --lines).
# 3. Each program runs alone: cargo test --locked -p sample_project-api --test <p> -- --test-threads=1, under the
#    caller's test-lane environment (the row wraps this script in the lane wrapper).
# Last line: 'TL-MUTANT VERDICT=<PASS|MAJOR|INCONCLUSIVE> ...'; exit 0 only on PASS. TL_MUTANT_DRY=1 stops after the
# selection (no cargo). TL_MUTANT_SAMPLE sets the sample size (default 12).
# v4: see "v4" below (lane features and env per program).
# v3 (10 Dec, XO): every program's full output is kept in TL_MUTANT_KEEP (default
# ~/review_lane/detached/tl-mutant-<h8>-<stamp>/<set>.<prog>.log, printed as kept=), and a failing program's own line
# carries status=FAILED so a row filter that keeps FAILED lines keeps it beside its detail lines (v2 lost the name).
set -uo pipefail
H=${1:-}; SEED=16208; K=${TL_MUTANT_SAMPLE:-12}
MARK="TL-MUTANT-MARK-${SEED}-create_tag_handler"
say() { echo "TL-MUTANT $*"; }
fin() { say "VERDICT=$1 $2"; exit "${3:-1}"; }
[[ $H =~ ^[0-9a-f]{40}$ ]] || fin INCONCLUSIVE "usage: tl-mutant.sh <head40>" 2
SRC=$(git rev-parse --show-toplevel 2>/dev/null) || fin INCONCLUSIVE "not inside a git checkout" 2
git -C "$SRC" cat-file -e "$H^{commit}" 2>/dev/null || fin INCONCLUSIVE "head $H not in $SRC" 2
T=$(mktemp -d /tmp/tl-mutant.XXXXXX) || fin INCONCLUSIVE "mktemp"
trap 'rm -rf "$T"' EXIT
git clone -q --shared --no-checkout "$SRC" "$T/r" 2>/dev/null || fin INCONCLUSIVE "git clone --shared of $SRC"
cd "$T/r" && git checkout -q --detach "$H" 2>/dev/null || fin INCONCLUSIVE "checkout $H in the clone"
F=backend/crates/sample_project-api/src/routes/tags.rs
python3 - "$F" "$MARK" <<'PY' || fin INCONCLUSIVE "could not place the marker in $F"
import re, sys
p, m = sys.argv[1], sys.argv[2]
L = open(p).read().split('\n')
i = next(k for k, l in enumerate(L) if l.startswith('pub async fn create_tag_handler('))
j = next(k for k in range(i, min(i + 30, len(L))) if re.match(r'^\).*\{\s*$', L[k]))
L.insert(j + 1, '    panic!("%s");' % m)
open(p, 'w').write('\n'.join(L))
PY
grep -q "$MARK" "$F" || fin INCONCLUSIVE "marker not in $F after placing it"
git -c user.name=tl-mutant -c user.email=tl-mutant@invalid commit -qam "tl-mutant: panic marker in create_tag_handler" \
  || fin INCONCLUSIVE "commit the mutant"
say "placed file=$F fn=create_tag_handler marker=$MARK head=${H:0:10} mutant=$(git rev-parse --short=10 HEAD)"
sel=$(python3 scripts/check-tests-lane-select.py --repo . --base "$H" --head HEAD --crate sample_project-api --lines) \
  || fin INCONCLUSIVE "selector exit $?"
line=$(printf '%s\n' "$sel" | awk -F'\t' '$1=="SEL" && $2=="sample_project-api"')
mode=$(cut -f3 <<<"$line"); total=$(cut -f4 <<<"$line"); run=$(cut -f5 <<<"$line")
# v4 (10 Dec, XO 18:1xZ): every program runs with the LANE's own features and env, taken from the head's
# scripts/check-tests-lane.sh (its SURFACE_FEATURES, POLICY_NEVER_FEATURES, env-default exports and the functions
# crate_defines, crate_features, policy_never, reader_gate_features), never hand-copied. v1-v3 ran each program with
# no features, so a program needing test-license-injection failed for that alone (l6cb16208: cbr 13/14, 400 vs 200).
LANEFN="$T/lane-fns.sh"
python3 - scripts/check-tests-lane.sh "$LANEFN" <<'PY' || fin INCONCLUSIVE "could not take the lane's feature functions from scripts/check-tests-lane.sh"
import re, sys
src, out = sys.argv[1], sys.argv[2]
L = open(src).read().split('\n')
keep = []
for want in (r'^SURFACE_FEATURES=\(', r'^POLICY_NEVER_FEATURES=', r'^export KMS_PASSPHRASE=', r'^export DB_REQUIRE_TLS='):
    hit = [l for l in L if re.match(want, l)]
    if not hit: sys.exit('missing line ' + want)
    keep.append(hit[0])
for fn in ('crate_defines', 'crate_features', 'policy_never', 'reader_gate_features'):
    i = next((k for k, l in enumerate(L) if l.startswith(fn + '() {')), None)
    if i is None: sys.exit('missing function ' + fn)
    if L[i].rstrip().endswith('}') and L[i].count('{') == L[i].count('}'):
        keep.append(L[i]); continue
    j = next(k for k in range(i + 1, len(L)) if L[k] == '}')
    keep.extend(L[i:j + 1])
open(out, 'w').write('declare -A READER_BINS=()\n' + '\n'.join(keep) + '\n')
PY
# shellcheck disable=SC1090
. "$LANEFN" || fin INCONCLUSIVE "could not source $LANEFN"
BASEFEATS=$(crate_features sample_project-api)
case ",$BASEFEATS," in *,test-license-injection,*) ;; *) crate_defines sample_project-api test-license-injection \
  && fin INCONCLUSIVE "lane features for sample_project-api lack test-license-injection though the crate defines it ($BASEFEATS)" ;; esac
say "lane-features crate=sample_project-api features=${BASEFEATS:-none} env=KMS_PASSPHRASE,DB_REQUIRE_TLS (from scripts/check-tests-lane.sh)"
progfeats() { # <prog>: the lane's crate features plus the program's own #![cfg(feature)] gate features, as run_readers adds them
  local g x f="$BASEFEATS"
  READER_BINS[sample_project-api]="$1"; g=$(reader_gate_features sample_project-api 2>/dev/null)
  for x in ${g//,/ }; do case ",$f," in *",$x,"*) ;; *) f="${f:+$f,}$x" ;; esac; done
  echo "$f"
}
declare -A PF=()
for p in $(ls backend/crates/sample_project-api/tests/*.rs | sed 's#.*/##; s#\.rs$##'); do PF[$p]=$(progfeats "$p"); done
cd backend/crates/sample_project-api || fin INCONCLUSIVE "cd crate"
ls tests/*.rs >/dev/null 2>&1 || fin INCONCLUSIVE "no tests/*.rs"
all=$(ls tests/*.rs | sed 's#^tests/##; s#\.rs$##' | sort)
nall=$(wc -l <<<"$all")
say "selector mode=$mode total=$total programs-on-disk=$nall"
[ "$mode" = narrow ] || fin INCONCLUSIVE "selector mode=$mode: nothing dropped, so nothing to prove"
selset=$(tr ',' '\n' <<<"$run" | grep -v '^-$' | sort -u)
cand=$(grep -lE '"/api/v1/tags|/tags"|/tags/|/tags\?|create_tag_handler' tests/*.rs | sed 's#^tests/##; s#\.rs$##' | sort -u)
dcand=$(comm -23 <(printf '%s\n' "$cand") <(printf '%s\n' "$selset") | grep -v '^$')
scand=$(comm -12 <(printf '%s\n' "$cand") <(printf '%s\n' "$selset") | grep -v '^$')
other=$(comm -23 <(comm -23 <(printf '%s\n' "$all") <(printf '%s\n' "$selset")) <(printf '%s\n' "$cand") | grep -v '^$')
samp=$(printf '%s\n' "$other" | python3 -c 'import random,sys; L=[l.strip() for l in sys.stdin if l.strip()]; k=int(sys.argv[2]); [print(x) for x in sorted(random.Random(int(sys.argv[1])).sample(L, min(k, len(L))))]' "$SEED" "$K")
n() { grep -c . <<<"${1:-}"; }
say "sets selected=$(n "$selset") url-oracle=$(n "$cand") dropped-url=$(n "$dcand") selected-url=$(n "$scand") dropped-other=$(n "$other") sample=$(n "$samp") seed=$SEED"
for p in $dcand; do say "plan set=dropped-url prog=$p features=${PF[$p]:-none}"; done
for p in $samp; do say "plan set=dropped-sample prog=$p features=${PF[$p]:-none}"; done
for p in $scand; do say "plan set=selected-url prog=$p features=${PF[$p]:-none}"; done
[ "${TL_MUTANT_DRY:-0}" = 1 ] && fin INCONCLUSIVE "dry run: selection only, no cargo" 3
v=$(cargo --version 2>/dev/null) || fin INCONCLUSIVE "cargo is not runnable"
case "$v" in cargo\ [0-9]*) ;; *) fin INCONCLUSIVE "cargo on PATH is not a real cargo ($v)" ;; esac
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$SRC/backend/target}"
say "cargo=$v target=$CARGO_TARGET_DIR"
KEEP=${TL_MUTANT_KEEP:-$HOME/review_lane/detached/tl-mutant-${H:0:8}-$(date -u +%Y%m%dT%H%M%SZ)}
mkdir -p "$KEEP" || fin INCONCLUSIVE "cannot make keep dir $KEEP"
say "kept=$KEEP (one <set>.<prog>.log per program)"
dmark=0; drun=0; dnodata=0; dother=0; smark=0; srun=0; snodata=0
runp() { # <set> <prog>: run one program against the mutant; print one line; set R_MARK R_RAN R_RC
  local o="$T/out.$2" f="${PF[$2]:-$BASEFEATS}"
  cargo test --locked -p sample_project-api ${f:+--features "$f"} --test "$2" -- --test-threads=1 > "$o" 2>&1; R_RC=$?
  R_RAN=$(grep -E '^test result: ' "$o" | sed -E 's/.* ([0-9]+) passed; ([0-9]+) failed.*/\1 \2/' | awk '{s+=$1+$2} END{print s+0}')
  # v2: the marker counts only as a panic message (a line that IS the marker, or "panicked at ...: <marker>"); the
  # compiler's unreachable-code warning quotes the source line `panic!("<marker>")` and must not count (v1 counted it).
  R_MARK=0; [ "$R_RC" != 0 ] && grep -qE "^$MARK\$|panicked at .*$MARK" "$o" && R_MARK=1
  cp "$o" "$KEEP/$1.$2.log" 2>/dev/null || say "keep-copy-failed prog=$2"
  local st=ok; [ "$R_RC" != 0 ] && st=FAILED
  say "prog set=$1 name=$2 rc=$R_RC ran=$R_RAN marker=$R_MARK status=$st features=${f:-none} kept=$1.$2.log"
  if [ "$R_MARK" = 1 ]; then grep -E "^test .* FAILED|^$MARK\$|panicked at" "$o" | head -n 6 | sed 's/^/TL-MUTANT   | /'
  elif [ "$R_RC" != 0 ]; then grep -E '^test .* FAILED|^error(\[|:)|panicked at|^test result' "$o" | head -n 8 | sed 's/^/TL-MUTANT   | /'; fi
}
for p in $dcand $samp; do
  runp dropped "$p"; drun=$((drun+1))
  [ "$R_MARK" = 1 ] && dmark=$((dmark+1))
  [ "$R_RAN" = 0 ] && dnodata=$((dnodata+1))
  [ "$R_RC" != 0 ] && [ "$R_MARK" = 0 ] && dother=$((dother+1))
done
for p in $scand; do
  runp selected "$p"; srun=$((srun+1))
  [ "$R_MARK" = 1 ] && smark=$((smark+1))
  [ "$R_RAN" = 0 ] && snodata=$((snodata+1))
done
say "kept=$KEEP"
c="dropped-run=$drun (url=$(n "$dcand") sample=$(n "$samp")) dropped-marker=$dmark dropped-nodata=$dnodata dropped-otherfail=$dother selected-run=$srun selected-marker=$smark selected-nodata=$snodata"
[ "$dmark" -gt 0 ] && fin MAJOR "a dropped program covers the change: $c" 1
[ "$smark" -lt 1 ] && fin INCONCLUSIVE "positive control failed (no selected program caught the marker): $c" 1
fin PASS "$c" 0
