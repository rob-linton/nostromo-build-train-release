# L6 3 Dec 00:2xZ (XO + L4 order): move l4clgred-cd6fd32e-q off slot q, where it sat ahead of #85465's cover (one of the
# twelve), to the slot slotpick picks now; it lands at that queue's tail, so it is ahead of no twelve-fix row there.
import importlib.util, json, sys
sp = importlib.util.spec_from_file_location("sm", "/var/tmp/example-lane/rr/slot-mover.py"); sm = importlib.util.module_from_spec(sp)
sys.argv = ["x"]; sp.loader.exec_module(sm)
rec = json.load(open("/var/tmp/example-lane/rr/launch/l4clgred-cd6fd32e-q.json"))
st = sm.poll_states([rec["tag"]]).get(rec["tag"]); print("state", st)
if st != "QUEUED": sys.exit("not queued: no move")
s, n = sm.pick_empty(rec.get("heavy", "0"), rec["script"]); print("pick", s, n)
if not s or s == "q": sys.exit("no other slot picked: no move")
print(sm.move(rec, s))
