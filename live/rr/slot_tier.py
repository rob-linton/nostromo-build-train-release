"""slot_tier.py: which build-VM queue tier a row waits in (L9 3 Dec, XO/Captain: Program A outranks B).

build-vm-queue.sh orders a NEW waiter by its lane: union (0) < prio (1) < anything else (2); FIFO within a tier, and a holder is
never displaced. Union rows already set BUILD_TRAIN_LANE=union (queue-X-l9union.sh). This marks prio:
  - the cut's proofs: a tag starting cut<N>, l9uniontip or tip-proof;
  - a row whose tag names a PR listed in rr/PRIO-PRS.txt (first field; the XO's ruled list, e.g. #85291 the S14.22 MAJOR);
  - a row whose change is based on main: its merge-base with integration is on main (a main PR, its covers, gates and TLs).
Anything it cannot read (no sha object, git error) stays tier 2: first-come, as before.
L6 4 Dec (Program C, C-A3; XO + Captain Amendment 2): the guest test (guest_gate.py) runs FIRST, before every prio rule.
A row at the head of a GUEST PR (listed author, ready, on main, ExampleOrg branch, no `hold`) waits in tier `guest` (3, behind
every fleet row) whatever lane its launcher chose, and only while guest rows running < rr/GUEST-CAPS rows. A row at the head
of any other non-fleet PR (DENY), a guest row over the cap (CAP), or a head the gate cannot place (UNKNOWN: a GitHub error
on a head not in its snapshot, or a gate error) is NOT launched: apply() prints GUEST-DENY / GUEST-CAP / GUEST-UNKNOWN
and `DETACHED-LAUNCH rc=3` and exits 3 (SystemExit passes the launcher's `except Exception` on purpose). Fleet and non-PR
shas (NONE/FLEET) are classified exactly as before. Otherwise it never raises.
Usage (test): python3 slot_tier.py <tag> <sha40>  -> prints the tier and why.
"""
import os
import re
import subprocess

PRIO_FILE = os.environ.get("SLOT_TIER_PRIO_FILE", "/var/tmp/example-lane/rr/PRIO-PRS.txt")
INT_REF, MAIN_REF = "origin/integration/ExampleOrg-agents", "origin/main"


def _guest_gate():
    import importlib.util as iu
    sp = iu.spec_from_file_location("guest_gate", os.path.join(os.path.dirname(os.path.abspath(__file__)), "guest_gate.py"))
    m = iu.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def classify(tag: str, sha: str, repo: str, guest=None) -> tuple[str, str]:
    """guest: the (kind, why) of guest_gate.row_gate, when the caller already has it (apply); else read by sha (CLI)."""
    if re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        gk, gwhy = guest or _guest_gate().sha_verdict(sha)[::2]
        if gk in ("GUEST", "DENY", "CAP"):
            return gk.lower(), gwhy
    if re.match(r"^(cut\d+|l9uniontip|tip-?proof)", tag):
        return "prio", "cut-proof tag"
    try:
        prs = [l.split()[0] for l in open(PRIO_FILE) if l.strip() and not l.lstrip().startswith("#")]
    except OSError:
        prs = []
    for p in prs:
        if p.isdigit() and re.search(rf"(?<!\d){p}(?!\d)", tag):
            return "prio", f"PRIO-PRS #{p}"
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        return "", "no sha"

    def g(*a):
        return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, timeout=20)
    if g("cat-file", "-e", sha + "^{commit}").returncode != 0:
        return "", "sha not in the clone"
    mb = g("merge-base", sha, INT_REF)
    if mb.returncode != 0 or not mb.stdout.strip():
        return "", "no merge-base with integration"
    if g("merge-base", "--is-ancestor", mb.stdout.strip(), MAIN_REF).returncode == 0:
        return "prio", "main-based"
    return "", "integration-based"


DEFAULT_LANE = "train-owner"   # build_train.py's lane when none is given; it carries no tier choice


def _lane_arg(argv: list):
    """(index of the value, value) of an argv --lane X / --lane=X, else (None, "")."""
    for i, a in enumerate(argv):
        if a == "--lane" and i + 1 < len(argv):
            return i + 1, argv[i + 1]
        if a.startswith("--lane="):
            return i, a[len("--lane="):]
    return None, ""


def apply(tag: str, argv: list, repo: str, err) -> None:
    """Set the row's tier lane. A lane already chosen (union, prio, any other) is kept. XO 2 Dec (GO on the tier gap): the
    launcher default "train-owner" is NOT a choice, so a main-based / cut-proof / PRIO-PRS row tagged train-owner ranks prio
    (env BUILD_TRAIN_LANE, and an argv --lane, which build_train.py reads first, are both rewritten in place); an
    integration-based train-owner row is left exactly as it was."""
    try:
        li, lv = _lane_arg(argv)
        cur = lv or os.environ.get("BUILD_TRAIN_LANE", "")
        sha = argv[argv.index("--sha") + 1] if "--sha" in argv else ""
        guest = ("NONE", "no sha")
        if re.fullmatch(r"[0-9a-f]{40}", sha):
            try:
                guest = _guest_gate().row_gate(tag, sha)
            except Exception as e:   # review H1: the gate failed: not launched (fail closed); the launcher retries
                guest = ("UNKNOWN", f"guest gate error {type(e).__name__}: {e}")
                err.write(f"GUEST-GATE-ERROR tag={tag} {type(e).__name__}: {e}\n")
        if guest[0] in ("DENY", "CAP", "UNKNOWN"):
            err.write(f"GUEST-{guest[0]} tag={tag} ({guest[1]}): not launched\nDETACHED-LAUNCH rc=3 tag={tag} guest-{guest[0].lower()}\n")
            raise SystemExit(3)
        if cur and cur != DEFAULT_LANE and guest[0] != "GUEST":
            return
        tier, why = classify(tag, sha, repo, guest)
        if tier:
            os.environ["BUILD_TRAIN_LANE"] = tier
            if li is not None:
                argv[li] = tier if argv[li] == lv else "--lane=" + tier
            err.write(f"SLOT-TIER {tier} tag={tag} ({why}{'; was ' + cur if cur else ''})\n")
    except Exception as e:  # never stop a launch: first-come on any error
        err.write(f"SLOT-TIER-SKIP tag={tag} {type(e).__name__}: {e}\n")


if __name__ == "__main__":
    import sys
    t, why = classify(sys.argv[1], sys.argv[2], os.environ.get("SLOT_TIER_REPO", "/home/reviewer/src/sample_project6"))
    print(f"{t or 'first-come'} ({why})")
