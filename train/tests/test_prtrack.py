#!/usr/bin/env python3
"""test_prtrack.py: the per-PR tracker (train/bin/measure/prtrack.py): stage, time in stage, owner and flags for each
open PR, and its two output files. No GitHub, no store: classify() and owner_of() are pure; write()/read() use a temp folder."""
import calendar
import os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'bin', 'measure'))
import prtrack as P  # noqa: E402

bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


NOW = 1796820000
H = 'a' * 40


def pr(**k):
    p = {'number': 7001, 'createdAt': '2026-12-09T00:00:00Z', 'updatedAt': '2026-12-09T00:00:00Z', 'isDraft': False, 'labels': [],
         'baseRefName': 'main', 'headRefName': 'PR/agents-l4-thing', 'headRefOid': H, 'mergeable': 'MERGEABLE', 'author': {'login': 'demo-maintainer'}, 'title': 't'}
    p.update(k)
    return p


def facts(**k):
    f = {'head_at': NOW - 600, 'rows': [], 'live': 0, 'signer': None, 'reasons': [], 'held': False, 'queue': None, 'base_open': True}
    f.update(k)
    return f


st = lambda p, f: P.classify(p, f, NOW)

print('# owner')
check('a lane in the branch name: PR/agents-l4-..., l8/..., ...-l2-...', [P.owner_of(b, 'demo-maintainer') for b in ('PR/agents-l4-x', 'l8/soft-bundle', 'fix-l2-y')] == ['L4', 'L8', 'L2'])
check('no lane and the fleet account: unowned; an outside author: guest:<login>', P.owner_of('PR/share-x', 'demo-maintainer') == 'unowned' and P.owner_of('feature/x', 'guest') == 'guest:guest')
check('a number that only looks like a lane is not one ("l10n-fixes", "pr-l15", "l0/x")', [P.owner_of(b, 'demo-maintainer') for b in ('l10n-fixes', 'pr-l15', 'l0/x', 'PR/agents-l123-x')] == ['unowned'] * 4)
check('two-digit lanes (14 Dec): PR/l10-..., PR/l11-..., PR/agents-l12-... (not L1), l12/...', [P.owner_of(b, 'demo-maintainer') for b in ('PR/l10-s18-hsm-egress', 'PR/l11-s15-x', 'PR/agents-l12-x', 'l12/y')] == ['L10', 'L11', 'L12', 'L12'])

_td = tempfile.mkdtemp()
_of = os.path.join(_td, 'owners.tsv')
open(_of, 'w').write('# comment\n85450\tL7\tXO 11 Dec via L7\n86058\tL1\tXO 11 Dec\n86058\tL3\tlater line wins\n'
                     '99\tL7\n100\tbogus\tx\nabc\tL2\tx\n101\tguest:example-author\tx\n102\tL10\tx\n')
_ow = P.read_owners(_of)
check('owners.tsv: a ruled owner per PR; a later line wins; lines missing a field, with a bad owner or a bad PR are not read',
      _ow == {85450: 'L7', 86058: 'L3', 101: 'guest:example-author', 102: 'L10'})
check('owners.tsv absent: no overrides', P.read_owners(os.path.join(_td, 'none.tsv')) == {})

print('# stages, in order')
check('draft first, whatever else is true', st(pr(isDraft=True), facts(held=True))[0] == 'DRAFT')
check('a hold label or a HOLD file: HELD', st(pr(), facts(held=True))[0] == 'HELD')
check('base is another PR: STACKED; base main or integration/...: not stacked', st(pr(baseRefName='PR/agents-l4-base'), facts())[0] == 'STACKED'
      and st(pr(baseRefName='integration/ExampleOrg-agents'), facts())[0] != 'STACKED')
check('a conflict: CONFLICT', st(pr(mergeable='CONFLICTING'), facts())[0] == 'CONFLICT')
check('in the merge queue: IN-QUEUE, timed from its queue entry', st(pr(), facts(queue=NOW - 120))[:2] == ('IN-QUEUE', NOW - 120))
check('signed at THIS head, not queued: SIGNED', st(pr(), facts(signer=('SIGN', H[:8], NOW - 300)))[0] == 'SIGNED')
check('signed at an OLD head is not signed', st(pr(), facts(signer=('SIGN', 'b' * 8, NOW - 300)))[0] == 'NO-VERDICT')
check('a row running or queued at the head: TESTING', st(pr(), facts(rows=[('running', None, NOW - 100, None)], signer=('REFUSE', H[:8], NOW - 50)))[0] == 'TESTING')
check('no row in the store but a launcher or waiter alive for it: TESTING (a row waiting at the picker is not lost)',
      st(pr(), facts(live=2, signer=('REFUSE', H[:8], NOW - 50)))[0] == 'TESTING')
check('nothing running and the signer has not judged this head: NO-VERDICT', st(pr(), facts())[0] == 'NO-VERDICT')
check('refused with a red row of its own and an R reason: RED', st(pr(), facts(rows=[('ended', 1, NOW - 900, NOW - 800)], signer=('REFUSE', H[:8], NOW - 700),
                                                                            reasons=['R: T:x newest rc=1']))[0] == 'RED')
check('refused, nothing running, nothing waiting, no red of its own: REFUSED-IDLE', st(pr(), facts(signer=('REFUSE', H[:8], NOW - 700), reasons=['T: no green step']))[0] == 'REFUSED-IDLE')

print('# flags and time in stage')
check('REFUSED-IDLE past 30 min: LOST; under it: no flag',
      st(pr(), facts(head_at=NOW - 40 * 60, signer=('REFUSE', H[:8], NOW - 39 * 60)))[2] == 'LOST' and st(pr(), facts(head_at=NOW - 10 * 60, signer=('REFUSE', H[:8], NOW - 9 * 60)))[2] == '')
check('SIGNED past 20 min: FORGOTTEN', st(pr(), facts(head_at=NOW - 3600, signer=('SIGN', H[:8], NOW - 25 * 60)))[2] == 'FORGOTTEN')
check('STACKED on a base that is no longer open: LOST at once', st(pr(baseRefName='PR/gone'), facts(base_open=False))[2] == 'LOST')
check('TESTING is timed from its LAST progress: a row that ended 10 min ago keeps a 2-day-old change unflagged',
      st(pr(), facts(head_at=NOW - 2 * 86400, rows=[('running', None, NOW - 3600, None), ('ended', 0, NOW - 4000, NOW - 600)], signer=('REFUSE', H[:8], NOW - 700)))[1:] == (NOW - 600, ''))
check('TESTING with no progress for over 6 h: STUCK', st(pr(), facts(head_at=NOW - 8 * 3600, live=1, signer=('REFUSE', H[:8], NOW - 8 * 3600)))[2] == 'STUCK')
check('STACKED for 3 days on an open base is not flagged (it waits on its base); after a week it is STUCK', st(pr(baseRefName='PR/b'), facts(head_at=NOW - 3 * 86400))[2] == '' and st(pr(baseRefName='PR/b'), facts(head_at=NOW - 8 * 86400))[2] == 'STUCK')
check('every stage has a limit', set(P.LIMIT_MIN) == set(P.ORDER))

print('# gather: the signer latest event wins over signer_last')
import sqlite3 as _sq, json as _js
_db = tempfile.mkdtemp(prefix='prt-db-')
_c = _sq.connect(os.path.join(_db, 'state.db'))
for ddl in ('create table changes (pr integer, head_since integer, first_seen integer)', 'create table head_moves (pr integer, new_head text, seen_at integer)',
            'create table rows (sha8 text, pr integer, tag text, state text, rc integer, started_at integer, ended_at integer, steps text)',
            'create table signer_last (pr integer, verdict text, head text, changed_at integer)', 'create table events (t integer, kind text, subject text, data text)',
            'create table queue (pr integer, head text, entered_at integer)'):
    _c.execute(ddl)
_c.execute('insert into changes values (7001, ?, ?)', (NOW - 3600, NOW - 3600))
_c.execute("insert into signer_last values (7001, 'REFUSE', 'bbbbbbbb', ?)", (NOW - 3000,))                         # lags: an old head
_c.execute("insert into events values (?, 'signer.verdict', '7001', ?)", (NOW - 600, _js.dumps({'verdict': 'REFUSE', 'head': H[:8], 'reasons': ['T: unit x: no green step']})))
_c.commit()
_r = P.gather(NOW, _c, [pr()], [], [])[0]
check('a verdict EVENT at the current head counts as judged, though signer_last still names an older head (#85948, 9 Dec)', _r['stage'] == 'REFUSED-IDLE' and _r['signer'] == 'REFUSE' and _r['why'].startswith('T: unit x'))
_c.execute('delete from events'); _c.commit()
check('with no event, signer_last is used (here at an old head: not judged)', P.gather(NOW, _c, [pr()], [], [])[0]['stage'] == 'NO-VERDICT')

print('# the signer log is the source for reasons (the store keeps a verdict only on a class change)')
LOG = """old junk before any header
#7001 aaaaaaaa base=main REFUSE
   R: never used: no round header above it
== 2026-12-09T14:26:26Z round 26 ready: 7001 7002
#7001 %s base=integration/x REFUSE
   R: still running/queued: l4tls7001-x.log
   T: unit a: no green step
#7002 cccccccc base=main SIGN SIGNED QUEUED
== 2026-12-09T14:59:56Z round 28 ready: 7001
#7001 %s base=integration/x REFUSE SKIPPED-UNCHANGED
   S: unchanged since its refusal at 13:47:07Z (no new head ...): its reasons then:
   R: T:check-tests-lane newest rc=1 (l4tls7001-x.log)
   OWN-T: backend tested: some.log
   T: unit b: no green step
not indented: ends the block
   T: stray line after the block
""" % (H[:8], H[:8])
_g = P.parse_signer_log(LOG)
_t28 = calendar.timegm(time.strptime('2026-12-09T14:59:56Z', '%Y-%m-%dT%H:%M:%SZ'))
check('the latest block per PR wins, timed by its round header', _g[7001][:3] == (_t28, 'REFUSE', H[:8]))
check('reasons: LETTER lines only, the SKIPPED-UNCHANGED note left out, nothing after the block ends',
      _g[7001][3] == ['R: T:check-tests-lane newest rc=1 (l4tls7001-x.log)', 'T: unit b: no green step'])
check('a block before any round header is not used; a SIGN block with no reasons is kept', 7002 in _g and _g[7002][1] == 'SIGN' and _g[7002][3] == [])
check('an S: line that is not the skipped note is a reason', P.parse_signer_log('== 2026-12-09T15:00:00Z round 1 ready: 1\n#1 cc61c6f5 base=main REFUSE\n   S: a real S reason\n')[1][3] == ['S: a real S reason'])
_c.execute("insert into events values (?, 'signer.verdict', '7001', ?)", (NOW - 86400, _js.dumps({'verdict': 'REFUSE', 'head': H[:8], 'reasons': ['R: still running/queued: l4tls7001-x.log']})))
_c.commit()
_a = P.gather(NOW, _c, [pr()], [], [])[0]
_b = P.gather(NOW, _c, [pr()], [], [], {7001: (NOW - 300, 'REFUSE', H[:8], ['R: T:check-tests-lane newest rc=1 (l4tls7001-x.log)'])})[0]
check('without the log: the store reason (stale, #85816 9 Dec)', _a['why'].startswith('R: still running'))
check('with the log at the current head: its reason, and the verdict time stays the store one when the verdict is the same',
      _b['why'].startswith('R: T:check-tests-lane newest rc=1') and _b['signer'] == 'REFUSE' and _b['mins'] == _a['mins'])
_o = P.gather(NOW, _c, [pr()], [], [], {7001: (NOW - 300, 'SIGN', 'dddddddd', [])})[0]
check('gather: an owners.tsv entry overrides the branch-name owner; without one the branch name decides',
      P.gather(NOW, _c, [pr()], [], [], owners={7001: 'L7'})[0]['owner'] == 'L7' and P.gather(NOW, _c, [pr()], [], [])[0]['owner'] == 'L4')
check('gather: the reason for a draft names the ruled owner', 'its author (L7)' in P.gather(NOW, _c, [pr(number=7099, isDraft=True)], [], [], owners={7099: 'L7'})[0]['why'])
check('a log block at another head is ignored', _o['why'] == _a['why'] and _o['signer'] == 'REFUSE')
_s = P.gather(NOW, _c, [pr()], [], [], {7001: (NOW - 300, 'SIGN', H[:8], [])})[0]
check('the log verdict differs from the store: the log wins, with its own time', _s['signer'] == 'SIGN' and _s['stage'] == 'SIGNED')
_c.execute('delete from events'); _c.commit()
_nq = P.parse_signer_log('== 2026-12-11T03:00:00Z round 1 ready: 9\n#9 cc61c6f5 base=integration/x SIGN SIGNED NOT-QUEUED: M: GitHub says CONFLICTING with integration/x: not queued (restack)\n')
check('parse: the flags after the verdict are kept as the 5th field', _nq[9][4].startswith('SIGNED NOT-QUEUED: M: GitHub says CONFLICTING'))
_f = P.gather(NOW, _c, [pr()], [], [], {7001: (NOW - 300, 'SIGN', H[:8], [], 'SIGNED NOT-QUEUED: M: GitHub says CONFLICTING with integration/x: not queued (restack)')})[0]
check('a signed PR the signer did not queue: the reason is the signer\'s (#85778 11 Dec: was empty)',
      _f['stage'] == 'SIGNED' and _f['why'] == 'signed; not queued: M: GitHub says CONFLICTING with integration/x: not queued (restack)')
_q = P.gather(NOW, _c, [pr()], [], [], {7001: (NOW - 300, 'SIGN', H[:8], [], 'SIGNED QUEUED')})[0]
check('a signed and queued PR keeps an empty reason', _q['why'] == '')
_r = P.gather(NOW, _c, [pr()], [], [], {7001: (NOW - 300, 'SIGN', 'dddddddd', [], 'SIGNED NOT-QUEUED: M: x')})[0]
check('a NOT-QUEUED note at another head is not used', 'not queued' not in _r['why'])
_dp = pr(); _dp['isDraft'] = True
_d = P.gather(NOW, _c, [_dp], [], [])[0]
check('a draft says why it is there (11 Dec: 23 drafts had an empty reason)', _d['stage'] == 'DRAFT' and _d['why'].startswith('draft: waits on its author'))
_lf = os.path.join(_db, 'autosign-timer.log')
open(_lf, 'w').write('x' * 500 + '\n' + LOG)
check('read_signer_log: a tail cut mid-file drops the partial first line and still parses', P.read_signer_log(_lf, len(LOG) + 10)[7001][2] == H[:8])
check('read_signer_log: a missing file gives {} (the store alone)', P.read_signer_log(os.path.join(_db, 'nope.log')) == {})

print('# a row is red by its steps, not by the launcher rc')
check('steps with a non-zero rc: red, though the rc column says 0', P.step_rc('[[1, "T:check-tests-lane"]]', 0) == 1)
check('steps all 0: green, though the rc column says 1', P.step_rc('[[0, "T:a"], [0, "T:b"]]', 1) == 0)
check('no steps on record (or unreadable): the rc column', P.step_rc(None, 3) == 3 and P.step_rc('', 0) == 0 and P.step_rc('not json', 2) == 2 and P.step_rc('[]', 5) == 5)

print('# WAIT-PARENT: a change ruled to wait for its parent (XO ruling (a), 10 Dec)')
check('a change with waits_on is WAIT-PARENT, not CONFLICT, and unflagged for days',
      st(pr(mergeable='CONFLICTING'), facts(head_at=NOW - 3 * 86400, waits_on=84943))[0::2] == ('WAIT-PARENT', ''))
check('after a week it is STUCK, like STACKED', st(pr(), facts(head_at=NOW - 8 * 86400, waits_on=84943))[2] == 'STUCK')
check('draft and held still come first', st(pr(isDraft=True), facts(waits_on=84943))[0] == 'DRAFT' and st(pr(), facts(held=True, waits_on=84943))[0] == 'HELD')
check('no waits_on: judged as before (CONFLICT)', st(pr(mergeable='CONFLICTING'), facts(head_at=NOW - 600))[0] == 'CONFLICT')

# XO 10 Dec: a signed PR that conflicts with its base is named in the hour (signed; needs a rebase), not after CONFLICT's 8 h
_sg = lambda mins: facts(head_at=NOW - mins * 60, signer=('SIGN', H[:8], NOW - mins * 60))
check('signed + CONFLICTING over 60 min: STUCK', st(pr(mergeable='CONFLICTING'), _sg(61)) == ('CONFLICT', NOW - 61 * 60, 'STUCK'))
check('signed + CONFLICTING under 60 min: not flagged', st(pr(mergeable='CONFLICTING'), _sg(59))[2] == '')
check('refused + CONFLICTING at 61 min: not flagged (CONFLICT keeps its 8 h)', st(pr(mergeable='CONFLICTING'), facts(head_at=NOW - 61 * 60, signer=('REFUSE', H[:8], NOW - 61 * 60)))[2] == '')
check('signed at an OLD head + CONFLICTING: not flagged by this rule', st(pr(mergeable='CONFLICTING'), facts(head_at=NOW - 61 * 60, signer=('SIGN', 'deadbeef', NOW - 61 * 60)))[2] == '')
_wf = os.path.join(tempfile.mkdtemp(prefix='prt-w-'), 'waits-on.tsv')
open(_wf, 'w').write('# pr<TAB>parent<TAB>who\n84948\t84943\tXO ruling (a) 10 Dec, L4\n84949\t84943\n15000\tabc\tx\n')
check('read_waits: full lines only', P.read_waits(_wf) == {84948: (84943, 'XO ruling (a) 10 Dec, L4')})
check('read_waits: no file is no rulings', P.read_waits(_wf + '.none') == {})
_c.execute("insert into events values (?, 'signer.verdict', '7001', ?)", (NOW - 600, _js.dumps({'verdict': 'REFUSE', 'head': H[:8], 'reasons': ['T: unit x: no green step']})))
_c.commit()
_par = pr(number=6999, headRefName='PR/parent')
_w = P.gather(NOW, _c, [pr(mergeable='CONFLICTING'), _par], [], [], None, {7001: (6999, 'XO ruling (a)')})
_r = [x for x in _w if x['pr'] == 7001][0]
check('gather: parent open -> WAIT-PARENT with the ruling as the reason', _r['stage'] == 'WAIT-PARENT' and _r['why'].startswith('waits on #6999 to merge first: XO ruling (a)'))
_r = P.gather(NOW, _c, [pr(mergeable='CONFLICTING')], [], [], None, {7001: (6999, 'XO ruling (a)')})[0]
check('gather: parent no longer open -> the ruling no longer applies (CONFLICT)', _r['stage'] == 'CONFLICT')
open(_wf, 'w').write('15036\t-\twaits on L9 rename + L4 restack (XO 10 Dec)\n85037\t-\t\n85038\tx\twhy\n')
check('read_waits: a ruled hold with no parent reads as parent None; a hold without words, or a bad parent, is not read', P.read_waits(_wf) == {15036: (None, 'waits on L9 rename + L4 restack (XO 10 Dec)')})
_r = P.gather(NOW, _c, [pr(mergeable='CONFLICTING')], [], [], None, {7001: (None, 'parked under the account cap; L5 releases it')})[0]
check('gather: a ruled hold is HELD (not LOST or CONFLICT) with its words as the reason', _r['stage'] == 'HELD' and _r['flag'] != 'LOST' and _r['why'] == 'held on purpose: parked under the account cap; L5 releases it')
_r = P.gather(NOW, _c, [pr(mergeable='CONFLICTING')], [], [], None, {})[0]
check('gather: no ruling, judged as before (both ways)', _r['stage'] == 'CONFLICT')
_c.execute('delete from events'); _c.commit()

_c.execute("insert into events values (?, 'signer.verdict', '7001', ?)", (NOW - 7200, _js.dumps({'verdict': 'SIGN', 'head': H[:8], 'reasons': []})))
_c.commit()
_r = P.gather(NOW + 300, _c, [pr(mergeable='CONFLICTING')], [], [], None, {})[0]   # 5 min past the fixture's 60-min-old head
check('gather: signed + CONFLICTING reads STUCK with "signed; needs a rebase onto <base>"', _r['stage'] == 'CONFLICT' and _r['flag'] == 'STUCK' and _r['why'] == 'signed; needs a rebase onto main')
_c.execute('delete from events'); _c.commit()

# 10 Dec (observer, XO): GitHub's CONFLICTING can be stale; a signed PR whose head merges clean onto its base tip is not flagged
_sgm = lambda m: dict(facts(head_at=NOW - 61 * 60, signer=('SIGN', H[:8], NOW - 61 * 60)), mt=m)
check('mt: a signed + CONFLICTING PR that merge-tree finds CLEAN is not flagged (GitHub stale)', st(pr(mergeable='CONFLICTING'), _sgm({'state': 'clean', 'tip': '8d8a953c'}))[2] == '')
check('mt: a REAL conflict keeps the STUCK flag', st(pr(mergeable='CONFLICTING'), _sgm({'state': 'conflict', 'files': ['a.sh']}))[2] == 'STUCK')
check('mt: a FAILED check keeps the STUCK flag (GitHub keeps its word)', st(pr(mergeable='CONFLICTING'), _sgm({'state': 'failed', 'why': 'fetch'}))[2] == 'STUCK')
check('mt words: stale, real (files named) and unknown',
      P.mt_words('main', {'state': 'clean', 'tip': '8d8a953c'}) == "signed; GitHub's conflict is stale (merge-tree clean onto main 8d8a953c)"
      and P.mt_words('main', {'state': 'conflict', 'files': ['a.sh', 'b.md']}) == 'signed; needs a rebase onto main: conflict in a.sh, b.md'
      and P.mt_words('main', None) == 'signed; needs a rebase onto main' and P.mt_words('main', {'state': 'failed'}) == 'signed; needs a rebase onto main')
# mt_check against a real local git remote: clean, conflict, and a missing PR ref
import subprocess as _sp
_rd = tempfile.mkdtemp(prefix='prt-mt-'); _rem = os.path.join(_rd, 'remote.git'); _wk = os.path.join(_rd, 'work')
_g = lambda *a: _sp.run(['git', '-C', _wk] + list(a), capture_output=True, text=True, env=dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@x', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@x'))
_sp.run(['git', 'init', '-q', '--bare', _rem]); _sp.run(['git', 'init', '-q', '-b', 'main', _wk])
open(os.path.join(_wk, 'f.txt'), 'w').write('a\nb\nc\n'); _g('add', '.'); _g('commit', '-qm', 'base')
_g('checkout', '-qb', 'pr1'); open(os.path.join(_wk, 'f.txt'), 'w').write('a\nB1\nc\n'); _g('commit', '-qam', 'pr1')
_g('checkout', '-q', 'main'); _g('checkout', '-qb', 'pr2'); open(os.path.join(_wk, 'g.txt'), 'w').write('new\n'); _g('add', '.'); _g('commit', '-qm', 'pr2')
_g('checkout', '-q', 'main'); open(os.path.join(_wk, 'f.txt'), 'w').write('a\nMAIN\nc\n'); _g('commit', '-qam', 'main moves')
_g('push', '-q', _rem, 'main', 'pr1:refs/pull/1/head', 'pr2:refs/pull/2/head')
_md = os.path.join(_rd, 'mt.git')
_c1 = P.mt_check(1, 'main', _md, _rem); _c2 = P.mt_check(2, 'main', _md, _rem); _c3 = P.mt_check(3, 'main', _md, _rem)
check('mt_check: a head that edits the same line as main is a conflict, file named', _c1.get('state') == 'conflict' and _c1.get('files') == ['f.txt'] and len(_c1.get('tip', '')) == 8)
check('mt_check: a head that touches another file merges clean onto the moved tip', _c2.get('state') == 'clean' and _c2.get('tip') == _c1.get('tip'))
check('mt_check: a PR ref that does not exist is failed, never clean', _c3.get('state') == 'failed')

_calls = []
_b = P.budgeted(lambda *a: _calls.append(a) or {'state': 'clean'}, 2)
check('budgeted: at most n checks a run; past that None (GitHub keeps its word)', [_b(1, 'main'), _b(2, 'main'), _b(3, 'main')] == [{'state': 'clean'}, {'state': 'clean'}, None] and len(_calls) == 2)

print('# files')
d = tempfile.mkdtemp(prefix='prtrack-')
recs = [{'pr': 1, 'stage': 'SIGNED', 'mins': 25, 'flag': 'FORGOTTEN', 'owner': 'L4'}, {'pr': 2, 'stage': 'DRAFT', 'mins': 5, 'flag': '', 'owner': 'L2'}]
snap = P.write(recs, NOW, d)
t, back = P.read(os.path.join(d, 'latest.jsonl'))
check('latest.jsonl holds the time and every record, read back whole', t == NOW and back == recs)
check('the hour snapshot is named by the hour and holds the same', os.path.basename(snap) == time.strftime('%Y%m%dT%HZ.jsonl', time.gmtime(NOW)) and P.read(snap)[1] == recs)
old = os.path.join(d, '20200101T00Z.jsonl')
open(old, 'w').write('{"t": 1}\n')
os.utime(old, (NOW - P.KEEP_S - 10, NOW - P.KEEP_S - 10))
P.write(recs, NOW, d)
check('snapshots older than 7 days are removed; latest is kept', not os.path.exists(old) and os.path.exists(os.path.join(d, 'latest.jsonl')))

# the observer, 10 Dec: keep the run before and 24 h of runs, so a change in a flag can be named by PR
d2 = tempfile.mkdtemp(prefix='prtrack-h-')
P.write([{'pr': 1, 'stage': 'TESTING', 'mins': 5, 'flag': '', 'owner': 'L4'}], NOW - 600, d2)
P.write([{'pr': 1, 'stage': 'TESTING', 'mins': 15, 'flag': 'STUCK', 'owner': 'L4'}], NOW, d2)
_pt, _pr = P.read(os.path.join(d2, 'previous.jsonl')); _lt, _lr = P.read(os.path.join(d2, 'latest.jsonl'))
check('previous.jsonl holds the run before latest.jsonl', _pt == int(NOW - 600) and _lt == int(NOW) and _pr[0]['flag'] == '' and _lr[0]['flag'] == 'STUCK')
_h = sorted(os.listdir(os.path.join(d2, 'hist')))
check('every run is kept in hist/ by the minute', _h == [time.strftime('%Y%m%dT%H%MZ.jsonl', time.gmtime(NOW - 600)), time.strftime('%Y%m%dT%H%MZ.jsonl', time.gmtime(NOW))])
_oldh = os.path.join(d2, 'hist', '20000101T0000Z.jsonl'); open(_oldh, 'w').write('{}\n'); os.utime(_oldh, (NOW - 86400 - 60, NOW - 86400 - 60))
P.write([], NOW + 600, d2)
check('hist runs older than 24 h are removed; younger ones kept', not os.path.exists(_oldh) and len(os.listdir(os.path.join(d2, 'hist'))) == 3)
check('the first run ever has no previous.jsonl and does not fail', not os.path.exists(os.path.join(tempfile.mkdtemp(prefix='prtrack-f-'), 'previous.jsonl')) and P.write([], NOW, tempfile.mkdtemp(prefix='prtrack-f-')))
check('an unreadable file reads as (None, [])', P.read(os.path.join(d, 'none.jsonl')) == (None, []))
cnt, by = P.summary(recs + [{'pr': 3, 'stage': 'DRAFT', 'mins': 9000, 'flag': 'STUCK', 'owner': 'L2'}])
check('summary: counts by stage; flagged by owner, drafts left out of the flagged list', cnt['DRAFT'] == 2 and list(by) == ['L4'])

print('# units')
_u = os.path.join(HERE, '..', 'systemd')
svc, tmr = open(os.path.join(_u, 'train-pr-track.service')).read(), open(os.path.join(_u, 'train-pr-track.timer')).read()
check('the service is a one-shot running prtrack.py with no --dry, no [Install], and a timeout', 'Type=oneshot' in svc and 'ExecStart=/usr/bin/python3 -B %h/src/build-train/train/bin/measure/prtrack.py\n' in svc
      and not any(l.strip() == '[Install]' for l in svc.splitlines()) and 'TimeoutStartSec=' in svc)
check('the timer starts it every 10 minutes', 'OnCalendar=*:0/10' in tmr and 'Unit=train-pr-track.service' in tmr)

print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
