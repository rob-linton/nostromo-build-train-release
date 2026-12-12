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
    "a-crate-wide-tests-run": ("steps.append('T:%s|%s %s -- --test-threads=1' % (step_label(c), head_cmd, ' '.join('--test ' + n for n, _ in mine)))", "steps.append('T:%s|%s --tests -- --test-threads=1' % (step_label(c), head_cmd))"),
    "over-six-programs-still-one-step-each": ("            if len(mine) > STEP_EACH_MAX:", "            if False:"),
    "one-step-for-a-crate-from-the-first-program": ("            if len(mine) > STEP_EACH_MAX:", "            if len(mine) > 0:"),
    "the-crate-step-loses-no-fail-fast": ("head_cmd = '../scripts/test-lane.sh cargo test --locked -p %s%s --no-fail-fast' % (c,", "head_cmd = '../scripts/test-lane.sh cargo test --locked -p %s%s' % (c,"),
    "the-test-lane-wrapper-is-dropped": ("head_cmd = '../scripts/test-lane.sh cargo test --locked", "head_cmd = 'cargo test --locked"),
    "a-label-is-the-program-name-alone": ("    return safe_label('a-%s.%s' % (crate, name) if name else 'a-%s-tests' % crate)", "    return safe_label('a-%s' % name if name else 'a-%s-tests' % crate)"),
    "a-label-is-the-crate-alone": ("    return safe_label('a-%s.%s' % (crate, name) if name else 'a-%s-tests' % crate)", "    return safe_label('a-%s' % crate)"),
    "a-reserved-beginning-is-let-through": ("    if label.startswith(RESERVED_STARTS):", "    if False:"),
    "a-reserved-ending-is-let-through": ("    if label.endswith(RESERVED_END):", "    if False:"),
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
    "a-hostile-flutter-name-is-passed": ("            elif SAFE_FE.match(rel) and '..' not in rel and len(rel) <= PATH_MAX:", "            elif True:"),
    "a-hostile-test-program-name-is-passed": ("            elif t and SAFE_TEST.match(t.group(1)):", "            elif t:"),
    "a-hostile-crate-name-is-passed": ("            if not SAFE_CRATE.match(c):", "            if False:"),
    "a-hostile-gated-label-is-passed": ("if isinstance(g, str) and SAFE_LABEL.match(g)]", "if isinstance(g, str)]"),
    "a-hostile-arm-key-is-passed": ("    if not GATE_SCRIPT.match(parts[0]) or any(not GATE_ARG.match(a) for a in parts[1:]):", "    if False:"),
    "an-arm-key-with-two-dots-is-passed": ("    if not isinstance(key, str) or '..' in key or not key or key != key.strip():", "    if not isinstance(key, str) or not key or key != key.strip():"),
    "a-hostile-feature-list-is-passed": ("        raise ValueError('a feature list holds a character that is not safe in a step')", "        pass"),
    "the-row-cap-is-ignored": ("    if len(rows) > max_rows:", "    if False:"),
    "the-flutter-cap-is-ignored": ("    if len(fe_list) > max_fe:", "    if False:"),
    "the-test-program-cap-is-ignored": ("        if len(progs) > max_tests:", "        if False:"),
    "the-nine-gate-split-is-ignored": ("        home = next((p for p in parts if len(p) < per and gate_stem(t)", "        home = next((p for p in parts if gate_stem(t)"),
    "two-scripts-with-one-label-share-a-row": (" and gate_stem(t) not in [gate_stem(x) for x in p]), None)", "), None)"),
    "a-gate-row-never-gets-a-database": ("        db = 1 if any(t.split('+', 1)[0].rsplit('/', 1)[-1] in GATE_DB_SCRIPTS for t in part) else 0", "        db = 0"),
    "a-gate-row-always-gets-a-database": ("        db = 1 if any(t.split('+', 1)[0].rsplit('/', 1)[-1] in GATE_DB_SCRIPTS for t in part) else 0", "        db = 1"),
    "one-database-script-is-off-the-list": ("GATE_DB_SCRIPTS = ('governance-safety-battery.sh', 'check-vector-security-suites.sh', 'check-bin-target-tests.sh')", "GATE_DB_SCRIPTS = ('governance-safety-battery.sh', 'check-vector-security-suites.sh')"),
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
    "the-analyze-row-is-dropped": ("    elif lib_files:\n        tag = 'gfa%d' % pr", "    elif False:\n        tag = 'gfa%d' % pr"),
    "the-flutter-line-keeps-H-outside": ("        return '( H=%s; TP=%s; echo", "        return '( TP=%.0s%s; echo"),
    "an-integration-test-is-not-run": ("        if (f.startswith('frontend/test/') or f.startswith('frontend/integration_test/')) and f.endswith('_test.dart'):", "        if f.startswith('frontend/test/') and f.endswith('_test.dart'):"),
    "the-eight-thousand-character-check-is-ignored": ("        if len(' '.join(fit + [x])) < MAX_FE_CHARS:", "        if True:"),
    "every-file-under-e2e-is-a-browser-spec": ("        elif E2E_BROWSER.match(f):", "        elif f.startswith('e2e/'):"),
    "the-e2e-pattern-is-not-the-signers": ("E2E_BROWSER = re.compile(r'^e2e/(?:standalone|tests|tests-remote)/[^/]+\\.spec\\.ts$|^e2e/helpers/[^/]+\\.ts$')", "E2E_BROWSER = re.compile(r'^e2e/.+\\.ts$')"),
    "clippy-without-all-targets": ("%s%s --all-targets -- -D warnings'", "%s%s -- -D warnings'"),
    "the-test-step-loses-its-feature-list": ("--no-fail-fast' % (c, ' --features ' + fe if fe else '')", "--no-fail-fast' % (c, '')"),
    "a-feature-list-that-was-not-read-is-not-said": ("        bare = [c for c in cl if c not in feats]", "        bare = []"),
    "an-empty-feature-list-is-said-as-not-read": ("        bare = [c for c in cl if c not in feats]", "        bare = [c for c in cl if not feats.get(c)]"),
    "the-guests-own-script-is-the-one-run": ("        r = _git(clone, 'show', '%s:scripts/check-tests-lane.sh' % base)", "        r = _git(clone, 'show', '%s:scripts/check-tests-lane.sh' % head)"),
    "the-crate-manifest-is-the-bases": ("            m = _git(clone, 'show', '%s:backend/crates/%s/Cargo.toml' % (head, c))", "            m = _git(clone, 'show', '%s:backend/crates/%s/Cargo.toml' % (base, c))"),
    "the-throwaway-folder-is-left-behind": ("    finally:\n        shutil.rmtree(tmp, ignore_errors=True)\n    if keep and all", "    finally:\n        pass\n    if keep and all"),
    "the-rust-row-needs-no-database": ("'env': {'L6_SLOT': None, 'SLOTPICK_DB': '1', 'L6_ENV_U': '1'},", "'env': {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'},"),
    "the-tests-lane-step-keeps-no-base": ("            row['argv'].append(tl_step.replace('@B@', base))", "            row['argv'].append(tl_step)"),
    "a-step-with-the-base-twice-is-taken": ("text.count('@B@') == 1 and", "text.count('@B@') >= 1 and"),
    "a-step-with-a-line-break-is-taken": (" and '\\n' not in text and '\\r' not in text and len(text) <= STEP_MAX", " and len(text) <= STEP_MAX"),
    "a-row-with-no-step-is-not-marked": ("            row['cannot_launch'] = 'lane 6\\'s step file rr/nltl-step.txt is not published'", "            pass"),
    "an-empty-gated-label-makes-an-empty-alternative": ("        good = [g for g in dict.fromkeys(gated) if isinstance(g, str) and SAFE_LABEL.match(g)]", "        good = [g if isinstance(g, str) else '' for g in dict.fromkeys(gated) if not isinstance(g, str) or not g or SAFE_LABEL.match(g)]"),
    "the-cap-sentence-drops-not-yet": ("'a refusal for the cap is \"not yet\", to be tried again'", "'a refusal for the cap is final'"),
    "a-comment-in-the-cap-file-is-read": ("                f = ln.split('#', 1)[0].split()\n                if len(f) == 2 and f[0] in out", "                f = ln.replace('#', ' ').replace(',', ' ').split()[-2:]\n                if len(f) == 2 and f[0] in out"),
    "green-a-running-row-counts": ("        if state != 'ended' or not re.match(r'^[A-Za-z0-9_.-]+$', str(tag)):", "        if not re.match(r'^[A-Za-z0-9_.-]+$', str(tag)):\n            continue\n        if False:"),
    "green-one-red-step-still-counts": ("        green = rc == 0 and bool(st) and all(x == 0 for x, _ in st)", "        green = rc == 0 and bool(st)"),
    "green-a-red-result-still-counts": ("        green = rc == 0 and bool(st) and all(x == 0 for x, _ in st)", "        green = bool(st) and all(x == 0 for x, _ in st)"),
    "green-a-label-alone-proves-a-gate-script": ("        if base == GATE_CMD:", "        if True:"),
    "green-a-gate-row-with-no-record-proves-its-labels": ("            toks = args[2].split() if rec is not None and len(args) >= 3 else None", "            toks = args[2].split() if rec is not None and len(args) >= 3 else ['scripts/' + l[2:] + '.sh' for _, l in st]"),
    "green-a-script-with-arguments-proves-the-plain-one": ("                if x is not None and '+' not in t and GATE_SCRIPT.match(t) and (green or x != 0):\n                    put(('gate', t), tag if green else None)", "                if x is not None and GATE_SCRIPT.match(t.split('+')[0]) and (green or x != 0):\n                    put(('gate', t.split('+')[0]), tag if green else None)"),
    "green-a-later-red-row-is-ignored": ("        if tag is None:\n            where.pop(key, None)", "        if tag is None:\n            pass"),
    "green-rows-are-not-taken-in-time-order": ("    for tag, state, rc, steps, ended, script in sorted(rows, key=lambda r: (r[4] or 0, str(r[0]))):", "    for tag, state, rc, steps, ended, script in rows:"),
    "green-an-unreadable-red-row-clears-nothing": ("            out.update(fe={}, analyze=None, cargo={}, cmds={})", "            pass"),
    "green-another-feature-list-still-skips": ("            tag = g_cargo.get('%s|%s|%s' % (c, fe, n))", "            tag = next((g_cargo[k] for k in g_cargo if k.startswith(c + '|') and k.endswith('|' + n)), None)"),
    "green-a-gate-tests-lane-skips-the-scoped-row": ("    elif cl and tl_step_ok(tl_step) and g_cmds.get(tl_step.replace('@B@', base).split('|', 1)[-1].strip()):", "    elif cl and (g_gate.get('scripts/check-tests-lane.sh') or (tl_step_ok(tl_step) and g_cmds.get(tl_step.replace('@B@', base).split('|', 1)[-1].strip()))):"),
    "green-a-folder-that-begins-the-same-covers": ("next((g_fe[d] for d in g_fe if x.startswith(d + '/')), None)", "next((g_fe[d] for d in g_fe if x.startswith(d)), None)"),
    "green-a-skipped-row-is-not-named": ("    notes.extend(skipped)\n", ""),
    "green-what-was-not-mapped-is-not-said": ("    if green.get('unmapped'):", "    if False:"),
    "green-the-store-rows-are-not-read": ("        at = {c['pr']: store_rows_at(conn, c['head']) for c in changes if SHA40.match(str(c.get('head') or ''))} if not a.ignore_green else {}", "        at = {}"),
    "green-a-flutter-analyze-of-part-counts": ("            if all(x.startswith('--') for x in _words_after(w, i + 2)):", "            if True:"),
    "green-a-lib-test-counts-as-a-test-program": ("                if x not in ('--locked', '--no-fail-fast', '--') and not re.match(r'^--test-threads=\\d+$', x):\n                    ok = False", "                pass"),
    "a-row-that-needs-the-base-is-planned-without-it": ("    elif cl and base is None:\n        notes.append(note('tests-lane'", "    elif False:\n        notes.append(note('tests-lane'"),
    "no-row-counts-as-a-named-class": ("NAMED_NOT_RUN = ('not-run-on-train', 'docs', 'docs-not-asked', 'docs-only')", "NAMED_NOT_RUN = ('not-run-on-train', 'docs', 'docs-not-asked', 'docs-only', 'no-row')"),
    "a-file-no-note-names-is-forgotten": ("(f in said if rows else f not in named)]", "(f in said)]"),
    "with-rows-every-unnamed-file-has-no-row": ("(f in said if rows else f not in named)]", "(f not in named)]"),
    "an-unsafe-name-is-not-a-file-with-no-row": ("SAID_NO_ROW = ('no-row', 'e2e-other', 'unsafe-name', 'too-long')", "SAID_NO_ROW = ('no-row', 'e2e-other', 'too-long')"),
    "a-too-long-label-is-not-a-file-with-no-row": ("SAID_NO_ROW = ('no-row', 'e2e-other', 'unsafe-name', 'too-long')", "SAID_NO_ROW = ('no-row', 'e2e-other', 'unsafe-name')"),
    "the-gated-row-keeps-the-hand-name-gatedef": ("            sfx = str(pr)        # always the change number", "            sfx = 'ef' if good == ['sample_project-api[embedded-frontend]'] else str(pr)        # always the change number"),
    "a-label-of-any-length-is-planned": ("            if len(step_label(c, n)) > LABEL_MAX:", "            if False:"),
    "the-long-label-is-left-out-unsaid": ("    if too_long:\n        notes.append(note('too-long',", "    if False:\n        notes.append(note('too-long',"),
    "a-lock-file-gets-no-row": ("    if lsteps:\n        tag = 'glk%d' % pr", "    if False:\n        tag = 'glk%d' % pr"),
    "the-lock-row-takes-a-database": ("        rows.append({'name': tag, 'kind': 'lock-deny', 'pick': {'tag': tag, 'pr': pr, 'db': 0},\n                     'env': {'L6_SLOT': None, 'SLOTPICK_DB': '0', 'L6_ENV_U': '1'},",
                                      "        rows.append({'name': tag, 'kind': 'lock-deny', 'pick': {'tag': tag, 'pr': pr, 'db': 1},\n                     'env': {'L6_SLOT': None, 'SLOTPICK_DB': '1', 'L6_ENV_U': '1'},"),
    "the-advisories-check-is-another-check": ("'cargo deny --manifest-path ../%s/Cargo.toml check advisories', lock_dirs),", "'cargo deny --manifest-path ../%s/Cargo.toml check', lock_dirs),"),
    "the-manifest-is-named-from-the-repo-root": ("'cargo deny --manifest-path ../%s/Cargo.toml check advisories', lock_dirs),", "'cargo deny --manifest-path %s/Cargo.toml check advisories', lock_dirs),"),
    "a-shipping-tool-gets-the-locked-resolve-check": ("                                   [d for d in lock_dirs if d not in SHIPPING_TOOLS])):", "                                   lock_dirs)):"),
    "the-locked-resolve-check-is-dropped": ("    for what, lab, form, dirs in (('the advisories check', 'l-deny-', 'cargo deny --manifest-path ../%s/Cargo.toml check advisories', lock_dirs),\n                                  ('the locked-resolve check',", "    for what, lab, form, dirs in (('the advisories check', 'l-deny-', 'cargo deny --manifest-path ../%s/Cargo.toml check advisories', lock_dirs),) + 0 * (('the locked-resolve check',"),
    "a-hostile-workspace-folder-is-passed": ("            elif LOCK_DIR.match(d) and '..' not in d and len(d) <= PATH_MAX:", "            elif True:"),
    "build-output-is-a-workspace": ("        elif LOCK_ANY.match(f) and not any(x in LOCK_NOT for x in f.split('/')) and", "        elif LOCK_ANY.match(f) and"),
    "a-deleted-lock-file-is-checked": ("            d = f[:-len('/Cargo.lock')]\n            if f in removed:", "            d = f[:-len('/Cargo.lock')]\n            if False:"),
    "the-lock-cap-is-ignored": ("    if len(lock_dirs) > MAX_LOCKS:", "    if False:"),
    "the-shipping-tools-note-is-dropped": ("    if ship:\n        notes.append(note('lock-not-planned',", "    if False:\n        notes.append(note('lock-not-planned',"),
    "a-green-advisories-check-is-run-again": ("            if g_cmds.get(cmd):\n                skipped.append(note('already-green', 'already green at this commit, so not run again: %s of %s (row %s)'", "            if False:\n                skipped.append(note('already-green', 'already green at this commit, so not run again: %s of %s (row %s)'"),
    "the-union-only-checks-are-listed-as-a-gap": ("    not_run = [k for k in a['not_run'] if k not in UNION_ONLY]", "    not_run = list(a['not_run'])"),
    "the-union-only-note-is-dropped": ("    if union_only:\n        notes.append(note('arm-union-only',", "    if False:\n        notes.append(note('arm-union-only',"),
    "a-very-long-path-is-passed": ("            elif SAFE_FE.match(rel) and '..' not in rel and len(rel) <= PATH_MAX:", "            elif SAFE_FE.match(rel) and '..' not in rel:"),
    "the-cache-is-not-read": ("    text, src = None, 'GitHub'\n    if keep and os.path.isfile(keep):", "    text, src = None, 'GitHub'\n    if False:"),
    "the-store-is-opened-for-writing": ("'file:%s?mode=ro'", "'file:%s?mode=rwc'"),
    "the-docs-script-import-writes-bytecode": ("    sys.dont_write_bytecode = True               # the import", "    sys.dont_write_bytecode = False              # the import"),
    "a-definition-of-documentation-of-its-own": ("        elif is_doc is not None and is_doc(f):", "        elif f.startswith(('docs/', 'Documentation/')):"),
    "a-fleet-change-is-listed-as-a-guest": ("        changes = [c for c in changes if GU.author_kind(c.get('author')) == 'guest']", "        pass"),
    "the-arm-folder-setting-is-not-the-one-read": ("    res = GU.read_arm_full(pr, ARM_WORKER, known=GU.read_known())", "    res = GU.read_arm_full(pr, None, known=GU.read_known())"),
    # Captain 12 Dec: lint and the moved checks at the release cut
    "clippy-at-cut-flag-is-ignored": ("        if clippy_at_cut:                           # Captain 12 Dec", "        if False:                           # Captain 12 Dec"),
    "clippy-is-always-at-the-cut": ("        if clippy_at_cut:                           # Captain 12 Dec", "        if True:                           # Captain 12 Dec"),
    "the-flag-file-is-not-read": ("    return os.path.exists(os.path.join(rr or RR, CLIPPY_AT_CUT_FLAG))", "    return False"),
    "a-moved-check-still-runs-per-change": ("        if s in AT_CUT_GATES:", "        if False:"),
    "the-own-file-exception-is-dropped": ("    own = [f for f in files if AT_CUT_GATES[script].fullmatch(f)]\n    if own:", "    own = [f for f in files if AT_CUT_GATES[script].fullmatch(f)]\n    if False:"),
    "the-cut-keep-list-is-ignored": ("    if cut_keep and script in CUT3_GATES:", "    if False:"),
    "the-vector-manifest-exception-is-dropped": ("        if hit:\n            return 'the change edits %s, a test program", "        if False:\n            return 'the change edits %s, a test program"),
    "feature-variants-are-never-moved": ("        if fgate is not None:                       # a variant whose", "        if False:                       # a variant whose"),
    "an-unread-variant-is-moved": ("            moved = [g for g in good if fgate.get(g, 'not read (fail closed)') is None]", "            moved = [g for g in good if not fgate.get(g)]"),
    "the-api-only-build-ignores-feature-gated-code": ("    if script == API_ONLY:\n        return api_only_kept(files, fgate)", "    if script == API_ONLY:\n        return None"),
    "unread-feature-gated-code-moves-the-api-only-build": ("        return 'feature-gated code was not read here (fail closed)'\n    dirs = crate_dirs(files)", "        return None\n    dirs = crate_dirs(files)"),
    "a-cfg-feature-gate-is-not-seen": ("        if any(FG_CFG_RE.search(x or '') for x in t):", "        if False:"),
    "the-at-cut-note-is-dropped": ("    if at_cut:\n        notes.append(note('at-cut'", "    if False:\n        notes.append(note('at-cut'"),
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
                               env=dict(os.environ, GUEST_ROWS_UNDER_TEST=prog, TMPDIR=t), timeout=300)       # a fault may leave temp folders behind: they go with t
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
