#!/usr/bin/env python3
"""guests-mutants.py: plant one fault at a time in a copy of train/lib/guests.py (who is a guest; the guest arm's standard
checks) or of the watchdog's GUEST-WAITING rule, and require the tests to FAIL on each. A fault the tests do not catch
is a check that cannot fail. Works on a copy of train/ in a temp folder; nothing live and nothing in the checkout is
changed. Run: python3 train/tests/guests-mutants.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
LIB, WD = "train/lib/guests.py", "train/bin/watchdog.py"
LIB_TESTS = (["train/tests/test_guests.py"], ["train/tests/test_live.py"], ["train/tests/test_guest_rows.py"])
WD_TESTS = (["train/tests/test_watchdog.py", "a_guest_change_waiting_with_nothing_started_is_said"],)
M = {
    "a-robot-with-the-bot-suffix-only": (LIB, "    if s.endswith('[bot]') or s.startswith('app/'):", "    if s.endswith('[bot]'):"),
    "no-login-is-a-guest": (LIB, "    if not s:\n        return NOT_KNOWN", "    if False:\n        return NOT_KNOWN"),
    "the-fleet-login-is-compared-as-typed": (LIB, "    s = str(login or '').strip().lower()\n    if not s:", "    s = str(login or '').strip()\n    if not s:"),
    "any-label-with-hold-in-it-is-a-hold": (LIB, "HOLD_LABEL = re.compile(r'(^|[-_ ])hold$|^hold([-_ ]|$)', re.I)", "HOLD_LABEL = re.compile(r'hold', re.I)"),
    "a-timeout-is-not-run": (LIB, "        if not number and str(rc).strip().upper() != 'TIMEOUT':", "        if not number:"),
    "a-cargo-blocked-check-is-failed": (LIB, "        elif number and cargo_blocked(x):\n            kind = 'blocked'", "        elif False:\n            kind = 'blocked'"),
    "the-marker-alone-does-not-count": (LIB, "    return counted or CARGO_MARK in str(x.get('tail') or '')", "    return counted"),
    "the-count-alone-does-not-count": (LIB, "    return counted or CARGO_MARK in str(x.get('tail') or '')", "    return CARGO_MARK in str(x.get('tail') or '')"),
    "a-count-written-as-text-does-not-count": (LIB, "counted = not isinstance(n, bool) and n is not None and float(n) >= 1", "counted = isinstance(n, int) and not isinstance(n, bool) and n >= 1"),
    "passed-with-cargo-blocked-is-plain-passed": (LIB, "            kind = 'passed_blocked' if cargo_blocked(x) else 'passed'", "            kind = 'passed'"),
    "the-page-does-not-count-it-as-passed": (LIB, "        if kind in ('passed', 'passed_blocked'):", "        if kind == 'passed':"),
    "the-list-key-is-compared-with-its-spaces": (LIB, "        elif key.strip() in known:", "        elif key in known:"),
    "the-list-wins-over-needs-a-build-host": (LIB, "        elif number and cargo_blocked(x):\n            kind = 'blocked'\n        elif key.strip() in known:\n            kind = 'main_red'",
                                              "        elif key.strip() in known:\n            kind = 'main_red'\n        elif number and cargo_blocked(x):\n            kind = 'blocked'"),
    "an-item-that-is-no-dict-is-not-counted": (LIB, "            unread += 1\n            continue", "            continue"),
    "tail-text-is-kept": (LIB, "        out.append((key, kind))", "        out.append((key + str(x.get('tail') or ''), kind))"),
    # (the size test alone is not a fault the tests can see: the read below it stops at the same limit, and a list cut there never parses)
    "a-file-of-any-size-is-read": (LIB, "        if st.st_size <= ARM_MAX:\n            with open(path, 'rb') as fh:\n                items = json.loads(fh.read(ARM_MAX + 1)",
                                   "        if True:\n            with open(path, 'rb') as fh:\n                items = json.loads(fh.read()"),
    "the-oldest-result-file-is-read": (LIB, "        if best is None or st.st_mtime > best[1].st_mtime:", "        if best is None or st.st_mtime < best[1].st_mtime:"),
    "a-result-in-the-same-second-counts": (LIB, "        return 'here' if (res.get('when') or 0) > since else 'earlier'", "        return 'here' if (res.get('when') or 0) >= since else 'earlier'"),
    "the-arm-log-does-not-decide": (LIB, "    if named and head:\n        return 'here' if head.startswith(named) else 'earlier'", "    if False:\n        return 'here' if head.startswith(named) else 'earlier'"),
    "an-unreadable-result-is-no-result": (LIB, "    if not res.get('ok'):\n        return 'unknown'", "    if not res.get('ok'):\n        return 'none'"),
    "a-log-of-a-later-attempt-names-the-commit": (LIB, "st.st_mtime) <= 120:", "st.st_mtime) <= 10 ** 9:"),
    "control-characters-pass-into-the-line": (LIB, "ch if ch.isprintable() else", "ch if True else"),
    "the-log-line-is-not-cut": (LIB, "    return out[:limit]\n\n\ndef arm_log_tail", "    return out\n\n\ndef arm_log_tail"),
    "the-log-is-read-from-its-start": (LIB, "            fh.seek(max(0, size - LOG_TAIL_MAX))", "            fh.seek(0)"),
    "the-full-keys-are-the-short-ones": (LIB, "        full = dict(out, checks=c['checks'], unread=c['unread'])", "        full = dict(out, checks=[(short_key(k), v) for k, v in c['checks']], unread=c['unread'])"),
    "wd-one-second-at-the-commit-is-enough": (WD, 'and ch["since"] and now - ch["since"] > GUEST_WAITING_S:', 'and ch["since"] and now - ch["since"] > 0:'),
    "wd-one-second-since-the-checks-is-enough": (WD, 'and ch["arm_when"] and now - ch["arm_when"] > GUEST_WAITING_S:', 'and ch["arm_when"] and now - ch["arm_when"] > 0:'),
    "wd-exactly-the-threshold-fires": (WD, 'and ch["since"] and now - ch["since"] > GUEST_WAITING_S:', 'and ch["since"] and now - ch["since"] >= GUEST_WAITING_S:'),
    "wd-a-draft-is-said": (WD, '        if ch["draft"] or not any(x in GU.TRAIN_LABELS', '        if not any(x in GU.TRAIN_LABELS'),
    "wd-a-hold-label-is-ignored": (WD, ' or any(GU.HOLD_LABEL.search(x) for x in labs) or str(ch["pr"]) in held:', ' or str(ch["pr"]) in held:'),
    "wd-the-hold-file-is-ignored": (WD, ' or str(ch["pr"]) in held:', ':'),
    "wd-no-train-label-is-said": (WD, 'if ch["draft"] or not any(x in GU.TRAIN_LABELS for x in labs) or', 'if ch["draft"] or'),
    "wd-a-fleet-change-is-said": (WD, '            if GU.author_kind(author) != "guest":\n                continue', '            if False:\n                continue'),
    "wd-a-closed-change-is-said": (WD, """FROM changes WHERE state = 'OPEN'").fetchall()\n        mine = []""", """FROM changes").fetchall()\n        mine = []"""),
    "wd-the-store-rows-are-not-counted": (WD, '        m["own_rows"] = started.get(m["head"][:8], 0) if len(m["head"]) >= 8 else 0', '        m["own_rows"] = 0'),
    "wd-any-row-in-the-store-counts": (WD, '        m["own_rows"] = started.get(m["head"][:8], 0) if len(m["head"]) >= 8 else 0', '        m["own_rows"] = sum(started.values()) + 1'),
    "wd-a-result-for-an-earlier-commit-is-quiet": (WD, '        if ch["arm"] in ("none", "earlier") and ch["since"]', '        if ch["arm"] == "none" and ch["since"]'),
    "wd-an-unreadable-result-is-no-result": (WD, '        m["arm"] = GU.arm_state(res, m["since"], m["head"])', '        m["arm"] = GU.arm_state(res, m["since"], m["head"]).replace("unknown", "none")'),
    "wd-every-name-is-printed": (WD, 'said = "; ".join(x[4] for x in hits[:GUEST_WAITING_NAMES])', 'said = "; ".join(x[4] for x in hits)'),
    "wd-the-alert-is-info": (WD, '    return [Alert("GUEST-WAITING", "warn",', '    return [Alert("GUEST-WAITING", "info",'),
    "wd-one-alert-for-each-change": (WD, '    return [Alert("GUEST-WAITING", "warn",\n                  f"{len(hits)} guest change(s)', '    return [Alert("GUEST-WAITING %d" % x[0], "warn", x[4], {}) for x in hits] or [Alert("GUEST-WAITING", "warn",\n                  f"{len(hits)} guest change(s)'),
    "wd-the-rule-is-not-run": (WD, '    (rule_guest_waiting, "GUEST-WAITING", True),\n', ''),
    "wd-it-runs-on-a-stale-store": (WD, '    (rule_guest_waiting, "GUEST-WAITING", True),', '    (rule_guest_waiting, "GUEST-WAITING", False),'),
    "wd-a-failed-store-read-is-no-guests": (WD, '    except (sqlite3.Error, TypeError, ValueError):\n        return None\n    for m in mine:', '    except (sqlite3.Error, TypeError, ValueError):\n        return {"changes": []}\n    for m in mine:'),
    "wd-the-what-to-do-words-are-dropped": (WD, 'if nothing of it is runnable (documentation, end-to-end or "', 'if it is quiet (documentation, end-to-end or "'),
    "wd-the-log-line-is-shown-for-the-second-kind-only": (WD, 'if m["arm"] in ("none", "earlier") else ""', 'if m["arm"] == "here" else ""'),
    "wd-the-threshold-is-not-from-the-environment": (WD, 'GUEST_WAITING_S = _env("GUEST_WAITING_S", 7200)', 'GUEST_WAITING_S = 7200'),
}


def main():
    src = {p: open(os.path.join(REPO, p)).read() for p in (LIB, WD)}
    missed = []
    for name, (path, old, new) in M.items():
        if src[path].count(old) != 1:
            print('BROKEN %s: its text is in %s %d times, not once' % (name, path, src[path].count(old)))
            missed.append(name)
            continue
        t = tempfile.mkdtemp(prefix='guests-mutant-')
        try:
            shutil.copytree(os.path.join(REPO, 'train'), os.path.join(t, 'train'), ignore=shutil.ignore_patterns('__pycache__'))
            open(os.path.join(t, path), 'w').write(src[path].replace(old, new))
            red = None
            for cmd in (LIB_TESTS if path == LIB else WD_TESTS):
                r = subprocess.run([sys.executable, '-B', os.path.join(t, cmd[0])] + cmd[1:], capture_output=True, text=True, timeout=600,
                                   env={k: v for k, v in os.environ.items() if not k.startswith(('TRAIN_', 'GUEST'))})
                if r.returncode != 0:
                    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL ')]
                    red = '%s: %s' % (os.path.basename(cmd[0]), ('%d failed, first: %s' % (len(fails), fails[0][5:95])) if fails else 'stopped with an error')
                    break
            if red:
                print('caught %s: %s' % (name, red))
            else:
                print('MISSED %s: the tests stayed green' % name)
                missed.append(name)
        finally:
            shutil.rmtree(t, ignore_errors=True)
    print('%d faults planted, %d caught, %d missed' % (len(M), len(M) - len(missed), len(missed)))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
