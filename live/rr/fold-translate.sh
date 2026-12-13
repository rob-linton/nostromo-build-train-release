# fold-translate.sh: SOURCED. The one L6 fold step translator (XO ruling 13 Dec; L6 owns it; gates L2's fold PR merge).
# In plain English: once sample_project-api's test files are folded into a few test programs (tests/fold/groups.tsv),
# a train step saying `cargo test -p sample_project-api --test <stem>` names a target that no longer exists. Every step
# writer calls l6_fold_tx at placement time, which rewrites such a command into one run per stem with L2's own
# rewriter (scripts/api-test-fold.py `args`, read FROM THE ROW'S SHA), each run preceded by its own marker command
# `echo "=== fold stem <stem> <program> ==="` (L9 signer shape). Pre-fold sha: every step is byte-identical.
#
#   l6_fold_tx <sha40> <step "T:<label>|<cmd>">   -> sets L6_FTX_STEP (the step to launch); rc 0, or rc 3 = refused
#        Messages on stderr: "FOLD-TX <label> <n> stems -> <programs>" per translated step, or
#        "FOLD-TX-REFUSED <reason>" (the caller prints ERROR and launches nothing). Coordinator 13 Dec: when a rewritten
#        command writes to a file, the step's own `grep -E "^ *Running ..." <file>` extract gets `^=== fold stem |` at the
#        start of its pattern (marker, Running, test result per stem in the row log); no such grep = no edit and a
#        "FOLD-TX-NOMARK <label>" line (the signer finds no marker: no credit).
#   l6_fold_map <sha40> <stem>...  -> stdout "FOLD-MAP PRE-FOLD <sha8>" (pre-fold, rc 0; keep --test <stem> as is), or one
#        "FOLD-MAP <stem> <program>" per stem (fold sha, rc 0), or "FOLD-MAP-REFUSED <reason>" (rc 3: unknown stem, map
#        failure, sha not in the clone after one fetch). Same cat-file, cache extract and map call as l6_fold_tx.
#        CLI (executed, not sourced; XO: one mapping for L9's union scripts): bash fold-translate.sh map <sha40> <stem>...
#   l6_fold_kind <sha40>      -> rc 0 fold sha, 1 pre-fold sha, 2 sha not in the local clone (one git cat-file call, cached)
#   l6_fold_wrap_q            -> wraps the slot q() already defined (call it right before the caller's q line, after any
#        `eval "$(declare -f q | sed ...)"`): q translates args 3.. with l6_fold_tx at arg 2's sha, sets
#        L6_KEEP_X='|^=== fold (stem |build: )' when a step holds `=== fold stem` or api-fold-ci-run, and on a refusal
#        prints "ERROR: ..." and returns 2 without launching.
#
# Order of checks (cheapest first): 1. a step that does not mention both sample_project-api and `--test <x>`/`--test=<x>`
# comes back unchanged with no process run; 2. one `git cat-file --batch-check` (the sha's commit and groups.tsv, one
# process, cached per sha) - a pre-fold sha comes back unchanged and the fold script is never run; 3. fold sha: python3 -I
# fold_translate.py with api-test-fold.py from the sha, --root = a per-sha extract of ONLY groups.tsv + tests/*.rs.
# A sha missing locally: one `git fetch -q origin <sha>` (L6_FOLD_FETCH=0: none), then refused if still missing.
# Env: L6_FOLD_GIT (repo, default /home/reviewer/src/sample_project6), L6_FOLD_CACHE (cache base, default
# /var/tmp/l6-fold-cache), L6_FOLD_PY (core, default next to this file).

L6_FTX_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

l6_fold_kind() {   # $1 = sha40
  local h=$1 g=${L6_FOLD_GIT:-/home/reviewer/src/sample_project6} o
  [[ "$h" =~ ^[0-9a-f]{40}$ ]] || return 2
  case " ${L6_FTX_KINDS:-} " in *" $h:0 "*) return 0;; *" $h:1 "*) return 1;; esac
  o=$(printf '%s^{commit}\n%s:backend/crates/sample_project-api/tests/fold/groups.tsv\n' "$h" "$h" | git -C "$g" cat-file --batch-check 2>/dev/null)
  if [ "$(sed -n 1p <<< "$o" | cut -d' ' -f2)" != commit ] && [ "${L6_FOLD_FETCH:-1}" = 1 ] && [ -z "${L6_FTX_FETCHED:-}" ]; then
    L6_FTX_FETCHED=1; git -C "$g" fetch -q origin "$h" </dev/null >/dev/null 2>&1
    o=$(printf '%s^{commit}\n%s:backend/crates/sample_project-api/tests/fold/groups.tsv\n' "$h" "$h" | git -C "$g" cat-file --batch-check 2>/dev/null)
  fi
  [ "$(sed -n 1p <<< "$o" | cut -d' ' -f2)" = commit ] || return 2
  if [ "$(sed -n 2p <<< "$o" | cut -d' ' -f2)" = blob ]; then L6_FTX_KINDS="${L6_FTX_KINDS:-} $h:0"; return 0; fi
  L6_FTX_KINDS="${L6_FTX_KINDS:-} $h:1"; return 1
}

l6_fold_root() {   # $1 = fold sha40; prints the per-sha cache dir (groups.tsv + tests/*.rs + scripts/api-test-fold.py)
  local h=$1 g=${L6_FOLD_GIT:-/home/reviewer/src/sample_project6} base=${L6_FOLD_CACHE:-/var/tmp/l6-fold-cache} d t
  d=$base/$h
  if [ ! -e "$d/.complete" ]; then
    mkdir -p "$base" || return 1
    t=$(mktemp -d "$base/.tmp.${h:0:8}.XXXXXX") || return 1
    if git -C "$g" archive "$h" -- backend/crates/sample_project-api/tests/fold/groups.tsv \
         ':(glob)backend/crates/sample_project-api/tests/*.rs' | tar -x -C "$t" \
       && mkdir -p "$t/scripts" && git -C "$g" show "$h:scripts/api-test-fold.py" > "$t/scripts/api-test-fold.py" \
       && [ -s "$t/backend/crates/sample_project-api/tests/fold/groups.tsv" ] && [ -s "$t/scripts/api-test-fold.py" ]; then
      touch "$t/.complete"; mv -T "$t" "$d" 2>/dev/null || rm -rf "$t"   # a racing writer won: use its copy
    else rm -rf "$t"; return 1; fi
  fi
  [ -e "$d/.complete" ] || return 1
  printf '%s' "$d"
}

l6_ftx_nx_ok() {   # $1 = sha40, $2 = command: 0 when every --test value is named binary(=x) in the same -E and a [[test]] name=x in sample_project-api/Cargo.toml at $1
  local h=$1 c=$2 e x n=0
  c=${c#*nextest-lanes.sh }; c=${c%% > *}   # only the nextest-lanes.sh invocation itself (up to its output redirect)
  e=$(grep -oE -- "-E '[^']*'" <<< "$c" | head -n 1); [ -n "$e" ] || return 1
  [ "$(grep -oE -- "-E '" <<< "$c" | wc -l)" = 1 ] || return 1
  for x in $(grep -oE -- '--test[= ][A-Za-z0-9_]+' <<< "$c" | sed -E 's/^--test[= ]//'); do
    n=$((n + 1)); grep -qF "binary(=$x)" <<< "$e" || return 1
    git -C "${L6_FOLD_GIT:-/home/reviewer/src/sample_project6}" show "$h:backend/crates/sample_project-api/Cargo.toml" 2>/dev/null | awk -v x="$x" '/^\[\[test\]\]/ {t = 1; next} /^\[/ {t = 0} t && $0 ~ "^name *= *\"" x "\"" {f = 1} END {exit !f}' || return 1
  done
  [ $n -ge 1 ] && [ "$(grep -cE -- '--test[= ]' <<< "$c")" -ge 1 ] && ! grep -qE -- '--test([^= A-Za-z0-9_]|$)' <<< "$c"
}

l6_fold_tx() {   # $1 = sha40, $2 = one step "T:<label>|<cmd>"; sets L6_FTX_STEP; rc 0 or 3
  local h=$1 s=$2 lb c d n rc e
  L6_FTX_STEP=$s
  # 1. no sample_project-api + --test mention: unchanged, no process run
  [[ "$s" == *sample_project-api* ]] || return 0
  [[ "$s" =~ --test[=[:space:]] ]] || return 0
  # 2. one cat-file: pre-fold sha = unchanged, the fold script never runs
  l6_fold_kind "$h"; rc=$?
  [ $rc = 1 ] && return 0
  [[ "$s" == T:*'|'* ]] && { lb=${s%%|*}; c=${s#*|}; } || { lb=T:?; c=$s; }
  # 2b. NEXTEST-TESTSEL (L6, staged 13 Dec; installs with signer .59): a nextest-lanes.sh step whose every `--test <x>` is a
  # binary(=<x>) of its own -E and a [[test]] this fold sha's sample_project-api Cargo.toml declares is already in this sha's form
  # (named-cover.py built it from this sha's fold map): unchanged. Anything else falls through to the refusal below.
  if [ $rc = 0 ] && [[ "$c" == *nextest-lanes.sh* ]] && l6_ftx_nx_ok "$h" "$c"; then return 0; fi
  [ $rc = 0 ] || { echo "FOLD-TX-REFUSED $lb: sha ${h:0:12} is not in the local clone ${L6_FOLD_GIT:-/home/reviewer/src/sample_project6}; cannot tell fold from pre-fold" >&2; return 3; }
  # 3. fold sha: translate with the sha's own rewriter
  d=$(l6_fold_root "$h") || { echo "FOLD-TX-REFUSED $lb: could not extract groups.tsv, tests/*.rs and api-test-fold.py at ${h:0:12}" >&2; return 3; }
  e=$(mktemp) || { echo "FOLD-TX-REFUSED $lb: no temp file" >&2; return 3; }
  n=$(printf '%s' "$c" | python3 -I "${L6_FOLD_PY:-$L6_FTX_DIR/fold_translate.py}" --script "$d/scripts/api-test-fold.py" --root "$d" --label "$lb" 2>"$e"; printf 'x%s' "$?")
  rc=${n##*x}; n=${n%x*}   # the x<rc> tail keeps a trailing newline of the command byte-exact and carries the core's status
  cat "$e" >&2
  if [ "$rc" != 0 ]; then grep -q '^FOLD-TX-REFUSED' "$e" || echo "FOLD-TX-REFUSED $lb: translator rc=$rc with no reason" >&2; rm -f "$e"; return 3; fi
  rm -f "$e"
  [ "$lb" = "T:?" ] && [[ "$s" != T:*'|'* ]] && L6_FTX_STEP=$n || L6_FTX_STEP="$lb|$n"
  return 0
}

l6_fold_wrap_q() {   # wrap the slot q() (see header); rc 1 when no q() is defined
  declare -F q >/dev/null || return 1
  declare -F l6_fold_q_orig >/dev/null && return 0
  eval "$(declare -f q | sed '1s/^q ()/l6_fold_q_orig ()/')"
  q() {
    local l6fq_t=$1 l6fq_h=$2 l6fq_s; shift 2
    local -a l6fq_x=()
    for l6fq_s in "$@"; do
      l6_fold_tx "$l6fq_h" "$l6fq_s" || { echo "ERROR: fold translation refused for $l6fq_t step ${l6fq_s%%|*} at ${l6fq_h:0:8} (FOLD-TX-REFUSED above); nothing launched"; return 2; }
      l6fq_x+=("$L6_FTX_STEP")
    done
    case "${l6fq_x[*]}" in *"=== fold stem"*|*api-fold-ci-run*) L6_KEEP_X='|^=== fold (stem |build: )';; esac
    l6_fold_q_orig "$l6fq_t" "$l6fq_h" "${l6fq_x[@]}"
  }
}

l6_fold_map() {   # $1 = sha40, $2.. = stems; see header
  local h=${1:-} d rc
  [ $# -gt 0 ] && shift
  [[ "$h" =~ ^[0-9a-f]{40}$ ]] || { echo "FOLD-MAP-REFUSED sha '${h:0:48}' is not 40 hex"; return 3; }
  l6_fold_kind "$h"; rc=$?
  [ $rc = 1 ] && { echo "FOLD-MAP PRE-FOLD ${h:0:8}"; return 0; }
  [ $rc = 0 ] || { echo "FOLD-MAP-REFUSED sha ${h:0:12} is not in the local clone ${L6_FOLD_GIT:-/home/reviewer/src/sample_project6} (after one fetch unless L6_FOLD_FETCH=0)"; return 3; }
  [ $# -gt 0 ] || { echo "FOLD-MAP-REFUSED no stem given"; return 3; }
  d=$(l6_fold_root "$h") || { echo "FOLD-MAP-REFUSED could not extract groups.tsv, tests/*.rs and api-test-fold.py at ${h:0:12}"; return 3; }
  local o; o=$(python3 -I "${L6_FOLD_PY:-$L6_FTX_DIR/fold_translate.py}" --script "$d/scripts/api-test-fold.py" --root "$d" --map "$@" </dev/null 2>/dev/null); rc=$?
  if [ $rc != 0 ]; then grep '^FOLD-MAP-REFUSED ' <<< "$o" || echo "FOLD-MAP-REFUSED map core rc=$rc with no reason"; return 3; fi
  printf '%s\n' "$o"
}

# executed (not sourced): the FOLD-MAP CLI
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  case "${1:-}" in
    map) shift; l6_fold_map "$@"; exit $? ;;
    *) echo "usage: bash ${0##*/} map <sha40> <stem>...   (or source it for l6_fold_tx / l6_fold_wrap_q)" >&2; exit 2 ;;
  esac
fi
