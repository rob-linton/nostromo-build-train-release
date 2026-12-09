#!/usr/bin/env python3
"""guest-launch-mutants.py: plant one fault at a time in a copy of train/bin/guest_launch.py (or of the switch tool
train/bin/guest-rows.sh) and require train/tests/test_guest_launch.py to FAIL on each. A fault the tests do not catch
is a check that cannot fail. Works on copies in a temp folder, under its own TMPDIR; nothing live and nothing in the
checkout is changed, and nothing is launched (the tests' launcher is a made-up command in a temp folder).
Run: python3 train/tests/guest-launch-mutants.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PY, SH = 'train/bin/guest_launch.py', 'train/bin/guest-rows.sh'
M = {
    # the switch and the modes
    "launch-without-the-switch": (PY, "    mode = read_switch(switch_path) if launch else 'dry'", "    mode = 'on' if launch else 'dry'"),
    "dry-reads-the-switch-and-launches": (PY, "    mode = read_switch(switch_path) if launch else 'dry'", "    mode = read_switch(switch_path)"),
    "any-first-word-mode-is-on": (PY, "return 'on' if ln.split() == ['mode', 'on'] else 'dry'", "return 'on' if ln.split()[:1] == ['mode'] else 'dry'"),
    "mode-on-anywhere-in-the-file-is-on": (PY, "                if ln.strip() and not ln.lstrip().startswith('#'):\n                    return 'on' if ln.split() == ['mode', 'on'] else 'dry'",
                                           "                if ln.split() == ['mode', 'on']:\n                    return 'on'"),
    "an-unreadable-switch-is-on": (PY, "    except OSError:\n        pass\n    return 'dry'", "    except OSError:\n        return 'on'\n    return 'dry'"),
    "the-switch-is-not-read-again-before-a-launch": (PY, "            if read_switch(switch_path) != 'on':                              # read again", "            if False:                              # read again"),
    "a-switch-turned-off-skips-one-row-and-goes-on": (PY, "                stop = True\n                break", "                continue"),
    "a-dry-round-writes-the-ledger": (PY, "            if mode != 'on':\n                n['would'] += 1", "            if mode != 'on':\n                append({'pr': pr, 'head': head, 'row': name, 'id': cid, 'outcome': 'intent'})\n                n['would'] += 1"),
    # once only
    "no-intent-line-before-the-call": (PY, "            entries.append(append(dict(rec, outcome='intent')))               # written", "            entries.append(dict(rec, outcome='intent'))               # written"),
    "an-intent-with-no-outcome-is-tried-again": (PY, "        if (e.get('outcome') == 'intent' and e.get('id') not in done) or e.get('outcome') == 'unknown':", "        if e.get('outcome') == 'unknown':"),
    "an-unknown-outcome-is-tried-again": (PY, "        if (e.get('outcome') == 'intent' and e.get('id') not in done) or e.get('outcome') == 'unknown':", "        if (e.get('outcome') == 'intent' and e.get('id') not in done):"),
    "a-launched-row-is-launched-again": (PY, "        if e.get('outcome') == 'launched':\n            return 'launched', e.get('tag') or ''", "        if False:\n            return 'launched', e.get('tag') or ''"),
    "once-only-is-by-change-alone-not-by-commit": (PY, "mine = [e for e in entries if e['pr'] == pr and e['head'] == head and e['row'] == name]", "mine = [e for e in entries if e['pr'] == pr and e['row'] == name]"),
    "once-only-forgets-the-row-name": (PY, "mine = [e for e in entries if e['pr'] == pr and e['head'] == head and e['row'] == name]", "mine = [e for e in entries if e['pr'] == pr and e['head'] == head]"),
    "a-final-skip-is-tried-again": (PY, "        if e.get('outcome') == 'skipped' and e.get('final'):", "        if False:"),
    "a-failed-row-is-tried-for-ever": (PY, "    if fails >= FAIL_MAX:", "    if False:"),
    "a-failed-row-is-tried-once": (PY, "FAIL_MAX = 3 ", "FAIL_MAX = 1 "),
    "the-store-never-settles-an-unknown": (PY, "            if state == 'unknown' and any(str(r[0]).startswith(stem_of(row, head)) for r in at.get(pr) or []):", "            if False:"),
    "the-ledger-is-not-synced": (PY, "        fh.write(json.dumps(d, sort_keys=True) + '\\n')\n        fh.flush()", "        fh.write(json.dumps(d, sort_keys=True))\n        fh.flush()"),
    # what an answer means
    "an-unknown-answer-is-failed": (PY, "    return 'unknown', 'the call ended %s with an answer that is none of the known ones", "    return 'failed', 'the call ended %s with an answer that is none of the known ones"),
    "a-timeout-is-failed": (PY, "        return 'unknown', 'the call ran out of time", "        return 'failed', 'the call ran out of time"),
    "the-guest-cap-refusal-is-failed": (PY, "        if word in ('guest-cap', 'guest-unknown'):", "        if word in ('guest-unknown',):"),
    "a-guest-deny-is-not-yet": (PY, "        if word in ('guest-cap', 'guest-unknown'):", "        if word in ('guest-cap', 'guest-unknown', 'guest-deny'):"),
    "any-rc3-is-not-yet": (PY, "        if word in ('guest-cap', 'guest-unknown'):", "        if r == '3':"),
    "a-refusal-line-is-launched": (PY, "    ok = [t for t, r in lines if r == '0']", "    ok = [t for t, r in lines]"),
    "the-launch-record-is-not-looked-for": (PY, "    seen = launch_evidence(stem, since, rr)\n    if seen:", "    seen = None\n    if seen:"),
    "an-old-launch-record-counts": (PY, "            if os.path.getmtime(f) >= since - 2 and", "            if True and"),
    "no-slot-is-failed": (PY, "NOT_YET = (('HELD-NOT-LAUNCHED', 'every host stayed over the load hold: no slot'), ('slotpick gave no slot', 'the picker gave no slot'))", "NOT_YET = ()"),
    "a-documentation-only-answer-is-unknown": (PY, "FINAL_SKIP = (('DOCS-ONLY-NO-ROW', 'lane 6\\'s command says the change is documentation only: nothing launched'),\n", "FINAL_SKIP = (\n"),
    "a-skip-by-the-launcher-is-not-final": (PY, "            return 'skipped', why, '', True", "            return 'skipped', why, '', False"),
    "other-peoples-output-is-kept-raw": (PY, "'failed', 'lane 6\\'s command refused the row: ' + GU.safe_line(next(l for l in out.splitlines() if mark in l), 200)", "'failed', 'lane 6\\'s command refused the row: ' + next(l for l in out.splitlines() if mark in l)"),
    "the-unknown-answer-is-kept-raw": (PY, "GU.safe_line(' / '.join(l for l in out.splitlines() if l.strip())[-300:], 300) or 'no output'", "out or 'no output'"),
    # the pace and the cap
    "the-pace-is-ignored": (PY, "            if n['calls'] + n['would'] >= max_per_round:", "            if False:"),
    "the-row-cap-is-ignored": (PY, "            if not caps or used >= caps['rows'] or (pr not in flying and len(flying) >= caps['inflight']):", "            if not caps or (pr not in flying and len(flying) >= caps['inflight']):"),
    "the-change-cap-is-ignored": (PY, "            if not caps or used >= caps['rows'] or (pr not in flying and len(flying) >= caps['inflight']):", "            if not caps or used >= caps['rows']:"),
    "an-unreadable-cap-is-no-cap": (PY, "            if not caps or used >= caps['rows'] or (pr not in flying and len(flying) >= caps['inflight']):", "            if caps and (used >= caps['rows'] or (pr not in flying and len(flying) >= caps['inflight'])):"),
    "ended-rows-count-as-in-flight": (PY, "\"select tag, pr, sha8 from rows where state in ('queued', 'running')\"", "\"select tag, pr, sha8 from rows\""),
    "a-fleet-row-counts-against-the-guest-cap": (PY, "        if owner is not None:\n            flying.setdefault(owner, []).append(tag)", "        if True:\n            flying.setdefault(owner, []).append(tag)"),
    # the pinned step text
    "no-pin-launches-the-tests-lane-row": (PY, "    except OSError:\n        return None, 'no pinned sha256 for lane 6\\'s step text", "    except OSError:\n        pin = hashlib.sha256(open(os.path.join(rr or G.RR, 'nltl-step.txt'), 'rb').read()).hexdigest()\n    if False:\n        return None, 'no pinned sha256 for lane 6\\'s step text"),
    "a-changed-step-text-is-launched": (PY, "    if hashlib.sha256(raw).hexdigest() != pin:", "    if False:"),
    "the-step-is-not-compared-with-the-pinned-text": (PY, "        if not G.tl_step_ok(step_text) or argv[5] != step_text.replace('@B@', base):", "        if not G.tl_step_ok(step_text):"),
    "a-step-skip-is-final": (PY, "                final = not (why.startswith(('step text changed', 'no pinned sha256', 'the pinned sha256')) or bool(row.get('cannot_launch')))", "                final = True"),
    "the-same-skip-is-written-every-round": (PY, "                if mode == 'on' and not (mine and mine[-1].get('outcome') == 'skipped' and mine[-1].get('why') == why):", "                if mode == 'on':"),
    # injection
    "a-row-is-not-checked-before-the-call": (PY, "                labels = check_row(row, pr, head, base, step_text)", "                labels = []"),
    "a-single-quote-in-a-step-is-let-through": (PY, "    if \"'\" in step:\n        raise Reject('step text holds a quote')", "    if False:\n        raise Reject('step text holds a quote')"),
    "a-double-quote-in-a-built-step-is-let-through": (PY, "    if not quotes_ok and '\"' in step:", "    if False:"),
    "a-step-of-any-length-is-let-through": (PY, "    if len(step.encode('utf-8', 'replace')) > G.STEP_BYTES_MAX:", "    if False:"),
    "a-step-need-not-be-a-fixed-form": (PY, "    if forms is not None and not any(rx.fullmatch(step) for _, rx in forms):", "    if False:"),
    "a-step-need-only-begin-as-a-fixed-form": (PY, "    if forms is not None and not any(rx.fullmatch(step) for _, rx in forms):", "    if forms is not None and not any(rx.match(step) for _, rx in forms):"),
    "a-label-may-hold-a-space-or-be-long": (PY, "    if ' ' in lab or len(lab) > G.LABEL_MAX or not re.fullmatch(r'[A-Za-z0-9_.\\[\\],+-]+', lab):", "    if False:"),
    "two-steps-may-share-a-label": (PY, "        if len(set(labels)) != len(labels):\n            raise Reject('two steps of the row have the same label')", "        if False:\n            raise Reject('two steps of the row have the same label')"),
    "a-flutter-path-is-not-checked": (PY, "            if not words or not all(G.SAFE_FE.fullmatch(w) and '..' not in w and len(w) <= PATH_MAX for w in words) or", "            if not words or"),
    "a-gate-script-is-not-checked": (PY, "not all(GATE_TOKEN.fullmatch(t) and '..' not in t and len(t) <= PATH_MAX for t in toks):", "False:"),
    "two-gate-scripts-may-share-a-label": (PY, "        if len(set(stems)) != len(stems):", "        if False:"),
    "the-gated-filter-is-not-checked": (PY, "        if only is not None and (len(str(only)) > 1000 or not GATED_ONLY.fullmatch(str(only))):", "        if False:"),
    "a-lock-step-is-not-checked": (PY, "                if not m or m.group('s') != m.group('d').replace('/', '-') or", "                if False and"),
    "the-commit-need-not-be-forty-hex": (PY, "    if not SHA40.match(str(head or '')):\n        raise Reject('the commit is not 40 hex')", "    if False:\n        raise Reject('the commit is not 40 hex')"),
    "the-base-need-not-be-forty-hex": (PY, "    if kind in ('gated', 'scoped-tl') and not SHA40.match(str(base or '')):", "    if False:"),
    "a-row-name-need-not-be-its-kinds-form": (PY, "    if not ok or len(name) > 64:", "    if False:"),
    "a-row-name-the-writer-cannot-find-is-launched": (PY, "    if not GU.row_stem_ok(name, pr):", "    if False:"),
    "an-environment-word-of-any-name-is-handed-over": (PY, "    if set(env) - set(ROW_ENV) or any(env[k] != v", "    if any(env[k] != v"),
    "a-fixed-environment-word-may-have-any-value": (PY, " or any(env[k] != v for k, v in ROW_ENV.items() if v is not None and k in env) or env.get('SLOTPICK_DB', '0') not in ('0', '1'):", ":"),
    "a-row-marked-not-launchable-is-launched": (PY, "    if row.get('cannot_launch'):\n        raise Reject(str(row['cannot_launch']))", "    if False:\n        raise Reject(str(row['cannot_launch']))"),
    "the-flutter-mode-may-be-anything": (PY, "        if argv[3:] != ['queue-X-fe.sh', mode, head] or env.get('L6_FETAG') != name:", "        if argv[3] != 'queue-X-fe.sh' or env.get('L6_FETAG') != name:"),
    "a-nul-in-a-word-is-let-through": (PY, "    if any('\\x00' in x for x in argv) or any('\\x00' in str(v) for v in env.values() if v is not None):", "    if False:"),
    # the call
    "the-programs-own-environment-is-passed-on": (PY, "    env = {k: os.environ[k] for k in BASE_ENV if k in os.environ}", "    env = dict(os.environ)"),
    "a-slot-is-given": (PY, "if v is not None and k not in ('L6_SLOT', 'SLOTPICK_TAGHINT')})", "if k not in ('SLOTPICK_TAGHINT',)})"),
    "the-call-waits-for-a-slot": (PY, "'SLOTPICK_HOLD_WAIT_S': str(HOLD_WAIT_S if hold_s is None else hold_s),", "'SLOTPICK_HOLD_WAIT_S': '14400',"),
    "the-commit-is-not-checked-at-the-slot": (PY, "                'L6_HEADCHECK': '%d %s' % (pr, head), 'L6_PLACE_PR': str(pr), 'L6_PLACE_HEAD': head})", "                'L6_PLACE_PR': str(pr), 'L6_PLACE_HEAD': head})"),
    "the-tests-lane-hint-is-not-the-capped-one": (PY, "    hint = '%s #%d' % (name, pr) + (' check-tests-lane' if kind == 'scoped-tl' else '')", "    hint = '%s #%d' % (name, pr)"),
    "the-database-word-is-always-one": (PY, "'SLOTPICK_DB': '1' if row.get('needs_db') else '0', 'L6_ENV_U': '1',", "'SLOTPICK_DB': '1', 'L6_ENV_U': '1',"),
    "the-call-goes-through-a-shell": (PY, "        r = subprocess.run(call['argv'], env=call['env'], cwd=call['cwd'], stdin=subprocess.DEVNULL,", "        r = subprocess.run(' '.join(call['argv']), shell=True, env=call['env'], cwd=call['cwd'], stdin=subprocess.DEVNULL,"),
    "the-call-inherits-the-input": (PY, "cwd=call['cwd'], stdin=subprocess.DEVNULL, capture_output=True", "cwd=call['cwd'], capture_output=True"),
    # eligibility, errors, the log
    "a-change-that-is-not-eligible-is-launched": (PY, "        if not res['eligible']:\n            continue", "        if False:\n            continue"),
    "one-changes-error-stops-the-round": (PY, "        except Exception as e:   # noqa: BLE001  one change must not stop the others; the round ends with an error\n            n['errors'] += 1", "        except ZeroDivisionError as e:   # noqa: BLE001\n            n['errors'] += 1"),
    "an-error-is-not-counted": (PY, "        if res.get('error'):\n            n['errors'] += 1", "        if res.get('error'):\n            n['errors'] += 0"),
    "the-no-row-warning-is-dropped": (PY, "        if norow:\n            log.say('WARN #%d %s: the train has no row for", "        if False:\n            log.say('WARN #%d %s: the train has no row for"),
    "the-flutter-name-warning-is-dropped": (PY, "            if row['kind'] in ('fe-file', 'fe-analyze'):\n                log.say('WARN %s: lane 6\\'s Flutter command names the row", "            if False:\n                log.say('WARN %s: lane 6\\'s Flutter command names the row"),
    "a-bad-ledger-line-is-not-said": (PY, "    if bad:\n        log.say('WARN %d line(s) of the ledger could not be read' % bad)", "    if False:\n        log.say('WARN %d line(s) of the ledger could not be read' % bad)"),
    "two-rounds-may-launch-side-by-side": (PY, "            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)", "            pass"),
    "dry-and-launch-together-are-taken": (PY, "    if a.dry and a.launch:", "    if False:"),
    # the switch tool
    "sh-on-needs-no-good-dry-round": (SH, "      g=$(good_round); [ -n \"$g\" ] || { say \"REFUSE: the log", "      g=$(good_round); true || { say \"REFUSE: the log"),
    "sh-on-needs-no-pin": (SH, "      [ -r \"$PIN\" ] && grep -qE '^[0-9a-f]{64}' \"$PIN\" || {", "      true || {"),
    "sh-a-round-of-any-age-counts": (SH, "            if 0 <= time.time() - t <= 1800:", "            if True:"),
    "sh-a-round-with-errors-counts": (SH, "errors=0 ', ln)", "errors=\\d+ ', ln)"),
    "sh-a-round-that-was-not-dry-counts": (SH, "        m = re.match(r'^ROUND-START (\\S+) (\\S+) mode=dry', ln)", "        m = re.match(r'^ROUND-START (\\S+) (\\S+) mode=', ln)"),
    "sh-an-end-with-no-start-counts": (SH, "        if m and m.group(2) in start:", "        if m:"),
    "sh-on-when-on-is-taken": (SH, "      [ \"$(mode)\" != on ] || { say \"REFUSE: the switch is already on\"; exit 1; }", "      true"),
    "sh-dry-writes-mode-on": (SH, "printf 'mode dry\\n# %s: dry at", "printf 'mode on\\n# %s: dry at"),
    "sh-on-leaves-no-line-in-the-log": (SH, "      note \"on ($WHO); the dry round it rests on: $g\"; say \"GUEST-ROWS on\";;", "      say \"GUEST-ROWS on\";;"),
}


def main():
    src = {p: open(os.path.join(REPO, p)).read() for p in (PY, SH)}
    missed = []
    for name, (path, old, new) in M.items():
        if src[path].count(old) != 1:
            print('BROKEN %s: its text is in %s %d times, not once' % (name, path, src[path].count(old)))
            missed.append(name)
            continue
        t = tempfile.mkdtemp(prefix='guest-launch-mutant-')
        try:
            shutil.copytree(os.path.join(REPO, 'train'), os.path.join(t, 'train'), ignore=shutil.ignore_patterns('__pycache__'))
            open(os.path.join(t, path), 'w').write(src[path].replace(old, new))
            os.makedirs(os.path.join(t, 'tmp'))
            try:
                r = subprocess.run([sys.executable, '-B', os.path.join(t, 'train/tests/test_guest_launch.py')], capture_output=True, text=True, timeout=600,
                                   env=dict({k: v for k, v in os.environ.items() if not k.startswith(('TRAIN_', 'GUEST', 'L6_', 'SLOTPICK_'))}, TMPDIR=os.path.join(t, 'tmp')))
                rc, out = r.returncode, r.stdout
            except subprocess.TimeoutExpired:
                rc, out = 1, 'FAIL the tests did not end'
            fails = [l for l in out.splitlines() if l.startswith('FAIL ')]
            if rc == 0:
                print('MISSED %s: the tests stayed green' % name)
                missed.append(name)
            else:
                print('caught %s: %s' % (name, ('%d failed, first: %s' % (len(fails), fails[0][5:95])) if fails else 'the tests stopped with an error'))
        finally:
            shutil.rmtree(t, ignore_errors=True)
    print('%d faults planted, %d caught, %d missed' % (len(M), len(M) - len(missed), len(missed)))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
