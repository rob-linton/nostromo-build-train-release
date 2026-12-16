#!/usr/bin/env bash
# api-fold-ci-run.sh: run one ci.yml shard of the folded sample_project-api tests, ONE test file per process.
#
# In plain English: sample_project-api's test files are compiled into a few test programs (tests/fold/groups.tsv).
# This builds the shard's programs once, then runs each file's tests on their own (`<program> -- <stem>::`), so one
# file's environment variables and statics never meet another's in a process, exactly as when every file was its own
# binary. Each file runs the program cargo just built directly (its path from the build's JSON), in the package's
# directory with the CARGO_* variables `cargo test` sets, after the `     Running <source> (<binary>)` line cargo would
# print: the same process and output per file, without a cargo start-up and fingerprint check per file (XO speed job,
# 14 Dec). Before each file it prints `=== fold stem <stem> <program> ===`, which scripts/ci-test-baseline-grade.py
# and scripts/ci-shard-measure.py read to name the file. With --stems, a named file that runs 0 tests fails (exit 4,
# a FOLD-ZERO line): a named file is evidence only when it ran something.
#
#   api-fold-ci-run.sh --features <list> --programs "<program> ..." --map <api-test-fold.py map output> [--lib] [--locked]
#   api-fold-ci-run.sh --features <list> --stems "<file stem> ..." [--map <map>] [--locked]
#       [--manifest-path <backend/Cargo.toml>] [--libtest "<more libtest args, e.g. --ignored --nocapture>"]
#
# --programs runs every file of those programs (ci.yml). --stems runs only the named files (a train row or gate
# that used to say `--test <stem>`); without --map it writes the map itself with scripts/api-test-fold.py.
#
# Run it from backend/, inside scripts/test-lane.sh (one lane for the whole shard, as before the fold). Output goes
# to stdout. Exit: 0 all green; otherwise the first non-zero cargo exit (a build failure stops before any run);
# 2 = bad arguments, a program with no file in the map, or a built program the build's JSON names no binary for;
# 3 = the BUILT fold map (the generator's) differs from api-test-fold.py's map, or could not be read (FOLD-PARITY lines
# say which), checked right after the build; 4 = a --stems file ran 0 tests (and nothing else failed first).
set -uo pipefail

FEATURES="" PROGRAMS="" STEMS="" MAP="" LIB=() LOCKED=() XTRA=()
while [ $# -gt 0 ]; do
  case "$1" in
    --features) FEATURES="$2"; shift 2 ;;
    --programs) PROGRAMS="$2"; shift 2 ;;
    --map) MAP="$2"; shift 2 ;;
    --stems) STEMS="$2"; shift 2 ;;
    --lib) LIB=(--lib); shift ;;
    --locked) LOCKED+=(--locked); shift ;;
    --manifest-path) LOCKED+=(--manifest-path "$2"); shift 2 ;;
    --libtest) read -ra XTRA <<< "$2"; shift 2 ;;
    *) echo "api-fold-ci-run.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done
FOLD_PY="$(dirname "$0")/api-test-fold.py"
FOLD_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
JSON=$(mktemp) || exit 2
BINS=$(mktemp) || exit 2
OUT=$(mktemp) || exit 2
TMPMAP=""
trap 'rm -f "$JSON" "$BINS" "$OUT" ${TMPMAP:+"$TMPMAP"}' EXIT
if [ -n "$STEMS" ] && [ -z "$MAP" ]; then
  TMPMAP=$(mktemp) || exit 2
  MAP="$TMPMAP"
  python3 "$FOLD_PY" --root "$FOLD_ROOT" map > "$MAP" || { echo "api-fold-ci-run.sh: api-test-fold.py map failed" >&2; exit 2; }
fi
[ -n "$FEATURES" ] && [ -r "$MAP" ] && { [ -n "$PROGRAMS" ] || [ -n "$STEMS" ]; } && ! { [ -n "$PROGRAMS" ] && [ -n "$STEMS" ]; } \
  || { echo "api-fold-ci-run.sh: need --features, one of --programs or --stems, and a readable --map" >&2; exit 2; }
if [ -n "$STEMS" ]; then
  for s in $STEMS; do
    p=$(awk -F'\t' -v s="$s" '$1 == s { print $2 }' "$MAP")
    [ -n "$p" ] || { echo "api-fold-ci-run.sh: $s is not a sample_project-api test file in $MAP" >&2; exit 2; }
    case " $PROGRAMS " in *" $p "*) ;; *) PROGRAMS="$PROGRAMS $p" ;; esac
  done
fi

TESTS=()
for p in $PROGRAMS; do
  awk -F'\t' -v p="$p" '$2 == p { n++ } END { exit n ? 0 : 1 }' "$MAP" || { echo "api-fold-ci-run.sh: program $p has no file in $MAP" >&2; exit 2; }
  TESTS+=(--test "$p")
done

echo "=== fold build: ${PROGRAMS} ${LIB[*]+${LIB[*]}} ==="
# The JSON stream (stdout) goes to a file for the parity check; diagnostics and progress still print to stderr.
cargo test ${LOCKED[@]+"${LOCKED[@]}"} -p sample_project-api --features "$FEATURES" --no-run ${LIB[@]+"${LIB[@]}"} ${TESTS[@]+"${TESTS[@]}"} \
  --message-format=json-render-diagnostics </dev/null > "$JSON"
rc=$?
[ "$rc" -eq 0 ] || exit "$rc"
# L9 R5: the programs just built hold exactly the files api-test-fold.py assigns them (the full map, every build).
python3 "$FOLD_PY" --root "$FOLD_ROOT" parity --cargo-json "$JSON" || exit 3

# Each built program's binary, source and package directory, from the build's own JSON: "<program>\t<binary>\t<source
# relative to the package>\t<package dir>\t<package name>\t<package version>", and the `Running` path as cargo shows
# it (relative to this directory when the binary is under it).
python3 - "$JSON" "$PWD" > "$BINS" <<'PY' || { echo "api-fold-ci-run.sh: could not read the built programs from the build's JSON" >&2; exit 2; }
import json, os, sys
cwd = sys.argv[2].rstrip("/") + "/"
for line in open(sys.argv[1]):
    try:
        m = json.loads(line)
    except ValueError:
        continue
    t = m.get("target") or {}
    if m.get("reason") != "compiler-artifact" or "test" not in t.get("kind", []) or not m.get("executable"):
        continue
    if not (m.get("profile") or {}).get("test"):
        continue
    pkg_dir = os.path.dirname(m["manifest_path"])
    exe = m["executable"]
    shown = exe[len(cwd):] if exe.startswith(cwd) else exe
    pid = m.get("package_id", "")
    # package_id: "path+file:///.../sample_project-api#0.1.0" (or the older "name version (source)").
    ver = pid.rsplit("#", 1)[-1].rsplit("@", 1)[-1] if "#" in pid else (pid.split(" ")[1] if " " in pid else "")
    print("\t".join([t["name"], exe, os.path.relpath(t["src_path"], pkg_dir), pkg_dir, "sample_project-api", ver, shown]))
PY

# FOLD_FRESH_DB=1: every file starts on the lane's freshly migrated database, not on what the file before it left.
# The files of a shard share one lane database. A file that empties `users` and adds its own user leaves the next
# one's /init answering "already set up" with no `admin` to log in as (16 Dec 2026, shard 4: 11 tests). The copy is
# taken here, before any test has run, and restored before each file.
FRESH_DB="" FRESH_TPL=""
fresh_sql() { psql "${DATABASE_URL%/*}/postgres" -v ON_ERROR_STOP=1 -q "$@"; }
if [ "${FOLD_FRESH_DB:-}" = 1 ]; then
  FRESH_DB="${DATABASE_URL##*/}"; FRESH_DB="${FRESH_DB%%\?*}"; FRESH_TPL="${FRESH_DB}_tpl"
  case "$FRESH_DB" in sample_project_test_l[0-9]*) ;; *) echo "api-fold-ci-run.sh: FOLD_FRESH_DB needs a test-lane database, not '$FRESH_DB'" >&2; exit 2 ;; esac
  fresh_sql -c "DROP DATABASE IF EXISTS $FRESH_TPL" -c "CREATE DATABASE $FRESH_TPL TEMPLATE $FRESH_DB" \
    || { echo "api-fold-ci-run.sh: could not copy the migrated database" >&2; exit 2; }
  trap 'rm -f "$JSON" "$BINS" "$OUT" ${TMPMAP:+"$TMPMAP"}; fresh_sql -c "DROP DATABASE IF EXISTS $FRESH_TPL" || true' EXIT
fi
fresh_db() {
  [ -n "$FRESH_DB" ] || return 0
  fresh_sql -c "DROP DATABASE IF EXISTS $FRESH_DB WITH (FORCE)" -c "CREATE DATABASE $FRESH_DB TEMPLATE $FRESH_TPL" \
    || { echo "api-fold-ci-run.sh: could not restore a fresh database" >&2; exit 2; }
}

if [ -n "${LIB[0]+x}" ]; then
  cargo test ${LOCKED[@]+"${LOCKED[@]}"} -p sample_project-api --features "$FEATURES" --no-fail-fast --lib -- --test-threads=1 </dev/null
  r=$?; [ "$r" -ne 0 ] && [ "$rc" -eq 0 ] && rc=$r
fi

for p in $PROGRAMS; do
  while IFS=$'\t' read -r stem prog _feats skips; do
    [ "$prog" = "$p" ] || continue
    if [ -n "$STEMS" ]; then case " $STEMS " in *" $stem "*) ;; *) continue ;; esac; fi
    SKIP=()
    if [ "$skips" != "-" ]; then
      IFS=',' read -ra others <<< "$skips"
      for o in "${others[@]}"; do SKIP+=(--skip "$o::"); done
    fi
    IFS=$'\t' read -r _p exe src pkgdir pkgname pkgver shown < <(awk -F'\t' -v p="$prog" '$1 == p' "$BINS" | head -n 1)
    [ -n "${exe:-}" ] && [ -x "$exe" ] || { echo "api-fold-ci-run.sh: the build named no binary for $prog" >&2; exit 2; }
    fresh_db
    echo "=== fold stem $stem $prog ==="
    # cargo's own status line, on stderr as cargo prints it; the program's stdout and stderr go where they went.
    echo "     Running $src ($shown)" >&2
    ( cd "$pkgdir" && CARGO_MANIFEST_DIR="$pkgdir" CARGO_PKG_NAME="$pkgname" CARGO_PKG_VERSION="$pkgver" \
        "$exe" --test-threads=1 ${XTRA[@]+"${XTRA[@]}"} "$stem::" ${SKIP[@]+"${SKIP[@]}"} </dev/null ) | tee "$OUT"
    r=${PIPESTATUS[0]}; [ "$r" -ne 0 ] && [ "$rc" -eq 0 ] && rc=$r
    if [ -n "$STEMS" ] && [ "$r" -eq 0 ] && grep -qE '^running 0 tests$' "$OUT"; then
      echo "FOLD-ZERO $stem $prog: the named file ran 0 tests"
      [ "$rc" -eq 0 ] && rc=4
    fi
  done < "$MAP"
done
exit "$rc"
