# relaunch-other.py <oldtag> <slot> ... (L6 3 Dec, XO 07:2xZ): relaunch a STOPPED row from its launch record on <slot>
# with the slot mover's own _launch; run with BUILD_TRAIN_LANE=other in the environment. Prints the new tag per row.
import importlib.util, json, os, sys
RR = "/var/tmp/example-lane/rr"
assert os.environ.get("BUILD_TRAIN_LANE") == "other", "set BUILD_TRAIN_LANE=other"
spec = importlib.util.spec_from_file_location("sm", f"{RR}/slot-mover.py"); sm = importlib.util.module_from_spec(spec)
a = sys.argv[1:]; sys.argv = sys.argv[:1]; spec.loader.exec_module(sm)
for tag, slot in zip(a[::2], a[1::2]):
    rec = json.load(open(f"{RR}/launch/{tag}.json"))
    # L6 3 Dec 07:4xZ (L4: #85506 restacked; an old-head relaunch was wasted): relaunch only if the PR head is still rec sha.
    import re, subprocess
    m = re.match(r"^[a-z0-9]*?[a-z](\d{5})", tag); pr = m.group(1) if m else None
    h = subprocess.run(["gh", "-R", "ExampleOrg/sample_project", "pr", "view", pr, "--json", "headRefOid", "-q", ".headRefOid"], capture_output=True, text=True, timeout=30).stdout.strip() if pr else ""
    if not h or h != rec["sha"]:
        print(tag, "->", slot, f"SKIP head-check: PR #{pr} head {h[:8] or '?'} != row sha {rec['sha'][:8]}", flush=True); continue
    new = sm._launch(rec, slot)
    print(tag, "->", slot, new or ("LAUNCH-FAILED " + (sm.LAST_LAUNCH_OUT or "")[-200:].replace("\n", " | ")), flush=True)
