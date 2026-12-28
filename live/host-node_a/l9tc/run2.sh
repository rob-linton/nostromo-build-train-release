#!/bin/bash
# tipcheck run2.sh: runs ON node_a-developer2 (remote-l10's VM) for the MAIN tip and the SLOW tier (observer direction,
# XO 14 Dec). Advisory only. Yields one way: before and during each step it waits while any cargo/rustc of another
# session runs or any /tmp/offload-l10-*.lock is held (its step is SIGSTOPped, then SIGCONTed), always at nice 19 +
# ionice idle. remote-l10 never waits on it.
# Usage: bash ~/l9tc/run2.sh main <tip40>   (fast + flutter + rust tiers at main's tip)
#        bash ~/l9tc/run2.sh int <tip40>    (the main mode's tiers at int's tip; observer 12:44 AEDT 15 Dec)
#        bash ~/l9tc/run2.sh slow <tip40>   (int's tip: W1 tripwire, s13_14 route authz, chat s13_10 every-tool-titled)
# L9 15 Dec (observer, train manager, 12:44 AEDT): the FAST modes (main, int) do not yield to lane builds and run at normal
# priority when a tip has moved; only the slow tier keeps the one-way yield (nice 19, ionice idle, SIGSTOP while others build).
set -u
M=$1; TIP=$2
case $M in main|int) FAST=1 ;; *) FAST= ;; esac
# L9 15 Dec (observer 14:33 AEDT): "noyield" (tc-once's overdue slow run) never stops for other builds (nice/ionice kept).
NOYIELD=; [ "${3:-}" = noyield ] && NOYIELD=1
T=$HOME/l9tc; R=$T/repo.git; W=$T/wt-$M; TD=$T/target-$M; L=$T/logs
FLOOR=$((120 * 1024 * 1024 * 1024))   # XO 14 Dec: on node_a stop under 120 GB free
export PATH=$HOME/flutter/bin:$HOME/.cargo/bin:$PATH CARGO_TARGET_DIR=$TD CARGO_INCREMENTAL=0 CARGO_TERM_COLOR=never
export FLUTTER_SUPPRESS_ANALYTICS=true DART_SUPPRESS_ANALYTICS=true
mkdir -p "$L"
exec 7>/tmp/l9-tipcheck.lock
flock -n 7 || { echo "TC-VERDICT BUSY (another l9 tip check holds /tmp/l9-tipcheck.lock)"; exit 7; }
free_b() { df --output=avail -B1 "$HOME" | tail -n 1 | tr -dc 0-9; }
now() { date -u +%FT%TZ; }
# L9 25 Dec (observer option A via XO; delegated, not the Captain's words): one TC-EARLY RED line per RED step, named by
# the step (the files/refinement still come at TC-VERDICT). Same switch and exclusions as the old chat-test/early_rust
# emitters: FAST mode only, off when $T/early-red.off exists, never a disk stop. tc-red-watch fires on it as a RED. This
# central helper is called from step() for an rc!=0 red and from the post-step red-adds (zero-tests, absent, ran-N,
# bad-line, fold-tx), so a 2nd red after a 1st in the same pass is no longer silent until TC-VERDICT (#89742, 49 min).
early_red() { [ -n "$FAST" ] && [ ! -e "$T/early-red.off" ] && case $1 in *"(disk)") ;; *) echo "TC-EARLY RED mode=$M tip=$TIP utc=$(now) reds: $1 (the pass carries on)" ;; esac; return 0; }
MYSID=$(ps -o sid= -p $$ | tr -d ' ')
others_busy() {   # 0 = someone else is building: a cargo/rustc outside our sessions, or an offload-l10 lock held
  local mine=" $MYSID ${STEPSID:-} " p s
  for p in $(pgrep -x 'cargo|rustc|cargo-clippy|clippy-driver' 2>/dev/null); do
    s=$(ps -o sid= -p "$p" 2>/dev/null | tr -d ' '); [ -n "$s" ] || continue
    case $mine in *" $s "*) ;; *) return 0 ;; esac
  done
  for f in /tmp/offload-l10-*.lock; do [ -e "$f" ] || continue; flock -n "$f" true 2>/dev/null || return 0; done
  return 1
}
YIELD=0; YP=0
ylog() { if [ $((YIELD - YP)) -ge 60 ]; then YP=$YIELD; echo "TC-YIELD total=$YIELD"; fi; }   # L9 14 Dec (XO): tc2.sh does not count yield against its cap
# L9 14 Dec (XO): when tc2.sh caps the run it TERMs this script; stop the running step group too (it is setsid, so it would outlive us)
onstop() { if [ -n "${STEPSID:-}" ]; then kill -CONT -- -"$STEPSID" 2>/dev/null; kill -TERM -- -"$STEPSID" 2>/dev/null; fi; echo "TC-VERDICT CAPPED-STOPPED (stopped by tc2.sh) mode=$M tip=$TIP utc=$(now)"; exit 9; }
trap onstop TERM HUP
echo "TC-START mode=$M tip=$TIP utc=$(now) free=$(free_b) nproc=$(nproc)"
echo "TC-NOTE flutter --version: $(flutter --version 2>/dev/null | head -n 1)"
if [ "$(free_b)" -lt $FLOOR ]; then echo "TC-VERDICT DISK-GUARD (free under 120 GB before start)"; exit 4; fi
if [ ! -d "$R" ]; then
  git init -q --bare "$R" && echo "$HOME/src/sample_project/.git/objects" > "$R/objects/info/alternates" \
    && git -C "$R" remote add origin https://git.example.invalid/ExampleOrg/sample_project.git || { echo "TC-VERDICT SETUP-FAIL"; exit 5; }
fi
case $M in main) REF=main ;; int|slow) REF=integration/ExampleOrg-agents ;; *) echo "TC-VERDICT BAD-MODE"; exit 2 ;; esac
git -C "$R" fetch -q origin "+refs/heads/$REF:refs/tc/$M" || { echo "TC-VERDICT FETCH-FAIL"; exit 5; }
got=$(git -C "$R" rev-parse "refs/tc/$M")
if [ "$got" != "$TIP" ]; then
  git -C "$R" cat-file -e "$TIP^{commit}" 2>/dev/null && git -C "$R" merge-base --is-ancestor "$TIP" "$got" \
    || { echo "TC-VERDICT TIP-MISMATCH (origin $got)"; exit 5; }
fi
if [ ! -d "$W" ]; then
  git -C "$R" worktree add -q --detach "$W" "$TIP" || { echo "TC-VERDICT WORKTREE-FAIL"; exit 5; }
else
  # L9 14 Dec (21:5xZ): a step's own `flutter pub get` rewrites pubspec.lock in this scratch worktree, and a dirty tree
  # fails the fast-forward (main tier NON-FF since 21:15Z). Drop local edits to tracked files first; --ff-only still
  # refuses a tip that is not a descendant of the worktree's commit.
  dirty=$(git -C "$W" status --porcelain --untracked-files=no | head -c 300 | tr '\n' ' ')
  [ -n "$dirty" ] && echo "TC-WT-RESET dropped local edits: $dirty"
  ( cd "$W" && git reset -q --hard HEAD && git merge -q --ff-only "$TIP" ) || { echo "TC-VERDICT NON-FF (worktree at $(git -C "$W" rev-parse HEAD))"; exit 6; }
fi
cd "$W" || exit 5
[ "$(git rev-parse HEAD)" = "$TIP" ] || { echo "TC-VERDICT HEAD-MISMATCH"; exit 6; }

# L9 14 Dec (observer 14:22 AEDT): a red clippy step whose output holds a rustc COMPILE error (an E-code, or a parse error,
# which has none) is recorded "clippy-workspace(compile)": the cut-only lint sweep (LINT-ONLY) must never hide a build break.
clippy_red_name() { local f=$1; if [ ! -r "$f" ] || [ ! -s "$f" ]; then echo "clippy-workspace(no-lint)"; elif grep -aqE '^error\[E[0-9]+\]|^error: (expected |unexpected |this file contains an unclosed delimiter|mismatched closing delimiter|unknown start of token|unterminated |cannot find macro|cannot find derive macro|cannot find attribute|no rules expected)' "$f"; then echo "clippy-workspace(compile)"; elif grep -aqE 'clippy::|implied by `-D warnings`|#!?\[deny\(' "$f"; then echo clippy-workspace; else echo "clippy-workspace(no-lint)"; fi; }   # L9 14 Dec (observer 14:26): plain name ONLY on positive lint proof
# L9 24 Dec (XO YES): a RED step's full output is kept per commit, compressed, the newest 20 kept (the next run overwrites
# $L/$M-<step>.out: the text of bb8c0d5f's red chat test was lost that way). Never changes a verdict: a failed keep is only said.
keep_red() {   # keep_red <step>
  local d=$L/red f; f=$d/$(date -u +%Y%m%dT%H%M%SZ)-$M-${TIP:0:8}-$1.out.gz
  if mkdir -p "$d" && gzip -c "$L/$M-$1.out" > "$f.tmp" && mv -f "$f.tmp" "$f"; then echo "RED-KEPT T:$1 $f"; else rm -f "$f.tmp"; echo "RED-NOT-KEPT T:$1"; fi
  find "$d" -maxdepth 1 -type f -name '20*.out.gz' | sort -r | tail -n +21 | while IFS= read -r f; do rm -f -- "$f"; done
  return 0
}
REDS=""
step() {   # step <tier> <name> <command...>
  local tier=$1 name=$2; shift 2
  local s w0; s=$(date +%s); w0=$YIELD
  [ -n "$FAST" ] || [ -n "$NOYIELD" ] || while others_busy; do sleep 20; YIELD=$((YIELD + 20)); ylog; done
  if [ "$(free_b)" -lt $FLOOR ]; then echo "== rc=DISK-GUARD T:$name tier=$tier secs=0"; REDS="$REDS $name(disk)"; return; fi
  if [ -n "$FAST" ]; then setsid "$@" > "$L/$M-$name.out" 2>&1 & else setsid nice -n 19 ionice -c3 "$@" > "$L/$M-$name.out" 2>&1 & fi
  local p=$! g=0 stopped=0
  STEPSID=$p
  while kill -0 $p 2>/dev/null; do
    sleep 10
    if [ $g = 0 ] && [ "$(free_b)" -lt $FLOOR ]; then g=1; echo "DISK-GUARD-STOP T:$name free=$(free_b)"; kill -CONT -- -$p 2>/dev/null; kill -TERM -- -$p 2>/dev/null; fi
    if [ -z "$FAST" ] && [ -z "$NOYIELD" ] && others_busy; then
      [ $stopped = 0 ] && { kill -STOP -- -$p 2>/dev/null; stopped=1; }
      YIELD=$((YIELD + 10)); ylog
    elif [ $stopped = 1 ]; then kill -CONT -- -$p 2>/dev/null; stopped=0; fi
  done
  wait $p; local rc=$?
  STEPSID=
  [ "$g" = 1 ] && rc=DISK-GUARD
  grep -aE '^(error|warning)(\[[a-z0-9_:]+\])?: |^ *--> |FAILED|^FAIL|^PASS|VERDICT|ERROR|^test result|panicked' "$L/$M-$name.out" | grep -avE 'generated [0-9]+ warning|jobserver' | head -n 80
  [ "$rc" = 0 ] || { tail -n 15 "$L/$M-$name.out"; grep -aA300 "off is not main" "$L/$M-$name.out" | head -n 300; }   # L9 14 Dec (XO + L4): keep the whole "off is not main" failure list (tail -n 15 hid 4 of 7)
  case $rc in 0|DISK-GUARD) ;; *) keep_red "$name" ;; esac
  echo "== rc=$rc T:$name tier=$tier secs=$(( $(date +%s) - s )) yielded=$(( YIELD - w0 ))"
  case $rc in
    0) ;;
    DISK-GUARD) REDS="$REDS $name(disk)" ;;   # L9 14 Dec: a mid-run disk-guard stop is could-not-look, not red
    *) local rn; if [ "$name" = clippy-workspace ]; then rn=$(clippy_red_name "$L/$M-$name.out"); else rn=$name; fi
       REDS="$REDS $rn"; early_red "$rn" ;;   # L9 25 Dec (observer A): one early line, named by the step
  esac
}

# L9 15 Dec (observer 13:36 AEDT): the chat suite's count and failing files, from flutter's expanded reporter. "+N" on the
# last progress line is the passed count, "-N" the failed count; a test line ending " [E]" names its file. Zero tests run
# (passed + failed = 0) is red; a red chat-test is renamed chat-test(<files>) in REDS so the verdict line names them.
chat_counts() {   # chat_counts <out-file> [<step name>, default chat-test]
  local f=$1 nm=${2:-chat-test} last n x ff
  last=$(grep -aoE '^[0-9]+:[0-9]+ \+[0-9]+( ~[0-9]+)?( -[0-9]+)?' "$f" 2>/dev/null | tail -n 1)
  n=$(printf '%s' "$last" | sed -nE 's/^[0-9:]+ \+([0-9]+).*/\1/p'); x=$(printf '%s' "$last" | sed -nE 's/.* -([0-9]+)$/\1/p')
  n=${n:-0}; x=${x:-0}
  ff=$(grep -aE ' \[E\]$' "$f" 2>/dev/null | grep -oE '[A-Za-z0-9_]+_test\.dart' | sort -u)
  echo "TC-COUNT T:$nm passed=$n failed=$x files-failed=$(printf '%s\n' "$ff" | grep -c .)"
  [ -n "$ff" ] && echo "$(echo "$nm" | tr a-z- A-Z_ | sed s/_TEST$//)-FAILED-FILES: $(printf '%s\n' "$ff" | head -n 8 | paste -sd, -)$( [ "$(printf '%s\n' "$ff" | grep -c .)" -gt 8 ] && echo ' (+more)')"
  if [ $((n + x)) -eq 0 ]; then
    case " $REDS " in *" $nm "*|*" $nm(disk) "*) ;; *) echo "== rc=ZERO-TESTS T:$nm"; REDS="$REDS $nm(zero-tests)"; early_red "$nm(zero-tests)" ;; esac
  elif [ -n "$ff" ]; then
    case " $REDS " in *" $nm "*) REDS=$(printf '%s' " $REDS " | sed "s# $nm # $nm($(printf '%s\n' "$ff" | head -n 8 | paste -sd, -)) #"); REDS=${REDS% }; REDS=${REDS# } ;; esac
  fi
}

# L9 26 Dec: the backend part of the package build, as "cargo check" of the same packages with the same features. The list
# is every "cargo build $CARGO_PROFILE_FLAG --package ..." of the tip's scripts/build-sampleci-package.sh, with the feature
# variable's value from the same file. Any line it cannot read whole, or a list without sampleci-inference, is red (absent).
pkg_step() {
  local cmd rc f="$L/$M-check-package-build.out" n g
  cmd=$(python3 - scripts/build-sampleci-package.sh <<'PKG_PY'
import re, sys
try:
    text = open(sys.argv[1], encoding='utf-8').read()
except OSError as e:
    sys.exit('TC-NOTE T:check-package-build: %s' % e)
text = '\n'.join(l for l in text.split('\n') if not l.lstrip().startswith('#')).replace('\\\n', ' ')
prod = re.findall(r'^PROD_FEATURES="([a-z0-9_,-]+)"$', text, re.M)
used = re.findall(r'^\s*SAMPLE_STORAGE_FEATURES="\$PROD_FEATURES"$', text, re.M)
out = []
for line in re.findall(r'^.*\bcargo build\b.*(?:--package|-p)[ =].*$', text, re.M):
    m = re.fullmatch(r'\s*cargo build \$CARGO_PROFILE_FLAG +(.*?)\s*', line)
    args = m.group(1) if m else line
    if '$SAMPLE_STORAGE_FEATURES' in args and len(prod) == 1 and used:
        args = args.replace('"$SAMPLE_STORAGE_FEATURES"', prod[0])
    args = ' '.join(args.split())
    if not m or not re.fullmatch(r'--package [a-z0-9_-]+(?: (?:--no-default-features|--bin [a-z0-9_-]+|--features [a-z0-9_,-]+))*', args):
        sys.exit('TC-NOTE T:check-package-build: a build line it cannot read: ' + line.strip()[:160])
    out.append(args)
if not any(a.startswith('--package sampleci-inference ') for a in out):
    sys.exit('TC-NOTE T:check-package-build: no build line for sampleci-inference')
# The server: its build line stands in scripts/build-single-binary.sh and names no package (observer YES 26 Dec 09:17 AEDT,
# via the XO; once per main). #90143: only the tests switched sampleci-agent's runner on, so every step that builds tests was
# green and the server did not compile. A line it cannot read is red (absent).
try:
    one = open('scripts/build-single-binary.sh', encoding='utf-8').read()
except OSError as e:
    sys.exit('TC-NOTE T:check-package-build: %s' % e)
feats = re.findall(r'^FEATURES="([a-z0-9_,-]+)"$', one, re.M)
if len(feats) != 1 or len(re.findall(r'^cargo build \$BUILD_MODE --features "\$FEATURES"$', one, re.M)) != 1:
    sys.exit('TC-NOTE T:check-package-build: the build line of the server cannot be read')
out.insert(0, '--features ' + feats[0])
print('mkdir -p frontend/build/web && cp -rn frontend/web/. frontend/build/web/; cd backend || exit 1; r=0; ' + ' '.join(
    's=$SECONDS; if cargo check --locked -j8 %s; then w=ok; else w=BROKEN; r=1; fi; echo "PACKAGE-CRATE $w $((SECONDS - s))s %s";' % (a, a) for a in out) + ' exit $r')
PKG_PY
  ); rc=$?
  if [ $rc != 0 ] || [ -z "$cmd" ]; then echo "== rc=ABSENT T:check-package-build tier=rust secs=0"; REDS="$REDS check-package-build(absent)"; early_red "check-package-build(absent)"; return; fi
  n=$(grep -o 'cargo check --locked' <<<"$cmd" | grep -c .)
  step rust check-package-build bash -c "$cmd"
  g=$(grep -acE '^PACKAGE-CRATE (ok|BROKEN) ' "$f" 2>/dev/null); echo "TC-COUNT T:check-package-build crates=$g of $n"; grep -aE '^PACKAGE-CRATE ' "$f" 2>/dev/null
  case " $REDS " in
    *" check-package-build "*|*" check-package-build(disk) "*) ;;
    *) [ "${g:-0}" = "$n" ] || { echo "== rc=NO-RESULT T:check-package-build"; REDS="$REDS check-package-build(ran-$g-of-$n)"; early_red "check-package-build(ran-$g-of-$n)"; } ;;
  esac
}
# A249b: one step for the "always" lines of the tip's scanner list. The failing programs are named in the verdict, as chat-test's files are.
# No list, no line, or a listed file that is gone is red, never skipped: a scanner that stops running must be seen.
scan_step() {
  local t=scripts/check-tests-lane-scanners.tsv c b w p= x= n=0 bad= f="$L/$M-scanners.out" g ff
  while IFS=$'\t' read -r c b w; do
    [ "$w" = always ] || continue
    if ! [[ "$c" =~ ^[a-z0-9][a-z0-9_-]*$ && "$b" =~ ^[a-z0-9][a-z0-9_]*$ ]] || [ ! -f "backend/crates/$c/tests/$b.rs" ]; then bad=1; echo "SCANNERS-BAD-LINE ${c:0:60} ${b:0:80}"; continue; fi
    [[ " $p " == *" -p $c "* ]] || p+=" -p $c"; x+=" --test $b"; n=$((n + 1))
  done < <(cat "$t" 2>/dev/null)
  if [ $n = 0 ]; then echo "== rc=ABSENT T:scanners tier=rust secs=0"; REDS="$REDS scanners(absent)"; early_red "scanners(absent)"; return; fi
  step rust scanners bash -c "cd backend && SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh cargo test --locked --no-fail-fast$p$x -- --test-threads=4"
  g=$(grep -acE '^test result: (ok|FAILED)\. [1-9]|^test result: FAILED\. 0 passed; [1-9]' "$f" 2>/dev/null); echo "TC-COUNT T:scanners programs=$g of $n"
  ff=$(grep -aoE 'to rerun pass `[^`]*--test [a-z0-9_]+' "$f" 2>/dev/null | grep -oE '[a-z0-9_]+$' | sort -u | paste -sd, -)
  case " $REDS " in
    *" scanners(disk) "*) ;;
    *" scanners "*) [ -n "$ff" ] && REDS=$(printf '%s' " $REDS " | sed "s# scanners # scanners($ff) #; s/^ *//; s/ *$//") ;;
    *) [ "${g:-0}" = "$n" ] || { echo "== rc=ZERO-TESTS T:scanners"; REDS="$REDS scanners(ran-$g-of-$n)"; early_red "scanners(ran-$g-of-$n)"; } ;;
  esac
  [ -z "$bad" ] || { REDS="$REDS scanners-list(bad-line)"; early_red "scanners-list(bad-line)"; }
}
vector_lib_step() {   # zero tests run is red: a green cargo says nothing when no test was in the program
  local n=sample_project-vector-lib c
  if [ ! -f backend/crates/sample_project-vector/Cargo.toml ]; then echo "== rc=ABSENT T:$n tier=rust secs=0"; REDS="$REDS $n(absent)"; early_red "$n(absent)"; return; fi
  step rust "$n" bash -c "cd backend && SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh cargo test --locked --no-fail-fast -p sample_project-vector --lib -- --test-threads=4"
  c=$(grep -aE '^test result: ' "$L/$M-$n.out" 2>/dev/null | awk '{p+=$4; f+=$6} END{print p+f+0}'); echo "TC-COUNT T:$n tests=$c"
  case " $REDS " in *" $n "*|*" $n(disk) "*) ;; *) [ "$c" -gt 0 ] || { echo "== rc=ZERO-TESTS T:$n"; REDS="$REDS $n(zero-tests)"; early_red "$n(zero-tests)"; } ;; esac
}

# L9 14 Dec (XO + observer, 21:4xZ): since the test fold (Captain 12 Dec) `--test <stem>` names no target ("no test target
# named ..."), so these steps went red having run nothing. fold_step translates with the TIP's own scripts/api-test-fold.py
# `args` (the same rewrite L6's fold-translate.sh uses; a pre-fold tip comes back unchanged) and runs the one line it
# gives. A step that ran 0 tests is red ("(zero-tests)"): an empty filter must never pass green. A refused or multi-line
# translation is red too ("(fold-tx)"), never skipped.
fold_step() {   # fold_step <tier> <name> <features> <stem>
  local tier=$1 name=$2 feats=$3 stem=$4 a arc c
  a=$(python3 -I scripts/api-test-fold.py args "-p sample_project-api --features $feats --no-fail-fast --test $stem -- --test-threads=1" 2>&1); arc=$?
  if [ $arc != 0 ] || [ "$(printf '%s\n' "$a" | grep -c .)" != 1 ] || ! printf '%s\n' "$a" | grep -qE -- "--test [A-Za-z0-9_]+ "; then
    echo "FOLD-TX-REFUSED T:$name rc=$arc out=$(printf '%s' "$a" | head -c 300 | tr '\n' ' ')"
    echo "== rc=FOLD-TX T:$name tier=$tier secs=0"; REDS="$REDS $name(fold-tx)"; early_red "$name(fold-tx)"; return
  fi
  echo "FOLD-TX T:$name $stem -> $(printf '%s\n' "$a" | grep -oE -- '--test [A-Za-z0-9_]+' | cut -d' ' -f2)"
  step "$tier" "$name" bash -c "cd backend && ../scripts/test-lane.sh cargo test --locked $a"
  c=$(grep -aE '^test result: ' "$L/$M-$name.out" | sed -nE 's/.* ([0-9]+) passed; ([0-9]+) failed.*/\1 \2/p' | awk '{s+=$1+$2} END{print s+0}')
  echo "TC-COUNT T:$name tests=$c"
  if [ "$c" -eq 0 ]; then
    case " $REDS " in *" $name "*|*" $name(disk) "*) ;; *) echo "== rc=ZERO-TESTS T:$name"; REDS="$REDS $name(zero-tests)"; early_red "$name(zero-tests)" ;; esac
  fi
}

F=s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness
if [ -n "$FAST" ]; then
  [ -f scripts/build-api-catalogue.py ] && step fast api-catalogue python3 scripts/build-api-catalogue.py --check
  step fast ci-shard-assign python3 scripts/test-ci-shard-assign.py
  step fast route-parity python3 scripts/check-frontend-api-route-parity.py
  [ -f scripts/check-tool-destructive-list.py ] && step fast tool-destructive-list python3 scripts/check-tool-destructive-list.py
  # L9 20 Dec (observer ~18:3x AEDT via XO, delegated; not the Captain's words): the AU-5 ratchet on the tip itself (nothing
  # else ran it on main after merges). Python only, seconds. Absent on main is red (it is on main since #87856); absent on
  # another branch is noted, never skipped silently.
  if [ -f scripts/check-audit-writes-counted.py ]; then step fast audit-writes-counted python3 scripts/check-audit-writes-counted.py
  elif [ "$M" = main ]; then echo "== rc=ABSENT T:audit-writes-counted tier=fast secs=0"; REDS="$REDS audit-writes-counted(absent)"
  else echo "TC-NOTE T:audit-writes-counted not present on $M"; fi
  for d in frontend chat; do
    [ -d "$d/assets/i18n" ] || continue
    for f in "$d"/assets/i18n/*.json; do
      case $f in */en.json) continue ;; esac
      lg=$(basename "$f" .json)
      step fast "i18n-$d-$lg" python3 scripts/i18n-seed-validate.py --en "$d/assets/i18n/en.json" --target "$f" --lang "$lg"
    done
  done
  for d in chat frontend; do [ -f "$d/pubspec.yaml" ] && step flutter "flutter-analyze-$d" bash -c "cd $d && flutter pub get >/dev/null && flutter analyze --no-pub"; done
  # L9 15 Dec (observer 13:36 AEDT): the chat package's WHOLE test suite in both fast tiers (main-fast, int-fast), after the
  # cheap steps and BEFORE clippy, so a chat red is known in the first minutes of a pass. Sequential, not beside the rust
  # tier: node_a has 12 cores and clippy/check run -j8, and step() then keeps its disk guard, stop handling and red
  # accounting. Zero tests run is red ("(zero-tests)"), as in fold_step; a red names its failing test files (up to 8).
  if [ -f chat/pubspec.yaml ]; then
    step flutter chat-test bash -c "cd chat && flutter pub get >/dev/null && flutter test --no-pub --reporter expanded"
    chat_counts "$L/$M-chat-test.out"
    # L9 25 Dec (observer A): the early chat-test line now comes from step()/chat_counts via early_red (named by the step,
    # not its files; the files still come at TC-VERDICT). Off switch unchanged: touch ~/l9tc/early-red.off on node_a.
  fi
  # L9 20 Dec (observer 18:07 AEDT via XO, delegated; not the Captain's words): the web app's WHOLE unit suite
  # (`cd frontend && flutter test`) in the same form as chat-test: zero tests run is red, a red names its failing files.
  # Before this, a GREEN pass said nothing about the web app (476ef10d was GREEN holding #87810 and #87860). It takes
  # ~14 min on node_a (861 s at load 12-18, 20 Dec), so it runs BESIDE the rust tier: a background subshell with its own
  # step() (own STEPSID, own TERM trap), its output and REDS kept in files and folded in after the rust steps. No result
  # file = red (frontend-test(no-result)), never green.
  FE_PID=
  if [ -f frontend/pubspec.yaml ]; then
    rm -f "$L/$M-frontend-test.reds" "$L/$M-frontend-test.step"
    ( REDS=""; step flutter frontend-test bash -c "cd frontend && flutter pub get >/dev/null && flutter test --no-pub --reporter expanded"
      chat_counts "$L/$M-frontend-test.out" frontend-test; printf '%s\n' "$REDS" > "$L/$M-frontend-test.reds" ) > "$L/$M-frontend-test.step" 2>&1 &
    FE_PID=$!
  fi
  FQ=$(echo "$F,cluster-mode" | tr ',' '\n' | sed 's#^#sample_project-api/#' | paste -sd, -)
  # L9 25 Dec (observer A): a rust compile/lint red now emits its early line from step() via early_red (clippy via
  # clippy_red_name, so clippy-workspace(compile) OR a lint-only clippy-workspace; check-shipped-features by name).
  step rust clippy-workspace bash -c 'cd backend && cargo clippy --locked --workspace --all-targets --keep-going -j8 -- -D warnings'
  step rust check-shipped-features bash -c "cd backend && cargo check --locked --workspace --all-targets --keep-going -j8 --features $FQ"
  # L9 20 Dec (observer 20:16 AEDT via XO, delegated; not the Captain's words): compile every TEST feature set the
  # gated-row manifest (scripts/buildtrain/rr/gated-rows.tsv, at this tip) lists, all at once (compile only, beside
  # check-shipped-features, which turns test features on for sample_project-api alone). Why: #87667's sample_storage-api test
  # stopped compiling under test-hooks after #87700 and nothing on main compiled it. No manifest on main = red (absent).
  TFQ=$(F="$F" python3 -I - <<'TFEAT_PY'
import os, re, sys, glob, tomllib
# Reads scripts/buildtrain/rr/gated-rows.tsv at the tip; prints the crate/feature list (one line) for one unified
# `cargo check --workspace --all-targets`. Notes go to stderr as TC-NOTE lines. Exit 2 if the manifest is absent.
F = os.environ.get('F', '')
man = 'scripts/buildtrain/rr/gated-rows.tsv'
if not os.path.isfile(man):
    print('TC-NOTE T:check-test-features: no %s at this tip' % man, file=sys.stderr); sys.exit(2)
crates = {}
for p in glob.glob('backend/crates/*/Cargo.toml') + glob.glob('backend/crates/*/*/Cargo.toml'):
    try:
        d = tomllib.load(open(p, 'rb'))
    except Exception:
        continue
    n = d.get('package', {}).get('name')
    if not n:
        continue
    feats = set(d.get('features', {}))
    for sect in ('dependencies', 'dev-dependencies', 'build-dependencies'):
        for k, v in d.get(sect, {}).items():
            if isinstance(v, dict) and v.get('optional'):
                feats.add(k)
    crates[n] = feats
out, seen = [], set()
for ln in open(man):
    if ln.startswith('#') or not ln.strip():
        continue
    cols = ln.rstrip('\n').split('\t')
    if len(cols) < 3:
        continue
    lab, cmd = cols[1], cols[2].replace('$APIF', F)
    ps = re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_-]+)', cmd)
    fm = re.search(r'--features\s+(\S+)', cmd)
    if not ps:
        print('TC-NOTE T:check-test-features: %s not covered (its row names no -p crate)' % lab, file=sys.stderr); continue
    fl = [x for x in (fm.group(1).split(',') if fm else []) if x]
    for f in fl:
        pairs = [f] if '/' in f else ['%s/%s' % (c, f) for c in ps if f in crates.get(c, ())]
        if not pairs:
            print('TC-NOTE T:check-test-features: %s: feature %s not declared by %s' % (lab, f, ','.join(ps)), file=sys.stderr)
        for q in pairs:
            c, g = q.split('/', 1)
            if g not in crates.get(c, ()):
                print('TC-NOTE T:check-test-features: %s: %s not declared' % (lab, q), file=sys.stderr); continue
            if q not in seen:
                seen.add(q); out.append(q)
print(','.join(out))
TFEAT_PY
  ); tfrc=$?
  if [ "$tfrc" = 0 ] && [ -n "$TFQ" ]; then
    step rust check-test-features bash -c "mkdir -p frontend/build/web && cp -rn frontend/web/. frontend/build/web/ && cd backend && cargo check --locked --workspace --all-targets --keep-going -j8 --features $FQ,$TFQ"
  elif [ "$M" = main ]; then echo "== rc=ABSENT T:check-test-features tier=rust secs=0"; REDS="$REDS check-test-features(absent)"
  else echo "TC-NOTE T:check-test-features not run on $M (manifest rc=$tfrc)"; fi
  # L9 23 Dec (XO via L6; observer to read the diff): the NAS share-cap guard (sample_project-acl tests/share_cap_guard.rs,
  # a source scan) ran in no train row, so #88795 and #88773 left it red on main from about 10:16Z unseen.
  # A249b (optimiser 25 Dec, the observer 02:03 AEDT: on main, not on each change): share_cap_guard is one of the product's own list of
  # tests that read EVERY crate, scripts/check-tests-lane-scanners.tsv; its other "always" lines ran nowhere, and #89306 (lake names)
  # and #89094 (device trust) left two of them red on main unseen. scan_step runs every "always" line of the tip's list.
  scan_step
  # L9 24 Dec (the Captain, /blockers 10:43 AEDT, via XO: "Once per main"): the api-only build check runs here once per
  # main tip; the signer no longer asks it of each change. Main only. Absent on main is red; elsewhere it is noted.
  if [ "$M" = main ] && [ -f scripts/check-api-only-build.sh ]; then step rust check-api-only-build bash scripts/check-api-only-build.sh
  elif [ "$M" = main ]; then echo "== rc=ABSENT T:check-api-only-build tier=rust secs=0"; REDS="$REDS check-api-only-build(absent)"
  else echo "TC-NOTE T:check-api-only-build runs on main only (not $M)"; fi
  # A254 (optimiser 25 Dec, the observer 03:31 AEDT: once per main tip, never on each change): sampleci-agent built alone, as the package
  # build does. Every other step builds it beside crates that switch its features on, so #89475 left it not compiling alone unseen.
  if [ "$M" = main ] && [ -f backend/crates/sampleci-agent/Cargo.toml ]; then step rust check-sampleci-agent-alone bash -c "cd backend && cargo check --locked -p sampleci-agent -j8"
  elif [ "$M" = main ]; then echo "== rc=ABSENT T:check-sampleci-agent-alone tier=rust secs=0"; REDS="$REDS check-sampleci-agent-alone(absent)"
  else echo "TC-NOTE T:check-sampleci-agent-alone runs on main only (not $M)"; fi
  # L9 26 Dec (XO via L6): every backend program as the package build compiles it. A crate that compiles only beside others,
  # which switch its features on, broke the package build unseen (sampleci-inference after #89800). The packages and their features
  # are read from the tip's own scripts/build-sampleci-package.sh, never copied here; a list that cannot be read is red. Main only.
  if [ "$M" = main ]; then pkg_step; else echo "TC-NOTE T:check-package-build runs on main only (not $M)"; fi
  # L9 27 Dec (optimiser, the observer 21:09 AEDT): the unit tests of sample_project-vector, which read SQL text that sample_project-db writes.
  # #91474 changed that text, and main was red with no check saying so. Once per main tip, never per change. Last of the Rust
  # steps, so a run that is cut off still has the older ones.
  if [ "$M" = main ]; then vector_lib_step; else echo "TC-NOTE T:sample_project-vector-lib runs on main only (not $M)"; fi
  if [ -n "$FE_PID" ]; then
    wait "$FE_PID"; cat "$L/$M-frontend-test.step" 2>/dev/null
    if [ -r "$L/$M-frontend-test.reds" ]; then fr=$(cat "$L/$M-frontend-test.reds"); [ -n "${fr// /}" ] && REDS="$REDS $fr"
    else echo "== rc=NO-RESULT T:frontend-test"; REDS="$REDS frontend-test(no-result)"; fi
  fi
else
  # The slow tier: the three contract binaries, each as CI runs it (ci.yml: the tripwire alone with cluster-mode added).
  export SAMPLECI_TEST_LANE_WAIT=1800
  fold_step slow w1-tripwire "$F,cluster-mode" pr_2026_12_08_w1_off_is_main_tripwire_tests
  fold_step slow s13-14-route-authz "$F" pr_2026_12_01_s13_14_phase1_route_authz_tests
  step slow s13-10-every-tool-titled bash -c 'cd chat && flutter pub get >/dev/null && flutter test test/chat/s13_10_every_tool_titled_test.dart'
fi
echo "TC-DISK target=$(du -sb "$TD" 2>/dev/null | cut -f1) free=$(free_b) yielded=$YIELD"
real=$(printf '%s\n' $REDS | grep -cv '(disk)$')
if [ -z "$REDS" ]; then echo "TC-VERDICT GREEN mode=$M tip=$TIP utc=$(now)"
elif [ "$real" = 0 ]; then echo "TC-VERDICT DISK-GUARD (every listed step stopped by the disk guard: could-not-look) mode=$M tip=$TIP utc=$(now) reds:$REDS"
else
  # L9 25 Dec (XO): for a reader, what is red and what the disk guard stopped stand apart. The reds: field stays whole and
  # last: auto-restack.sh reads a step that is not in it as green, and tcclass.sh would call a lone clippy red LINT-ONLY.
  look=""
  if printf '%s\n' $REDS | grep -q '(disk)$'; then
    look=" RED: $(printf '%s\n' $REDS | grep -v '(disk)$' | paste -sd' ') | DID NOT LOOK (disk): $(printf '%s\n' $REDS | sed -n 's/(disk)$//p' | paste -sd, - | sed 's/,/, /g') |"
  fi
  echo "TC-VERDICT RED mode=$M tip=$TIP utc=$(now)$look reds:$REDS"
fi
exit 0
