# L6 3 Dec (XO): move queued rows (args = tags) to the slot slotpick picks, in the prio lane, via mover move() (copy first,
# cancel after lock). A gate row whose record lost GATEROW_PRE gets the interim env back (XO interim rule).
import importlib.util, json, sys, os
TAGS = sys.argv[1:]
sp = importlib.util.spec_from_file_location("sm", "/var/tmp/example-lane/rr/slot-mover.py"); sm = importlib.util.module_from_spec(sp)
sys.argv = ["x"]; sp.loader.exec_module(sm)
os.environ["SLOTPICK_HOLD_WAIT_S"] = "0"
PRE = "GATEROW_PRE='env -u RUST_TEST_THREADS -u CHECK_TESTS_LANE_BATCH bash /home/builduser/review_lane/tools/keep-tmp.sh ' "
for t in TAGS:
    rec = json.load(open(f"/var/tmp/example-lane/rr/launch/{t}.json"))
    st = sm.poll_states([t]).get(t); print(t, "state", st, flush=True)
    if st != "QUEUED": continue
    s, n = sm.pick_empty(rec.get("heavy", "0"), rec["script"]); print(t, "pick", s, n, flush=True)
    if not s or s == t.rsplit("-", 1)[-1]: print(t, "no other slot: stays"); continue
    env = "BUILD_TRAIN_LANE=prio SLOTPICK_HOLD_WAIT_S=0 " + rec["env"]
    if rec["script"].endswith("queue-X-gaterow.sh") and "GATEROW_PRE" not in env: env = PRE + env
    if sm.poll_states([t]).get(t) != "QUEUED": print(t, "started before launch: no move"); continue
    print(t, sm.move(dict(rec, env=env), s), flush=True)
