#!/bin/bash
# L8 5 Dec (observer 11:30 GUEST ROUTE (c)): the keys are data, never shell. Each gate token goes into the row's step text,
# so allowlist before anything runs (before slotdefault.sh picks a slot): head 40 hex; tagprefix [A-Za-z0-9_-]; gate list only "<top>/<path>.sh|.py" tokens, <top> one of scripts, Documentation, deploy, docs (L3 #85717, XO 5 Dec), .claude (the record of real keys, 48 h to 5 Dec 01:0xZ: stage-guest-l8-docs/RECORD-KEYS.txt),
# each with optional "+arg" parts of [A-Za-z0-9._=:,/-], one space apart, no "..". Anything else: ERROR ... refused, exit 2.
[[ "${1:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "ERROR gate key refused: head is not 40 hex"; exit 2; }
[[ "${2:-}" =~ ^[A-Za-z0-9_-]{1,64}$ ]] || { echo "ERROR gate key refused: tagprefix outside [A-Za-z0-9_-]"; exit 2; }
[[ "${3:-}" =~ ^(scripts|Documentation|deploy|docs|\.claude)/[A-Za-z0-9._/-]+\.(sh|py)(\+[A-Za-z0-9._=:,/-]+)*(\ (scripts|Documentation|deploy|docs|\.claude)/[A-Za-z0-9._/-]+\.(sh|py)(\+[A-Za-z0-9._=:,/-]+)*)*$ ]] && [[ "${3:-}" != *..* ]] \
  || { echo "ERROR gate key refused: the gate list is not scripts/, Documentation/, deploy/, docs/ or .claude/<path>.sh|.py tokens (allowed: letters, digits . _ / - and +args of . _ = : , / -)"; exit 2; }
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L6 2 Dec (XO ruling: a gate that cannot run in the arm runs where it can): run each named gate script with REAL cargo on a
# slot, one step each, serially, under the slot's own 6 h timeout; LOAD and STEPSECS printed. args: <head40> <tagprefix> "<gate scripts>".
# Gate scripts are repo paths (scripts/...). vector-wire gets DATABASE_URL on the slot's PG host; governance-safety-battery gets
# (L6 3 Dec, L8 #85229: check-day1-model-pack first builds sample_project-model-cli and gets SAMPLECI_MODEL_CLI, so its self-test can run)
# (L6 3 Dec, L8: test-build-update-iso gets SAMPLECI_CTL_TEST_BIN = sampleci-ctl's unit-test executable from cargo test --no-run, so its READER ARM runs)
# SAMPLECI_BATTERY_DB=1 + lanes 10-33 (its gate 5 / M4 makes its own test-lane DB; without the opt-in it is BLOCKED, L4 23:5xZ). Slot L6_SLOT.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; TP=${2:?tagprefix}; G=${3:?gate scripts}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
# L6 3 Dec 04:3xZ (XO, Captain's fix order): a tests-lane step runs only on a head that carries the observer's fix (#85235/#85236,
# the head's check-tests-lane.sh knows CHECK_TESTS_LANE_TEST_THREADS); on any other head the step is dropped (TL-NOFIX), never run,
# and a row left with no gate is not launched. L6_TL_NOFIX_OK=1 overrides (XO only).
case " $G " in *" scripts/check-tests-lane.sh "*|*" scripts/check-tests-lane.sh+"*) if [ "${L6_TL_NOFIX_OK:-0}" != 1 ]; then C6=/home/reviewer/src/sample_project6
  git -C $C6 cat-file -e "$H^{commit}" 2>/dev/null || timeout 120 git -C $C6 fetch -q origin "$H" 2>/dev/null
  if ! git -C $C6 show "$H:scripts/check-tests-lane.sh" 2>/dev/null | grep -q CHECK_TESTS_LANE_TEST_THREADS; then G2=
    for g in $G; do case "$g" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo "TL-NOFIX ${H:0:8} $g dropped: head lacks the tests-lane fix (#85235/#85236)";; *) G2="$G2 $g";; esac; done
    G=${G2# }; [ -n "$G" ] || { echo "TL-NOFIX ${H:0:8}: no gate left, nothing launched"; exit 0; }; fi; fi;; esac
# L6 6 Dec (XO + observer 22:00 AEDT; rr/tl-dup.sh): ONE tests-lane copy per head. A hand row (tag not cover*) drops its
# check-tests-lane step when a cover row of it at this head is RUNNING or GREEN; a cover row (cover*) drops it when a lane GATE row
# of it is. Red/killed/unreadable copies do not count. R37 is not exempt. A row left with no gate is not launched.
case " $G " in *" scripts/check-tests-lane.sh "*|*" scripts/check-tests-lane.sh+"*) . ./tl-dup.sh
  if l6_tl_dup "$H" "$TP"; then G2=; for g in $G; do case "$g" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo "TL-DUP ${H:0:8} $g dropped for $TP: a running/green copy exists";; *) G2="$G2 $g";; esac; done
    G=${G2# }; [ -n "$G" ] || { echo "TL-DUP ${H:0:8}: no gate left, nothing launched"; exit 0; }; fi;; esac
# L6 2 Dec 23:4xZ (XO MAJOR: check-tests-lane never finished; rc 124 = l5cg.sh TO=3600, and this row runs all steps under
# build_train REMOTE_RUN_TIMEOUT, default 21600 s): a row holding check-tests-lane gets 43200 s unless the caller set one.
# 23:5xZ: also vector-security-suites (7200 s alone) and any row of 6+ gates: the slot mover relaunches from the launch record
# without the caller env, so the cap must come from the row itself.
set -- $G; case " $G " in *check-tests-lane*|*check-vector-security-suites*) l6long=1;; *) [ $# -ge 6 ] && l6long=1 || l6long=0;; esac; set --
[ $l6long = 1 ] && { export BUILD_TRAIN_REMOTE_RUN_TIMEOUT=${BUILD_TRAIN_REMOTE_RUN_TIMEOUT:-43200}; echo "GATEROW-TIMEOUT ${BUILD_TRAIN_REMOTE_RUN_TIMEOUT}s (long row)"; }
# L6 4 Dec 10:2xZ (XO, observer ruling: #85638 lkrun red = port collision in the ephemeral range 32768-60999): until L1's
# script fix is on main, a row running test-lakekeeper-fips-runtime gets LK_RT_PG_PORT in 61000-65499 (it also uses +1, +2) via
# L6_STEP_ENV, env only. A caller's own LK_RT_PG_PORT wins. A mover relaunch re-runs this and draws a fresh port.
case " $G " in *test-lakekeeper-fips-runtime*) case " ${L6_STEP_ENV:-} " in *" LK_RT_PG_PORT="*) ;; *) L6_STEP_ENV="${L6_STEP_ENV:+$L6_STEP_ENV }LK_RT_PG_PORT=$((61000 + RANDOM % 4500))"; echo "GATEROW-LKPORT $L6_STEP_ENV";; esac;; esac
( . ./slot${L6_SLOT}-q.sh; P="$P|STEPSECS|LOAD|VERDICT|FAILED|COULD NOT LOOK|floor|^test result|PASS|FAIL|^GATEEV|^RCC-CONTEXTS-SHIPPED|^L6-LAKEKEEPER-BIN"
[ "${L6_GATEROW_CMDLINE:-0}" = 1 ] && P="$P|^GATE-CMD "   # L6 5 Dec (c): the row log keeps the GATE-CMD line (flag only)
# L6 5 Dec 01:0xZ (XO OK, L9 row-evidence fix; evidence only): the per-step result grep also keeps cargo's 'Running'/'Doc-tests' lines, so the signer can tie each 'test result' to its binary and crate (a green --all row then credits db/audit/iceberg). No test selection or verdict change.
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/grep -E -A4/grep -E -A6/; s/tail -n 8/tail -n 30/; s#grep -E '\''^test result'\'' /tmp/l6o#grep -E '\''^ *Running |^ *Doc-tests |^test result'\'' /tmp/l6o#')"
# L6 5 Dec (c; L9: exactly ONE GATE-CMD line per script per row): with the flag, the T: tail section of q() skips GATE-CMD
# lines (the P grep keeps the one line); without the flag q() is untouched.
if [ "${L6_GATEROW_CMDLINE:-0}" = 1 ]; then eval "$(declare -f q | sed 's#tail -n 30 \(/tmp/l6o[^;]*\);;#grep -av ^GATE-CMD \1 | tail -n 30;;#')"; fi
# L6 3 Dec (XO/observer, tests-lane batch trial): L6_STEP_ENV="K=V ..." is exported at the start of every step of this row
# (names [A-Z_][A-Z0-9_]*, values [A-Za-z0-9._/:-]*, anything else refuses the launch). L6_ prefix: the launch record keeps it.
# XO 2 Dec 06:3xZ (fix A): gate scripts call scripts/test-lane.sh themselves; without this they got its default 10-15 (6 lanes
# per host, 600 s) while slot test steps share 10-33. Each step exports the slot range; Milvus pre keeps its explicit 13-15.
l6se=; if [ -n "${L6_STEP_ENV:-}" ]; then [[ "$L6_STEP_ENV" =~ ^[A-Z_][A-Z0-9_]*=[A-Za-z0-9._/:-]*(\ [A-Z_][A-Z0-9_]*=[A-Za-z0-9._/:-]*)*$ ]] || { echo "ERROR L6_STEP_ENV refused: $L6_STEP_ENV"; exit 2; }
  l6se="export $L6_STEP_ENV; echo L6-STEP-ENV $L6_STEP_ENV; "; fi
A=(); for g in $G; do
  # L6 3 Dec 00:1xZ (XO: tests-lane --all on main): a token "scripts/x.sh+--a+--b" runs x.sh with args "--a --b"; the label
  # and GATEEV script stay x.sh. Args ride in the gate list (arg 3), so the launch record and a slot-mover relaunch keep them.
  ga=""; case "$g" in *+*) ga=" ${g#*+}"; ga=${ga//+/ }; g=${g%%+*};; esac
  pre=""; case "$g" in *check-vector-wire-conformance.sh) pre="env DATABASE_URL=postgresql://\$SAMPLECI_TEST_PG_HOST/postgres " ;; *milvus-pymilvus-e2e.sh) pre="env SAMPLECI_TEST_LANES=13-15 SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh " ;; *governance-safety-battery.sh) pre="env SAMPLECI_BATTERY_DB=1 SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800 " ;; *check-day1-model-pack.sh) pre="cargo build --locked -p sample_project-model-cli --bin sample_project-model >&2 && env SAMPLECI_MODEL_CLI=\${CARGO_TARGET_DIR:-target}/debug/sample_project-model " ;; *test-build-update-iso.sh) pre="env SAMPLECI_CTL_TEST_BIN=\$(cargo test --locked --manifest-path ../tools/sampleci-ctl/Cargo.toml --no-run 2>&1 | sed -n 's/^ *Executable unittests src\/main.rs (\(.*\))\$/\1/p' | tail -n 1) " ;; esac
  # L6 2 Dec (XO GO, gate-row evidence rule): the gate output goes to a file; l6-gateev.snip prints GATEEV lines over ALL of it
  # L6 2 Dec (XO GO (B), FSC band 1): GATEROW_PRE (e.g. "env FSL_LANE_LOCK=... ") is prepended to every gate command
  # XO 3 Dec 03:5xZ (observer 14:48): the gate's whole output is kept on the host in ~/review_lane/raw/gate-logs/ (the row keeps a
  # 30-line tail; a red tests-lane step had no failed test name on disk).
  # XO 3 Dec 03:1xZ: the per-slot band (LC_DB_PREFIX, own redis-server, own cargo/pending/FSL locks) now lives in every
  # slot*-q.sh q() (": XO-SLOT-BAND"), so every gate gets it, not only check-tests-lane.
  pre="${GATEROW_PRE:-}$pre"
  # L6 5 Dec 18:0xZ (XO GO): the build hosts have no gh, so check-required-contexts-are-produced.py always ended rc=2 there
  # (CANNOT DETERMINE = NO DATA). The dev box reads the live branch-protection contexts HERE, at launch, and ships them base64
  # in the step; the gate reads them through its own REQUIRED_CONTEXTS_JSON_FILE override (:152). A failed or malformed fetch
  # ships nothing: the step then runs exactly as before (rc=2, NO DATA). Every other gate's step text is unchanged.
  # L6_RCC_GH overrides the gh binary (tests only).
  l6rc=; case "$g" in *check-required-contexts-are-produced.py)
    if [ -z "${l6rcb+x}" ]; then l6rct=$(date -u +%FT%TZ)
      l6rcb=$(timeout 60 "${L6_RCC_GH:-gh}" api "repos/${SAMPLECI_PROTECTED_REPO:-ExampleOrg/sample_project}/branches/main/protection" --jq '.required_status_checks.contexts // []' 2>/dev/null \
        | python3 -I -c 'import json,re,sys,base64
d=json.loads(sys.stdin.read())
assert isinstance(d,list) and all(isinstance(c,str) and re.fullmatch(r"[A-Za-z0-9 ._()/:-]{1,120}",c) for c in d)
print(base64.b64encode(json.dumps(d).encode()).decode())' 2>/dev/null) || l6rcb=
      [[ "$l6rcb" =~ ^[A-Za-z0-9+/=]+$ ]] || l6rcb=
      if [ -n "$l6rcb" ]; then l6rcm="contexts fetched: $(echo "$l6rcb" | base64 -d)"; else l6rcm="fetch FAILED: nothing shipped, the gate stays NO DATA (rc=2)"; fi
      echo "$l6rct GATEROW-RCC ${TP}-${H:0:8} $l6rcm" >> gaterow-rcc.log; fi
    if [ -n "$l6rcb" ]; then l6rc="rcf=\$(mktemp); echo $l6rcb | base64 -d > \$rcf; echo RCC-CONTEXTS-SHIPPED fetched=$l6rct \$(cat \$rcf); "; pre="env REQUIRED_CONTEXTS_JSON_FILE=\$rcf $pre"; fi;;
  esac
  run=bash; case "$g" in *.py) run=python3;; esac  # L6 2 Dec: a .py gate runs under python3 (bash ../x.py failed #83784 debctl)
  # L6 4 Dec (XO item (3)): L6_GATEROW_ROOT_CWD=1 runs the gate itself from the repo root (env -C .., coreutils 9.4 on both hosts);
  # its wrappers (GATEROW_PRE, pre) and the GATEEV snippet still run from backend/. Unset or 0: the step text is byte-identical.
  gx="$run ../$g$ga"; [ "${L6_GATEROW_ROOT_CWD:-0}" = 1 ] && gx="env -C .. $run $g$ga"
  # L6 6 Dec (XO MAJOR, #85912): a tests-lane step diffs from the slot clone's origin/main, which only moved when something pushed it
  # (56 of 58 slot clones sat at 47a10ee9, 5 Dec 18:03Z; 14 tl rows since 06:00Z ran on a stale base, 4 of them WHOLE-backend only
  # because of it). Each slot clone's origin IS the host mirror ~/sample_project, which push-refs keeps at main: one local fetch of main
  # right before the step. A failed fetch leaves the ref as it was and says so; the step runs either way.
  l6mf=; case "$g" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) l6mf="git -c gc.auto=0 fetch -q origin +refs/heads/main:refs/remotes/origin/main 2>/dev/null && echo MAIN-FRESH origin/main=\$(git rev-parse --short=10 origin/main) || echo MAIN-FRESH-FAILED origin/main=\$(git rev-parse --short=10 origin/main 2>/dev/null); ";; esac
  # L6 5 Dec (XO, DoD-C1 item 1 (c); L9 credit needs the command): "GATE-CMD T:<label> <gate> <args>" goes into the row log
  # just before the gate runs, outside its output file.
  # Observer 15:57: GATE-CMD is printed ONLY on a new-style self-test row: the flag (set by whichever launcher answers the
  # signer's "gate=<script>+--self-test" need) AND a token whose args are EXACTLY --self-test. That step gets its own label
  # T:<name>+self-test (L9 gst v2), so it and the plain T:<name> row can stand at one head ("+" is in no gate path). Every
  # other step, flag or not (plain gates, a legacy +--self-test under its plain label, other args), is byte-identical.
  lb=$(basename $g .sh); l6gc=
  if [ "${L6_GATEROW_CMDLINE:-0}" = 1 ] && [ "$ga" = " --self-test" ]; then lb="$lb+self-test"; l6gc="echo GATE-CMD T:$lb $g$ga; "; fi
  # L6 5 Dec 20:2xZ (XO, no root): the pinned FIPS Lakekeeper lives at ~/review_lane/tools/lakekeeper-0.13.8 on each build host. Every
  # gate step exports LAKEKEEPER_BIN to it ONLY when that file is executable there and the caller set none; otherwise nothing changes.
  l6lk="if [ -z \"\${LAKEKEEPER_BIN:-}\" ] && [ -x \$HOME/review_lane/tools/lakekeeper-0.13.8 ]; then export LAKEKEEPER_BIN=\$HOME/review_lane/tools/lakekeeper-0.13.8; echo L6-LAKEKEEPER-BIN \$LAKEKEEPER_BIN; fi; "
  # L6 6 Dec 07:5xZ (XO GO, -54 host owner; #85835/#85836): ONE gate only, scripts/test-monitoring-vector-targets.sh, gets the pinned
  # promtool/amtool already on each build host (~/review_lane/tools/monitoring-bin, prometheus 2.53.2 / alertmanager 0.27.0, the versions
  # deploy/sampleci/monitoring pins) first on PATH, ONLY when both files hash to -54's verified sha256; otherwise the step prints COULD NOT LOOK
  # and exits 3 (NO DATA) without running the gate. Nothing fetched or written on the host. Every other gate: l6mon empty, step text unchanged.
  l6mon=; [ "$g" = scripts/test-monitoring-vector-targets.sh ] && l6mon="M=\$HOME/review_lane/tools/monitoring-bin; if [ \"\$(sha256sum < \$M/promtool 2>/dev/null | cut -c1-64)\" = 0000000000000000000000000000000000000000000000000000000000000000 ] && [ \"\$(sha256sum < \$M/amtool 2>/dev/null | cut -c1-64)\" = 0000000000000000000000000000000000000000000000000000000000000000 ]; then export PATH=\"\$M:\$PATH\"; echo L6-MONITORING-BIN LOADED \$M promtool+amtool sha256 match; else echo L6-MONITORING-BIN NOT LOADED: COULD NOT LOOK, promtool/amtool sha256 mismatch or missing in \$M: NO DATA; exit 3; fi; "
  l6st=; case "$(basename "$g")" in test-*) l6st="unset CHECK_TESTS_LANE_BATCH RUST_TEST_THREADS LC_DB_PREFIX CARGO_TARGET_DIR; ";; esac   # L6 2 Dec 09:3xZ (XO): +LC_DB_PREFIX CARGO_TARGET_DIR (test-ci-isolated-test-runner failed 10+1 arms on the slot values). L6 2 Dec: a self-test asserts the gate DEFAULTS (test-check-tests-lane wants --batch 25); the slot-wide batch-100 export must not reach it
  A+=("T:$lb|( export SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800; ${l6lk}${l6mon}${l6st}${l6se}echo LOAD-START \$(cut -d' ' -f1-3 /proc/loadavg); t0=\$(date +%s); o=\$(mktemp); ${l6rc}${l6gc}${l6mf}${pre}$gx > \$o 2>&1; r=\$?; cat \$o; G=$g; $(cat /var/tmp/example-lane/rr/l6-gateev.snip); mkdir -p \$HOME/review_lane/raw/gate-logs; cp \$o \$HOME/review_lane/raw/gate-logs/${TP}-${H:0:8}-\$(basename $g .sh)-\$(date -u +%H%M%S).log 2>/dev/null; echo GATE-LOG-KEPT \$HOME/review_lane/raw/gate-logs/${TP}-${H:0:8}-\$(basename $g .sh); rm -f \$o; echo STEPSECS=\$(( \$(date +%s)-t0 )) LOAD-END \$(cut -d' ' -f1-3 /proc/loadavg); exit \$r )")
done
q ${TP}-${H:0:8}-${L6_SLOT} $H "${A[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^TL-DUP '
)
