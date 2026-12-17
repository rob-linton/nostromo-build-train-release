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
LIB_TESTS = (["train/tests/test_guests.py"], ["train/tests/test_live.py"], ["train/tests/test_guest_rows.py"], ["train/tests/test_watchdog.py", "a_guest_row_under_a_name_the_verdict_writer_cannot_find_is_said"])
WD_TESTS = (["train/tests/test_watchdog.py", "a_guest_change_waiting_with_nothing_started_is_said", "a_guest_change_with_nothing_runnable_is_one_info_line_not_a_warning",
             "a_guest_row_under_a_name_the_verdict_writer_cannot_find_is_said"],)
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
    "wd-the-rule-is-not-run": (WD, '    (rule_guest_waiting, "GUEST-", True),              # GUEST-WAITING and GUEST-NOTHING-RUNNABLE\n', ''),
    "wd-it-runs-on-a-stale-store": (WD, '    (rule_guest_waiting, "GUEST-", True),', '    (rule_guest_waiting, "GUEST-", False),'),
    "wd-a-failed-store-read-is-no-guests": (WD, '    except (sqlite3.Error, TypeError, ValueError):\n        return None\n    for m in mine:', '    except (sqlite3.Error, TypeError, ValueError):\n        return {"changes": []}\n    for m in mine:'),
    "wd-the-what-to-do-words-are-dropped": (WD, 'if nothing of it is runnable (documentation, end-to-end or "', 'if it is quiet (documentation, end-to-end or "'),
    "wd-the-log-line-is-shown-for-the-second-kind-only": (WD, 'if m["arm"] in ("none", "earlier") else ""', 'if m["arm"] == "here" else ""'),
    "wd-nothing-runnable-still-warns": (WD, '            if run is False:\n                nothing.append', '            if False:\n                nothing.append'),
    "wd-not-known-is-taken-as-nothing-runnable": (WD, '            if run is False:\n                nothing.append', '            if run is not True and run != "no-row":\n                nothing.append'),
    "wd-the-not-known-words-are-dropped": (WD, '+ ("" if run is True else " (what it touches is not known here, so it may have nothing runnable)"),', '+ "",'),
    "wd-a-runnable-change-is-said-as-not-known": (WD, '+ ("" if run is True else " (what it touches is not known here, so it may have nothing runnable)"),', '+ " (what it touches is not known here, so it may have nothing runnable)",'),
    "wd-a-list-cut-short-is-taken-as-whole": (WD, 'and n > 0 and len(files) == n\n', 'and n > 0\n'),
    "wd-an-empty-list-is-nothing-runnable": (WD, 'and n > 0 and len(files) == n\n', 'and len(files) == n\n'),
    "wd-a-list-older-than-the-commit-is-used": (WD, 'and since and seen > since):', 'and since):'),
    "wd-a-missing-cache-is-nothing-runnable": (WD, '    if not isinstance(e, dict):\n        return None, "the page\'s cache has no file list for it"', '    if not isinstance(e, dict):\n        return False, "no files"'),
    "wd-a-failed-plan-is-nothing-runnable": (WD, '        return None, f"the planner failed ({type(ex).__name__})"', '        return False, "nothing"'),
    "wd-a-planner-that-cannot-load-is-nothing-runnable": (WD, '    if planner is None:\n        return None, "the planner could not be loaded"', '    if planner is None:\n        return False, "nothing"'),
    "wd-the-info-line-is-a-warning": (WD, 'out.append(Alert("GUEST-NOTHING-RUNNABLE", "info",', 'out.append(Alert("GUEST-NOTHING-RUNNABLE", "warn",'),
    "wd-the-info-line-names-everyone": (WD, 'for n, _, why in nothing[:GUEST_WAITING_NAMES])', 'for n, _, why in nothing)'),
    "wd-the-info-line-drops-the-reason": (WD, '"; ".join(f"#{n} ({why})" for n, _, why in nothing[:GUEST_WAITING_NAMES])', '"; ".join(f"#{n}" for n, _, why in nothing[:GUEST_WAITING_NAMES])'),
    "wd-one-info-line-for-each-change": (WD, '    if nothing:\n        nothing.sort()\n        out.append(Alert("GUEST-NOTHING-RUNNABLE", "info",', '    for n_, h_, w_ in nothing:\n        out.append(Alert("GUEST-NOTHING-RUNNABLE %d" % n_, "info", w_, {}))\n    if False:\n        nothing.sort()\n        out.append(Alert("GUEST-NOTHING-RUNNABLE", "info",'),
    "wd-the-first-kind-is-quiet-when-nothing-is-runnable": (WD, '    ask = [m for m in mine if m["arm"] == "here" and not m["own_rows"]]', '    ask = [m for m in mine if not m["own_rows"]]\n    mine = [m for m in mine if m not in ask or m["arm"] == "here" or not (pr_changes(changes_path) or {}).get("p", {}).get(str(m["pr"]))]'),
    "wd-a-cache-over-the-limit-is-read": (WD, '            if st.st_size <= PR_CHANGES_MAX:\n                with open(path, "rb") as fh:\n                    d = json.loads(fh.read(PR_CHANGES_MAX + 1)', '            if True:\n                with open(path, "rb") as fh:\n                    d = json.loads(fh.read()'),
    "wd-the-cache-is-parsed-every-time": (WD, '    if _PRC["key"] != key:\n        v = None', '    if True:\n        v = None'),
    "wd-a-changed-cache-is-not-read-again": (WD, '    key = (path, st.st_mtime_ns, st.st_size)\n    if _PRC["key"] != key:', '    key = path\n    if _PRC["key"] != key:'),
    "wd-the-base-given-to-the-planner-is-none": (WD, 'planner.plan(files, pr, head, NO_BASE, arm=None', 'planner.plan(files, pr, head, None, arm=None'),
    "wd-lane-6s-documentation-rule-is-not-asked": (WD, '            is_doc = planner.load_is_doc(T.RR) if planner is not None else None', '            is_doc = None'),
    "wd-the-info-prefix-is-not-held-with-a-stale-store": (WD, '    (rule_guest_waiting, "GUEST-", True),', '    (rule_guest_waiting, "GUEST-WAITING", True),'),
    "wd-a-plan-with-a-row-is-nothing-runnable": (WD, '        if rows:\n            return True, "", norow', '        if False:\n            return True, "", norow'),
    "wd-a-plan-with-no-row-is-runnable": (WD, '        if rows:\n            return True, "", norow', '        if True:\n            return True, "", norow'),
    "wd-files-with-no-row-land-in-the-info-line": (WD, '        if norow:\n            return "no-row", "", norow', '        if False:\n            return "no-row", "", norow'),
    "wd-a-no-row-change-is-quiet": (WD, '            if run == "no-row":\n                eg =', '            if run == "no-row":\n                continue\n            if False:\n                eg ='),
    "wd-the-no-row-count-is-dropped-from-a-runnable-change": (WD, '(f"; {len(norow)} of its files have no row" if run is True and norow else "")', '""'),
    "wd-every-file-with-no-row-is-named": (WD, 'for x in norow[:GUEST_PATH_NAMES])', 'for x in norow)'),
    "wd-a-path-with-no-row-is-printed-as-it-is": (WD, 'eg = ", ".join(GU.safe_line(x, GUEST_PATH_MAX) for x', 'eg = ", ".join(x[:GUEST_PATH_MAX] for x'),
    "wd-a-path-with-no-row-is-not-cut": (WD, 'GUEST_PATH_NAMES, GUEST_PATH_MAX = 3, 80', 'GUEST_PATH_NAMES, GUEST_PATH_MAX = 3, 8000'),
    "wd-the-no-row-warning-says-not-known": (WD, '"someone must say what tests them)", "no", f"no row for {len(norow)} of its files"))', '"someone must say what tests them)", "not known", f"no row for {len(norow)} of its files"))'),
    "wd-the-no-row-files-are-not-kept-in-the-facts": (WD, 'm["runnable"], m["why"], m["norow"] = guest_runnable(', 'm["runnable"], m["why"], _ = guest_runnable('),
    "the-row-name-may-begin-with-a-digit-among-letters": (LIB, "    return r'[a-z]+%d(?:[a-z][a-z0-9]*)?' % int(pr)", "    return r'[a-z0-9]+%d(?:[a-z][a-z0-9]*)?' % int(pr)"),
    "the-row-name-need-not-hold-the-change-number": (LIB, "    return r'[a-z]+%d(?:[a-z][a-z0-9]*)?' % int(pr)", "    return r'[a-z]+(?:%d)?(?:[a-z][a-z0-9]*)?' % int(pr)"),
    "the-row-name-suffix-may-be-anything": (LIB, "    return r'[a-z]+%d(?:[a-z][a-z0-9]*)?' % int(pr)", "    return r'[a-z]+%d(?:[a-z0-9_.-]*)?' % int(pr)"),
    "a-row-name-is-matched-at-its-start-only": (LIB, "    return isinstance(stem, str) and re.fullmatch(guest_row_stem(pr), stem) is not None", "    return isinstance(stem, str) and re.match(guest_row_stem(pr), stem) is not None"),
    "a-row-at-any-commit-is-seen": (LIB, "    if m is None or m.group(1) != h8:", "    if m is None:"),
    "a-row-with-another-changes-number-is-seen": (LIB, "    return re.search(r'(?<![0-9])%s(?![0-9])' % n, stem) is not None or re.search(r'[0-9]{%d,}' % len(n), stem) is None", "    return True"),
    "a-row-with-no-number-is-unseen": (LIB, "    return re.search(r'(?<![0-9])%s(?![0-9])' % n, stem) is not None or re.search(r'[0-9]{%d,}' % len(n), stem) is None", "    return re.search(r'(?<![0-9])%s(?![0-9])' % n, stem) is not None"),
    "a-number-inside-a-longer-number-is-seen": (LIB, "    return re.search(r'(?<![0-9])%s(?![0-9])' % n, stem) is not None or re.search(r'[0-9]{%d,}' % len(n), stem) is None", "    return re.search(r'%s' % n, stem) is not None or re.search(r'[0-9]{%d,}' % len(n), stem) is None"),
    "a-row-name-may-begin-with-a-digit": (LIB, "SEEN_TAG = re.compile(r'[a-z][a-z0-9-]*-([0-9a-f]{8})-[a-z0-9]+')", "SEEN_TAG = re.compile(r'[a-z0-9][a-z0-9-]*-([0-9a-f]{8})-[a-z0-9]+')"),
    "a-row-name-is-matched-at-its-start-only-when-seen": (LIB, "    m = SEEN_TAG.fullmatch(tag)", "    m = SEEN_TAG.match(tag)"),
    "the-seen-rule-is-the-launch-pattern": (LIB, "    stem = tag.rsplit('-', 2)[0]\n", "    return re.fullmatch(guest_row_stem(n), tag.rsplit('-', 2)[0]) is not None\n    stem = tag.rsplit('-', 2)[0]\n"),
    "no-change-number-sees-everything": (LIB, "    except (TypeError, ValueError):\n        return False", "    except (TypeError, ValueError):\n        return True"),
    "wd-a-row-at-another-commit-is-charged": (WD, 'if len(m["head"]) >= 8 and sha8 == m["head"][:8] and pr in (None, m["pr"])', 'if pr in (None, m["pr"])'),
    "wd-a-row-of-another-change-is-charged": (WD, 'if len(m["head"]) >= 8 and sha8 == m["head"][:8] and pr in (None, m["pr"])', 'if len(m["head"]) >= 8 and sha8 == m["head"][:8]'),
    "wd-a-row-with-no-change-on-record-is-not-looked-at": (WD, 'and pr in (None, m["pr"])', 'and pr == m["pr"]'),
    "wd-the-unseen-rule-is-not-run": (WD, '    (rule_guest_row_unseen, "GUEST-ROW-UNSEEN", True),\n', ''),
    "wd-the-unseen-alert-is-info": (WD, '    return [Alert("GUEST-ROW-UNSEEN", "warn",', '    return [Alert("GUEST-ROW-UNSEEN", "info",'),
    "wd-every-unseen-row-is-named": (WD, '", ".join(GU.safe_line(t, 80) for t in tags[:GUEST_WAITING_NAMES])', '", ".join(GU.safe_line(t, 80) for t in tags)'),
    "wd-one-unseen-alert-for-each-change": (WD, '    return [Alert("GUEST-ROW-UNSEEN", "warn",\n                  f"{len(hits)} guest change(s) have test runs', '    return [Alert("GUEST-ROW-UNSEEN #%d" % n_, "warn", "x", {}) for n_, _, _ in hits] or [Alert("GUEST-ROW-UNSEEN", "warn",\n                  f"{len(hits)} guest change(s) have test runs'),
    "wd-a-seen-row-is-called-unseen": (WD, '                             and not GU.row_seen(str(tag), m["pr"], m["head"]))', '                             )'),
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
