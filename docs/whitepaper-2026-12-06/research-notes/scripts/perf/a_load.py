"""Load git history, per-commit file lists and the GitHub PR pull into one table (imported by the analysis scripts)."""
import sys, os, re, json, glob, datetime, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

DOC_RE = re.compile(r"^(Documentation/|docs/|reports/|\.claude/|MCP-chrome-testing/|chat/design/|\{docs)|(^|/)[^/]*\.(md|mdx|txt|png|webp|jpg|jpeg|svg|pdf)$|^CLAUDE\.md$|^README")
TEST_RE = re.compile(r"^backend/crates/[^/]+/tests/|^backend/crates/[^/]+/benches/|^(frontend|chat)/(test|integration_test)/|^packages/[^/]+/test/|^e2e/|^tests/|^test/|^keyservice/.*/(test|tests)/|^tools/[^/]+/tests?/|^bench/|^backend/fuzz/|_test\.dart$")
BACK_RE = re.compile(r"^backend/")
FLUT_RE = re.compile(r"^(frontend|chat|packages)/|^keyservice/(admin|cli)/|^tools/(policy_pulse|demo)/")

def classify(files):
    """docs-only / test-only / backend / flutter / other; exclusive, in that order of test."""
    if not files: return "empty"
    nd = [f for f in files if not DOC_RE.search(f)]
    if not nd: return "docs-only"
    nt = [f for f in nd if not TEST_RE.search(f)]
    if not nt: return "test-only"
    b = any(BACK_RE.search(f) for f in nt); fl = any(FLUT_RE.search(f) for f in nt)
    if b and fl: return "backend+flutter"
    if b: return "backend code"
    if fl: return "flutter code"
    return "other (scripts, deploy, tools, CI)"

def load_numstat(path):
    files = collections.defaultdict(list); cur = None
    for l in open(path, errors="replace"):
        l = l.rstrip("\n")
        if l.startswith("@@"): cur = l[2:]; files[cur]
        elif l and cur:
            p = l.split("\t")
            if len(p) == 3: files[cur].append(p[2])
    return files

def load_git(path):
    out = []
    for l in open(path, errors="replace"):
        p = l.rstrip("\n").split("\t")
        m = re.search(r"\(#(\d+)\)$", p[5])
        out.append(dict(sha=p[0], ad=iso(p[1]), cd=iso(p[2]).astimezone(UTC), committer=p[4], pr=int(m.group(1)) if m else None, subj=p[5]))
    return out

def load_prs():
    prs = {}; counts = {}
    for f in sorted(glob.glob(f"{S}/gh/prs-*.jsonl")):
        n = 0; ic = None
        for l in open(f):
            d = json.loads(l); ic = d["issueCount"]
            for x in d["nodes"]:
                if not x: continue
                n += 1; prs[x["number"]] = x
        counts[os.path.basename(f)] = (n, ic)
    return prs, counts

def train_merges():
    """merge sha -> (branch, pr, head8, time-only string) from the two merge-loop logs."""
    tm = {}
    for path in ("/var/tmp/example-lane/rr/automerge.log", "/var/tmp/example-lane/rr/automerge-l9.log"):
        for l in open(path, errors="replace"):
            m = re.match(r"(\d\d:\d\d:\d\dZ) AUTOMERGED #(\d+) (\w+) -> (\S+) ([0-9a-f]{40})", l)
            if m: tm[m.group(5)] = (m.group(4), int(m.group(2)), m.group(3), os.path.basename(path))
    return tm
