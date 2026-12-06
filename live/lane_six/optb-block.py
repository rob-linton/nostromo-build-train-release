# C-C3 option B (XO ruling 7 Dec; L6; M1/M2/M3 per XO after the pilot review): a fleet row is no longer refused just because GitHub
# could not be read (the 4 Dec rate limit refused 5 fleet rows GUEST-UNKNOWN). On a push-record lookup FAILURE only (an exception
# from gh: rate limit, network), and only for a fleet author (unlisted and guest authors are never helped), the gate falls back to:
#   1. a cached OK for the same head sha (every push to the branch up to that head was by a fleet login; guest-state/pushers/ok-<sha>);
#   2. FLEET only if EVERY login with push access to ExampleOrg/sample_project is in FLEET-LOGINS (then nobody else can have pushed onto
#      the branch). One cached read of the collaborators list (guest-state/push-logins.json), valid at most PUSH_MAX_S and only for
#      the FLEET-LOGINS and GUESTS lists it was read under (a change to either re-reads it). Kept warm on the healthy path: every
#      successful open-PR snapshot re-reads it once it is PUSH_WARM_S old (M3), so it is there when an outage starts.
# Fail-closed everywhere else (M2): an unreadable FLEET-LOGINS or GUESTS, an empty or unreadable collaborators list, any login that
# is not a plain GitHub login, a permissions object that is missing or not a plain read/triage role (an unexpected value counts as
# push), any login with push outside FLEET-LOGINS (App, bot or human) -> UNKNOWN (not launched, retried). A failed read is never cached.
# Limit: GitHub Apps that hold contents:write through an installation are not collaborators and are not listed by this API.
PUSH_MAX_S = 3600
PUSH_WARM_S = 3000
NO_PUSH_ROLES = ("read", "triage")


def _ok_path(sha):
    return f"{ST}/pushers/ok-{sha}"


def _ok_put(sha):
    if re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        _write(_ok_path(sha), "OK\n")


def _ok_cached(sha):
    try:
        return bool(re.fullmatch(r"[0-9a-f]{40}", sha or "")) and open(_ok_path(sha)).read().strip() == "OK"
    except OSError:
        return False


def _logins_strict(name):
    """The login set, or None when the file cannot be read (M2: the fallback treats that as UNKNOWN, never as an empty list)."""
    try:
        return {l.split("#")[0].strip() for l in open(f"{D}/{name}") if l.split("#")[0].strip()}
    except (OSError, UnicodeDecodeError):
        return None


def _lists_key(fleet, guests):
    return hashlib.sha256(("F\n" + "\n".join(sorted(fleet)) + "\nG\n" + "\n".join(sorted(guests))).encode()).hexdigest()


def _read_push_logins():
    """Every collaborator login with push access (sorted list), or None when the list cannot be read or looks wrong."""
    try:
        out = _gh(["api", "--paginate", f"repos/{REPO}/collaborators?per_page=100&affiliation=all",
                   "--jq", '.[] | [(.login // ""), ((.permissions // {}) | [(.push // "x"), (.maintain // "x"), (.admin // "x")] | map(tostring) | join(",")), (.role_name // "")] | @tsv'],
                  timeout=60)
    except Exception:
        return None
    push = set()
    rows = [l.split("\t") for l in out.splitlines() if l.strip()]
    if not rows:
        return None   # a repository always has an owner or admin: an empty list is a bad read
    for r in rows:
        if len(r) != 3:
            return None
        login, perms, role = r
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", login):
            push.add(login or "?")   # not a plain login (a bot, an App, garbage): counted as push, so never in FLEET-LOGINS
            continue
        flags = perms.split(",")
        if flags == ["false", "false", "false"] and role in NO_PUSH_ROLES:
            continue   # the only shape that counts as no push
        push.add(login)
    return sorted(push)


def _push_logins(fleet, guests, refresh_after=PUSH_MAX_S):
    """(list|None, why) from the cache when it is younger than refresh_after and read under these lists; else a fresh read."""
    p, key = f"{ST}/push-logins.json", _lists_key(fleet, guests)
    try:
        c = json.load(open(p))
        age = time.time() - float(c["t"])
        if c["key"] == key and 0 <= age <= min(refresh_after, PUSH_MAX_S) and isinstance(c["push"], list):
            return c["push"], f"push access list read {int(age)} s ago"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    push = _read_push_logins()
    if push is None:
        return None, "push access list unreadable"
    _write(p, json.dumps({"key": key, "t": time.time(), "push": push}))
    return push, "push access list read now"


def warm_push_logins():
    """M3: called after a successful open-PR snapshot (GitHub is answering): re-read the list once it is PUSH_WARM_S old."""
    fleet, guests = _logins_strict("FLEET-LOGINS"), _logins_strict("GUESTS")
    if fleet and guests is not None:
        try:
            _push_logins(fleet, guests, refresh_after=PUSH_WARM_S)
        except Exception as e:
            sys.stderr.write(f"GUEST-GATE-PUSHLIST-WARM-FAIL {type(e).__name__}: {e}\n")


def _fleet_fallback(pr, a, failed_why):
    """verdict() for a fleet author whose push record could not be READ. FLEET only under rule 1 or 2 above; else UNKNOWN."""
    head = pr.get("headRefOid") or ""
    if _ok_cached(head):
        return "FLEET", f"fleet author {a} ({failed_why}; cached OK for head {head[:8]})"
    fleet, guests = _logins_strict("FLEET-LOGINS"), _logins_strict("GUESTS")
    if not fleet or guests is None:
        return "UNKNOWN", f"fleet author {a}, but {failed_why} (FLEET-LOGINS or GUESTS unreadable or empty): not launched, retried"
    push, why = _push_logins(fleet, guests)
    if push is None:
        return "UNKNOWN", f"fleet author {a}, but {failed_why} ({why}): not launched, retried"
    others = [x for x in push if x not in fleet]
    if others:
        return "UNKNOWN", f"fleet author {a}, but {failed_why} (push access outside FLEET-LOGINS: {','.join(others[:5])}; {why}): not launched, retried"
    return "FLEET", f"fleet author {a} ({failed_why}; every login with push access is in FLEET-LOGINS: {why})"
