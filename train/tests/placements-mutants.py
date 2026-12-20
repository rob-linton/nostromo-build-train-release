#!/usr/bin/env python3
"""placements-mutants.py: plant one fault at a time in copies of the placements reader and the watchdog, and require
train/tests/test_placements.py to FAIL on each. A fault the tests do not catch is a check that cannot fail.
Works on copies in a temp folder; nothing live and nothing in the checkout is changed.
Run: python3 train/tests/placements-mutants.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PL, WD = "train/bin/measure/placements.py", "train/bin/watchdog.py"
M = {
    "done-signed-head-is-ignored": (PL, "            if (p['pr'], p['head'][:8]) in (done or ()):", "            if False:"),
    "done-any-head-counts": (PL, "            if (p['pr'], p['head'][:8]) in (done or ()):", "            if any(pr == p['pr'] for pr, _ in (done or ())):"),
    "docs-only-is-still-an-error": (PL, "        if word == 'error' and (p['text'] or '').startswith('DOCS-ONLY-NO-ROW'):", "        if False:"),
    "retry-the-picker-hold-is-still-an-error": (PL, "            word = 'retry'                 # the picker's", "            pass  # 'retry'                 # the picker's"),
    "retry-the-window-never-ends": (PL, "and p['t'] >= now - RETRY_S:", "and True:"),
    # 10 Dec (observer ruling): the give-ups ARE retries now; the old mutant "the four-hour give-up is a retry" is the rule.
    "giveup-is-still-owed-at-once": (PL, "            word = 'retry'                 # a give-up the re-placers", "            pass  # 'retry'                 # a give-up the re-placers"),
    "giveup-window-never-ends": (PL, "_GIVEUP_TEXT.match(p['text'] or '') and now - p['t'] <= RETRY_S:", "_GIVEUP_TEXT.match(p['text'] or '') and True:"),
    "giveup-any-no-pick-text-is-a-retry": (PL, "and _GIVEUP_TEXT.match(p['text'] or '') and", "and True and"),
    "giveup-head-moved-becomes-a-retry": (PL, "        if word in ('error', 'no-pick') and _GIVEUP_TEXT", "        if word in ('error', 'no-pick', 'head-moved') and _GIVEUP_TEXT"),
    "giveup-not-anchored": (PL, "_GIVEUP_TEXT.match(p['text'] or '')", "re.search(_GIVEUP_TEXT.pattern[1:], p['text'] or '')"),
    "retry-not-anchored-at-the-start": (PL, "_RETRY_TEXT.match(p['text'] or '')", "re.search(_RETRY_TEXT.pattern[1:], p['text'] or '')"),
    "a-launched-line-before-the-refusal-closes-it": (PL, "last_launch_t.get((n, p['head']), 0) >= p['t']", "last_launch_t.get((n, p['head']), 0) > 0"),
    "a-launch-in-the-same-second-does-not-close-it": (PL, "last_launch_t.get((n, p['head']), 0) >= p['t']", "last_launch_t.get((n, p['head']), 0) > p['t']"),
    "the-name-with-the-commit-twice-is-not-tried": (PL, "names = (p['tag'], '%s-%s' % (p['tag'], p['head'][:8]))", "names = (p['tag'],)"),
    "the-store-is-not-asked": (PL, " or launched.get(n, 0) >= p['t'] for n in names", " or False for n in names"),
    "a-row-that-started-before-the-line-closes-it": (PL, "launched.get(n, 0) >= p['t']", "launched.get(n, 0) > 0"),
    "a-row-the-store-shows-started-in-the-same-second-does-not-close-it": (PL, "launched.get(n, 0) >= p['t']", "launched.get(n, 0) > p['t']"),
    "a-merged-change-stays-open": (PL, "if st != 'OPEN' or (head is not None", "if (head is not None"),
    "a-moved-head-stays-open": (PL, "or (head is not None and not head.startswith(p['head'])):", "or False:"),
    "the-quiet-words-are-owed": (PL, "if not (word in OWED or (fixed and word in FIXED_OWED)):\n            continue", "pass"),
    "a-fixed-release-row-is-quiet-on-head-moved": (PL, "FIXED_OWED = ('head-moved', 'not-due')", "FIXED_OWED = ('not-due',)"),
    "a-fixed-release-row-is-quiet-on-not-due": (PL, "FIXED_OWED = ('head-moved', 'not-due')", "FIXED_OWED = ('head-moved',)"),
    "duplicate-pages-on-a-fixed-release-row": (PL, "FIXED_OWED = ('head-moved', 'not-due')", "FIXED_OWED = ('head-moved', 'not-due', 'duplicate')"),
    "an-unknown-word-is-quiet": (PL, "word = p['why'] if p['why'] in WORDS else 'error'", "word = p['why'] if p['why'] in WORDS else 'duplicate'"),
    "a-row-with-no-change-always-pages": (PL, "            if not fixed:\n                continue", "            pass"),
    "the-page-window-is-two-hours": (PL, "'open': [r for r in allrows if r['t'] >= now - window_s]", "'open': [r for r in allrows if r['t'] >= now - 7200]"),
    "the-page-window-is-a-day": (PL, "'open': [r for r in allrows if r['t'] >= now - window_s]", "'open': [r for r in allrows if r['t'] >= now - 86400]"),
    "an-eight-day-line-still-pages": (PL, "'open': [r for r in allrows if r['t'] >= now - window_s]", "'open': allrows"),
    "an-eight-day-line-is-dropped-unseen": (PL, "'old': [r for r in allrows if r['t'] < now - window_s]", "'old': []"),
    "the-counts-line-reads-the-whole-file": (PL, "if p['t'] >= now - count_s:\n            counts[word] += 1", "if True:\n            counts[word] += 1"),
    "a-bad-line-is-dropped-unseen": (PL, "            bad += 1\n", "            pass\n"),
    "a-bad-line-stops-the-read": (PL, "                bad_new_first = bad_new_first or raw[:160]\n            continue", "                bad_new_first = bad_new_first or raw[:160]\n            break"),
    "a-line-without-a-head-parses": (PL, r"pr=(\d+|-) head=([0-9a-f]{6,40}) why=", r"pr=(\d+|-)(?: head=([0-9a-f]{6,40}))? why="),
    "stack-bottoms-do-not-page": (PL, "elif p['pr'].isdigit() and (bottoms or {}).get(int(p['pr'])):", "elif False:"),
    "exempt-changes-do-not-page": (PL, "elif p['pr'] in exempt:", "elif False:"),
    "release-class-changes-do-not-page": (PL, "elif p['pr'] in release['prs'] or any(p['tag'].startswith(x) for x in release['tags']):", "elif False:"),
    "every-open-row-pages": (PL, "'n': 0, 'cls': cls, 'page': bool(cls) and not rp, 'answered': ans or bool(rp)}", "'n': 0, 'cls': cls or 'x', 'page': True, 'answered': ans or bool(rp)}"),
    # 20 Dec 2026 (the observer): a REPLACED line whose new row launched closes the old line; before that it is not a page
    "a-replace-is-not-read": (PL, "rp = [(t, nt) for j, t, nt in replaced.get((p['tag'], p['head']), ()) if j > i]", "rp = []"),
    "a-replace-before-the-refusal-counts": (PL, "for j, t, nt in replaced.get((p['tag'], p['head']), ()) if j > i]", "for j, t, nt in replaced.get((p['tag'], p['head']), ())]"),
    # 16 Dec 2026 (the observer): a re-place under a new name answers the warning; waiting counts as busy; a 15-min grace
    "a-re-place-does-not-answer": (WD, " and not o.get(\"answered\")]", "]"),
    "a-re-place-at-another-head-answers": (PL, "pr_launch_t.get((p['pr'], p['head'][:8]), 0) >= p['t']", "max(list(pr_launch_t.values()) or [0]) >= p['t']"),
    "a-re-place-before-the-refusal-answers": (PL, "pr_launch_t.get((p['pr'], p['head'][:8]), 0) >= p['t']", "pr_launch_t.get((p['pr'], p['head'][:8]), 0) > 0"),
    "waiting-does-not-answer": (PL, " or p['pr'] in (waiting_prs or ())", ""),
    "no-grace": (WD, " and f[\"now\"] - o[\"t\"] > PLACEMENT_OWED_GRACE_S", ""),
    "ruled-minute-to-the-ten-unread": (PL, "\\d[\\dx]')", "\\d\\d')"),
    "the-rotated-part-is-not-read": (PL, "text, whole = _tail([path, path + '.1'], n)", "text, whole = _tail([path], n)"),
    "the-read-is-never-widened": (PL, "        n = min(n * 4, cap)", "        break"),
    "exempt-matches-inside-a-line": (PL, "re.match(r'^EXEMPT (\\d+)$', ln.rstrip('\\n'))", "re.search(r'EXEMPT (\\d+)', ln)"),
    "one-page-for-all-changes": (WD, 'by.setdefault(o["pr"] if o["pr"] != "-" else o["tag"], []).append(o)', 'by.setdefault("0", []).append(o)'),
    "the-page-leaves-out-the-launchers-line": (WD, "The launcher said: \\\"{first['text'][:300]}\\\". ", ""),
    "an-unreadable-file-is-silent": (WD, '    if p is None or "unread" in p:\n        why = (p or {}).get("unread") or "the reader did not run"', '    if p is None or "unread" in p:\n        return []\n        why = ""'),
    "an-unreadable-file-pages": (WD, 'return [Alert("PLACEMENTS-UNREAD", "warn",\n                      f"rr/placements.log could not be read', 'return [Alert("PLACEMENTS-UNREAD", "page",\n                      f"rr/placements.log could not be read'),
    "a-silent-log-is-not-noticed": (WD, "    if idle > 86400 and (p.get(\"store_rows_24h\") or 0) > 0:", "    if False:"),
    "a-quiet-day-warns": (WD, "    if idle > 86400 and (p.get(\"store_rows_24h\") or 0) > 0:", "    if idle > 86400:"),
    "the-old-readers-row-is-counted-twice": (WD, "if (o[\"pr\"], o[\"tag\"]) not in seen and f[\"now\"]", "if f[\"now\"]"),
    "ordinary-open-rows-are-not-in-the-warning": (WD, "    if pw or pold:\n", "    if False:\n"),
    "the-idle-change-is-not-named-first": (WD, "for o in sorted(pw, key=lambda o: (not o[\"idle\"], o[\"t\"])):", "for o in sorted(pw, key=lambda o: o[\"t\"]):"),
    "the-not-due-changes-are-not-named": (WD, "not-due {c.get('not-due', 0)}{nd}, ", "not-due {c.get('not-due', 0)}, "),
    "a-relaunch-loop-is-not-seen": (PL, "for t, ts in again.items() if len(ts) >= REPEAT_WARN]", "for t, ts in again.items() if False]"),
    "two-launches-warn": (PL, "REPEAT_WARN, REPEAT_PAGE = 3, 6", "REPEAT_WARN, REPEAT_PAGE = 2, 6"),
    "a-loop-of-seven-only-warns": (PL, "REPEAT_WARN, REPEAT_PAGE = 3, 6", "REPEAT_WARN, REPEAT_PAGE = 3, 60"),
    "three-launches-page": (PL, "REPEAT_WARN, REPEAT_PAGE = 3, 6", "REPEAT_WARN, REPEAT_PAGE = 3, 3"),
    "launches-over-any-span-count-as-a-loop": (PL, "            if p['t'] >= now - REPEAT_S:\n                again", "            if True:\n                again"),
    "another-commit-counts-as-the-same-row": (PL, "again.setdefault(p['tag'], []).append(p['t'])", "again.setdefault(p['tag'].rsplit('-', 1)[0], []).append(p['t'])"),
    "the-loop-rule-is-not-in-the-list": (WD, '    (rule_row_launched_repeatedly, "ROW-LAUNCHED-REPEATEDLY ", False),\n', ''),
    "a-failed-write-is-not-seen": (WD, '    if wf and wf.get("recent"):\n', '    if False:\n'),
    "a-failed-write-warns-for-ever": (PL, "'recent': bool(lines) and now - t <= window_s,", "'recent': bool(lines),"),
    "an-empty-fail-file-warns": (PL, "'recent': bool(lines) and now - t <= window_s,", "'recent': now - t <= window_s,"),
    "a-ruled-line-withdraws-nothing": (PL, "        if last_ruled.get((p['tag'], p['head']), -1) > i:\n            continue", "        pass"),
    "a-ruled-line-withdraws-later-lines-too": (PL, "        if last_ruled.get((p['tag'], p['head']), -1) > i:", "        if last_ruled.get((p['tag'], p['head']), -1) >= 0:"),
    "a-ruled-line-withdraws-every-commit-of-the-row": (PL, "            last_ruled[(p['tag'], p['head'])] = i\n", "            last_ruled[(p['tag'], p['head'])] = i\n            for q in recs: last_ruled[(q['tag'], q['head'])] = i if q['tag'].rsplit('-', 1)[0] == p['tag'].rsplit('-', 1)[0] else last_ruled.get((q['tag'], q['head']), -1)\n"),
    "a-withdrawal-is-not-shown-on-the-page": (WD, '    for o in (p.get("ruled") or [])[-3:]:', '    for o in []:'),
    "a-withdrawal-is-shown-without-its-text": (WD, 'took = " | ".join(o["withdrew"])[:260] or', 'took = "" or'),
    "a-withdrawal-is-shown-for-ever": (PL, "if p['kind'] == 'RULED' and p['t'] >= now - RULED_SHOW_S:", "if p['kind'] == 'RULED':"),
    "a-ruled-line-need-not-say-who": (PL, "            if not (_WHO.search(text) and _WHEN.search(text)):", "            if not _WHEN.search(text):"),
    "a-ruled-line-need-not-say-when": (PL, "            if not (_WHO.search(text) and _WHEN.search(text)):", "            if not _WHO.search(text):"),
    "a-lane-may-give-the-word": (PL, "_WHO = re.compile(r'\\b(XO|observer)\\b', re.I)", "_WHO = re.compile(r'\\b(XO|observer|lane)\\b', re.I)"),
    "the-rules-are-not-in-the-list": (WD, '    (rule_row_not_launched, "ROW-NOT-LAUNCHED ", False),\n', ''),
}


def main():
    caught, missed = 0, []
    for name, (path, a, b) in M.items():
        tmp = tempfile.mkdtemp(prefix="pl-mut-")
        try:
            shutil.copytree(os.path.join(REPO, "train"), os.path.join(tmp, "train"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            p = os.path.join(tmp, path)
            src = open(p).read()
            if src.count(a) != 1:
                print(f"BAD-MUTANT {name}: the text to change occurs {src.count(a)} times")
                missed.append(name)
                continue
            open(p, "w").write(src.replace(a, b))
            r = subprocess.run([sys.executable, "-B", os.path.join(tmp, "train", "tests", "test_placements.py")], capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                caught += 1
            else:
                missed.append(name)
                print(f"NOT CAUGHT {name}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"placements mutants: {len(M)} planted, {caught} caught" + (f"; NOT caught: {', '.join(missed)}" if missed else ""))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
