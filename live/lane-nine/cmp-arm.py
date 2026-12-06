# cmp-arm.py (L9, S8.9): compare a parallel (private-/tmp) arm with L6's serial arm of the same head, per gate:
# rc, and for a failing gate its failure lines (FAIL/ERROR/RED/not ok/Traceback..., normalised: tmp paths, hex, numbers).
# usage: cmp-arm.py <serial-res.json> <parallel-res.json>  -> exit 1 on any difference or missing gate.
import json, re, sys
def norm(tail):
    out = []
    for l in tail.splitlines():
        if re.search(r"FAIL|ERROR|Error|RED|not ok|Traceback|refus|DANGLING|MISSING|panicked", l):
            l = re.sub(r"/(tmp|var/tmp|dev/shm|home/builder)/[^\s:'\"]*", "<path>", l)
            l = re.sub(r"\b[0-9a-f]{7,40}\b", "<hex>", l); l = re.sub(r"\d+(\.\d+)?", "<n>", l)
            out.append(l.strip())
    return out
a = {g["key"]: g for g in json.load(open(sys.argv[1]))}; b = {g["key"]: g for g in json.load(open(sys.argv[2]))}
diff = 0
for k in sorted(set(a) | set(b)):
    if k not in a or k not in b: print("MISSING", "serial" if k not in a else "parallel", k); diff += 1; continue
    ra, rb = a[k]["rc"], b[k]["rc"]
    if ra != rb: print(f"DIFF rc serial={ra} parallel={rb} {k}\n  serial: {a[k]['tail'][-300:]!r}\n  parallel: {b[k]['tail'][-300:]!r}"); diff += 1
    elif ra != 0 and norm(a[k]["tail"]) != norm(b[k]["tail"]):
        print(f"DIFF failure-lines (rc {ra} both) {k}\n  serial: {norm(a[k]['tail'])[-3:]}\n  parallel: {norm(b[k]['tail'])[-3:]}"); diff += 1
fails = sum(1 for g in a.values() if g["rc"])
sa, sb = sum(g["secs"] for g in a.values()), sum(g["secs"] for g in b.values())
print(f"{'MATCH' if not diff else 'DIFFER'}: {len(a)} serial / {len(b)} parallel gates ({fails} failing in both, same lines), {diff} differences; gate-seconds serial {sa:.0f} parallel {sb:.0f}")
sys.exit(1 if diff else 0)
