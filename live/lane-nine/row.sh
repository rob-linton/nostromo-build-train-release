#!/bin/bash
# row.sh: THE ONLY WAY L9 launches a hand-built test row (XO 2 Dec 18:2xZ, after three NOT-RUN rows: l9ocr's --no-fail-fast after
# `--`, l9cn's `| grep -q` under pipefail, l9cn2's quoting expanded on node_c by queue-T-l9.sh's eval). No step text is ever built
# inline in a shell string: steps come from a FILE, are checked, printed, dry-run through the exact eval queue-T-l9.sh applies, and
# only then queued. queue-T-l9.sh refuses any launch whose steps do not carry this generator's token (L9_ROWGEN = sha256 of them).
#
# Usage: row.sh [--dry] [--now <slot>] <tagstem> <sha40> <stepfile>
#   stepfile, one step per line (# comments and blank lines skipped):
#     T:<label>|<host command>     plain: may use $TL / $A4 (the slot's test-lane and api args) and NO other $, ", `, or \
#     T:<label>|@b64 <bodyfile>    the body file is base64-embedded (any quoting, runs as `bash` in backend/); it must not hold a
#                                  nextest-lanes RAM-PG (127.0.0.12) command: L6's cap wrapper reads plain step text only
#   --dry: check and print, never launch. --now <slot>: queue on that slot at once (default: launch-when-free.sh, the load hold).
set -u
RR=/var/tmp/example-lane/rr; HERE=/var/tmp/lane-nine; DRY=0; NOW=
while [ $# -gt 0 ]; do case "$1" in --dry) DRY=1; shift;; --now) NOW=${2:?slot}; shift 2;; *) break;; esac; done
TS=${1:?tagstem}; H=${2:?sha40}; F=${3:?stepfile}
[[ "$H" =~ ^[0-9a-f]{40}$ ]] || { echo "ROWGEN REFUSE: sha must be 40 hex"; exit 2; }
[[ "$TS" =~ ^[a-z0-9][a-z0-9.-]{1,40}$ ]] || { echo "ROWGEN REFUSE: tagstem must be [a-z0-9.-]"; exit 2; }
[ -r "$F" ] || { echo "ROWGEN REFUSE: no step file $F"; exit 2; }
# The slot's TL / A4 exactly as queue-T-l9.sh sees them (identical on every slot; read from one slot file).
TLV=$(bash -c ". '$RR/slot8-q.sh' >/dev/null 2>&1; printf '%s' \"\$TL\"")
A4V=$(bash -c ". '$RR/slot8-q.sh' >/dev/null 2>&1; printf '%s' \"\$A4\"")
[ -n "$TLV" ] && [ -n "$A4V" ] || { echo "ROWGEN REFUSE: could not read TL/A4 from slot8-q.sh"; exit 2; }
CARGO_FLAGS='--no-fail-fast|--lib|--bins?|--tests?|--features|--all-features|--no-default-features|--locked|--release|--workspace|-p|--package|--doc|--examples?|--benches|--bench|--all-targets|--manifest-path|-j|--jobs|--profile|--target|--offline|--frozen'
steps=(); n=0; bad=0
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in ''|'#'*) continue;; esac
  n=$((n + 1)); lbl=${line%%|*}; cmd=${line#*|}
  if [[ ! "$lbl" =~ ^T:[A-Za-z0-9._-]+$ ]] || [ "$cmd" = "$line" ] || [ -z "${cmd// /}" ]; then
    echo "ROWGEN REFUSE step $n: want 'T:<label>|<command>' with a non-empty command: $line"; bad=1; continue; fi
  if [[ "$cmd" =~ ^@b64\ (.+)$ ]]; then
    bf=${BASH_REMATCH[1]}; [ -r "$bf" ] || { echo "ROWGEN REFUSE step $n: no body file $bf"; bad=1; continue; }
    body=$(cat "$bf"); chk=$body
    if grep -q 'nextest-lanes' <<< "$body" && grep -q '127\.0\.0\.12' <<< "$body"; then
      echo "ROWGEN REFUSE step $n: a nextest-lanes RAM-PG command must be a plain step (L6's cap wrapper reads it)"; bad=1; continue; fi
    b=$(base64 -w0 < "$bf"); p="/tmp/l9s-$TS-${lbl#T:}.sh"
    cmd="echo $b | base64 -d > $p && bash $p"
  else
    chk=$cmd
    rest=${cmd//\$\{TL\}/}; rest=${rest//\$TL/}; rest=${rest//\$\{A4\}/}; rest=${rest//\$A4/}
    case "$rest" in *'$'*|*'"'*|*'`'*|*'\'*)
      echo "ROWGEN REFUSE step $n: a plain step may use \$TL/\$A4 only, never \$ \" \` or \\ (queue-T-l9.sh evals it on node_c); use @b64 <file>"; bad=1; continue;; esac
  fi
  # cargo flags must sit BEFORE `--` (l9ocr: --no-fail-fast after it ran no test)
  while IFS= read -r seg; do
    case "$seg" in *cargo\ *' -- '*)
      after=${seg#* -- }
      if grep -qE "(^| )($CARGO_FLAGS)( |=|$)" <<< "$after"; then
        echo "ROWGEN REFUSE step $n: a cargo flag sits after \`--\` (it goes to the test binary): $seg"; bad=1; fi;; esac
  done < <(sed -E 's/(\&\&|\|\||;)/\n/g' <<< "$chk")
  # XO 2 Dec: a slot clone's origin/main is only as fresh as its last fetch (it read 28 Oct for weeks): name the main sha instead
  if grep -qE 'origin/(main|HEAD)([^/A-Za-z0-9_-]|$)' <<< "$chk"; then
    echo "ROWGEN REFUSE step $n: reads origin/main on the host; pass the main sha explicitly (git rev-parse origin/main on node_c)"; bad=1; fi
  # no producer piped into grep -q (SIGPIPE under pipefail reads a match as a miss; l9cn)
  if grep -qE '\|[[:space:]]*grep[[:space:]]+(-[A-Za-z]*q|--quiet)' <<< "$chk"; then
    echo "ROWGEN REFUSE step $n: '| grep -q' (use: grep -q PAT < file, or a captured file)"; bad=1; fi
  s="$lbl|$cmd"
  # the exact transform queue-T-l9.sh applies, with the slot's TL/A4; the result must be the intended command
  got=$(TL=$TLV A4=$A4V; eval "echo \"$s\"" 2>&1)
  want=${s//\$\{TL\}/$TLV}; want=${want//\$TL/$TLV}; want=${want//\$\{A4\}/$A4V}; want=${want//\$A4/$A4V}
  if [ "$got" != "$want" ]; then echo "ROWGEN REFUSE step $n: the eval changes it"; echo "  want: $want"; echo "  got:  $got"; bad=1; continue; fi
  steps+=("$s"); printf 'ROWGEN STEP %d (after eval, as the host runs it in backend/):\n  %s\n' "$n" "$got"
done < "$F"
[ $n -ge 1 ] || { echo "ROWGEN REFUSE: no steps in $F"; exit 2; }
[ $bad = 0 ] || { echo "ROWGEN REFUSED: nothing launched"; exit 3; }
export L9_ROWGEN=$(printf '%s\n' "${steps[@]}" | sha256sum | cut -c1-64)
echo "ROWGEN OK tag=$TS-${H:0:8} steps=${#steps[@]} token=${L9_ROWGEN:0:12} mode=$([ -n "$NOW" ] && echo "now slot $NOW" || echo when-free)"
[ $DRY = 1 ] && { echo "ROWGEN DRY: not launched"; exit 0; }
if [ -n "$NOW" ]; then (cd "$RR" && bash queue-T-l9.sh "$TS" "$H" "$NOW" "${steps[@]}")
else nohup setsid bash "$HERE/launch-when-free.sh" "$TS" "$H" "${steps[@]}" >> "$HERE/lwf.log" 2>&1 < /dev/null &
  echo "ROWGEN QUEUED when-free (pid $!): see $HERE/lwf.log"; fi
