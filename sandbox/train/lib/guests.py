"""Classify in-memory check results and evaluate their freshness."""

CARGO_MARK = '[example build unavailable]'


def cargo_blocked(x):
    """Accept a count of at least one or the synthetic marker in a log tail."""
    n = x.get('cargo_blocked')
    try:
        counted = not isinstance(n, bool) and n is not None and float(n) >= 1
    except (TypeError, ValueError):
        counted = False
    return counted or CARGO_MARK in str(x.get('tail') or '')


def classify(items, known=None):
    """Classify each check once, retaining its full key and discarding the tail.

    A blocked numeric failure takes precedence over the known baseline.
    TIMEOUT follows the baseline lookup. Other non-integers mean no run.
    Count malformed entries separately. A missing list yields None.
    """
    if not isinstance(items, list):
        return None
    known = known or {}
    out, unread = [], 0
    for x in items:
        if not isinstance(x, dict):
            unread += 1
            continue
        rc = x.get('rc')
        key = str(x.get('key') or '')
        number = isinstance(rc, int) and not isinstance(rc, bool)
        if not number and str(rc).strip().upper() != 'TIMEOUT':
            kind = 'not_run'
        elif number and rc == 0:
            kind = 'passed_blocked' if cargo_blocked(x) else 'passed'
        elif number and cargo_blocked(x):
            kind = 'blocked'
        elif key.strip() in known:
            kind = 'main_red'
        else:
            kind = 'failed'
        out.append((key, kind))
    return {'checks': out, 'unread': unread}


def arm_keys(checks, known=None):
    """Group raw or classified results by key. Only ordinary passes are counted."""
    c = checks if isinstance(checks, dict) else classify(checks, known)
    out = {'blocked': [], 'not_run': [], 'failed': [], 'main_red': [], 'passed_blocked': [], 'passed': 0, 'unread': 0}
    if not c:
        return out
    out['unread'] = c.get('unread', 0)
    for key, kind in c.get('checks') or []:
        if kind == 'passed':
            out['passed'] += 1
        else:
            out[kind].append(key)
    return out


def arm_state(res, since, head=''):
    """A recorded revision prefix takes precedence over the result timestamp."""
    if res is None:
        return 'none'
    if not res.get('ok'):
        return 'unknown'
    named, head = (res.get('head') or '').lower(), (head or '').lower()
    if named and head:
        return 'here' if head.startswith(named) else 'earlier'
    if since:
        return 'here' if (res.get('when') or 0) > since else 'earlier'
    return 'undated'
