set -u; RR=/var/tmp/example-lane/rr; G=/home/reviewer/src/sample_project6; SIGNER=/dev/null; RS=/nonexistent
# S13.19 (L6 14 Dec): the paths that trigger T:agent-eval-py (step (f)); the step itself is rr/aev-step.txt (@H8@ = head8).
AEV_RE='^(backend/crates/sampleci-agent/src/(engine|runner|instructions|effort|contract)\.rs|backend/crates/sampleci-agent/src/bin/|backend/crates/sample_project-inference/src/adapters/common\.rs|backend/crates/sampleci-mcp/skills/|tools/agent-eval/)'
AEV_FILE=${AUTOONE_AEV_FILE:-$RR/aev-step.txt}
ci_need() { python3 -I -c '
import ast, re, sys
R = {"RUST_RE": r"""(\.rs$|(^|/)Cargo\.(toml|lock)$|^rust-toolchain|^backend/|^\.github/workflows/ci\.yml$|^scripts/check-test-lane-coverage\.py$)""",
     "DART_RE": r"""(\.dart$|(^|/)pubspec\.(yaml|lock)$|^frontend/|^packages/|(^|/)analysis_options\.ya?ml$|^\.github/workflows/ci\.yml$)"""}
src = "copy"
try:
    got = {}
    for n in ast.walk(ast.parse(open(sys.argv[1]).read())):
        if (isinstance(n, ast.Assign) and len(n.targets) == 1 and getattr(n.targets[0], "id", None) in R and isinstance(n.value, ast.Call)
                and n.value.args and isinstance(n.value.args[0], ast.Constant) and isinstance(n.value.args[0].value, str)):
            got[n.targets[0].id] = n.value.args[0].value
    if set(got) == set(R):
        R, src = got, "poster"
except Exception:
    pass
fl = [l for l in sys.stdin.read().split("\n") if l]
rust = any(re.search(R["RUST_RE"], f) for f in fl); dart = any(re.search(R["DART_RE"], f) for f in fl)
print("rust=%d dart=%d src=%s" % (rust, dart, src))' "${AUTOONE_POSTER:-/home/reviewer/src/build-train/train/bin/ci-status-post.py}"; }
steps() {  # steps <PR> <head40> <base-ref>: the l6one steps, one per line (empty = none)
  local p=$1 H=$2 b=$3 mb fl nf nc
  mb=$(git -C "$G" merge-base "$b" "$H" 2>/dev/null) || return 2
  fl=$(git -C "$G" diff --name-only "$mb" "$H" 2>/dev/null) || return 2
  hv() { [[ " ${AUTOONE_HAVE:-} " == *" $1 "* ]]; }
  cn=$(ci_need <<< "$fl")   # v10: the poster's RUST_RE / DART_RE decide (v5-v9 used .rs only and frontend/*.dart|pubspec only)
  [[ " $cn " == *" rust=1 "* ]] && ! hv rustfmt && echo "T:rustfmt|cargo fmt --all -- --check"
  if [[ " $cn " == *" dart=1 "* ]] && ! hv flutter-analyze; then x=$(fa_literal); [ -n "$x" ] && echo "$x" || echo "AUTOONE-ERROR T:flutter-analyze: /tmp/lane_six/s-ci-rffa.txt line 2 missing or not the signer's CI_SUB_STEPS literal"; fi
  [[ " $cn " == *" rust="* ]] || echo "AUTOONE-ERROR could not classify the changed paths (ci_need gave: ${cn:-nothing})"
  grep -q '^frontend/' <<< "$fl" && ! hv frontend-unit && echo "$FEU"
  nc=; hv named || nc=$(NAMED_COVER_LOG=${NAMED_COVER_LOG:-/dev/null} timeout 300 python3 -I "$RR/named-cover.py" "$p" "$H" "$b" 2>/dev/null)
  nf="$RS/$p-${H:0:4}.named"
  if hv named; then :
  elif [ -s "$nf" ]; then grep -E '^T:' "$nf" | { if [ -e "${CLIPPY_AT_CUT_FILE:-$RR/CLIPPY-AT-CUT}" ]; then grep -v '^T:clippy-'; else cat; fi; } | grep -vE '^T:(frontend|chat)-named-tests\|'
  else grep -E '^T:' <<< "$nc" | grep -vE '^T:(frontend|chat)-named-tests\|'; fi
  if grep -q '^chat/' <<< "$fl"; then hv analyze || echo "$CHA"; grep -E '^T:chat-named-tests\|' <<< "$nc"; fi
  # (f) S13.19 (L6 14 Dec, XO order): the agent eval set runs when the PR edits the engine, the instructions (system prompt),
  # the runner, or a file the eval itself reads (effort.rs, contract.rs, the inference adapters' common.rs, sampleci-mcp skills,
  # tools/agent-eval/). rr/moved-to-cut.txt strips the same step from any row whose PR edits none of them (same globs).
  if grep -qE "$AEV_RE" <<< "$fl" && ! hv agent-eval-py; then
    if [ -s "$AEV_FILE" ]; then sed "s/@H8@/${H:0:8}/" "$AEV_FILE" | grep -m1 '^T:agent-eval-py|'; else echo "AUTOONE-ERROR T:agent-eval-py: $AEV_FILE missing"; fi; fi
  return 0; }
# ---- v9 (STAGED) ------------------------------------------------------------------------------------------------------------
# why_read <PR> <head40>: the signer's own grade of this head, every reason. Lines: "LOOK ok|fail <why>", "WHY <reason>" (all of
# why[], in order), "KEPT <gate> <why>" (its GATE-PER-PR notes), "FGM <json>" (its fgmissing rows). AUTOONE_WHY_CMD (tests) replaces it.
