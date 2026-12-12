#!/usr/bin/env python3
"""guest_gate.py (L6 4 Dec, Program C: C-A1 intake key, C-A3 guest tier and caps). Who may run rows on the build hosts.

One verdict per PR, from box-side files only (never the repo):
  FLEET  the author is in FLEET-LOGINS (the box login): every launch path behaves exactly as before.
  GUEST  the author is in GUESTS, the PR is ready (not draft), based on main, a ExampleOrg/sample_project branch (no fork), and has
         no `hold` label (Captain's Amendment 2, 4 Dec 10:24 AEDT: the `train` label is NOT required). Its rows wait in the
         guest tier (behind every fleet row) and count against GUEST-CAPS.
  DENY   anything else (an unlisted author, a fork, a draft, `hold`, not on main; and for intake: conflicts, the head lacks
         the tests-lane fix, an old head). A DENY row is never launched.
A sha that is no open PR's head and was never a non-fleet head (a union tree, a fleet head) is NONE: unchanged behaviour.

Files (dir GUEST_GATE_DIR, default rr/): GUESTS and FLEET-LOGINS (one login per line, # comments), GUEST-CAPS
("inflight N" and "rows N"; missing or unreadable = 0 = no guest work), guest-state/ (open.json snapshot, heads.tsv every
non-fleet head ever seen, rows.tsv guest rows launched, verdict/<PR>.json for the C-A2 comment).
CLI: guest_gate.py pr <N> | sha <sha40> [tag] | caps | sync | row-gate <tag> <sha40>     (fixtures: GUEST_GATE_OFFLINE=1)
"""
import fcntl, glob, hashlib, json, os, re, subprocess, sys, time, urllib.parse

RR = "/var/tmp/example-lane/rr"
D = os.environ.get("GUEST_GATE_DIR", RR)
ST = f"{D}/guest-state"
REPO, OWNER = "ExampleOrg/sample_project", "ExampleOrg"
CLONE = os.environ.get("GUEST_GATE_CLONE", "/home/reviewer/src/sample_project6")
OFFLINE = os.environ.get("GUEST_GATE_OFFLINE") == "1"
SNAP_MAX_S = 120
GUEST_LOCKS = tuple(os.environ.get("GUEST_GATE_LOCKS", "/tmp/l6-arm_worker-guest-i1 /tmp/l6-arm_worker-guest-i2").split())
LAUNCH = os.environ.get("GUEST_GATE_LAUNCH", f"{RR}/launch")


def _logins(name):
    try:
        return {l.split("#")[0].strip() for l in open(f"{D}/{name}") if l.split("#")[0].strip()}
    except OSError:
        return set()


def caps():
    c = {"inflight": 0, "rows": 0}
    try:
        for l in open(f"{D}/GUEST-CAPS"):
            f = l.split("#")[0].split()
            if len(f) == 2 and f[0] in c and f[1].isdigit():
                c[f[0]] = int(f[1])
    except OSError:
        pass
    return c


def _gh(args, timeout=60):
    if OFFLINE:
        raise RuntimeError("offline")
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.new"   # review MED: one temp name per process, so concurrent writers never mix
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def _append(path, line):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX); f.write(line + "\n")


FIELDS = "number,author,isDraft,baseRefName,isCrossRepository,headRepository,headRepositoryOwner,headRefName,headRefOid,labels,updatedAt"
GUEST_SNAP_MAX_S = 600   # review MED: a GUEST verdict from an older snapshot is re-read from GitHub first


def _snap_age():
    try:
        return time.time() - os.path.getmtime(f"{ST}/open.json")
    except OSError:
        return 1e9


def _note_heads(prs):
    """Remember every non-fleet head, for the old-head refusal. Only while the fleet list is readable (review H2: an
    unreadable list must never record fleet heads as non-fleet)."""
    fleet = _logins("FLEET-LOGINS")
    if not fleet:
        return
    seen = set(_heads())
    for x in prs:
        if x["author"]["login"] not in fleet and (x["headRefOid"], x["number"]) not in seen:
            _append(f"{ST}/heads.tsv", f"{x['headRefOid']}\t{x['number']}\t{x['author']['login']}")


def snapshot(fresh=False):
    """Open PRs, re-read from GitHub when older than SNAP_MAX_S (one gh call shared by every caller). On a failed read the
    old snapshot is kept and returned; a head missing from it is looked up by sha (sha_verdict)."""
    p = f"{ST}/open.json"
    # L8 5 Dec (L6 revert 01:03Z): a snapshot written before headRefName was a field is stale, whatever its age
    try:
        old_shape = "headRefName" not in (json.load(open(p)) or [{}])[0]
    except (OSError, ValueError, IndexError, TypeError):
        old_shape = False
    if (fresh or old_shape or _snap_age() > SNAP_MAX_S) and not OFFLINE:
        try:
            t0 = time.time()
            prs = json.loads(_gh(["pr", "list", "-R", REPO, "--state", "open", "-L", "2000", "--json", FIELDS]))
            # L6 9 Dec (XO, #86105 ARM-REFUSED 03:05Z): the list read takes ~4 s and many callers refresh at once; a read
            # that STARTED before another writer's newer snapshot must not overwrite it (a PR opened in between vanished).
            try:
                if os.path.getmtime(p) > t0:
                    _note_heads(prs)
                    return json.load(open(p))
            except (OSError, ValueError):
                pass
            _write(p, json.dumps(prs))
            _note_heads(prs)
            return prs
        except Exception as e:
            sys.stderr.write(f"GUEST-GATE-SNAPSHOT-UNREAD {type(e).__name__}: {e}\n")
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return []


def _heads():
    """[(sha, PR)] in file order (the last line for a sha is the newest)."""
    try:
        return [(l.split("\t")[0], int(l.split("\t")[1])) for l in open(f"{ST}/heads.tsv") if l.count("\t") >= 2]
    except OSError:
        return []


def _pushers(pr, fleet, guests):
    """("OK"|"GUEST"|"UNLISTED"|"UNKNOWN", login or why): who PUSHED the PR's head branch, from GitHub's activity API (each
    push, force push and branch creation with actor.login: GitHub's own record, not the forgeable git author/committer).
    OK only when every record is by a fleet login AND the newest record lands on the current head (else the record does not
    cover the head: UNKNOWN). A definitive answer is cached per (branch, head); UNKNOWN never is."""
    br, head = pr.get("headRefName") or "", pr.get("headRefOid") or ""
    if not br and re.fullmatch(r"[0-9a-f]{40}", head) and pr.get("number"):
        # L8 5 Dec (L6 revert 01:03Z): an older snapshot has no headRefName; read it for this PR (and its head must match)
        try:
            pv = json.loads(_gh(["api", f"repos/{REPO}/pulls/{int(pr['number'])}"], timeout=30))
            if (pv.get("head") or {}).get("sha") == head:
                br = (pv.get("head") or {}).get("ref") or ""
        except Exception as e:
            return "UNKNOWN", f"head branch unreadable ({type(e).__name__}: {str(e)[:80]})"
    if not br or not re.fullmatch(r"[0-9a-f]{40}", head):
        return "UNKNOWN", "no head branch or head sha to read the push record of"
    cp = f"{ST}/pushers/{hashlib.sha256(f'{br}\0{head}'.encode()).hexdigest()[:24]}.json"
    try:
        c = json.load(open(cp))
        if c[0] in ("OK", "GUEST", "UNLISTED"):
            return c[0], c[1]
    except (OSError, ValueError, IndexError, TypeError):
        pass
    q = urllib.parse.quote("refs/heads/" + br, safe="/")
    try:
        out = _gh(["api", "--paginate", f"repos/{REPO}/activity?ref={q}&direction=desc&per_page=100",
                   "--jq", '.[] | [(.actor.login // ""), (.after // ""), (.activity_type // "")] | @tsv'], timeout=60)
    except Exception as e:
        return "UNKNOWN", f"push record unreadable ({type(e).__name__}: {str(e)[:80]})"
    rows = [l.split("\t") for l in out.splitlines() if l.strip()]
    if not rows or len(rows[0]) < 2:
        return "UNKNOWN", "no push record for the head branch"
    if rows[0][1] != head:
        return "UNKNOWN", f"the newest push record ({rows[0][1][:8] or '?'}) is not the head {head[:8]}"
    others = sorted({r[0] for r in rows} - fleet)
    if not others:
        res = ("OK", "")
    elif all(o in guests for o in others):
        res = ("GUEST", others[0])
    else:
        res = ("UNLISTED", ",".join(o or "?" for o in others if o not in guests))
    _write(cp, json.dumps(res))
    return res


STRICT = {"DENY": 0, "UNKNOWN": 1, "GUEST": 2, "NONE": 3, "FLEET": 4}   # observer 11:47: the stricter verdict wins


def verdict(pr, draft_ok=False):
    """(FLEET|GUEST|DENY|UNKNOWN, reason) for one PR dict (gh pr list fields). No I/O but the two login files and, for a
    fleet-authored PR on ExampleOrg/sample_project, GitHub's push record of its head branch (_pushers; cached per head).
    Review H2: an unreadable or empty FLEET-LOGINS blocks GUESTS only; any other author is treated as before (FLEET).
    L8 5 Dec (observer/XO close (2)): the author alone is not enough, since a guest with push access can push onto a fleet
    PR's branch. A fleet-authored head counts as FLEET only when every recorded push to its branch is by a fleet login;
    a listed guest's push makes it a guest head (the guest checks below), anyone else's DENY, an unreadable record UNKNOWN."""
    a = (pr.get("author") or {}).get("login", "")
    fleet, guests = _logins("FLEET-LOGINS"), _logins("GUESTS")
    via = ""
    if a and a in fleet:
        if pr.get("isCrossRepository") or (pr.get("headRepositoryOwner") or {}).get("login") != OWNER:
            return "FLEET", f"fleet author {a}"   # a fork's branch is not in this repository's push record: as before
        pk, who = _pushers(pr, fleet, guests)
        if pk == "OK":
            return "FLEET", f"fleet author {a}"
        if pk == "UNKNOWN":
            return "UNKNOWN", f"fleet author {a}, but {who}: not launched, retried"
        if pk == "UNLISTED":
            return "DENY", f"fleet PR whose head branch was pushed by unlisted {who}"
        a, via = who, f" (fleet PR by {a}; its head branch was pushed by guest {who})"
    if not fleet:
        if a in guests:
            return "DENY", "rr/FLEET-LOGINS unreadable or empty: guest rows wait until it is fixed"
        return "FLEET", f"rr/FLEET-LOGINS unreadable or empty: {a or '?'} is not a listed guest, so as before"
    if not a or a not in guests:
        return "DENY", f"unlisted-author {a or '?'}"
    if pr.get("isCrossRepository") or (pr.get("headRepositoryOwner") or {}).get("login") != OWNER:
        return "DENY", "fork: the branch must be on ExampleOrg/sample_project"
    if pr.get("isDraft") and not draft_ok:
        return "DENY", "draft"
    if "hold" in {l.get("name") for l in pr.get("labels") or []}:
        return "DENY", "hold label"
    if pr.get("baseRefName") != "main":
        return "DENY", f"not-on-main (base {pr.get('baseRefName')})"
    if pr.get("isDraft"):   # draft_ok: only row_gate sets it, for a fleet lane's hand row (HAND_ROW); hold/fork/base still apply
        return "GUEST", "listed author, DRAFT (a fleet lane's hand row), on main, no hold" + via
    return "GUEST", "listed author, ready, on main, no hold" + via


def git_refusal(n, head):
    """Intake's cheap refusals that need git (guest heads only): conflicts with main, or no tests-lane fix. None = clean."""
    def g(*a, t=120):
        return subprocess.run(["git", "-C", CLONE, *a], capture_output=True, text=True, timeout=t)
    if g("cat-file", "-e", head + "^{commit}").returncode != 0:
        g("fetch", "-q", "origin", f"+pull/{n}/head:refs/l6g/pr{n}")
    if g("cat-file", "-e", head + "^{commit}").returncode != 0:
        return "head-unread (fetch failed; retried next pass)"
    if g("merge-tree", "--write-tree", "origin/main", head).returncode != 0:
        return "conflicts with main: rebase onto main"
    if "CHECK_TESTS_LANE_TEST_THREADS" not in g("show", f"{head}:scripts/check-tests-lane.sh").stdout:
        return "rebase needed: the head lacks the tests-lane fix (#85235/#85236)"
    return None


def pr_verdict(n):
    for x in snapshot():
        if x["number"] == n:
            k, why = verdict(x)
            return k, why, x
    return "DENY", "not an open PR (closed, merged or unread)", None


def _rest_pr(p):
    """A REST pulls object as the gh-pr-list fields verdict() reads (author straight from user.login: review H2)."""
    repo = (p.get("head") or {}).get("repo") or {}
    return {"number": p["number"], "author": {"login": (p.get("user") or {}).get("login", "")},
            "headRefOid": (p.get("head") or {}).get("sha", ""), "headRefName": (p.get("head") or {}).get("ref", ""),
            "isDraft": bool(p.get("draft")),
            "baseRefName": (p.get("base") or {}).get("ref", ""), "isCrossRepository": repo.get("full_name") != REPO,
            "headRepositoryOwner": {"login": (repo.get("owner") or {}).get("login", "")},
            "labels": [{"name": l.get("name")} for l in p.get("labels") or []]}


def _by_rest(sha, draft_ok=False):
    """(kind, PR, why) from GitHub's commit->pulls API. Review H1: only "No commit found" (a union tree, never pushed) is
    NONE; any other error is UNKNOWN, and an UNKNOWN row is not launched (its launcher retries)."""
    if OFFLINE:
        return "UNKNOWN", 0, "offline: no lookup"
    try:
        pulls = json.loads(_gh(["api", f"repos/{REPO}/commits/{sha}/pulls"], timeout=30))
    except Exception as e:
        if "No commit found" in str(e):
            return "NONE", 0, "not on GitHub (a union tree or a local commit)"
        return "UNKNOWN", 0, f"GitHub lookup failed ({type(e).__name__}: {str(e)[:80]}): retried"
    op = [_rest_pr(p) for p in pulls if p.get("state") == "open" and (p.get("head") or {}).get("sha") == sha]
    if not op:
        return "NONE", 0, "no open PR has this head"
    _note_heads(op)
    ks = [(verdict(x, draft_ok), x["number"]) for x in op]
    # observer 11:47 (was: the fleet verdict wins): a head shared by several PRs takes the STRICTEST verdict
    (k, why), n = min(ks, key=lambda v: STRICT.get(v[0][0], 0))
    return k, n, why


def sha_verdict(sha, draft_ok=False):
    """(kind, PR or 0, reason) for a row at `sha`: FLEET | GUEST | DENY | NONE (no open non-fleet PR has this head and it
    was never one) | UNKNOWN (cannot tell: not launched, retried)."""
    prs = snapshot()
    hit = [x for x in prs if x["headRefOid"] == sha]
    if hit:   # observer 11:47: several open PRs at one head take the STRICTEST verdict
        (k, why), x = min(((verdict(x, draft_ok), x) for x in hit), key=lambda v: STRICT.get(v[0][0], 0))
        if k == "GUEST" and _snap_age() > GUEST_SNAP_MAX_S and not OFFLINE:
            return _by_rest(sha, draft_ok)   # a stale GUEST is re-read (it may have turned draft or got `hold`)
        return k, x["number"], why
    hist = [n for h, n in _heads() if h == sha]
    if hist:   # a non-fleet head seen before: open PRs are in the snapshot, so it is an old head or a closed PR
        cur = {x["number"]: x for x in prs}
        n = hist[-1]
        # L6 9 Dec (XO, #86105 ARM-REFUSED 03:05Z): the snapshot is a cache; never DENY a known head from it alone. GitHub's
        # commit->pulls read decides: an open PR at this head takes its own verdict, UNKNOWN is retried (not launched),
        # and only NONE (no open PR has this head) keeps the old-head / not-open refusal below.
        k, rn, why = _by_rest(sha, draft_ok)
        if k != "NONE":
            return k, rn, why
        if n in cur:
            return "DENY", n, f"old head: #{n} is now at {cur[n]['headRefOid'][:8]}"
        return "DENY", n, f"#{n} is not open"
    return _by_rest(sha, draft_ok)   # a head newer than the snapshot (or a union tree)


def _row_states(tags):
    import importlib.util as iu
    sp = iu.spec_from_file_location("slot_mover", f"{RR}/slot-mover.py")
    m = iu.module_from_spec(sp); sp.loader.exec_module(m)
    # build-train 12 Dec (Captain: no tries at a stopped host): a row on a host flagged HOST_STOPPED_DIR/HOST-STOPPED-<host>
    # is not read over ssh. It reads UNKNOWN, the answer the timed-out ssh gave (poll_states: no output = UNKNOWN), so every
    # caller decides as before, without the ssh (up to 120 s a pass at worker_a, every intake pass). The flag gone, it is read again.
    stopped = [t for t in tags if host_stopped(m.HOST_OF.get(t.rsplit("-", 1)[-1], ""))]
    out = m.poll_states([t for t in tags if t not in stopped]) if len(stopped) < len(tags) else {}
    out.update({t: "UNKNOWN" for t in stopped})
    return out


HOST_STOPPED_DIR = os.environ.get("GUEST_GATE_HOST_STOPPED_DIR", "/var/tmp/lane-nine")   # fixtures point it at a temp dir


def host_stopped(host):
    return bool(host) and os.path.exists(f"{HOST_STOPPED_DIR}/HOST-STOPPED-{host}")


def _host_of(tags):
    """{tag: host} from the slot letter, through slot-mover's HOST_OF (the map poll_states uses). {} if unreadable."""
    try:
        import importlib.util as iu
        sp = iu.spec_from_file_location("slot_mover", f"{RR}/slot-mover.py")
        m = iu.module_from_spec(sp); sp.loader.exec_module(m)
        return {t: m.HOST_OF.get(t.rsplit("-", 1)[-1], "") for t in tags}
    except Exception:
        return {}


def guest_arms_running():
    n = 0
    for lk in GUEST_LOCKS:
        try:
            with open(lk, "a") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); fcntl.flock(f, fcntl.LOCK_UN)
        except BlockingIOError:
            n += 1
        except OSError:
            pass
    return n


def guest_rows_running(states=None):
    """Guest rows launched (a launch record exists) and not ENDED, plus guest arms holding their host lock."""
    try:
        tags = [l.split("\t")[0] for l in open(f"{ST}/rows.tsv") if l.strip()]
    except OSError:
        tags = []
    tags = [t for t in dict.fromkeys(tags) if os.path.exists(f"{LAUNCH}/{t}.json")
            and time.time() - os.path.getmtime(f"{LAUNCH}/{t}.json") < 24 * 3600]
    st = (states or _row_states)(tags) if tags else {}
    # L6 12 Dec (optimiser YES 03:43Z, observer's design): a row on a STOPPED host reads UNKNOWN for ever (its host cannot
    # be read over ssh), so after worker_a was stopped for good 56 such rows held the cap (12) shut and every guest row was
    # refused. A host is stopped when HOST_STOPPED_DIR/HOST-STOPPED-<host> exists: the same flag the signer reads, so one
    # switch covers both and nothing goes stale when a host returns. Only UNKNOWN rows on a flagged host are left out; a
    # row read QUEUED or STARTED, or on any other host, counts as before. In plain English: rows on a machine that is
    # switched off are not running, so they no longer use up the guests' places.
    hof = _host_of(tags)
    return sum(1 for t in tags if st.get(t) != "ENDED"
               and not (st.get(t) == "UNKNOWN" and host_stopped(hof.get(t, "")))) + guest_arms_running()


# L6 12 Dec (XO + observer YES in principle, #86099): a fleet lane's HAND row (tag l<lane digit><letters><PR>..., e.g.
# l7cv16099) at a guest's DRAFT head reads GUEST (guest tier, counted against the GUEST-CAPS rows cap) instead of DENY "draft",
# so a lane can test a guest draft by hand (Captain rule 2). Every automatic path keeps DENY: the guest launcher's tags
# (gfe/gfa/a<PR>r/glk/gated/a<PR>tls/gcb), autocover (cover/gated/gatednx) and intake never start with l<digit>. Hold, fork,
# unlisted-author and not-on-main still DENY a hand row. In plain English: a lane may run its own tests on a guest's
# unfinished pull request; nothing automatic does.
HAND_ROW = re.compile(r"l[1-9][a-z]+[0-9]{4,6}([^0-9].*)?")


def row_gate(tag, sha, states=None):
    """slot_tier.py calls this for every row. (kind, reason): NONE/FLEET launch as before; GUEST launches in the guest
    tier (the row is recorded); DENY, CAP and UNKNOWN are not launched (UNKNOWN and CAP: the launcher retries).
    A fleet hand row (HAND_ROW) at a guest draft head reads GUEST (L6 12 Dec, #86099)."""
    k, n, why = sha_verdict(sha, draft_ok=bool(HAND_ROW.fullmatch(tag or "")))
    if k != "GUEST":
        return k, (f"#{n} " if n else "") + why
    c = caps()["rows"]
    try:
        r = guest_rows_running(states)
    except Exception as e:   # cannot count: no guest row starts (fail closed); its launcher retries
        return "CAP", f"#{n} guest rows running unreadable ({type(e).__name__}: {e})"
    if r >= c:
        return "CAP", f"#{n} guest rows running {r} >= cap {c} (rr/GUEST-CAPS): retried by its launcher"
    _append(f"{ST}/rows.tsv", f"{tag}\t{sha}\t{n}\t{int(time.time())}")
    return "GUEST", f"#{n} {why}; guest rows running {r} < cap {c}"



def sha_cli(args):
    """`sha <sha40> [tag]`: the line a slot's q() reads to pick its target tier. With the row's tag, a fleet HAND_ROW at a
    guest draft head reads GUEST here exactly as row_gate reads it (L6 12 Dec, XO (B): without the tag, q() expected the
    l6 target while row_gate launched the row in the guest tier, and the slot's target guard stopped l7cv16099 rc=3)."""
    try:
        tag = args[1] if len(args) > 1 else ""
        k, n, why = sha_verdict(args[0], draft_ok=bool(HAND_ROW.fullmatch(tag)))
        return f"{k} {n} {why}"
    except Exception as e:   # review H1: a gate error is never an empty answer that callers could read as "go"
        return f"UNKNOWN 0 gate error {type(e).__name__} {str(e)[:100]}"

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["pr"]:
        k, why, _ = pr_verdict(int(a[1])); print(k, a[1], why)
    elif a[:1] == ["sha"]:
        print(sha_cli(a[1:]))
    elif a[:1] == ["caps"]:
        print(" ".join(f"{k} {v}" for k, v in caps().items()), "| guest rows running", guest_rows_running())
    elif a[:1] == ["sync"]:
        print(len(snapshot(fresh=True)), "open PRs")
    elif a[:1] == ["row-gate"]:
        k, why = row_gate(a[1], a[2]); print(k, why)
    else:
        sys.exit(__doc__)
