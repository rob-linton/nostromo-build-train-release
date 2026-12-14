# L6: list the gates train2's own select_gates() picks for one PR's changed files (read-only; imports scripts/train2.py from the worktree).
# Build-train optimiser 12 Dec (Captain 11:54 "narrow tests for every PR"; observer-approved plan): an optional 3rd arg <base-ref>
# (e.g. origin/main, the ref push-refs.sh took the merge-base against) reads scripts/local-gates.tsv from that BASE TIP instead of
# the head, when the tip contains #86274 (the narrowed triggers) and the PR has not changed local-gates.tsv since <merge-base>.
# Otherwise (ref absent on this host, tip without #86274, PR edits the tsv, anything unreadable) the head's tsv, as before.
# The JSON then carries "narrow_base_tsv": "NARROW-BASE-TSV base=<tip sha10>|head reason=<why>". With 2 args the output is
# byte-identical to the old selector (no new key). #86274 did not change scripts/train2.py: select_gates is the head's, unchanged.
import importlib.util, json, re, subprocess, sys
wt, base = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("t2", f"{wt}/scripts/train2.py"); t2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(t2)
files = subprocess.run(["git", "-C", wt, "diff", "--name-only", f"{base}...HEAD"], capture_output=True, text=True, check=True).stdout.split()
tsv = open(f"{wt}/scripts/local-gates.tsv").read()
M16274 = "59f9dac61208d83c630e574d513dabdaa1ae64c0"
nb = None
if len(sys.argv) > 3 and sys.argv[3]:
    def git_(*a): return subprocess.run(["git", "-C", wt, *a], capture_output=True, text=True)
    ref, why, tip, head_tsv = sys.argv[3], None, "", tsv
    if not re.fullmatch(r"origin/[A-Za-z0-9._/-]+", ref) or ".." in ref: why = "bad-base-ref"
    else:
        r = git_("rev-parse", "-q", "--verify", f"{ref}^{{commit}}"); tip = r.stdout.strip()
        if r.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", tip): why = "base-ref-not-on-host"
    if why is None:
        a = git_("merge-base", "--is-ancestor", M16274, tip).returncode
        why = None if a == 0 else ("base-lacks-16274" if a == 1 else "cannot-tell-16274")
    if why is None:
        d = git_("diff", "--quiet", base, "HEAD", "--", "scripts/local-gates.tsv").returncode
        why = None if d == 0 else ("pr-edits-local-gates-tsv" if d == 1 else "cannot-diff-local-gates-tsv")
    if why is None:
        s = git_("show", f"{tip}:scripts/local-gates.tsv")
        if s.returncode == 0 and s.stdout.strip(): tsv = s.stdout
        else: why = "base-tsv-unreadable"
    if why is None:
        try: sel = t2.select_gates(tsv, {"pr": files})   # an older head's train2.py may not read the tip's tsv: then the head's, never an ARM-FAIL
        except Exception: why, tsv = "head-train2-cannot-read-base-tsv", head_tsv
    nb = f"NARROW-BASE-TSV base={tip[:10]} reason=base-tip-narrow-triggers" if why is None else f"NARROW-BASE-TSV base=head reason={why}"
    if why is not None: tsv = head_tsv; sel = t2.select_gates(tsv, {"pr": files})
else: sel = t2.select_gates(tsv, {"pr": files})
out = {"files": len(files), "gates": [{k: g.get(k) for k in ("key", "script", "args", "why", "skipped", "not_applicable")} for g in sel]}
if nb is not None: out["narrow_base_tsv"] = nb
print(json.dumps(out))
