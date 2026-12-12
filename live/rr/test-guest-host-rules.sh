#!/bin/bash
# test-guest-host-rules.sh [autoarm.sh] [guest-intake.py] (L6 12 Dec; optimiser YES 04:1xZ): the guest-arm host rules.
# A guest head is never armed onto a host flagged HOST-STOPPED-<host> or listed in SLOTPICK-AVOID, and an arm marker or
# run-log ARM line naming a stopped host does not count as armed. Checks the LINES autoarm.sh runs (extracted from the file
# under test, so the old code can be run red) and guest-intake.py's own functions. Temp dirs only: no gh, no systemd, no
# host, and the real guest locks are never touched (lock paths are rewritten into the temp dir).
# In plain English: tests are never sent to a switched-off machine, and an arm that ran on one is redone on a live one.
set -u
AA=${1:-/var/tmp/example-lane/rr/autoarm/autoarm.sh}; GI=${2:-/var/tmp/example-lane/rr/guest-intake.py}
TD=$(mktemp -d); trap 'rm -rf "$TD"' EXIT; fails=0
ok() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1: got '$2' want '$3'"; fails=$((fails+1)); fi; }
export GUEST_HOST_STOPPED_DIR=$TD/hs GUEST_HOST_AVOID=$TD/avoid; mkdir -p $TD/hs
[ -f "$(dirname "$AA")/guest-host.sh" ] && . "$(dirname "$AA")/guest-host.sh"
# The two armed-check lines and the two host-loop lines, exactly as the file under test has them.
CHK=$(grep -A1 -E '^    \[ -e "\$mk" \]' "$AA")
LOOP=$(grep -A1 -E '^    gh_=; for hh in worker_a worker_b' "$AA" | sed "s#/tmp/l6-arm_worker-guest-#$TD/lock-#")
[ -n "$CHK" ] && [ -n "$LOOP" ] || { echo "FAIL: guest lines not found in $AA"; exit 1; }
armed_check() { local p=16307 h8=871fdc64 mk=$TD/marker HA=$TD out=SKIP
  for _ in 1; do eval "$CHK"; out=GO; done; echo $out; }
host_pick() { local gused= gh_=; for _ in 1; do eval "$LOOP"; done; echo "${gh_:-none}"; }
reset() { rm -f $TD/hs/* $TD/avoid $TD/marker $TD/run-16307-par.log; : > $TD/avoid; }

reset; echo worker_a > $TD/marker; touch $TD/hs/HOST-STOPPED-worker_a
ok "autoarm: marker on a STOPPED host = re-arm" "$(armed_check)" GO
reset; echo worker_b > $TD/marker
ok "autoarm: marker on a live host = skip" "$(armed_check)" SKIP
reset; echo worker_a > $TD/marker
ok "autoarm: marker on worker_a with NO flag = skip (as before)" "$(armed_check)" SKIP
reset; touch $TD/hs/HOST-STOPPED-worker_a; echo "ARM 16307 head=871fdc64 base=x host=worker-1 03:20:05Z" > $TD/run-16307-par.log
ok "autoarm: run-log ARM on a STOPPED host = re-arm" "$(armed_check)" GO
reset; echo "ARM 16307 head=871fdc64 base=x host=worker-2 04:12:30Z" > $TD/run-16307-par.log
ok "autoarm: run-log ARM on a live host = skip" "$(armed_check)" SKIP
reset; touch $TD/hs/HOST-STOPPED-worker_a
ok "autoarm host: worker_a flagged = worker_b" "$(host_pick)" worker_b
reset; echo worker_a > $TD/avoid
ok "autoarm host: worker_a in SLOTPICK-AVOID, not flagged = worker_b" "$(host_pick)" worker_b
reset; touch $TD/hs/HOST-STOPPED-worker_a; echo worker_b > $TD/avoid
ok "autoarm host: both excluded = none (wait)" "$(host_pick)" none
reset
ok "autoarm host: nothing excluded = worker_a (as before)" "$(host_pick)" worker_a

# guest-intake.py: its own functions, with its locks and paths pointed at the temp dir.
GI_OUT=$(GUEST_INTAKE_HOST_STOPPED_DIR=$TD/hs python3 -I - "$GI" "$TD" <<'EOF' 2>&1
import importlib.machinery as im, importlib.util as iu, sys, os
gi_path, td = sys.argv[1], sys.argv[2]
ld = im.SourceFileLoader("gi_t", gi_path); sp = iu.spec_from_loader("gi_t", ld); m = iu.module_from_spec(sp); ld.exec_module(m)
m.RR = td
m.free = lambda lock: True
m.open_by_any = lambda path: False
hs = os.path.join(td, "hs")
def clear():
    for f in os.listdir(hs): os.remove(os.path.join(hs, f))
    open(os.path.join(td, "SLOTPICK-AVOID"), "w").close()
def flag(h): open(os.path.join(hs, f"HOST-STOPPED-{h}"), "w").close()
def say(name, got, want): print(("PASS " if got == want else "FAIL ") + name + ("" if got == want else f": got {got!r} want {want!r}"))
mk = os.path.join(td, "mk")
islive = getattr(m, "marker_live", os.path.exists)
clear(); open(mk, "w").write("worker_a\n"); flag("worker_a")
say("intake: marker on a STOPPED host = not armed (re-arm)", islive(mk), False)
clear(); open(mk, "w").write("worker_b\n")
say("intake: marker on a live host = armed (skip)", islive(mk), True)
clear(); flag("worker_a")
say("intake host: worker_a flagged = worker_b", m.host_for_guest(), "worker_b")
clear(); open(os.path.join(td, "SLOTPICK-AVOID"), "w").write("worker_a\n")
say("intake host: worker_a in SLOTPICK-AVOID = worker_b", m.host_for_guest(), "worker_b")
clear(); flag("worker_a"); open(os.path.join(td, "SLOTPICK-AVOID"), "w").write("worker_b\n")
say("intake host: both excluded = None (wait)", m.host_for_guest(), None)
EOF
)
echo "$GI_OUT"; fails=$((fails + $(grep -c '^FAIL' <<< "$GI_OUT") + $(grep -cE 'Traceback|Error' <<< "$GI_OUT")))
echo "TEST-GUEST-HOST-RULES $([ $fails = 0 ] && echo PASS || echo "FAIL ($fails)")"; exit $((fails > 0))
