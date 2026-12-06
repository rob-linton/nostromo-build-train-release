"""Train-owner hold list (XO K0 ruling, corrected 2026-10-27 ~12:5xZ). Prints the branches the next train must hold:
  - PR/ice-l4-s3-c036-view-allowlist (#8139, XO hold) while it is selected;
  - PR/ice-l1-claude-md-node_d-vm-traps (#8649, XO 20:31 ruling: out of the train) while it is selected;
  - any selected member whose newest line has a WHOLE-CRATE test step (no --test/--lib/--doc) for `sample_storage-api`, or for
    a crate with NO measured peak, or whose measured peak is >= 60 GB (the train's floor).
Measured peaks come from the train logs themselves: a whole-crate step's START line paired with that step's TRIM size.
Usage: whole-crate-holds.py <runner build_train.py>   (stdout: space-separated branches; stderr: one reason per hold)
"""
import glob, importlib.util, os, re, sys

s = importlib.util.spec_from_file_location("bt", sys.argv[1])
m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
WHOLE = lambda t: not re.search(r"(^|\s)(--test|--lib|--doc)(\s|=|$)", t)

def crate_of(t):
    mm = re.search(r"(?:^|\s)-p\s+([A-Za-z0-9_-]+)", t)
    if mm:
        return mm.group(1)
    mm = re.search(r"--manifest-path\s+(\S+)/Cargo\.toml", t)
    return os.path.basename(mm.group(1)) if mm else None

peaks = {}
for log in glob.glob(os.path.join(m.RESULTS, "train-*.log")):
    start = {}
    for line in open(log, errors="replace"):
        a = re.match(r"\[[0-9:Z]+\] STEP (\S+) START: .*?cargo test (.*)$", line)
        if a and WHOLE(a.group(2)) and crate_of(a.group(2)):
            start[a.group(1)] = crate_of(a.group(2))
        b = re.match(r"\[[0-9:Z]+\] TRIM (\S+?): removed \d+ test executable\(s\), ([0-9.]+) GB", line)
        if b and b.group(1) in start:
            c = start[b.group(1)]
            peaks[c] = max(peaks.get(c, 0.0), float(b.group(2)))
XO_HOLDS = {"PR/ice-l4-s3-c036-view-allowlist": "XO #8139 hold",
            "PR/ice-l1-claude-md-node_d-vm-traps": "XO #8649 out of the train (20:31 ruling; 01:52 panel M5)"}
# HOLD_QUEUE: test only (a throwaway copy of the queue); the live queue is never written here.
lines = open(os.environ.get("HOLD_QUEUE") or m.QUEUE).read().splitlines()
entries, _ = m.select_entries(lines, m.read_cursor())
holds = []
for e in entries:
    why = []
    if e["branch"] in XO_HOLDS:
        why.append(XO_HOLDS[e["branch"]])
    for t in e.get("tests", []):
        if not WHOLE(t):
            continue
        c = crate_of(t) or "?"
        if c == "sample_storage-api":
            why.append("whole-crate -p sample_storage-api")
        elif c not in peaks:
            why.append(f"whole-crate {c}: no measured peak")
        elif peaks[c] >= float(os.environ.get("BUILD_TRAIN_MIN_FREE_GB", "60")):
            why.append(f"whole-crate {c}: measured peak {peaks[c]:.1f} GB >= floor")
    if why:
        holds.append(e["branch"])
        print(f"HOLD {e['branch']}: {'; '.join(why)}", file=sys.stderr)
print("PEAKS " + ", ".join(f"{k}={v:.1f}GB" for k, v in sorted(peaks.items())), file=sys.stderr)
print(" ".join(dict.fromkeys(holds)))
