#!/usr/bin/env python3
"""guest-rows-mutants.py: plant one fault at a time in a copy of train/bin/guest_rows.py and require
train/tests/test_guest_rows.py to FAIL on each. A fault the tests do not catch is a check that cannot fail.
Works on copies in a temp folder; nothing live and nothing in the checkout is changed.
Run: python3 train/tests/guest-rows-mutants.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
M = {
    "a-crate-wide-tests-run": ("--no-fail-fast --test %s -- --test-threads=1'", "--no-fail-fast --tests%.0s -- --test-threads=1'"),
    "the-whole-flutter-suite": ("'queue-X-fe.sh', 'file', head]", "'queue-X-fe.sh', 'full', head]"),
    "a-draft-is-eligible": ("    if change.get('draft'):", "    if False:"),
    "a-fleet-author-is-eligible": ("    if kind != 'guest':", "    if kind not in ('guest', 'fleet'):"),
    "a-robot-is-eligible": ("    if kind != 'guest':", "    if kind not in ('guest', 'bot'):"),
    "a-closed-change-is-eligible": ("    if change.get('state') != 'OPEN':", "    if False:"),
    "no-train-label-is-eligible": ("    if not any(x in TRAIN_LABELS for x in labels):", "    if False:"),
    "a-held-change-is-eligible": ("    if any(GU.HOLD_LABEL.search(x) for x in labels):", "    if False:"),
    "not-admitted-by-intake-is-eligible": ("    if not intake_admitted:", "    if False:"),
    "no-standard-checks-result-is-eligible": ("        why.append('its standard checks have no result yet')", "        pass"),
    "a-result-that-does-not-count-for-the-commit-is-eligible": ("    elif state != 'here':", "    elif False:"),
    "an-unreadable-result-is-said-as-an-old-one": ("    elif state == 'unknown':", "    elif False:"),
    "launched-before-is-eligible-again": ("    if launched_before:", "    if False:"),
    "launch-is-not-refused": ("    if a.launch:", "    if False:"),
    "the-unknown-path-note-is-dropped": ("    nr = whole + unknown\n    if nr:", "    nr = whole + unknown\n    if False:"),
    "the-nothing-runnable-note-is-dropped": ("    if not rows:\n        notes.append(note('nothing'", "    if False:\n        notes.append(note('nothing'"),
    "a-hostile-flutter-name-is-passed": ("            elif SAFE_FE.match(rel) and '..' not in rel:", "            elif True:"),
    "a-hostile-test-program-name-is-passed": ("            elif t and SAFE_TEST.match(t.group(1)):", "            elif t:"),
    "a-hostile-crate-name-is-passed": ("            if not SAFE_CRATE.match(c):", "            if False:"),
    "a-hostile-gated-label-is-passed": ("if isinstance(g, str) and SAFE_LABEL.match(g)]", "if isinstance(g, str)]"),
    "a-hostile-arm-key-is-passed": ("    if not GATE_SCRIPT.match(parts[0]) or any(not GATE_ARG.match(a) for a in parts[1:]):", "    if False:"),
    "an-arm-key-with-two-dots-is-passed": ("    if not isinstance(key, str) or '..' in key or not key or key != key.strip():", "    if not isinstance(key, str) or not key or key != key.strip():"),
    "a-hostile-feature-list-is-passed": ("        raise ValueError('a feature list holds a character that is not safe in a step')", "        pass"),
    "the-row-cap-is-ignored": ("    if len(rows) > max_rows:", "    if False:"),
    "the-flutter-cap-is-ignored": ("    if len(fe_list) > max_fe:", "    if False:"),
    "the-test-program-cap-is-ignored": ("        if len(progs) > max_tests:", "        if False:"),
    "the-nine-gate-split-is-ignored": ("    for i in range(0, len(toks), max(1, max_gates)):\n        part = toks[i:i + max(1, max_gates)]", "    for i in range(0, min(1, len(toks))):\n        part = toks"),
    "a-not-run-check-is-planned": ("    for k in a['blocked']:", "    for k in a['blocked'] + a['not_run']:"),
    "a-real-failure-is-run-again": ("    for k in a['blocked']:", "    for k in a['blocked'] + a['failed']:"),
    "a-check-that-fails-on-main-too-is-not-said": ("    if a['main_red']:", "    if False:"),
    "the-list-of-main-reds-is-not-used": ("    blocked_by_arm = GU.arm_keys(arm, known)", "    blocked_by_arm = GU.arm_keys(arm, None)"),
    "a-deleted-flutter-test-is-asked-to-run": ("            if f in removed:\n                gone_tests.append(f)\n            elif SAFE_FE", "            if False:\n                gone_tests.append(f)\n            elif SAFE_FE"),
    "a-deleted-test-program-is-asked-to-run": ("            if t and f in removed:", "            if False:"),
    "the-whole-backend-runs-on-a-lock-change": ("    if cl and whole:", "    if False:"),
    "every-gated-row-runs-on-a-manifest-change": ("    if 'backend/Cargo.toml' in files:", "    if False:"),
    "the-gated-filter-is-dropped": ("'env': {'L6_GATED_ONLY': only, 'L6_TAGSFX': sfx,", "'env': {'L6_TAGSFX': sfx,"),
    "documentation-only-still-plans-rows": ("    if docs_verdict is not None and docs_verdict[0]:", "    if False:"),
    "the-mirrored-folder-takes-its-sub-folders": ("        elif len(direct) == len(under):", "        elif True:"),
    "a-file-under-lib-runs-the-whole-suite": ("        if not d:\n            notes.append(note('fe-left-out', 'no test folder is added", "        if False:\n            notes.append(note('fe-left-out', 'no test folder is added"),
    "a-folder-that-does-not-exist-is-passed": ("        if not under:\n            notes.append", "        if False:\n            notes.append"),
    "the-i18n-tests-are-dropped": ("    if i18n_hit:\n        if test_tree is not None", "    if False:\n        if test_tree is not None"),
    "the-analyze-row-is-dropped": ("    if lib_files:\n        tag = 'gfa%d' % pr", "    if False:\n        tag = 'gfa%d' % pr"),
    "clippy-without-all-targets": ("%s%s --all-targets -- -D warnings'", "%s%s -- -D warnings'"),
    "the-test-step-loses-its-feature-list": ("' --features ' + fe if fe else '', n))", "'', n))"),
    "the-rust-row-needs-no-database": ("'env': {'L6_SLOT': None, 'SLOTPICK_DB': '1', 'L6_ENV_U': '1'},", "'env': {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'},"),
    "the-tests-lane-step-keeps-no-base": ("TL_STEP.replace('@BASE@', base)]", "TL_STEP]"),
    "a-row-that-needs-the-base-is-planned-without-it": ("    elif cl and base is None:", "    elif False:"),
    "the-cache-is-not-read": ("    if keep and os.path.isfile(keep):", "    if False:"),
    "the-store-is-opened-for-writing": ("'file:%s?mode=ro'", "'file:%s?mode=rwc'"),
    "the-docs-script-import-writes-bytecode": ("    sys.dont_write_bytecode = True               # the import", "    sys.dont_write_bytecode = False              # the import"),
    "a-definition-of-documentation-of-its-own": ("        elif is_doc is not None and is_doc(f):", "        elif f.startswith(('docs/', 'Documentation/')):"),
    "a-fleet-change-is-listed-as-a-guest": ("        changes = [c for c in changes if GU.author_kind(c.get('author')) == 'guest']", "        pass"),
    "the-arm-folder-setting-is-not-the-one-read": ("    res = GU.read_arm_full(pr, ARM_WORKER, known=GU.read_known())", "    res = GU.read_arm_full(pr, None, known=GU.read_known())"),
    "the-launcher-line-drops-the-tag": ("    return 'TP=%s; s=$(pick %s %d %d); [ -n \"$s\" ] && echo", "    return 'TQ=%s; s=$(pick %s %d %d); [ -n \"$s\" ] && echo"),
}


def main():
    src = open(os.path.join(REPO, 'train/bin/guest_rows.py')).read()
    missed, n = [], 0
    for name, (old, new) in M.items():
        if src.count(old) != 1:
            print('BROKEN %s: its text is in the program %d times, not once' % (name, src.count(old)))
            missed.append(name)
            continue
        n += 1
        t = tempfile.mkdtemp(prefix='guest-rows-mutant-')
        try:
            os.makedirs(os.path.join(t, 'train/bin'))
            os.makedirs(os.path.join(t, 'train/tests'))
            shutil.copytree(os.path.join(REPO, 'train/lib'), os.path.join(t, 'train/lib'), ignore=shutil.ignore_patterns('__pycache__'))
            shutil.copy(os.path.join(REPO, 'train/tests/test_guest_rows.py'), os.path.join(t, 'train/tests/test_guest_rows.py'))
            prog = os.path.join(t, 'train/bin/guest_rows.py')
            open(prog, 'w').write(src.replace(old, new))
            r = subprocess.run([sys.executable, '-B', os.path.join(t, 'train/tests/test_guest_rows.py')], capture_output=True, text=True,
                               env=dict(os.environ, GUEST_ROWS_UNDER_TEST=prog), timeout=300)
            fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL ')]
            if r.returncode == 0:
                print('MISSED %s: the tests stayed green' % name)
                missed.append(name)
            else:
                print('caught %s: %s' % (name, ('%d failed, first: %s' % (len(fails), fails[0][5:105])) if fails else 'the tests stopped with an error'))
        finally:
            shutil.rmtree(t, ignore_errors=True)
    print('%d faults planted, %d caught, %d missed' % (len(M), len(M) - len(missed), len(missed)))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
