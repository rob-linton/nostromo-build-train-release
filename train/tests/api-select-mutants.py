#!/usr/bin/env python3
"""api-select-mutants.py: plant one fault at a time in a copy of the API test selection
(train/patches/check-tests-lane-api-select.py), of its replay (train/bin/measure/api_narrow_replay.py) or of the watchdog's
ROW-WHOLE-BACKEND rule, and require the tests to FAIL on each. A fault the tests do not catch is a check that cannot
fail. Works on a copy of train/ in a temp folder, under its own TMPDIR; nothing live and nothing in the checkout is changed.
Run: python3 train/tests/api-select-mutants.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SEL, REP, WD = 'train/patches/check-tests-lane-api-select.py', 'train/bin/measure/api_narrow_replay.py', 'train/bin/watchdog.py'
TESTS = {SEL: ['train/tests/test_api_select.py'], REP: ['train/tests/test_api_select.py'], WD: ['train/tests/test_watchdog.py']}
M = {
    "a-deleted-program-is-selected": (SEL, "            elif not os.path.isfile(os.path.join(tests, rest)):", "            elif False:"),
    "a-hostile-program-name-is-selected": (SEL, "            elif not NAME.fullmatch(rest[:-3]):", "            elif False:"),
    "a-name-need-only-begin-plain": (SEL, "            elif not NAME.fullmatch(rest[:-3]):", "            elif not NAME.match(rest[:-3]):"),
    "a-file-that-is-no-rs-file-is-a-program": (SEL, "            if not rest.endswith('.rs'):", "            if False:"),
    "a-path-with-dot-dot-is-placed": (SEL, "        if '\\x00' in p or any(x in ('', '.', '..') for x in parts):", "        if '\\x00' in p:"),
    "another-crates-test-is-selected": (SEL, "        if not p.strip() or not p.startswith(CRATE_TESTS + '/'):", "        if not p.strip() or CRATE_TESTS + '/' not in p:\n            continue\n        p = p[p.index(CRATE_TESTS):]\n        if False:"),
    "a-helper-change-selects-nothing": (SEL, "        for n in users:\n            why.setdefault(n, 'includes changed helper tests/%s' % folder)", "        for n in []:\n            why.setdefault(n, 'includes changed helper tests/%s' % folder)"),
    "a-helper-change-selects-every-program": (SEL, "        users = [n for n in sorted(known) if includes(known[n], folder)]", "        users = sorted(known)"),
    "mod-in-a-comment-or-string-counts": (SEL, "r'(?m)^[ \\t]*(?:pub(?:\\([a-z:_ ]+\\))?[ \\t]+)?mod[ \\t]+%s[ \\t]*;' % d", "r'mod[ \\t]+%s[ \\t]*;' % d"),
    "pub-mod-does-not-count": (SEL, "r'(?m)^[ \\t]*(?:pub(?:\\([a-z:_ ]+\\))?[ \\t]+)?mod[ \\t]+%s[ \\t]*;' % d", "r'(?m)^[ \\t]*mod[ \\t]+%s[ \\t]*;' % d"),
    "a-longer-module-name-counts": (SEL, "mod[ \\t]+%s[ \\t]*;' % d, text) is not None \\", "mod[ \\t]+%s' % d, text) is not None \\"),
    "the-path-attribute-does-not-count": (SEL, "        or re.search(r'#[ \\t]*\\[[ \\t]*path[ \\t]*=[ \\t]*\"%s/' % d, text) is not None", "        or False"),
    "the-path-attribute-matches-a-longer-folder": (SEL, "path[ \\t]*=[ \\t]*\"%s/' % d, text) is not None", "path[ \\t]*=[ \\t]*\"[^\"]*%s' % d, text) is not None"),
    "a-helper-with-no-user-is-not-said": (SEL, "        if not users:\n            ignored += ", "        if False:\n            ignored += "),
    "changed-does-not-win-over-helper": (SEL, "            why.setdefault(n, 'includes changed helper tests/%s' % folder)", "            why[n] = 'includes changed helper tests/%s' % folder"),
    "a-folder-with-main-rs-is-a-helper": (SEL, "        elif os.path.isfile(os.path.join(tests, parts[0], 'main.rs')):", "        elif False:"),
    "a-missing-tests-folder-is-none": (SEL, "    if not os.path.isdir(tests):\n        raise CouldNotLook('the tests folder %s is missing' % CRATE_TESTS)", "    if not os.path.isdir(tests):\n        return [], {}, []"),
    "a-missing-root-is-none": (SEL, "    if not os.path.isdir(root):\n        raise CouldNotLook(", "    if False:\n        raise CouldNotLook("),
    "a-read-error-skips-the-file": (SEL, "    except OSError as e:\n        raise CouldNotLook('%s cannot be read (%s)' % (safe(path), type(e).__name__))", "    except OSError as e:\n        return False"),
    "a-huge-file-is-read-in-part": (SEL, "    if len(raw) > READ_MAX:\n        raise CouldNotLook(", "    if False:\n        raise CouldNotLook("),
    "could-not-look-ends-zero": (SEL, "        sys.stderr.write('could not look: %s\\n' % e)\n        return 2", "        sys.stderr.write('could not look: %s\\n' % e)\n        sys.stdout.write('NONE\\n')\n        return 0"),
    "the-names-are-not-sorted": (SEL, "    return sorted(why), why, ignored", "    return list(why), why, ignored"),
    "stdout-holds-a-line-for-each-name": (SEL, "    sys.stdout.write(('SELECT ' + ' '.join(names) if names else 'NONE') + '\\n')", "    sys.stdout.write(('SELECT ' + '\\nSELECT '.join(names) if names else 'NONE') + '\\n')"),
    "nothing-selected-prints-an-empty-select": (SEL, "    sys.stdout.write(('SELECT ' + ' '.join(names) if names else 'NONE') + '\\n')", "    sys.stdout.write('SELECT ' + ' '.join(names) + '\\n')"),
    "an-ignored-path-is-printed-raw": (SEL, "        sys.stderr.write('ignored %s: %s\\n' % (safe(p), reason))", "        sys.stderr.write('ignored %s: %s\\n' % (p, reason))"),
    "the-why-lines-are-dropped": (SEL, "        sys.stderr.write('why %s: %s\\n' % (n, why[n]))", "        pass"),
    "an-unknown-option-is-taken": (SEL, "    elif args:\n        sys.stderr.write('usage:", "    elif False:\n        sys.stderr.write('usage:"),
    "a-src-change-is-said-as-ignored": (SEL, "            continue                                       # empty, or outside the crate's tests folder: not this script's", "            if p.strip():\n                ignored.append((p, 'outside'))\n            continue"),
    "rep-a-cut-row-is-a-per-change-row": (REP, "    return pr is not None and kind != 'release' and not CUT_STEM.match(stem or '')", "    return pr is not None and kind != 'release'"),
    "rep-a-row-with-no-change-is-per-change": (REP, "    return pr is not None and kind != 'release' and not CUT_STEM.match(stem or '')", "    return kind != 'release' and not CUT_STEM.match(stem or '')"),
    "rep-a-release-row-is-per-change": (REP, "    return pr is not None and kind != 'release' and not CUT_STEM.match(stem or '')", "    return pr is not None and not CUT_STEM.match(stem or '')"),
    "rep-any-cargo-lock-is-whole-backend": (REP, "'whole': any(f in WHOLE for f in files),", "'whole': any(f.endswith(('Cargo.lock', 'Cargo.toml')) for f in files),"),
    "rep-the-estimate-may-exceed-the-measured": (REP, "    return tuple(min(measured, x) for x in (at(0), at(1), at(2)))", "    return tuple(x for x in (at(0), at(1), at(2)))"),
    "rep-a-whole-backend-row-is-narrowed": (REP, "    if whole or not model or 1 not in model:", "    if not model or 1 not in model:"),
    "rep-no-model-still-claims-a-saving": (REP, "    if whole or not model or 1 not in model:\n        return measured, measured, measured", "    if whole:\n        return measured, measured, measured\n    if not model or 1 not in model:\n        return 0, 0, 0"),
    "rep-a-helper-change-is-costed-as-one-program": (REP, "        if selected <= 20:\n            return (model.get(6) or model[1])[i]", "        if True:\n            return (model.get(6) or model[1])[i]"),
    "rep-nothing-selected-costs-nothing": (REP, "            b = model.get(max(1, selected)) or model[1]", "            b = model.get(selected) or (0, 0, 0, 0)"),
    "rep-a-cut-short-list-is-not-flagged": (REP, "    return [f for f in files if isinstance(f, str)], entry.get('nfiles') != len(files)", "    return [f for f in files if isinstance(f, str)], False"),
    "rep-a-list-never-read-is-an-empty-list": (REP, "    if not isinstance(files, list):\n        return None, False", "    if not isinstance(files, list):\n        return [], False"),
    "rep-the-rule-is-copied-not-imported": (REP, "    for p in (os.path.join(product, 'scripts', 'check-tests-lane-api-select.py'), os.path.join(HERE,", "    for p in (os.path.join(HERE,"),
    "rep-the-percentiles-are-the-median": (REP, "statistics.median(v), pct(v, 0.25), pct(v, 0.75), len(v))", "statistics.median(v), statistics.median(v), statistics.median(v), len(v))"),
    "wd-any-row-in-the-store-is-recent": (WD, "\"SELECT tag, stem, kind, pr, secs, ended_at, steps FROM rows WHERE state = 'ended' AND ended_at > ? AND ended_at <= ? AND steps LIKE ?\",\n                        (now - window,", "\"SELECT tag, stem, kind, pr, secs, ended_at, steps FROM rows WHERE state = 'ended' AND ended_at > ? AND ended_at <= ? AND steps LIKE ?\",\n                        (0,"),
    "wd-a-row-that-ended-later-is-in-the-hour": (WD, "AND ended_at > ? AND ended_at <= ? AND steps LIKE ?\",\n                        (now - window, now,", "AND ended_at > ? AND ended_at <= ? AND steps LIKE ?\",\n                        (now - window, 9e12,"),
    "wd-a-running-row-is-said": (WD, "FROM rows WHERE state = 'ended' AND ended_at > ? AND ended_at <= ? AND steps LIKE ?", "FROM rows WHERE coalesce(ended_at, ?) >= ? - 3600 AND steps LIKE ?"),
    "wd-any-step-counts-as-the-tests-lane": (WD, "(now - window, now, '%\"T:check-tests-lane\"%')).fetchall()", "(now - window, now, '%')).fetchall()"),
    "wd-a-label-that-begins-the-same-counts": (WD, "(now - window, now, '%\"T:check-tests-lane\"%')).fetchall()", "(now - window, now, '%\"T:check-tests-lane%')).fetchall()"),
    "wd-a-pre-cut-row-is-said": (WD, "        if not per_change_row(stem, kind, pr):\n            continue", "        if pr is None:\n            continue"),
    "wd-a-crates-own-manifest-counts": (WD, '"whole": [x for x in WHOLE_BACKEND_FILES if x in files],', '"whole": [x for x in files if x.endswith(("Cargo.toml", "Cargo.lock"))],'),
    "wd-a-row-not-judged-is-not-counted": (WD, '    dark = w.get("unread", 0) + sum(1 for r in w["rows"] if r["cut_short"] and not r["whole"])', '    dark = 0'),
    "wd-rows-not-judged-raise-the-alert": (WD, '    hits = sorted((r for r in w["rows"] if r["whole"]), key=lambda r: (r["pr"], r["tag"]))\n    if not hits:\n        return []', '    hits = sorted((r for r in w["rows"] if r["whole"]), key=lambda r: (r["pr"], r["tag"]))\n    if not hits and not w.get("unread"):\n        return []'),
    "wd-the-limit-is-not-said": (WD, '"one place that says so for certain is the row\'s log on the build host', '"row\'s log on the build host'),
    "wd-every-row-is-named": (WD, "                     for r in hits[:WHOLE_BACKEND_NAMES])", "                     for r in hits)"),
    "wd-the-whole-backend-alert-is-info": (WD, '    return [Alert("ROW-WHOLE-BACKEND", "warn",', '    return [Alert("ROW-WHOLE-BACKEND", "info",'),
    "wd-the-whole-backend-rule-is-not-run": (WD, '    (rule_row_whole_backend, "ROW-WHOLE-BACKEND", True),\n', ''),
    "wd-a-failed-store-read-is-no-rows": (WD, '    except (sqlite3.Error, TypeError):\n        return None\n    meta = (pr_changes(changes_path)', '    except (sqlite3.Error, TypeError):\n        return {"rows": [], "unread": 0}\n    meta = (pr_changes(changes_path)'),
}


def main():
    src = {p: open(os.path.join(REPO, p)).read() for p in (SEL, REP, WD)}
    missed = []
    for name, (path, old, new) in M.items():
        if src[path].count(old) != 1:
            print('BROKEN %s: its text is in %s %d times, not once' % (name, path, src[path].count(old)), flush=True)
            missed.append(name)
            continue
        t = tempfile.mkdtemp(prefix='api-select-mutant-')
        try:
            shutil.copytree(os.path.join(REPO, 'train'), os.path.join(t, 'train'), ignore=shutil.ignore_patterns('__pycache__'))
            open(os.path.join(t, path), 'w').write(src[path].replace(old, new))
            os.makedirs(os.path.join(t, 'tmp'))
            red = None
            for test in TESTS[path]:
                try:
                    r = subprocess.run([sys.executable, '-B', os.path.join(t, test)], capture_output=True, text=True, timeout=600,
                                       env=dict({k: v for k, v in os.environ.items() if not k.startswith(('TRAIN_', 'API_'))}, TMPDIR=os.path.join(t, 'tmp')))
                    rc, out = r.returncode, r.stdout
                except subprocess.TimeoutExpired:
                    rc, out = 1, 'FAIL the tests did not end'
                if rc != 0:
                    fails = [l for l in out.splitlines() if l.startswith('FAIL ')]
                    red = ('%d failed, first: %s' % (len(fails), fails[0][5:100])) if fails else 'the tests stopped with an error'
                    break
            if red:
                print('caught %s: %s' % (name, red), flush=True)
            else:
                print('MISSED %s: the tests stayed green' % name, flush=True)
                missed.append(name)
        finally:
            shutil.rmtree(t, ignore_errors=True)
    print('%d faults planted, %d caught, %d missed' % (len(M), len(M) - len(missed), len(missed)))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
