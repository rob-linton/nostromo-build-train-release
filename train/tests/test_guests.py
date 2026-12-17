#!/usr/bin/env python3
"""test_guests.py: train/lib/guests.py, the ONE definition of who is a guest and of what became of each of the guest
arm's standard checks, used by the status page, the planner of a guest's own rows and the watchdog.
Everything is made-up lists and a temp folder: no network, no live store, no live folder.
Run: python3 train/tests/test_guests.py"""
import json, os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix='test-guests-')
for d_ in ('state', 'rr', 'cache', 'arm_worker', 'stage89', 'lane_six', 'repo'):
    os.makedirs(os.path.join(TMP, d_))
# every module below reads its folders once, at import: all of them are under the temp folder
os.environ.update(TRAIN_V3_STATE=os.path.join(TMP, 'state'), TRAIN_RR=os.path.join(TMP, 'rr'), TRAIN_V3_CACHE=os.path.join(TMP, 'cache'),
                  TRAIN_ARM_WORKER=os.path.join(TMP, 'arm_worker'), TRAIN_ARM_RED_ON_MAIN=os.path.join(TMP, 'arm-red-on-main.tsv'),
                  TRAIN_STAGE89=os.path.join(TMP, 'stage89'), TRAIN_LANE_SIX=os.path.join(TMP, 'lane_six'), TRAIN_BT_REPO=os.path.join(TMP, 'repo'))
os.environ.pop('TRAIN_FLEET_AUTHORS', None)
sys.dont_write_bytecode = True
LIB, BIN = os.path.join(HERE, '..', 'lib'), os.path.join(HERE, '..', 'bin')
sys.path.insert(0, os.environ.get('GUESTS_LIB_UNDER_TEST') or LIB)
import guests as GU   # noqa: E402
bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


def eq(got, want, name):
    check(name, got == want)
    if got != want:
        print('   got:  %r\n   want: %r' % (got, want))


print('# who is a guest')
eq([GU.author_kind(x) for x in ('demo-maintainer', ' demo-maintainer ', 'guest-contributor-SampleCompany', 'dependabot[bot]', 'app/dependabot', 'App/Renovate', '', None, '   ')],
   ['fleet', 'fleet', 'guest', 'bot', 'bot', 'bot', 'not known', 'not known', 'not known'], 'author_kind: fleet (any case), guest, both spellings of a robot, and no login is "not known", never a guest')
two = GU.fleet_authors('demo-maintainer, Second-Fleet ,')
check('the fleet list: two logins, lower case; unset or empty is the default demo-maintainer', two == ('demo-maintainer', 'second-fleet') and GU.fleet_authors(None) == ('demo-maintainer',) == GU.fleet_authors(' , ') == GU.FLEET)
check('a given fleet list is the one used', GU.author_kind('SECOND-Fleet', two) == 'fleet' and GU.author_kind('second-fleet') == 'guest' and GU.author_kind('third', two) == 'guest')
r = subprocess.run([sys.executable, '-B', '-c', 'import guests; print(guests.FLEET, guests.author_kind("beta"), guests.author_kind("demo-maintainer"), guests.author_kind("app/x"))'],
                   capture_output=True, text=True, cwd=os.path.dirname(GU.__file__), env=dict(os.environ, TRAIN_FLEET_AUTHORS='alpha,beta'))
eq(r.stdout.strip(), "('alpha', 'beta') fleet guest bot", 'TRAIN_FLEET_AUTHORS is read from the environment')
eq([bool(GU.HOLD_LABEL.search(x)) for x in ('hold', 'HOLD', 'train-hold', 'hold-int', 'do_not_merge hold', 'holding', 'threshold', 'train')], [True, True, True, True, True, False, False, False],
   'the hold-label pattern: the word hold at an end of the label, not inside another word')
eq(GU.TRAIN_LABELS, ('train', 'train2'), 'the train labels')

print('# the name of a guest\'s row: the one pattern, for the watchdog and for the launch path')
eq([GU.row_stem_ok(s, 86108) for s in ('yk86108r', 'gated86108', 'gcb86108', 'gcb86108b', 'glk86108', 'a86108tls', 'gfe86108', 'cover86108g1594', 'x86108')], [True] * 9,
   'row_stem_ok: letters, the change number, an optional letter-led suffix')
eq([GU.row_stem_ok(s, 86108) for s in ('l5yk86108r', 'gatedef', '86108r', 'yk86105r', 'yk861080', 'yk86108-r', 'YK86108r', 'yk86108_r', 'yk86108r ', 'yk86108r\n', '', None, 'yk86108' + 'r' * 5 + ';id', 'yk86108.r', 'yk86108r-1a39d35d')],
   [False] * 15, 'row_stem_ok: a digit among the leading letters, no change number, another number, a dash, capitals, a space or line break, or anything else is not such a name')
H = '1a39d35d' + '0' * 32
eq([GU.row_seen(t, 86108, H) for t in ('yk86108r-1a39d35d-j', 'gated86108-1a39d35d-1c', 'cover86108g1594-1a39d35d-f', 'yk86108-1a39d35d-2b')], [True] * 4, 'row_seen: <stem>-<the commit\'s first 8>-<slot>')
# 17 Dec 2026: the writer's own rule (ca2/train-verdict.py since 9 Dec): by the commit; the change number only a second key
eq([GU.row_seen(t, 86108, H) for t in ('l5yk86108r-1a39d35d-j', 'l6one86108-1a39d35d-o', 'gatedef-1a39d35d-t', 'gfe86108-file-1a39d35d-b', 'yk86108-r-1a39d35d-j', 'l3tls86108-1a39d35d-4')], [True] * 6,
   'row_seen: a digit among the letters (auto-one\'s l6one<PR>), no number at all (gatedef), the Flutter mode before the commit, a dash in the stem: the writer finds them')
eq([GU.row_seen(t, 86108, H) for t in ('yk86108r-da143157-j', 'yk86108r-000af21', 'xyk86108r-1a39d35d-j'[1:5], None, 'yk86105r-1a39d35d-j', 'yk861080r-1a39d35d-j', 'YK86108r-1a39d35d-j',
                                       '6yk86108r-1a39d35d-j', 'yk86108r-1a39d35d-j\n', 'yk86108r-CBE15C0A-j', 'yk86108r-1a39d35d-', 'yk86108r_1a39d35d-j')], [False] * 12,
   'row_seen: another commit, a short or missing commit, another change\'s number, a longer number, capitals, a digit first, a line break, a capital commit, no slot, no dash: not seen')
# the three real rows the watchdog called unseen (17 Dec 2026, #87221 at 02:39Z and #87234 at 04:4xZ): red on the 9 Dec rule, seen now
eq([GU.row_seen(t, p, h + '0' * 32) for t, p, h in (('l6one87234-8356e646-o', 87234, '8356e646'), ('l6one87221-4c907511-t', 87221, '4c907511'), ('l6pa87221-4c907511-x', 87221, '4c907511'))], [True] * 3,
   'row_seen: l6one87234-8356e646-o, l6one87221-4c907511-t, l6pa87221-4c907511-x are found by the writer')
check('row_seen takes the change number as a number: the text and the int agree, and no number on record sees nothing',
      GU.row_seen('l6one86108-1a39d35d-o', '86108', H) is True and GU.row_seen('l6one86108-1a39d35d-o', None, H) is False and GU.row_seen('l6one86108-1a39d35d-o', 'x', H) is False)
check('row_seen needs the commit: no commit on record sees nothing', GU.row_seen('yk86108r-1a39d35d-j', 86108, '') is False and GU.row_seen('yk86108r-1a39d35d-j', 86108, None) is False)
check('the change number is taken as a number, never as text in the pattern', GU.guest_row_stem('86108') == GU.guest_row_stem(86108) and GU.row_stem_ok('yk86108r', '86108'))

print('# the one classifier of the arm\'s result list')
A = lambda key, rc, cb=0, tail='': {'key': key, 'rc': rc, 'secs': 1, 'cargo_blocked': cb, 'tail': tail}
MARK = 'L6-CARGO-BLOCKED'
kind = lambda item, known=None: GU.classify([item], known)['checks'][0][1]
eq(kind(A('scripts/a.sh', 0)), 'passed', 'rc 0: passed')
eq([kind(A('scripts/a.sh', 1)), kind(A('scripts/a.sh', 137)), kind(A('scripts/a.sh', -1))], ['failed'] * 3, 'another number, cargo not blocked: failed')
eq([kind(A('s', 1, 1)), kind(A('s', 1, 18)), kind(A('s', 1, 0, 'x ' + MARK + ' y')), kind(A('s', 2, 3, MARK))], ['blocked'] * 4, 'another number with the count, the marker, or both: needs a build host')
eq([kind(A('s', 'NOT-RUN')), kind(A('s', 'NOT-RUN', 5, MARK))], ['not_run'] * 2, 'NOT-RUN: not run, also when cargo was blocked')
eq([kind(A('s', 0, 1)), kind(A('s', 0, 0, MARK))], ['passed_blocked'] * 2, 'rc 0 although cargo was blocked: its own class')
eq(kind(A('k', 1), {'k': 'note'}), 'main_red', 'a failed check whose key is on the list: fails on main too')
eq(kind(A('k', 1), {'k'}), 'main_red', 'the list may be a set of keys')
eq(kind(A('  k ', 1), {'k': ''}), 'main_red', 'the key is compared without the spaces around it')
eq([kind(A('k', 0), {'k': ''}), kind(A('k', 1, 2), {'k': ''}), kind(A('k', 'NOT-RUN'), {'k': ''}), kind(A('k', 0, 1), {'k': ''})], ['passed', 'blocked', 'not_run', 'passed_blocked'],
   'the list changes nothing for a check that passed, needs a build host or was not run')
eq([kind(A('other', 1), {'k': ''}), kind(A('k selftest', 1), {'k': ''})], ['failed', 'failed'], 'a key that is not on the list exactly is failed')
print('# where the planner\'s old copy differed: the page\'s behaviour is the one kept')
eq([kind(A('s', 'TIMEOUT')), kind(A('s', ' timeout ')), kind(A('s', 'TIMEOUT'), {'s': ''})], ['failed', 'failed', 'main_red'], 'difference 1: the word TIMEOUT is a failure (the old copy: unread)')
eq(kind(A('s', 'TIMEOUT', 3, MARK)), 'failed', 'difference 1: a TIMEOUT is never "needs a build host", whatever the count says')
eq([kind(A('s', 'N/A')), kind(A('s', 'weird')), kind(A('s', None)), kind({'key': 's'}), kind(A('s', True, 1)), kind(A('s', '1'))], ['not_run'] * 6,
   'difference 2: any other word, no result, true/false or a number written as text is not run (the old copy: only the exact word NOT-RUN; the rest unread)')
eq([kind(A('s', 1, '3')), kind(A('s', 1, 2.5)), kind(A('s', 1, '0')), kind(A('s', 1, 'many')), kind(A('s', 1, True)), kind(A('s', 1, None)), kind(A('s', 1, 0.5))],
   ['blocked', 'blocked', 'failed', 'failed', 'failed', 'failed', 'failed'], 'difference 3: the cargo-blocked count is any number of 1 or more, also written as text (the old copy: a whole number only)')
c = GU.classify(['junk', 3, None, {'rc': 1}, {'rc': 0, 'key': 5}, A('scripts/a.sh', 0)])
eq((c['checks'], c['unread']), ([('', 'failed'), ('5', 'passed'), ('scripts/a.sh', 'passed')], 3),
   'difference 4: an item with no key is still classed, by its result (the old copy: unread); only an item that is not a {...} is unread')
check('not a list at all: None, never an empty result', GU.classify(None) is None and GU.classify({'key': 'x', 'rc': 0}) is None and GU.classify('[]') is None and GU.classify([]) == {'checks': [], 'unread': 0})
check('nothing of a check\'s output is kept', 'SECRET-TAIL' not in json.dumps(GU.classify([A('s', 1, 0, 'SECRET-TAIL ' + MARK), A('t', 1, 0, 'SECRET-TAIL')])))

print('# the page\'s figures and the planner\'s keys, both from that one classifier')
MIX = [A('scripts/p.sh', 0), A('scripts/pb.sh', 0, 1), A('scripts/b.sh', 1, 1), A('bench/clearance-leak/run.sh selftest', 1), A('scripts/f.sh', 2), A('scripts/n.sh', 'NOT-RUN'), 'junk']
KN = {'bench/clearance-leak/run.sh selftest': ''}
eq(GU.arm_result(MIX, 7, KN), {'run': 5, 'passed': 2, 'failed': ['f.sh'], 'main_red': [('clearance-leak/run.sh selftest', 'being fixed on main')], 'blocked': ['b.sh'], 'skipped': 1, 'when': 7},
   'arm_result: the page\'s figures, short names; a check that passed although cargo was blocked is counted with the passed (difference 5: the page shows no separate class)')
eq(GU.arm_result(MIX, 7, {'bench/clearance-leak/run.sh selftest': 'lane 3 has it'})['main_red'], [('clearance-leak/run.sh selftest', 'lane 3 has it')], 'arm_result: the note of the list entry')
eq(GU.arm_result(MIX, 7, set(KN))['main_red'], [('clearance-leak/run.sh selftest', 'being fixed on main')], 'arm_result: a set of keys gets the standard note')
check('arm_result: not a list is None', GU.arm_result(None) is None and GU.arm_result({}) is None)
eq(GU.arm_keys(MIX, KN), {'blocked': ['scripts/b.sh'], 'not_run': ['scripts/n.sh'], 'failed': ['scripts/f.sh'], 'main_red': ['bench/clearance-leak/run.sh selftest'],
                          'passed_blocked': ['scripts/pb.sh'], 'passed': 1, 'unread': 1}, 'arm_keys: the FULL keys by class (difference 6: fails on main too is new to the planner)')
eq(GU.arm_keys(GU.classify(MIX, KN)), GU.arm_keys(MIX, KN), 'arm_keys takes the classifier\'s answer as well as the raw list')
eq(GU.arm_keys(None), {'blocked': [], 'not_run': [], 'failed': [], 'main_red': [], 'passed_blocked': [], 'passed': 0, 'unread': 0}, 'arm_keys: nothing in, every class empty')
check('every figure of the page is a count of one class: run + skipped + unread = the items', (lambda r, c: r['run'] + r['skipped'] + c['unread'] == len(MIX))(GU.arm_result(MIX), GU.classify(MIX)))

print('# does a result count for the change\'s present commit: one rule')
R = lambda when, head='', ok=True: dict(GU.arm_result([A('s', 0)], when), ok=ok, head=head)
eq([GU.arm_state(None, 100, 'abc'), GU.arm_state({'ok': False, 'when': 5}, 100, 'abc')], ['none', 'unknown'], 'no result file: none; one that could not be read: unknown')
eq([GU.arm_state(R(101), 100), GU.arm_state(R(100), 100), GU.arm_state(R(99), 100)], ['here', 'earlier', 'earlier'], 'a result later than the commit counts; one written in the same second or before does not')
eq([GU.arm_state(R(50, '06358337'), 100, 'ABCDEF0123456789'), GU.arm_state(R(500, 'deadbeef'), 100, '9b1437b852bd0114')], ['here', 'earlier'],
   'the arm\'s own log decides when it names a commit: an older file counts, a newer file for another commit does not (difference 7: the old copy went by the time alone)')
eq([GU.arm_state(R(500, '06358337'), None, 'cd4e888448'), GU.arm_state(R(500, '06358337'), 100, '')], ['here', 'here'], 'the log names this commit and nothing says when it appeared: here; no commit on record: the time decides')
eq([GU.arm_state(R(500), None, 'abc'), GU.arm_state(R(500), 0)], ['undated', 'undated'], 'nothing says when the present commit appeared: not claimed for it')
eq(GU.arm_at_head(R(101), 100)['state'], GU.arm_state(R(101), 100), 'arm_at_head, the page\'s form, says the same word')

print('# the reader of the arm\'s result files')
HA = os.path.join(TMP, 'arm_worker')


def arm_file(pr, host, items, when, raw=None):
    path = os.path.join(HA, 'l6-%d-res-%s-par.json' % (pr, host))
    open(path, 'w').write(raw if raw is not None else json.dumps(items))
    os.utime(path, (when, when))
    return path


def arm_log(pr, text, when):
    path = os.path.join(HA, 'run-%d-par.log' % pr)
    open(path, 'wb').write(text if isinstance(text, bytes) else text.encode())
    os.utime(path, (when, when))


T0 = int(time.time()) - 86400
check('no result file: None', GU.read_arm(801) is None and GU.read_arm_full(801) is None)
arm_file(801, 'worker_a', MIX, T0)
arm_file(801, 'worker_b', [A('scripts/x.sh', 1)], T0 + 50)
arm_file(8010, 'worker_a', [A('scripts/other-change.sh', 0)], T0 + 99)
eq(GU.read_arm(801), {'run': 1, 'passed': 0, 'failed': ['x.sh'], 'main_red': [], 'blocked': [], 'skipped': 0, 'when': T0 + 50, 'ok': True, 'head': ''}, 'the newest file of the change is the one read (and never another change\'s)')
full = GU.read_arm_full(801)
eq((full['checks'], full['unread'], {k: v for k, v in full.items() if k not in ('checks', 'unread')} == GU.read_arm(801)), ([('scripts/x.sh', 'failed')], 0, True),
   'read_arm_full is the same one read, with the full keys kept (difference 8: the planner had its own reader)')
os.utime(HA, (T0, T0))                               # a folder nothing has touched for a while: what was read is kept
check('an unchanged file is not read again', GU.read_arm(801) is GU.read_arm(801) and GU.read_arm_full(801) is GU.read_arm_full(801))
arm_file(802, 'worker_a', None, T0, raw='{not json')
arm_file(803, 'worker_a', None, T0, raw=json.dumps({'key': 'not a list'}))
arm_file(804, 'worker_a', None, T0, raw=json.dumps([A('pad', 0, tail='z' * (GU.ARM_MAX + 10))]))
eq([GU.read_arm(n) for n in (802, 803, 804)], [{'ok': False, 'when': T0}] * 3, 'not JSON, not a list, or over 200 KB: not known, with its time (difference 9: the old copy read a file of any size)')
check('a file that could not be read is never taken as "no checks failed"', GU.arm_state(GU.read_arm(804), T0 - 5, 'abc') == 'unknown' and GU.read_arm_full(804) == {'ok': False, 'when': T0})
open(os.path.join(HA, 'l6-805-res-evil host;x-par.json'), 'w').write('[]')
check('a file whose name is not the arm\'s form is not read (difference 10: the old copy took any host name)', GU.read_arm(805) is None)
check('a folder that is not there: not known', GU.read_arm(801, os.path.join(TMP, 'nowhere')) == {'ok': False, 'when': None})
arm_file(806, 'worker_a', [A('s', 0)], T0)
arm_log(806, '806 ARM 806 head=06358337 slots=4\nmore\n', T0 + 60)
arm_file(807, 'worker_a', [A('s', 0)], T0)
arm_log(807, '807 ARM-REFUSED DENY 807 #807 is not open (relaunch the arm)\n', T0 + 3000)
arm_file(808, 'worker_a', [A('s', 0)], T0)
arm_log(808, '808 ARM 808 head=06358337\n', T0 + 3000)
eq([GU.read_arm(n)['head'] for n in (806, 807, 808)], ['06358337', '', ''], 'the commit the arm\'s log names is read only from a log written with the result file, beginning with its ARM line')
check('nothing of a check\'s output is in the answer', 'zzzz' not in json.dumps([GU.read_arm_full(n) for n in (801, 804, 806)]) and 'tail' not in json.dumps(GU.read_arm_full(801)))
open(os.environ['TRAIN_ARM_RED_ON_MAIN'], 'w').write('# comment\nscripts/x.sh\tbeing fixed on main\tlane 3, 9 Dec\nscripts/no-judge.sh\tnote\n')
eq(GU.read_known(), {'scripts/x.sh': 'being fixed on main'}, 'the list of checks that fail on main too: a line needs its key and who judged it')
eq((GU.read_arm(801, known=GU.read_known())['failed'], GU.read_arm(801, known=GU.read_known())['main_red'], GU.read_arm(801)['failed']), ([], [('x.sh', 'being fixed on main')], ['x.sh']),
   'read with the list, the check is "fails on main too"; read without it, failed: the list is part of what is kept')

print('# the last line of the arm\'s own log, made safe to print')
check('no log: nothing', GU.arm_log_tail(801) == '' and GU.arm_log_tail(801, os.path.join(TMP, 'nowhere')) == '')
arm_log(811, 'first\n86105 ARM-REFUSED DENY 86105 #86105 is not open (relaunch the arm)\nHOST-CHAIN-DONE 03:05Z\n\n  \n', T0)
eq(GU.arm_log_tail(811), 'HOST-CHAIN-DONE 03:05Z', 'the last line that is not empty')
arm_log(812, 'ok\n' + 'x' * 400 + '\n', T0)
eq(len(GU.arm_log_tail(812)), 160, 'at most 160 characters of it')
arm_log(813, b'ok\nbad \x1b[31mred\x1b[0m \x07bell\ttab \xe2\x80\xae flipped \x00nul \xff\rsame line?', T0)
t = GU.arm_log_tail(813)
check('no terminal escape, control character, tab or direction mark comes through', all(ch.isprintable() for ch in t) and '\x1b' not in t and '\\x1b[31m' not in GU.arm_log_tail(811))
arm_log(814, 'A' * 5000 + '\nHEAD-LINE-FAR-BACK\n' + 'b' * 3000 + '\nthe end\n', T0)
check('only the last 2 KB is read: a line further back is never shown', GU.arm_log_tail(814) == 'the end' and GU.LOG_TAIL_MAX == 2048)
arm_log(815, 'c' * 5000, T0)
eq(GU.arm_log_tail(815), 'c' * 160, 'one very long line: its last 2 KB, cut at 160')
eq(GU.safe_line('a\nb\x1b[2Jc‮d e'), 'a\\nb\\x1b[2Jc\\u202ed\\u2028e', 'safe_line writes each unsafe character as its code')
arm_log(816, 'pre\n\x1b[31mred\n', T0)
eq(GU.arm_log_tail(816), '\\x1b[31mred', 'an escape in the last line is written as text')

print('# the three programs use these, and hold no copy')
sys.path.insert(0, BIN)
import live as L          # noqa: E402
import guest_rows as G    # noqa: E402
import watchdog as W      # noqa: E402
check('the page uses the library\'s author rule, hold pattern, classifier and reader (the same objects)',
      L.author_kind is GU.author_kind and L.HOLD_LABEL is GU.HOLD_LABEL and L.arm_result is GU.arm_result and L.read_arm is GU.read_arm and L.arm_at_head is GU.arm_at_head and L.FLEET == GU.FLEET)
check('the planner and the watchdog use the same library', G.GU is GU and W.GU is GU)
for name in ('live.py', 'guest_rows.py', 'watchdog.py'):
    src = open(os.path.join(BIN, name)).read()
    check('%s holds no copy: no author rule, no classifier, no reader of the arm\'s result files of its own' % name,
          not any(w in src for w in ('def author_kind', 'def fleet_authors', 'def cargo_blocked', 'def classify', 'def arm_result', 'def read_arm', 'def arm_at_head', 'def arm_state', 'def known_red', 'def read_known', 'def short_key', "endswith('[bot]') or", 'CARGO_MARK = ', 'ARM_FILE = ')))
check('the planner does not load the page\'s module', "live" not in open(os.path.join(BIN, 'guest_rows.py')).read().split('"""', 2)[2].replace('deliver', ''))
check('the library is plain Python: standard library only, and it never writes', (lambda s: all(l.split()[1].split('.')[0] in ('collections', 'json', 'os', 're', 'time') for l in s.splitlines() if l.startswith(('import ', 'from ')))
                                                                              and "open(path, 'w" not in s and '.write(' not in s and 'os.remove' not in s and 'os.replace' not in s)(open(GU.__file__).read()))
print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
