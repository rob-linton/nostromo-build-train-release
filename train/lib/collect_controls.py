"""collect_controls: the train's operator-visible switches, recorded when they change.

A measurement is only readable beside the settings in force when it was taken (the picker's order flag, the cap on full
test-suite rows, the load hold, batching, the union waiter, the reaper's mode). Each round this reads each switch file's
presence and first line and emits control.changed when either differs from the last round. The first pass records the
state as it found it (control.state), not as a change.
"""
import os

import trainlib as T

FILES = {
    "PICKER-ORDERED": os.path.join(T.RR, "PICKER-ORDERED"), "TL-CAP": os.path.join(T.RR, "TL-CAP"),
    "LOAD-HOLD": os.path.join(T.RR, "LOAD-HOLD"), "MAIN-BATCH-ON": os.path.join(T.RR, "MAIN-BATCH-ON"),
    "MAIN-CHAIN-ON": os.path.join(T.RR, "MAIN-CHAIN-ON"), "SLOTPICK-PAUSE": os.path.join(T.RR, "SLOTPICK-PAUSE"),
    "SLOTPICK-AVOID": os.path.join(T.RR, "SLOTPICK-AVOID"), "SLOT-EXCLUSIVE": os.path.join(T.RR, "SLOT-EXCLUSIVE"),
    "UNION-WAIT-ON": os.path.join(T.UNION, "UNION-WAIT-ON"), "LAYER-NOT-BEFORE": os.path.join(T.STAGE89, "after-cut", "LAYER-NOT-BEFORE"),
    "REAPER-MODE": os.path.join(T.STATE, "REAPER-MODE"), "REAPER-OFF": os.path.join(T.STATE, "REAPER-OFF"),
    "REAPER-NEVER": os.path.join(T.STATE, "REAPER-NEVER"),
    "PICK-CHARGE-BY-KIND": os.path.join(T.RR, "PICK-CHARGE-BY-KIND"), "PICK-GAP": os.path.join(T.RR, "PICK-GAP"),
    "PICK-LOAD-WEIGHT": os.path.join(T.RR, "PICK-LOAD-WEIGHT"),
}


def read(path):
    try:
        with open(path, errors="replace") as f:
            data = f.read(4000)
    except OSError:
        return "absent"
    lines = [l for l in data.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return "present: " + (" | ".join(lines)[:160] if lines else "(empty)")


def collect(c, ctx):
    first = T.kv_get(c, "controls.seen") is None
    for name, path in FILES.items():
        now = read(path)
        old = T.kv_get(c, "control." + name)
        if old == now:
            continue
        T.kv_set(c, "control." + name, now)
        if first or old is None:
            T.emit(c, "control.state", name, value=now)
        else:
            T.emit(c, "control.changed", name, was=old, now=now)
    T.kv_set(c, "controls.seen", "1")
