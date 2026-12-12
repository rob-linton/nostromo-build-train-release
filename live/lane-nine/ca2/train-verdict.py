#!/usr/bin/env python3
"""train-verdict.py (L9 4 Dec, Program C step C-A2, MASTER_PLAN §1C + Amendments 1-4). ONE pass, run by a timer.

For every open PR by a LISTED GUEST (rr/GUESTS through L6's guest_gate.py; a fleet or unlisted author is never touched) it
writes ONE comment by the box login (demo-maintainer), edited in place, carrying the C-A2 v1 block agreed with L3
(<!-- sampleci-train-verdict v1 {json} -->, sample scripts/fixtures/sampleci-train-verdict-v1.sample.json on #85562), and a commit
status `sampleci-train` on the head. It READS what the train records and never signs, queues, merges, launches or cancels:
  intake     rr/guest-state/verdict/<PR>.json (L6's C-A1: refused / waiting / armed)
  rows       every row log of the PR at its head on both build hosts (hostread.sh over ssh stdin; read-only)
  arm        /var/tmp/example-lane/arm_worker/run-<PR>-par.log + l6-<PR>-res-*-par.json (real reds only; NOT-RUN and
             cargo-blocked keys are the covers' job)
  signer     the newest block for <PR> <head8> in autosign-timer.log (its R:/A:/T:/D:/N:/C: reasons)
  merge      the main merge loop's newest REFUSE for the PR (rr/automerge.log) while it is in rr/automerge-queue.txt at its head
Error tails are redacted (secret shapes, env dumps, IPs, host names, home paths) and capped at 20 lines.
A guest PR queued over 6 h at one head gets ONE alert line in alerts.log (the lane relays it to the observer).

POSTING is OFF unless ALL hold (Amendment 4): env CA2_LIVE=1; no file OFF here (reversal: touch it); C-B #85566 MERGED into
main; the file MACOS-PROOF here names a ExampleOrg/sample_project Actions run whose conclusion is success (#85565's workflow).
Otherwise (and with --dry) each body goes to out/<PR>.md and nothing leaves the box. New comments are PACED: at most
CA2_NEW_PER_PASS (1) per pass and CA2_NEW_GAP_S (300) apart; the first one on a PR is the first contact (Amendment 2).
Usage: train-verdict.py [--dry] [--pr N ...]     Exit 0 = pass done (any per-PR problem is logged and skipped).
"""
import importlib.util as iu, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
E = os.environ.get
RR = E("CA2_RR", "/var/tmp/example-lane/rr")
REPO = "ExampleOrg/sample_project"
AUTHOR = "demo-maintainer"
MARKER = "<!-- sampleci-train-verdict v1 "
CONTEXT = "sampleci-train"
D = E("CA2_DIR", HERE)
STATE, OUT, LOG, ALERTS = f"{D}/state.json", f"{D}/out", f"{D}/verdict.log", f"{D}/alerts.log"
HOST_STOPPED_DIR = E("CA2_HOST_STOPPED_DIR", "/var/tmp/lane-nine")     # the signer's own marker dir (autosign-l9.py HOST_STOPPED_DIR)
ARM_WORKER = E("CA2_ARM_WORKER", "/var/tmp/example-lane/arm_worker")
SIGNLOG = E("CA2_SIGNLOG", "/var/tmp/lane-nine/autosign-timer.log")
MERGELOG = E("CA2_MERGELOG", f"{RR}/automerge.log")
MQUEUE = E("CA2_MQUEUE", f"{RR}/automerge-queue.txt")
GH = E("CA2_GH", "gh")
CB_PR = int(E("CA2_CB_PR", "15566"))
NOW = float(E("CA2_NOW", "0")) or time.time()
UTC = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW))
WAIT_ALERT_S = 6 * 3600
TAIL_LINES = 20


def git_refusals(gg, prs):
    """{n: reason} from L6's guest_gate.git_refusal (conflicts with main / no tests-lane fix) for PRs with no intake verdict at
    their head (C-A1 not live yet, or not reached): Amendment 2's cheap "rebase needed" refusal. Run in L9's own clone after
    one fetch of main; a failed fetch skips them for this pass (never a wrong refusal). Fixture: CA2_GIT_REFUSAL_FILE."""
    if E("CA2_GIT_REFUSAL_FILE"):
        return {int(k): v for k, v in json.load(open(E("CA2_GIT_REFUSAL_FILE"))).items()}
    if not prs:
        return {}
    r = subprocess.run(["git", "-C", gg.CLONE, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        log(f"GIT-FETCH-FAIL {gg.CLONE}: {r.stderr.strip()[:160]} (no git refusals this pass)"); return {}
    out = {}
    for p in prs:
        try:
            why = gg.git_refusal(p["number"], p["headRefOid"])
        except Exception as e:
            log(f"#{p['number']} GIT-REFUSAL-UNREAD {type(e).__name__}"); continue
        if why and not why.startswith("head-unread"):
            out[p["number"]] = why
    return out


def load_gg():
    os.environ.setdefault("GUEST_GATE_CLONE", E("CA2_CLONE", "/home/reviewer/src/sample_project"))
    for p in (E("CA2_GG", ""), f"{RR}/guest_gate.py", f"{RR}/stage-c/guest_gate.py"):
        if p and os.path.exists(p):
            sp = iu.spec_from_file_location("guest_gate", p); m = iu.module_from_spec(sp); sp.loader.exec_module(m); return m
    raise SystemExit("CA2-ERROR guest_gate.py not found (C-A1): nothing done")


def log(m):
    with open(LOG, "a") as f:
        f.write(f"{UTC} {m}\n")


def gh(args, data=None, timeout=60):
    r = subprocess.run([GH, *args], input=None if data is None else json.dumps(data), capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])} rc={r.returncode}: {r.stderr.strip()[:200]}")
    return r.stdout


def tail_text(path, nbytes):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2); n = f.tell(); f.seek(max(0, n - nbytes))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


# ---------------------------------------------------------------- redaction (Amendment C-A2: secret shapes, env dumps, IPs, hosts, home paths)
# L3 review HIGH 8: a multi-line key block is removed over the JOINED text first; then every line; reasons, details, labels
# and row names go through the same function (non-HIGH note).
PEM = re.compile(r"-----BEGIN [A-Z0-9 ]*(?:PRIVATE KEY|CERTIFICATE|PGP [A-Z ]*BLOCK)[A-Z ]*-----.*?(?:-----END [A-Z0-9 ]*-----|\Z)", re.S)
RED = [
    (re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"), "<redacted>"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{16,})\b"), "<redacted>"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"), "<redacted-jwt>"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 <redacted>"),
    (re.compile(r"(?i)((?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential|auth)[A-Za-z0-9_]*\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1<redacted>"),
    (re.compile(r"\b([A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_KEY|ACCESS_KEY|PRIVATE_KEY|CREDENTIAL)[A-Z0-9_]*)\s+(?![<(])\S+"), r"\1 <redacted>"),
    (re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@"), "<scheme>://<redacted>@"),
    (re.compile(r"[A-Za-z0-9+/]{40,}={0,2}"), "<redacted-blob>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){4,7}[0-9a-fA-F]{1,4}\b"), "<ip>"),
    (re.compile(r"(?i)\b(?:worker-\d+|interim[12]|ip-\d+-\d+-\d+-\d+)\b"), "<host>"),
    (re.compile(r"(?i)\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:internal|local|lan|corp|amazonaws\.com|compute|ts\.net)\b"), "<host>"),
    (re.compile(r"(?i)\b(?:[a-z0-9-]+\.){2,}(?:com|net|org|io|au|dev|cloud|app|co|uk|us|gov|mil)\b"), "<host>"),
    (re.compile(r"\b[a-z_][a-z0-9_-]*@<?[A-Za-z0-9.<>-]+"), "<user>@<host>"),
    (re.compile(r"(/home/|/Users/)[^/\s]+"), "<home>"),
    (re.compile(r"(?<![\w.])~/[^\s:'\"]*"), "<home>/..."),
    (re.compile(r"/root\b"), "<home>"),
    (re.compile(r"/(?:var/)?tmp/[^\s:'\"]+"), "<tmp>"),
]
ENVLINE = re.compile(r"^\s*(?:export\s+|declare -x\s+)?[A-Z][A-Z0-9_]{2,}=")


def red1(x):
    """One string, redacted (no line cap): for reasons, details, labels, row names."""
    x = PEM.sub("<redacted-key>", x)
    if ENVLINE.match(x):
        return "<env line redacted>"
    for rx, rep in RED:
        x = rx.sub(rep, x)
    return x.replace("```", "'''")


def redact(lines):
    text = PEM.sub("<redacted-key>", "\n".join(lines))
    out = [red1(x)[:240] for x in text.split("\n")] if lines else []
    ded = [x for i, x in enumerate(out) if i == 0 or x != out[i - 1]]
    if len(ded) > TAIL_LINES:
        ded = ded[:TAIL_LINES - 1] + [f"... ({len(ded) - TAIL_LINES + 1} more lines)"]
    return ded


# ---------------------------------------------------------------- inputs
def host_rows(pairs):
    """({(pr, sha8): [row]}, ok). ok False when ANY host read failed (ssh rc, or no HOSTREAD-END line): L3 review HIGH 2,
    the caller then changes nothing for open PRs this pass (a vanished host's rows are never read as current)."""
    res, outs, ok = {}, [], True
    if not pairs:
        return res, True
    args = " ".join(f"{p}:{s}" for p, s in pairs)
    cmd = E("CA2_HOSTREAD", "")
    runs = [("fixture", ["bash", "-c", f"{cmd} {args}"], None)] if cmd else \
           [(h, ["bash", E("CA2_BH", "/var/tmp/lane-fleet/bh.sh"), h, "run", f"bash -s -- {args}"], f"{HERE}/hostread.sh") for h in ("worker_a", "worker_b")
            if not os.path.exists(f"{HOST_STOPPED_DIR}/HOST-STOPPED-{h}")]   # L3 re-check N1: a host stopped on purpose is skipped, as the signer does
    for h, argv, script in runs:
        try:
            with open(script or os.devnull) as sc:
                r = subprocess.run(argv, stdin=sc, capture_output=True, text=True, timeout=300)
            if r.returncode != 0 or not re.search(r"^HOSTREAD-END$", r.stdout, re.M):
                log(f"COLLECT-FAIL {h} rc={r.returncode} end={'HOSTREAD-END' in r.stdout}"); ok = False
            outs.append(r.stdout)
        except Exception as e:
            log(f"COLLECT-FAIL {h} {type(e).__name__}: {e}"); ok = False
    rows = {}
    for o in outs:
        for l in o.splitlines():
            f = l.split(" ", 4)
            if f[0] == "ROW" and len(f) >= 5:
                rows[f[1]] = {"tag": f[1], "ended": f[2] == "1", "start": f[3], "end": f[4], "steps": [], "tails": {}}
            elif f[0] == "STEP" and len(f) >= 4 and f[1] in rows:
                rows[f[1]]["steps"].append((int(f[2]) if f[2].isdigit() else 255, f[3]))
            elif f[0] == "TAIL" and len(f) >= 3 and f[1] in rows:
                t = l.split(" ", 3)                       # TAIL <tag> <label> <text>
                rows[f[1]]["tails"].setdefault(t[2], []).append(t[3] if len(t) > 3 else "")
    # L9 9 Dec (observer order via XO, -54's replay: 5 of 7 guest changes lost rows named l<N>tls<PR>, gfe<PR>-file-, gatedef-):
    # a row belongs to a guest change by its HEAD COMMIT, the exact 8-hex field before the slot at the end of every row name.
    # The change number in the name is only the second key: a row whose name holds the change's number (not inside a longer
    # number) is its row; a row whose name holds no number as long as the change's (gatedef-, l6tls-) is its row too; a row
    # whose name holds another change's number (cover1105g1- at #105's head) is not.
    want = {}
    for p, s in pairs:
        want.setdefault(str(s)[:8], []).append(int(p))
    for r in rows.values():
        m = re.match(r"^[a-z][a-z0-9-]*-([0-9a-f]{8})-[a-z0-9]+$", r["tag"])
        if not m or m.group(1) not in want:
            continue
        stem = r["tag"].rsplit("-", 2)[0]
        for p in want[m.group(1)]:
            if re.search(rf"(?<![0-9]){p}(?![0-9])", stem) or not re.search(r"[0-9]{%d,}" % len(str(p)), stem):
                res.setdefault((p, m.group(1)), []).append(r)
    return res, ok


def arm_result(pr, head8):
    """{done, tails{key: lines}} of the newest arm at this head, or None. Which keys are RED is the signer's call (HIGH 1)."""
    try:
        run = open(f"{ARM_WORKER}/run-{pr}-par.log").read()
    except OSError:
        return None
    heads = re.findall(rf"^{pr} ARM {pr} head=([0-9a-f]{{8}})", run, re.M)
    if not heads or heads[-1] != head8:
        return None
    last = run[run.rfind(f"{pr} ARM {pr} head={head8}"):]
    done = bool(re.search(rf"^{pr} SUMMARY ", last, re.M))
    tails = {}
    for h in ("worker_a", "worker_b"):
        if done and f"host=worker-{h[-1]}" in last.splitlines()[0]:
            try:
                for x in json.load(open(f"{ARM_WORKER}/l6-{pr}-res-{h}-par.json")):
                    tails[x.get("key", "?")] = (x.get("tail") or "").splitlines()[-40:]
            except (OSError, ValueError):
                pass
    return {"done": done, "tails": tails}


def signer_block(pr, head8, text):
    """(verdict word, flags, [reason lines]) of the newest signer block for this PR at this head, else None."""
    last = None
    for m in re.finditer(rf"^#{pr} {head8} base=\S+ (SIGN|REFUSE)([^\n]*)\n((?:   [^\n]*\n)*)", text, re.M):
        last = m
    if not last:
        return None
    rs = [x.strip() for x in last.group(3).splitlines() if x.strip()]
    rs = [x for x in rs if re.match(r"^[A-Z]-?[A-Z]*:", x) and not x.startswith(("OWN-T:", "A-COVERED:"))]
    return last.group(1), last.group(2).split(), rs


def read_from(path, off):
    """The text of `path` from byte `off` (a file shorter than off was rotated: all of it is new), at most its last 4 MB."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2); n = f.tell(); off = 0 if n < off else off
            f.seek(max(off, n - 4_000_000)); return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def merge_state(pr, head, qtext, ltext):
    """(queue position 1.., newest REFUSE text) while the PR is in the main queue at its head, else (None, None). ltext is only
    the merge log written AFTER this head was first seen (L3 review HIGH 3: a REFUSE line carries no sha)."""
    pos, n = None, 0
    for l in qtext.splitlines():
        f = l.split()
        if len(f) >= 3 and not l.startswith("#") and f[2] == "main":
            n += 1
            if f[0] == str(pr) and f[1] == head:
                pos = n
    if pos is None:
        return None, None
    ref = None
    for m in re.finditer(rf"(\d\d:\d\d:\d\dZ) REFUSE #{pr} (.*?)(?= \d\d:\d\d:\d\dZ |\n|$)", ltext):
        ref = m.group(2).strip()
    return pos, ref


CLOSING = re.compile(r"\b(close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b(\s*:?\s+)((?:[\w.-]+/[\w.-]+)?#\d+|https://github\.com/[\w.-]+/[\w.-]+/issues/\d+)", re.I)
# the C-A2 v1 refusal codes (agreed with L3, 4 Dec): nothing else is ever written (L3 review HIGH 6)
V1_CODES = {"draft", "hold", "fork", "not-main", "conflicts", "stale-base", "closing-keyword", "migration-order", "chain-order", "union",
            "anchors", "regen", "mergeable"}
INTAKE_CODE = [("draft", "draft", "the pull request is still a draft; the fleet is updating this change"),
               ("hold label", "hold", "it carries the `hold` label; the fleet is updating this change"),
               ("fork", "fork", "the branch is on a fork; the fleet is updating this change"),
               ("not-on-main", "not-main", "its base is not main; the fleet is updating this change"),
               ("conflicts with main", "conflicts", "it no longer merges cleanly with main; the fleet is updating this change"),
               ("rebase needed", "stale-base", "its base lacks a fix on main that the tests need; the fleet is updating this change")]
# L3 review HIGH 4: only merge-tree rc=1 is a conflict (rc=0 is clean, rc=128 a git error: a reason, never a refusal)
MERGE_CODE = [(r"^sim: merge-tree rc=1\b", "conflicts", "it no longer merges cleanly with main; the fleet is updating this change"),
              (r"^chain order", "chain-order", None), (r"^draft\b", "draft", "the pull request is still a draft; the fleet is updating this change"),
              (r"closing keyword", "closing-keyword", None), (r"check-anchors|\banchors?\b", "anchors", None),
              (r"\bregen(erate)?\b", "regen", None), (r"not mergeable", "mergeable", None)]
RED_R = re.compile(r"^R: (T:\S+) newest rc=([0-9]+) \(([a-z0-9-]+)\.log\)")
RED_A = re.compile(r"^A: arm bad (\S+) rc=([0-9]+)\b")
RED_C = re.compile(r"^C: CI RED:(.+)$")


# ---------------------------------------------------------------- the decision (pure)
def decide(pr, intake, rows, arm, signer, mpos, mref):
    """The v1 block (dict) and per-step tails {tail_ref: (label, lines)} for one guest PR. L3 review HIGH 1/5: red, green and
    signed follow the SIGNER's verdict at this head (its exclusions, re-runs and arm-vs-main rules are its own); rows only say
    how far the train has got."""
    head, n = pr["headRefOid"], pr["number"]
    b = {"pr": n, "head": head, "state": "queued", "updated": UTC, "failing": [], "reasons": [], "refuse": [], "queue": None, "progress": None}
    tails = {}
    st = pr.get("state", "OPEN")
    if st == "MERGED":
        b["state"] = "merged"; return b, tails
    if st == "CLOSED":
        b["state"] = "closed"; return b, tails
    ref = []
    if pr.get("isDraft"):
        ref.append(("draft", "the pull request is still a draft; the fleet is updating this change"))
    if "hold" in {l.get("name") for l in pr.get("labels") or []}:
        ref.append(("hold", "it carries the `hold` label; the fleet is updating this change"))
    if pr.get("isCrossRepository") or (pr.get("headRepositoryOwner") or {}).get("login", "ExampleOrg") != "ExampleOrg":
        ref.append(("fork", "the branch is on a fork; the fleet is updating this change"))
    if pr.get("baseRefName") != "main":
        ref.append(("not-main", f"the base is {pr.get('baseRefName')}, not main; the fleet is updating this change"))
    m = CLOSING.search(pr.get("body") or "")
    if m:
        ref.append(("closing-keyword", f"the description says \"{m.group(0)[:60]}\"; the fleet is updating this change"))
    if intake and intake.get("head") == head and intake.get("state") == "refused":
        why = intake.get("reason", "")
        hit = [(c, d) for k, c, d in INTAKE_CODE if k in why]
        if hit:
            ref += hit
        else:
            b["reasons"].append(f"I: {why[:160]}")
    if mref:
        hit = [(c, d or mref[:160]) for rx, c, d in MERGE_CODE if re.search(rx, mref)]
        if hit:
            ref += hit[:1]
        else:
            b["reasons"].append(f"M: {mref[:160]}")
    seen = set()
    for c, d in ref:
        if c in V1_CODES and c not in seen:
            seen.add(c); b["refuse"].append({"code": c, "detail": red1(d)})
    if signer:
        b["reasons"] += [red1(r)[:200] for r in signer[2]][:8]
    b["reasons"] = [red1(r) for r in b["reasons"]]
    if b["refuse"]:
        b["state"] = "refused"; return b, tails
    rows_by_tag = {r["tag"]: r for r in rows}
    if signer and signer[0] == "SIGN":
        if mpos:
            b["state"] = "signed"; b["queue"] = {"position": mpos, "age_s": None}
        else:
            b["state"] = "green"
        return b, tails
    if signer:   # REFUSE: red only from the signer's own red lines
        k = 0
        for r in signer[2]:
            k0 = k
            mr, ma, mc = RED_R.match(r), RED_A.match(r), RED_C.match(r)
            if mr:
                lab, tag = mr.group(1), mr.group(3); k += 1
                b["failing"].append({"label": red1(lab), "row": red1(tag), "tail_ref": f"tail-{k}"})
                tails[f"tail-{k}"] = (red1(lab), redact((rows_by_tag.get(tag) or {}).get("tails", {}).get(lab, [])))
            elif ma:
                key = ma.group(1); k += 1
                b["failing"].append({"label": red1(f"ARM:{key}"), "row": f"arm{n}-{head[:8]}", "tail_ref": f"tail-{k}"})
                tails[f"tail-{k}"] = (red1(f"ARM:{key}"), redact(((arm or {}).get("tails") or {}).get(key, [])))
            elif mc:
                for job in [j for j in mc.group(1).split(";") if j.strip()][:6]:
                    k += 1
                    b["failing"].append({"label": red1(f"CI:{job.strip()}"), "row": "ci", "tail_ref": f"tail-{k}"})
                    tails[f"tail-{k}"] = (red1(f"CI:{job.strip()}"), ["(see this pull request's CI checks)"])
        if b["failing"]:
            b["state"] = "red"; return b, tails
    total = len(rows) + (1 if arm else 0)
    done = sum(1 for r in rows if r["ended"]) + (1 if arm and arm["done"] else 0)
    if total and done < total:
        b["state"] = "running"; b["progress"] = {"done": done, "total": total}; return b, tails
    b["queue"] = {"position": (intake or {}).get("queue_pos"), "age_s": None}
    return b, tails


# Captain ~20:09 AEDT 9 Dec (via observer + XO): a guest author has handed the PR over; this comment never asks them to rebase,
# fix or change anything. Where the train needs a change, it says the fleet is updating this change.
FIRST = ("This pull request is in the automatic test and merge queue. You do not need to do anything: the queue builds and tests "
         "it, the fleet updates the change if the train needs anything, and the queue merges it when it is green. This comment "
         "shows where it stands.")


def block_json(blk):
    """The marker's JSON with < > & escaped, so no reason text can close the HTML comment (L3 review HIGH 7)."""
    return json.dumps(blk, separators=(',', ':')).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


NOSELFTEST_RE = re.compile(r"T: scripts-only PR: (\S+) has no self-test at this head")
def todo_lines(reasons):
    """XO 5 Dec (#85727): the plain author action for the reasons that ask the AUTHOR for a change (not the train)."""
    out = []
    for r in reasons:
        m = NOSELFTEST_RE.search(r)
        if m:
            t = f"`{m.group(1)}` needs a test before the train can take it; the fleet is updating this change."
            if t not in out: out.append(t)
    return out


# Captain 14:55 9 Dec ("guest access to the train needs to work correctly and smoothly without hand holding"); observer via XO:
# when a guest change is green at its head, L9 gives it the pilot review and the result goes in THIS comment. L9 writes the
# plain text to review/<PR>-<head40>.md; it shows only while that is the PR's head (a new head drops it until reviewed).
REVIEW_DIR = E("CA2_REVIEW_DIR", f"{D}/review")
REVIEW_MAX = 4000


# The customer-books scrub (docs/tools/customer_scrub.py at main da143157, pinned beside this file) plus the fleet's own
# words it does not cover: a bare lane name, the build hosts, internal paths, the customer. Any hit, or a scrub copy that
# cannot be loaded, refuses the review (fail closed).
SCRUB_COPY = E("CA2_SCRUB", f"{HERE}/customer_scrub.py.main-da143157")
EXTRA_LEAKS = [("lane name", re.compile(r"\bL[0-9]{1,2}\b")), ("build host", re.compile(r"(?i)\binterim[0-9]\b|\bfsp[0-9]+\b")),
               ("internal path", re.compile(r"/var/tmp/|/tmp/|~/|/home/|(?<![\w.-])rr/|\bgated-ok\b")), ("customer", re.compile(r"(?i)sk[åa]ne")),
               ("observer", re.compile(r"(?i)\bobserver\b|\bCaptain\b"))]


def review_leaks(t):
    """None when the text is safe for an outside author; else the first thing found."""
    try:
        import importlib.machinery as im
        ld = im.SourceFileLoader("customer_scrub_ca2", SCRUB_COPY); cs = iu.module_from_spec(iu.spec_from_loader("customer_scrub_ca2", ld))
        ld.exec_module(cs)
        for name, pat in list(cs.FORBIDDEN) + EXTRA_LEAKS:
            if pat.search(t):
                return name
        return None
    except Exception as e:
        return f"scrub could not run ({type(e).__name__})"


# Observer via XO 15:1x AEDT 9 Dec (step 1): the author-facing "still needs" list and refusal details go through the SAME
# scrub as reviews. A line that flags is REPLACED by a plain fallback (never dropped silently); repeats of it collapse to one.
# The raw reasons stay in our own logs (autosign-timer.log); only the comment and its v1 block carry the plain list.
PLAIN_FALLBACK = "a check has not finished yet"


def plain_lines(lines):
    out = []
    for x in lines:
        y = PLAIN_FALLBACK if review_leaks(x) else x
        if y == PLAIN_FALLBACK and PLAIN_FALLBACK in out:
            continue
        out.append(y)
    return out


def plain_block(b):
    """b with reasons and refusal details scrubbed (a copy; never raises: a failure gives the fallback everywhere)."""
    b = dict(b)
    try:
        b["reasons"] = plain_lines(b.get("reasons") or [])
        b["refuse"] = [dict(r, detail=PLAIN_FALLBACK if review_leaks(str(r.get("detail", ""))) else r.get("detail"))
                       for r in (b.get("refuse") or [])]
    except Exception:
        b["reasons"] = [PLAIN_FALLBACK] if b.get("reasons") else []
        b["refuse"] = [dict(r, detail=PLAIN_FALLBACK) for r in (b.get("refuse") or [])]
    return b


# Observer step 2 (via XO 9 Dec): each signer reason becomes ONE plain sentence for the author, saying what is waiting and
# whether they must act (L3's pure plain_map.py, pinned beside this file); the raw reason stays only in the signer log. A
# sentence that asks the author to change the pull request goes under "What to change"; the rest under the waiting list. The
# review scrub still runs over every sentence. If the map cannot load or raises, step 1's scrubbed raw lines are used instead.
PLAIN_MAP = E("CA2_PLAIN_MAP", f"{HERE}/plain_map.py.lane-fleet")


def plain_sentences(reasons):
    """(waiting, todo) sentence lists from raw reasons; None when the map cannot be used."""
    try:
        import importlib.machinery as im
        ld = im.SourceFileLoader("plain_map_ca2", PLAIN_MAP); pm = iu.module_from_spec(iu.spec_from_loader("plain_map_ca2", ld))
        ld.exec_module(pm)
        waiting, todo = [], []
        for r in reasons:
            st, act = pm.plain(r)
            if not st or st in waiting or st in todo:
                continue
            (todo if act else waiting).append(st)
        return waiting, todo
    except Exception:
        return None


# The row output ("tails") an author sees: the failing test's name and message, never our folders or machines. Paths are cut
# back to their repo-relative part, build-slot words go, and a line the review scrub still flags is replaced (never silent).
TAIL_REPO = re.compile(r"(?:<home>|<tmp>|/)\S*?/((?:backend|frontend|scripts|tools|deploy|docs|e2e|keyservice|bench|appliance|tests)/)")
TAIL_SLOT = re.compile(r"(?i)\b(?:nostromo|remote-target)[\w.-]*")
TAIL_HIDDEN = "(a build-machine line, not shown)"


def plain_tail(lines):
    out = []
    for x in lines or []:
        y = TAIL_SLOT.sub("", TAIL_REPO.sub(r"\1", x))
        y = TAIL_HIDDEN if review_leaks(y) else y
        if not (y == TAIL_HIDDEN and out and out[-1] == TAIL_HIDDEN):
            out.append(y)
    return out


def plain_label(lab):
    """A failing step's name as the author sees it: a standard check by its file name, a CI job by its name, else a test run."""
    lab = str(lab or "")
    if lab.startswith("ARM:"):
        nm = os.path.basename(lab[4:].split()[0]) if lab[4:].split() else ""
        return f"standard check {nm}" if nm and not review_leaks(nm) else "a standard check"
    if lab.startswith("CI:"):
        nm = lab[3:].strip()
        return f"CI check {nm}" if nm and not review_leaks(nm) else "a CI check"
    return "a test run of your change"


def review_of(n, head):
    """The review text for this exact head, made safe for the comment; None when there is none or it cannot be read."""
    if not re.fullmatch(r"[0-9a-f]{40}", head or ""):
        return None
    try:
        t = open(f"{REVIEW_DIR}/{int(n)}-{head}.md", encoding="utf-8").read().strip()
    except Exception:
        return None
    if not t:
        return None
    if review_leaks(t):     # observer 15:07 AEDT (b): nothing internal reaches an outside author; flagged = shown nowhere
        log(f"#{n} {head[:8]} REVIEW-SCRUB refused: {review_leaks(t)}")
        return None
    t = re.sub(r"(?<![`\w])@([A-Za-z0-9][A-Za-z0-9-]*)", r"`@\1`", t)   # observer (a): a review never notifies anyone
    t = t.replace("<!--", "&lt;!--").replace("-->", "--&gt;")      # never opens or closes an HTML comment (the v1 marker)
    return t if len(t) <= REVIEW_MAX else t[:REVIEW_MAX].rstrip() + "\n\n(cut at 4000 characters)"


def owner_note():
    """The first line of <D>/NOTE (the owner's one-line note for open PRs, e.g. "GitHub CI is paused"), or "" when the file is
    absent, empty or unreadable. Plain text only: backticks, angle brackets and the marker are stripped so it cannot break the
    comment's machine block."""
    try:
        with open(f"{D}/NOTE", encoding="utf-8") as f:
            line = f.readline().strip()
    except OSError:
        return ""
    return re.sub(r"[`<>]", "", line)[:300]


def render(b, tails, age_s, first, review=None, todo=None, waiting=None):
    st = b["state"]
    head = f"## Test and merge queue: {st}" + (f" {b['progress']['done']} of {b['progress']['total']}" if st == "running" and b["progress"] else "")
    blk = dict(b)
    if blk.get("queue") is not None:
        blk["queue"] = dict(blk["queue"], age_s=age_s)
    if first:
        blk["first_contact"] = True
    s = f"{head}\n\n{MARKER}{block_json(blk)} -->\n\n"
    s += FIRST + "\n\n" if first else ""
    if st == "queued":
        q = blk.get("queue") or {}
        s += f"Waiting for the queue" + (f" (position {q['position']})" if q.get("position") else "") + f", {age_s // 60} min at this head.\n"
    elif st == "signed":
        s += f"Green and signed; position {b['queue']['position']} in the merge queue.\n"
    elif st == "green":
        s += "Green and signed; waiting for its place in the merge queue.\n"
    elif st == "refused":
        s += "The train will not take this head yet:\n\n" + "".join(f"- `{r['code']}`: {r['detail']}\n" for r in b["refuse"])
    note = owner_note()
    if note and st in ("queued", "running", "refused", "red"):   # L9 12 Dec (XO direct word; optimiser word, observer 14:18): the owner's note
        s += f"\n{note}\n"
    for tr, (lab, lines) in tails.items():
        s += f"\n**{plain_label(lab)}**\n<!-- {tr} -->\n```text\n" + "\n".join(plain_tail(lines) or ["(no error lines captured)"]) + "\n```\n"
    todo = (todo if todo is not None else todo_lines(b["reasons"])) if st not in ("merged", "closed") else []
    if todo:   # XO 5 Dec: say plainly what the author must change, outside the collapsed list
        s += "\n**What the fleet is updating**\n\n" + "".join(f"- {t}\n" for t in todo)
    if b["reasons"] and st not in ("merged", "closed"):
        if waiting is not None:   # step 2: plain sentences, shown open
            s += ("\n**What is still waiting**\n\n" + "".join(f"- {r}\n" for r in waiting[:12])) if waiting else ""
        else:
            s += "\n<details><summary>What the train still needs</summary>\n\n" + "".join(f"- {r}\n" for r in b["reasons"][:12]) + "\n</details>\n"
    if review and st not in ("merged", "closed"):
        s += f"\n**Review of this head**\n\n{review}\n"
    s += f"\n<sub>Updated {b['updated']} at head {b['head'][:8]}. This comment is edited in place by the queue.</sub>\n"
    return s


def status_of(b):
    st = b["state"]
    if st == "closed":
        return None
    if st in ("queued", "running"):
        d = "running %d of %d" % (b["progress"]["done"], b["progress"]["total"]) if st == "running" and b["progress"] else "queued"
        return "pending", d
    if st == "red":
        return "failure", ("red: " + ", ".join(dict.fromkeys(plain_label(f["label"]) for f in b["failing"])))[:139]
    if st == "refused":
        return "failure", ("refused: " + ", ".join(r["code"] for r in b["refuse"]))[:139]
    return "success", {"green": "green and signed", "signed": "green and signed, in the merge queue", "merged": "merged"}[st]


PROOF_PATH = E("CA2_PROOF_PATH", ".github/workflows/cb-macos-proof.yml")


def live_ok():
    """(bool, why): Amendment 4's conditions plus the operator switches."""
    if E("CA2_LIVE") != "1":
        return False, "CA2_LIVE is not 1"
    if os.path.exists(f"{D}/OFF"):
        return False, "OFF file present (reversal)"
    try:
        x = json.loads(gh(["pr", "view", str(CB_PR), "-R", REPO, "--json", "state,baseRefName"]))
    except Exception as e:
        return False, f"C-B #{CB_PR} unread: {e}"
    if x.get("state") != "MERGED" or x.get("baseRefName") != "main":
        return False, f"C-B #{CB_PR} is {x.get('state')} on {x.get('baseRefName')}, not MERGED on main"
    try:
        rid = open(f"{D}/MACOS-PROOF").read().split()[0]
        assert re.fullmatch(r"\d+", rid)
        y = json.loads(gh(["api", f"repos/{REPO}/actions/runs/{rid}"]))
    except Exception as e:
        return False, f"macOS proof unread ({type(e).__name__})"
    if (y.get("status"), y.get("conclusion"), y.get("path")) != ("completed", "success", PROOF_PATH):
        return False, f"macOS proof run {rid} is {y.get('status')}/{y.get('conclusion')} of {y.get('path')}, not a passed {PROOF_PATH}"
    return True, f"C-B #{CB_PR} merged on main and macOS proof run {rid} passed"


def main():
    a = sys.argv[1:]
    dry = "--dry" in a
    only = {int(x) for x in a[a.index("--pr") + 1:] if x.isdigit()} if "--pr" in a else None
    os.makedirs(OUT, exist_ok=True)
    gg = load_gg()
    guests = gg._logins("GUESTS")
    fleet = gg._logins("FLEET-LOGINS")
    try:
        state = json.load(open(STATE))
    except (OSError, ValueError):
        state = {"prs": {}, "last_new": 0, "alerted": []}
    if not guests or not fleet:
        print(f"CA2 nothing to do: GUESTS has {len(guests)} logins, FLEET-LOGINS {len(fleet)} (both must be set)"); return 0
    fields = "number,headRefOid,author,isDraft,baseRefName,labels,body,isCrossRepository,headRepositoryOwner,state,createdAt"
    prs = json.loads(gh(["pr", "list", "-R", REPO, "--state", "open", "-L", "1000", "--json", fields]))
    if len(prs) >= 1000:
        print("CA2-ERROR open list reached 1000: not trusted, nothing done"); return 2
    mine = [p for p in prs if (p.get("author") or {}).get("login") in guests and (p.get("author") or {}).get("login") not in fleet]
    open_n = {p["number"] for p in prs}
    for k, v in state["prs"].items():
        if int(k) not in open_n and v.get("final") is None and v.get("comment_id"):
            try:
                mine.append(json.loads(gh(["pr", "view", k, "-R", REPO, "--json", fields.replace(",isCrossRepository", "")])))
            except Exception as e:
                log(f"#{k} UNREAD {e}")
    if only:
        mine = [p for p in mine if p["number"] in only]
    live, why = (False, "--dry") if dry else live_ok()
    print(f"CA2 pass {UTC}: {len(mine)} guest PR(s); posting {'ON' if live else 'OFF'} ({why})")
    opn = [p for p in mine if p.get("state", "OPEN") == "OPEN"]
    rows, collect_ok = host_rows([(p["number"], p["headRefOid"][:8]) for p in opn])
    if not collect_ok:
        print("COLLECT-FAIL: a build host could not be read: only signer- or GitHub-decided states are written this pass "
              "(refused / red / green / signed / merged / closed); running and queued, which need the rows, keep their comment")

    def intake_of(n, head):
        try:
            x = json.load(open(f"{gg.ST}/verdict/{n}.json"))
            return x if x.get("head") == head else None
        except (OSError, ValueError):
            return None
    gref = git_refusals(gg, [p for p in opn if not intake_of(p["number"], p["headRefOid"])])
    stext, qtext = tail_text(SIGNLOG, 4_000_000), tail_text(MQUEUE, 200_000)
    try:
        msize = os.path.getsize(MERGELOG)
    except OSError:
        msize = 0
    new_left = int(E("CA2_NEW_PER_PASS", "1")); gap = int(E("CA2_NEW_GAP_S", "300"))
    for p in sorted(mine, key=lambda p: p["number"]):
        n, head = p["number"], p["headRefOid"]; key = str(n); rec = state["prs"].setdefault(key, {})
        try:
            if rec.get("head") != head:
                rec.update(head=head, head_seen=NOW, alerted=False, mlog_off=msize)
            intake = intake_of(n, head)
            if intake is None and n in gref:
                intake = {"pr": n, "head": head, "state": "refused", "reason": gref[n]}
            mpos, mref = merge_state(n, head, qtext, read_from(MERGELOG, rec.get("mlog_off", msize)))
            b, tails = decide(p, intake, rows.get((n, head[:8]), []), arm_result(n, head[:8]), signer_block(n, head[:8], stext), mpos, mref)
            ps = plain_sentences(b["reasons"])   # observer step 2: one plain sentence per reason (L3's map), for the visible text
            waiting = plain_lines(ps[0]) if ps is not None else None
            todo = plain_lines(ps[1]) if ps is not None else plain_lines(todo_lines(b["reasons"]))
            b = plain_block(b)      # step 1: the v1 block (read by the train-fix reader) keeps the scrubbed raw lines
            if not collect_ok and b["state"] in ("running", "queued"):
                continue      # L3 re-check N1: rows unread -> only the row-derived states are frozen; the signer's verdict still goes out
            age = int(NOW - rec["head_seen"])
            if b["state"] == "queued" and age > WAIT_ALERT_S and not rec.get("alerted"):
                with open(ALERTS, "a") as f:
                    f.write(f"{UTC} GUEST-WAIT-6H #{n} {head[:8]} queued {age // 3600} h at this head\n")
                rec["alerted"] = True
            first = not rec.get("comment_id")
            rv = review_of(n, head)
            body = render(b, tails, age, first, rv, todo, waiting)
            sigd = {k2: v for k2, v in b.items() if k2 != "updated"}
            if rv:      # only a PR with a review gets the key, so installing this re-edits no comment
                sigd["review"] = rv
            if todo:    # the author's action line is part of what they see
                sigd["todo"] = todo
            if waiting is not None:   # step 2: the plain waiting list is part of what they see
                sigd["waiting"] = waiting
            note = owner_note()
            if note and b["state"] in ("queued", "running", "refused", "red"):   # L9 12 Dec: the shown note is part of what they see, so a new/changed/removed NOTE re-edits; no NOTE = no key = no re-edit
                sigd["note"] = note
            sig = json.dumps(sigd, sort_keys=True)
            stat = status_of(b)
            open(f"{OUT}/{n}.md", "w").write(body)
            if not live:
                act = "create" if first else ("edit" if sig != rec.get("sig") else "nothing")
                print(f"DRY #{n} {head[:8]} {b['state']} would {act}; status {stat}")
                continue
            if sig == rec.get("sig") and rec.get("comment_id"):
                continue
            if not rec.get("comment_id"):
                cid = find_comment(n)
                if cid:
                    rec["comment_id"] = cid
            if rec.get("comment_id"):
                gh(["api", "-X", "PATCH", f"repos/{REPO}/issues/comments/{rec['comment_id']}", "--input", "-"],
                   {"body": render(b, tails, age, False, rv, todo, waiting)})
                log(f"#{n} {head[:8]} EDIT {b['state']}")
            else:
                if new_left <= 0 or NOW - state.get("last_new", 0) < gap:
                    print(f"PACED #{n} first comment waits (next after {gap} s gap, {new_left} left this pass)"); continue
                c = json.loads(gh(["api", "-X", "POST", f"repos/{REPO}/issues/{n}/comments", "--input", "-"], {"body": body}))
                rec["comment_id"] = c["id"]; state["last_new"] = NOW; new_left -= 1
                log(f"#{n} {head[:8]} CREATE {b['state']} comment {c['id']} (first contact)")
            if stat and (stat, head) != (tuple(rec.get("status") or ()), rec.get("status_head")):
                gh(["api", "-X", "POST", f"repos/{REPO}/statuses/{head}", "--input", "-"],
                   {"state": stat[0], "context": CONTEXT, "description": stat[1]})
                rec["status"], rec["status_head"] = list(stat), head
            rec["sig"] = sig
            if b["state"] in ("merged", "closed"):
                rec["final"] = b["state"]
        except Exception as e:
            log(f"#{n} SKIP {type(e).__name__}: {str(e)[:200]}")
            print(f"SKIP #{n} {type(e).__name__}: {str(e)[:200]}")
    tmp = STATE + ".tmp"
    json.dump(state, open(tmp, "w")); os.replace(tmp, STATE)
    return 0


def find_comment(n):
    """The box login's existing verdict comment on PR n (state lost or first run), else None."""
    cs = []
    for page in re.split(r"(?<=\])\s*(?=\[)", gh(["api", "--paginate", f"repos/{REPO}/issues/{n}/comments"]).strip() or "[]"):
        cs += json.loads(page)
    mine = [c for c in cs if (c.get("user") or {}).get("login") == AUTHOR and MARKER in (c.get("body") or "")]
    return max(mine, key=lambda c: c["id"])["id"] if mine else None


if __name__ == "__main__":
    sys.exit(main())
