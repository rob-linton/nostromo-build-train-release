#!/bin/bash
# test-slot-tier-trainowner.sh [slot_tier.py]: XO 2 Dec GO (tier gap). A main-based row the launcher tagged "train-owner" (env or
# argv --lane) ranks prio; a union stays union (above it); an integration-based train-owner row is unchanged; any other explicit
# lane is kept; an unset lane still classifies as before. Real shas in the sample_project6 clone (main-based: L1's DCC row 5f65902e;
# integration-based: integration tip ff829c9b). PRIO-PRS is an empty temp file so only the sha decides.
S=${1:-/var/tmp/example-lane/rr/slot_tier.py}; R=/home/reviewer/src/sample_project6
M=b4a1cd53cdd66dde700b9e99f872f2cd14e392e3; I=aca68d248c09417d0db408d624a376b66a17d5f4
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; : > "$T/prio"
SLOT_TIER_PRIO_FILE=$T/prio python3 - "$S" "$R" "$M" "$I" <<'PY'
import importlib.util, io, os, sys
S, R, M, I = sys.argv[1:5]
sp = importlib.util.spec_from_file_location("st", S); st = importlib.util.module_from_spec(sp); sp.loader.exec_module(st)
bad = 0
def run(env_lane, argv, sha):
    os.environ.pop("BUILD_TRAIN_LANE", None)
    if env_lane is not None: os.environ["BUILD_TRAIN_LANE"] = env_lane
    a = list(argv) + ["--sha", sha]; e = io.StringIO(); st.apply("rowtag", a, R, e)
    return os.environ.get("BUILD_TRAIN_LANE"), a, e.getvalue()
def ok(name, cond):
    global bad
    print(("PASS " if cond else "FAIL ") + name); bad += 0 if cond else 1
assert st.classify("x", M, R)[0] == "prio" and st.classify("x", I, R)[0] == "", "fixture shas no longer classify as expected"
env, a, e = run("train-owner", [], M)
ok("env train-owner + main-based -> prio (main tier)", env == "prio" and "was train-owner" in e)
env, a, e = run(None, ["--lane", "train-owner"], M)
ok("argv --lane train-owner + main-based -> argv and env prio", a[1] == "prio" and env == "prio")
env, a, e = run(None, ["--lane=train-owner"], M)
ok("argv --lane=train-owner + main-based -> --lane=prio", a[0] == "--lane=prio" and env == "prio")
env, a, e = run("union", [], M)
ok("union stays union (ranks above prio)", env == "union" and e == "")
env, a, e = run(None, ["--lane", "union"], M)
ok("argv union stays union", a[1] == "union" and env is None)
env, a, e = run("train-owner", [], I)
ok("integration-based train-owner is unchanged", env == "train-owner" and e == "")
env, a, e = run(None, ["--lane", "train-owner"], I)
ok("integration-based argv train-owner is unchanged", a[1] == "train-owner" and env is None)
env, a, e = run("chat", [], M)
ok("another explicit lane (chat) is kept", env == "chat")
env, a, e = run(None, [], M)
ok("unset lane + main-based -> prio (as before)", env == "prio")
env, a, e = run(None, [], I)
ok("unset lane + integration-based -> unset (as before)", env is None)
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-SLOT-TIER-TRAINOWNER PASS" || echo "TEST-SLOT-TIER-TRAINOWNER FAIL"; exit $r
