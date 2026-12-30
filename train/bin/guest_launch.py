#!/usr/bin/env python3
"""guest_launch.py: launches a guest change's OWN test rows through lane 6's commands. DRY BY DEFAULT.

The owner's order of 9 Dec 2026: "guest access to the train needs to work correctly and smoothly without hand holding".
train/bin/guest_rows.py PLANS a guest change's own rows; this program is the step that starts them (docs/GUEST-ROWS.md).

One round, for each eligible guest change (the planner's eligible(), unchanged):
  1. plan again, just before acting (the planner's look(): the store, the arm's result, the file list, the green rows);
  2. for each planned row that this program has not already launched for that change AND commit (its ledger), that is
     not marked "cannot be launched", and whose every word passes its strict pattern (check_row()): build ONE call of
     lane 6's own command for the row (build_call(): a list of words and a map of environment words, never a shell
     string) and hand it to the launcher.

Modes
  --dry      the default. Prints what it would launch. Writes nothing but its log, when --dry-log names one (and the
             planner's cache of file lists, when --cache names a folder).
  --launch   acts ONLY when the switch file <state>/GUEST-ROWS-MODE says "mode on". Absent, unreadable or anything else:
             dry. The switch is read at the start of the round and again IMMEDIATELY before each launch: a switch turned
             off in the middle of a round stops the round.

Once only. A row is launched at most ONCE for a change and commit. Before the launcher is called an "intent" line goes
to the ledger; after it, the outcome. An intent with no outcome (a crash between the two) is "unknown": the row is NOT
launched again and every round warns, until the store shows the row or a person settles it. The same holds for a call
whose output is none of the known answers, or that ran out of time: only PROOF that nothing was launched allows another
try.

The ledger, <state>/guest-rows-ledger.jsonl, append-only, one JSON line for each row and outcome:
  {"t": UTC time of the write, "pr", "head" (40 hex), "row", "kind", "labels" (its step labels), "id" (this call),
   "outcome": intent | launched | not-yet | failed | skipped | unknown, "why", "tag" (the row's name on the train)}
  launched   lane 6's own success line was seen ("<tag> DETACHED-LAUNCH rc=0 ...")
  not-yet    the guest cap refused it ("DETACHED-LAUNCH rc=3 tag=<tag> guest-cap"), or the picker gave no slot: tried
             again next round; never counted as launched and never as a result
  failed     proof that nothing was launched, for any other reason (the text made safe): tried at most 3 times for a
             row and commit, then left, with a warning every round
  skipped    with the reason ("final": true when the reason cannot change for this commit)
  unknown    see "once only"

It never writes to GitHub, never writes to the store, never touches a running row, never raises a row's class.

usage: guest_launch.py [--dry | --launch] [--dry-log PATH] [--cache DIR] [--max-per-round N] [--pr N]
"""
import argparse
import concurrent.futures
import fcntl
import glob
import hashlib
import json
import os
import signal
import re
import sqlite3
import subprocess
import sys
import time

if __name__ == "__main__" and os.environ.get("NOSTROMO_BUILD_TRAIN_LIVE_OPT_IN") != "1":
    print("This command is part of the historical build system. "
          "Use sandbox/WALKTHROUGH.md for the offline example.", file=sys.stderr)
    raise SystemExit(78)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'lib'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import guests as GU        # noqa: E402   who is a guest; the name a guest's row must have; safe_line
import guest_rows as G     # noqa: E402   the planner: eligible(), look(), plan(); it does not load the status page

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
SWITCH = os.path.join(STATE, 'GUEST-ROWS-MODE')            # "mode on" = launch; anything else = dry
LEDGER = os.path.join(STATE, 'guest-rows-ledger.jsonl')
STEP_SHA = os.path.join(STATE, 'GUEST-ROWS-NLTL-SHA')      # the sha256 of lane 6's rr/nltl-step.txt that a person has read and pinned
LOCK = os.path.join(STATE, 'guest-rows.lock')
# Where lane 6's commands live (the words of a call), as apart from where this program READS (the planner's G.RR).
L6_RR = os.environ.get('GUEST_ROWS_L6_RR', G.L6_RR)
LANE_SIX = os.environ.get('GUEST_ROWS_LANE_SIX', '/tmp/lane_six')

MAX_PER_ROUND = 2            # launcher calls in one round
FAIL_MAX = 3                 # tries of a row at a commit that ended "failed"
HOLD_WAIT_S = 90             # how long lane 6's command waits for a slot inside one call (slotdefault.sh's SLOTPICK_HOLD_WAIT_S)
                             # 9 Dec 2026: at 0, each call left the picker's ORDERED line on its first HOLD and came back two minutes
                             # later at its end, behind ~150 waiters: it could never start. So it became 14400 (85f7a5c).
                             # 11 Dec 2026 (L6, XO and observer YES): 14400 held ONE round "activating" for over an hour on two class-5
                             # calls (#86185), so no other guest row launched. 85f7a5c's reason no longer holds: slotpick.sh keeps a
                             # hint's FIRST ask in rr/slotpick-first-ask.tsv, and a new waiter line with the same hint ("<row> #<change>",
                             # the same every round) takes that age back when its old line left under 3600 s ago; only a pick drops it.
                             # At 90 the call ends "not yet" (slotdefault's HELD-NOT-LAUNCHED), the round ends, and the next round's
                             # ask keeps the row's place. In plain English: wait briefly, give up the turn, keep the place in the queue.
CALL_TIMEOUT_S = HOLD_WAIT_S + 300   # one call: the wait in the picker's line, the slot pick and the detached launch (its ssh step allows 120 s)
PATH_MAX = G.PATH_MAX        # a path or a script word from a change is at most this long (the planner leaves a longer one out)
OUT_MAX = 20000              # at most this much of a call's output is read
WAITERS = os.environ.get('GUEST_ROWS_WAITERS')   # the picker's waiter list; None = rr/slotpick-waiters.tsv (tests point it at a file of their own)
LOG_MAX = 5 * 1024 * 1024    # the round log (--dry-log) moves to <log>.1 at this size: a round every two minutes must not fill the disk
BASE_ENV = ('HOME', 'PATH', 'USER', 'LOGNAME', 'LANG', 'SSH_AUTH_SOCK', 'XDG_RUNTIME_DIR')     # what a call inherits; nothing else

SHA40 = G.SHA40
CRATE = r'[a-z0-9][a-z0-9_-]{0,63}'
PROG = r'[A-Za-z0-9_][A-Za-z0-9_-]{0,127}'
FEAT = r'[A-Za-z0-9_][A-Za-z0-9_,/-]{0,400}'
WS = r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}(?:/[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}){0,5}'
# Every step this program hands to lane 6's row command is ONE of these, whole: a fixed template, and values that each
# passed their own pattern. A shell on the build host runs the part after the '|', so nothing else is ever let through.
STEP_FORMS = (
    ('one test program', re.compile(r'T:a-(?P<c>%s)\.(?P<p>%s)\|\.\./scripts/test-lane\.sh cargo test --locked -p (?P=c)(?: --features %s)? --no-fail-fast --test (?P=p) -- --test-threads=1' % (CRATE, PROG, FEAT))),
    ('a crate\'s test programs', re.compile(r'T:a-(?P<c>%s)-tests\|\.\./scripts/test-lane\.sh cargo test --locked -p (?P=c)(?: --features %s)? --no-fail-fast(?: --test %s){2,} -- --test-threads=1' % (CRATE, FEAT, PROG))),
    ('clippy', re.compile(r'T:b-clippy-[A-Za-z0-9_-]{1,80}\|cargo clippy --locked(?: -p %s)+(?: --features %s)? --all-targets -- -D warnings' % (CRATE, FEAT))),
    ('fmt', re.compile(r'T:b-fmt-[A-Za-z0-9_-]{1,80}\|cargo fmt --check(?: -p %s)+ && echo FMT-OK' % CRATE)),
)
LOCK_FORMS = (re.compile(r'T:l-deny-(?P<s>[A-Za-z0-9_.-]{1,110})\|cargo deny --manifest-path \.\./(?P<d>%s)/Cargo\.toml check advisories' % WS),
              re.compile(r'T:l-meta-(?P<s>[A-Za-z0-9_.-]{1,110})\|cargo metadata --locked --format-version 1 --manifest-path \.\./(?P<d>%s)/Cargo\.toml > /dev/null && echo LOCKED-OK' % WS))
GATED_LABEL = r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}\\\[[A-Za-z0-9_][A-Za-z0-9_,-]{0,200}\\\]'
GATED_ONLY = re.compile(r'\^T:(?:%s|\(%s(?:\|%s)+\))\$' % (GATED_LABEL, GATED_LABEL, GATED_LABEL))
# A gate script as lane 6's gate command itself accepts it (queue-X-gaterow.sh, its first lines).
GATE_TOKEN = re.compile(r'(?:scripts|Documentation|deploy|docs|\.claude|keyservice)/[A-Za-z0-9._/-]+\.(?:sh|py)(?:\+[A-Za-z0-9._=:,/-]+)*')
# The environment words a planned row may carry (None: checked where its kind is checked), and the fixed value of the rest.
ROW_ENV = {'SLOTPICK_TAGHINT': None, 'L6_FETAG': None, 'L6_FETEST': None, 'L6_GATED_ONLY': None, 'L6_TAGSFX': None, 'L6_SLOT': None, 'SLOTPICK_DB': None, 'L6_ENV_U': '1'}
ROW_NAME = {'fe-file': 'gfe%d', 'fe-analyze': 'gfa%d', 'l1-rows': 'a%dr', 'lock-deny': 'glk%d', 'gated': 'gated%d', 'scoped-tl': 'a%dtls'}

# Lane 6's answers, as its scripts print them (read 9 Dec 2026; each line is quoted with its place in docs/GUEST-ROWS.md).
LAUNCH_LINE = re.compile(r'^(?P<tag>[A-Za-z0-9_.-]+) DETACHED-LAUNCH rc=(?P<rc>\d+)', re.M)
NOT_YET = (('HELD-NOT-LAUNCHED', 'every host stayed over the load hold: no slot'), ('slotpick gave no slot', 'the picker gave no slot'))
FINAL_SKIP = (('DOCS-ONLY-NO-ROW', 'lane 6\'s command says the change is documentation only: nothing launched'),
              ('HEAD-MOVED-NOT-LAUNCHED', 'the change left this commit while the launch waited: nothing launched'),
              ('GATED-NONE', 'lane 6\'s gated command found no gated row for this change'),
              ('no gate left, nothing launched', 'lane 6\'s command dropped every gate of the row (a copy runs or is green)'),
              ('NOFULL refused', 'lane 6\'s command refuses a whole-suite run'))
NOT_LAUNCHED = ('ERROR gate key refused', 'NEED-FULL-SHA', 'ERROR GATED-NOOBJ', 'ERROR GATED-ROWS', 'ERROR PER_PR_EXCLUDE', 'ERROR unexpanded',
                'ERROR: no step left to launch', 'BAD-MODE', 'is exclusive')


class Reject(Exception):
    """A row that must not be handed to a launcher. The message is the reason, in plain words."""


def utc(t=None):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() if t is None else t))


# ---------------------------------------------------------------------------------------------------------------------
# The check of every word, and the call. Pure.

def step_parts(step):
    """Pure. 'T:label|command' -> (label without its T:, command), or (None, None)."""
    if not isinstance(step, str) or not step.startswith('T:') or '|' not in step:
        return None, None
    lab, cmd = step.split('|', 1)
    return lab[2:], cmd


def check_step(step, forms, quotes_ok=False):
    """Pure. One step as it will be handed to lane 6's row command: raises Reject unless it is safe.
    Lane 6: its launchers wrap a step in single quotes, so a step holds none. Lane 9: the signer reads a step's command
    up to the first double quote, so a command this program builds holds none (quotes_ok: lane 6's own published
    tests-lane step, which holds double quotes and is credited by its one launch argument). A label holds no space and
    at most 120 characters. A step is at most 4,000 bytes. And it is, whole, one of `forms`."""
    if not isinstance(step, str):
        raise Reject('a step is not text')
    if "'" in step:
        raise Reject('step text holds a quote')
    if len(step.encode('utf-8', 'replace')) > G.STEP_BYTES_MAX:
        raise Reject('a step is over %d bytes' % G.STEP_BYTES_MAX)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in step):
        raise Reject('a step holds a control character')
    if not quotes_ok and '"' in step:
        raise Reject('step text holds a double quote')
    lab, cmd = step_parts(step)
    if lab is None or not lab:
        raise Reject('a step is not of the form T:label|command')
    if ' ' in lab or len(lab) > G.LABEL_MAX or not re.fullmatch(r'[A-Za-z0-9_.\[\],+-]+', lab):
        raise Reject('a step label holds a space, is over %d characters or is not plain' % G.LABEL_MAX)
    if lab.startswith(G.RESERVED_STARTS) or lab.endswith(G.RESERVED_END):
        raise Reject('a step label is one of the names the signer has rules of its own for')
    if forms is not None and not any(rx.fullmatch(step) for _, rx in forms):
        raise Reject('a step is not one of the fixed forms this program hands over')
    return lab


def check_row(row, pr, head, base, step_text=None):
    """Pure. EVERY string of a planned row that comes from the change and would reach a command line, checked against its
    strict pattern. Raises Reject (the row is skipped; nothing is ever escaped or repaired). It does not trust the
    planner: it is a second, independent lock on the same door.
    step_text: lane 6's published tests-lane step (the text whose sha256 a person pinned), for a scoped-tl row."""
    if not (isinstance(pr, int) and not isinstance(pr, bool) and 0 < pr < 10 ** 7):
        raise Reject('the change number is not a number')
    if not SHA40.match(str(head or '')):
        raise Reject('the commit is not 40 hex')
    kind, name, argv, env = row.get('kind'), row.get('name'), row.get('argv'), row.get('env')
    if not isinstance(argv, list) or not all(isinstance(x, str) for x in argv) or not isinstance(env, dict) or not isinstance(name, str):
        raise Reject('the row is not a list of words and a map of environment words')
    if any('\x00' in x for x in argv) or any('\x00' in str(v) for v in env.values() if v is not None):
        raise Reject('a word holds a NUL')
    if row.get('cannot_launch'):
        raise Reject(str(row['cannot_launch']))
    if set(env) - set(ROW_ENV) or any(env[k] != v for k, v in ROW_ENV.items() if v is not None and k in env) or env.get('SLOTPICK_DB', '0') not in ('0', '1'):
        raise Reject('the row carries an environment word this program does not hand over')
    # the name: the fixed form of its kind, and one the guest verdict writer can find (guests.row_stem_ok, lane 9's pattern)
    if kind == 'gate-cargo-blocked':
        ok = re.fullmatch(r'gcb%d[b-z]?' % pr, name) is not None
    else:
        ok = kind in ROW_NAME and name == ROW_NAME[kind] % pr
    if not ok or len(name) > 64:
        raise Reject('the row name is not the fixed form of its kind')
    if not GU.row_stem_ok(name, pr):
        raise Reject('the guest verdict writer cannot find a row of this name')
    if head not in argv:
        raise Reject('the row does not name the commit')
    if kind in ('gated', 'scoped-tl') and not SHA40.match(str(base or '')):
        raise Reject('the base commit is not 40 hex')
    labels = []
    if kind in ('fe-file', 'fe-analyze'):
        mode = 'file' if kind == 'fe-file' else 'analyze'
        if argv[3:] != ['queue-X-fe.sh', mode, head] or env.get('L6_FETAG') != name:
            raise Reject('the Flutter row is not of the fixed form')
        if kind == 'fe-file':
            words = str(env.get('L6_FETEST') or '').split(' ')
            if not words or not all(G.SAFE_FE.fullmatch(w) and '..' not in w and len(w) <= PATH_MAX for w in words) or len(' '.join(words)) >= G.MAX_FE_CHARS or len(words) > G.MAX_FE:
                raise Reject('a Flutter test path is not a plain path under test/ or integration_test/')
        elif 'L6_FETEST' in env:
            raise Reject('an analyze row carries a file list')
    elif kind in ('l1-rows', 'lock-deny'):
        if argv[3:6] != ['queue-X-l1-rows.sh', name, head] or len(argv) < 7:
            raise Reject('the row command is not of the fixed form')
        for s in argv[6:]:
            if kind == 'l1-rows':
                labels.append(check_step(s, STEP_FORMS))
            else:
                labels.append(check_step(s, None))
                m = next((x for x in (rx.fullmatch(s) for rx in LOCK_FORMS) if x), None)
                if not m or m.group('s') != m.group('d').replace('/', '-') or '..' in m.group('d') or m.group('d') == 'backend' or any(x in G.LOCK_NOT for x in m.group('d').split('/')):
                    raise Reject('a step is not one of the fixed forms this program hands over')
        if len(set(labels)) != len(labels):
            raise Reject('two steps of the row have the same label')
    elif kind == 'gated':
        if argv[3:] != ['queue-X-gated.sh', head, base] or env.get('L6_TAGSFX') != str(pr):
            raise Reject('the gated row is not of the fixed form')
        only = env.get('L6_GATED_ONLY')
        if only is not None and (len(str(only)) > 1000 or not GATED_ONLY.fullmatch(str(only))):
            raise Reject('the gated filter is not a plain list of labels')
    elif kind == 'gate-cargo-blocked':
        if argv[3:6] != ['queue-X-gaterow.sh', head, name] or len(argv) != 7:
            raise Reject('the gate row is not of the fixed form')
        toks = argv[6].split(' ')
        if not toks or len(toks) > G.MAX_GATES or not all(GATE_TOKEN.fullmatch(t) and '..' not in t and len(t) <= PATH_MAX for t in toks):
            raise Reject('a gate script is not a plain script path that lane 6\'s gate command takes')
        stems = [G.gate_stem(t) for t in toks]
        if len(set(stems)) != len(stems):
            raise Reject('two gate scripts of the row would get the same label')
        labels = stems
    elif kind == 'scoped-tl':
        if argv[:5] != ['nltl', str(pr), head, name, base] or len(argv) != 6:
            raise Reject('the tests-lane row is not of the fixed form')
        if not G.tl_step_ok(step_text) or argv[5] != step_text.replace('@B@', base):
            raise Reject('step text changed')
        labels.append(check_step(argv[5], None, quotes_ok=True))
    else:
        raise Reject('a row kind this program does not launch')
    return labels


def build_call(row, pr, head, base, rr=None, lane_six=None, timeout_s=None, hold_s=None):
    """Pure. One planned row (that passed check_row) -> the ONE call that launches it: {'argv': [...], 'env': {...},
    'cwd'}. A list of words and a map of environment words; nothing here is ever joined into a string for a shell.
    The words are those of the planner's row (the same that launcher_line() prints for a person), with three
    differences, each because this is a program on a two-minute timer and not a launcher that waits:
      - no slot is picked first. L6_SLOT is left unset, so lane 6's command picks the slot itself (its slotdefault.sh),
        with the SAME hint its launchers give the picker ("<row> #<change>"; for the tests-lane row the capped hint,
        which also names check-tests-lane) and the same SLOTPICK_DB;
      - it does not wait for a slot inside the call (SLOTPICK_HOLD_WAIT_S): no slot now is "not yet", and the next
        round asks again;
      - the commit is checked again at the slot (L6_HEADCHECK), and lane 6's own launch record gets the change and the
        commit (L6_PLACE_PR, L6_PLACE_HEAD), as its launchers' okhead does."""
    rr, lane_six = rr or L6_RR, lane_six or LANE_SIX
    kind, name, argv = row['kind'], row['name'], row['argv']
    env = {k: os.environ[k] for k in BASE_ENV if k in os.environ}
    env.update({k: str(v) for k, v in row['env'].items() if v is not None and k not in ('L6_SLOT', 'SLOTPICK_TAGHINT')})
    hint = '%s #%d' % (name, pr) + (' check-tests-lane' if kind == 'scoped-tl' else '')
    env.update({'SLOTPICK_TAGHINT': hint, 'SLOTPICK_DB': '1' if row.get('needs_db') else '0', 'L6_ENV_U': '1',
                'SLOTPICK_HOLD_WAIT_S': str(HOLD_WAIT_S if hold_s is None else hold_s),
                'SLOTPICK_WX_RECORD': '0',   # no rr/wait-expired/*.qx: the next round retries the row itself, so wx-replace must not re-run it too
                'L6_HEADCHECK': '%d %s' % (pr, head), 'L6_PLACE_PR': str(pr), 'L6_PLACE_HEAD': head})
    if kind == 'scoped-tl':
        words = [os.path.join(lane_six, 'queue-X-l1-rows-run.sh'), name, head, argv[5]]
    else:
        words = [os.path.join(rr, argv[3])] + list(argv[4:])
    return {'argv': ['timeout', str(CALL_TIMEOUT_S if timeout_s is None else timeout_s), 'bash'] + words, 'env': env, 'cwd': rr}


def stem_of(row, head):
    """Pure. How the row's name on the train begins, as lane 6's command forms it: <name>-<commit8>- ; the Flutter command
    puts its mode between (<name>-file-<commit8>-)."""
    mode = {'fe-file': 'file-', 'fe-analyze': 'analyze-'}.get(row['kind'], '')
    return '%s-%s%s-' % (row['name'], mode, head[:8])


# ---------------------------------------------------------------------------------------------------------------------
# What a call's answer means.

def launch_evidence(stem, since, rr=None):
    """Did lane 6's launcher write its launch record for a row whose name begins `stem`, at or after `since`? It writes
    rr/launch/<tag>.json only after its own "DETACHED-LAUNCH rc=0". -> the tag, or None. Read only."""
    best = None
    for f in glob.glob(os.path.join(rr or L6_RR, 'launch', glob.escape(stem) + '*.json')):
        try:
            if os.path.getmtime(f) >= since - 2 and (best is None or f > best):
                best = f
        except OSError:
            continue
    return os.path.basename(best)[:-len('.json')] if best else None


def refusal_word(tag, rr=None):
    """Why lane 6's launcher refused the row `tag` with rc 3: the last word of its own line "DETACHED-LAUNCH rc=3
    tag=<tag> guest-cap" in rr/<tag>.launch.out (the line the command prints is cut at 40 characters, before that
    word). -> 'guest-cap', 'guest-unknown', 'guest-deny', 'slot-tier-load-fail', ... or '' when it cannot be read."""
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', tag or ''):
        return ''
    try:
        with open(os.path.join(rr or L6_RR, tag + '.launch.out'), 'rb') as fh:
            size = os.fstat(fh.fileno()).st_size
            fh.seek(max(0, size - 4096))
            text = fh.read(4096).decode('utf-8', 'replace')
    except OSError:
        return ''
    m = re.findall(r'^DETACHED-LAUNCH rc=3 tag=%s ([a-z-]+)\s*$' % re.escape(tag), text, re.M)
    return m[-1] if m else ''


def classify(rc, out, stem, since, rr=None):
    """One call's answer -> (outcome, why, the row's tag or '', final). Only PROOF that nothing was launched gives
    "not-yet", "failed" or "skipped"; an answer that is none of the known ones, or a call that ran out of time, is
    "unknown" (the row is not tried again)."""
    out = (out or '')[-OUT_MAX:]
    lines = LAUNCH_LINE.findall(out)
    ok = [t for t, r in lines if r == '0']
    if ok:
        return 'launched', 'lane 6\'s launcher answered DETACHED-LAUNCH rc=0', ok[-1], True
    seen = launch_evidence(stem, since, rr)
    if seen:
        return 'launched', 'lane 6\'s launch record for the row was written, although its success line was not seen', seen, True
    for mark, why in FINAL_SKIP:
        if mark in out:
            return 'skipped', why, '', True
    bad = [(t, r) for t, r in lines if r != '0']
    if bad:
        tag, r = bad[-1]
        word = refusal_word(tag, rr) if r == '3' else ''
        if word in ('guest-cap', 'guest-unknown'):
            return 'not-yet', 'the guest gate refused it for now (%s)' % word, '', False
        return 'failed', 'lane 6\'s launcher answered DETACHED-LAUNCH rc=%s%s' % (r, (' ' + word) if word else (', and why could not be read' if r == '3' else '')), '', False
    for mark, why in NOT_YET:
        if mark in out:
            return 'not-yet', why, '', False
    for mark in NOT_LAUNCHED:
        if mark in out:
            return 'failed', 'lane 6\'s command refused the row: ' + GU.safe_line(next(l for l in out.splitlines() if mark in l), 200), '', False
    if STOPPED_MARK in out:
        if 'picker chose' in out or 'L6_SLOT=' in out:
            return 'unknown', 'the switch turned off after the call had its slot: whether the row was launched is not known', '', False
        return 'not-yet', 'the switch turned off while the call waited in the picker\'s line: stopped there, nothing queued', '', False
    if rc in (124, 137):
        return 'unknown', 'the call ran out of time (%d s): whether a row was launched is not known' % CALL_TIMEOUT_S, '', False
    return 'unknown', 'the call ended %s with an answer that is none of the known ones: %s' % (rc, GU.safe_line(' / '.join(l for l in out.splitlines() if l.strip())[-300:], 300) or 'no output'), '', False


STOPPED_MARK = 'GUEST-LAUNCH-STOPPED'
POLL_S = 30                  # while a call waits in the picker's line, the switch is read this often


def run_call(call, stop=None):
    """THE launcher: runs one call. A list of words, an environment built word by word, no shell of ours.
    -> (exit code, its output). Tests put a made-up command of the same names in a temp folder.
    The call may wait in the picker's line for hours (HOLD_WAIT_S). Every POLL_S seconds `stop()` is asked (the round
    passes "the switch no longer says mode on", the observer, 9 Dec); when it says yes, the call's process group is
    stopped and STOPPED_MARK is added to its output, so classify() can tell a stop in the line from a stop after a slot."""
    try:
        proc = subprocess.Popen(call['argv'], env=call['env'], cwd=call['cwd'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors='replace', start_new_session=True)
    except OSError as e:
        return 127, 'ERROR: the call could not be started (%s)' % type(e).__name__
    end, stopped = time.time() + int(call['argv'][1]) + 30, False
    while True:
        try:
            out, _ = proc.communicate(timeout=POLL_S)
            break
        except subprocess.TimeoutExpired:
            if time.time() > end or (stop is not None and stop()):
                stopped = time.time() <= end
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except OSError:
                    pass
                try:
                    out, _ = proc.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        pass
                    out, _ = proc.communicate()
                if not stopped:
                    return 124, out or ''
                return proc.returncode, (out or '') + '\n' + STOPPED_MARK
    return proc.returncode, out or ''


# ---------------------------------------------------------------------------------------------------------------------
# The switch, the pin, the ledger.

def read_switch(path=None):
    """'on' only when the switch file's first line that is not empty and not a comment reads exactly "mode on". Absent,
    unreadable or anything else: 'dry'."""
    try:
        with open(path or SWITCH, errors='replace') as fh:
            for ln in fh.read(4096).splitlines():
                if ln.strip() and not ln.lstrip().startswith('#'):
                    return 'on' if ln.split() == ['mode', 'on'] else 'dry'
    except OSError:
        pass
    return 'dry'


def step_text_now(rr=None, pin_path=None):
    """Lane 6's tests-lane step, read NOW from rr/nltl-step.txt, and only when its sha256 is the one a person pinned in
    <state>/GUEST-ROWS-NLTL-SHA -> (text, ''), or (None, why). The text is never kept in this repo."""
    try:
        with open(pin_path or STEP_SHA, errors='replace') as fh:
            pin = (fh.read(4096).split() or [''])[0].lower()
    except OSError:
        return None, 'no pinned sha256 for lane 6\'s step text (%s is absent): rows that need it are refused' % os.path.basename(pin_path or STEP_SHA)
    if not re.fullmatch(r'[0-9a-f]{64}', pin):
        return None, 'the pinned sha256 for lane 6\'s step text is not 64 hex'
    try:
        with open(os.path.join(rr or G.RR, 'nltl-step.txt'), 'rb') as fh:
            raw = fh.read(G.STEP_MAX + 2)
    except OSError:
        return None, 'step text changed: lane 6\'s rr/nltl-step.txt is not there'
    if hashlib.sha256(raw).hexdigest() != pin:
        return None, 'step text changed: the sha256 of lane 6\'s rr/nltl-step.txt is not the pinned one'
    try:
        text = raw.decode('utf-8')
    except ValueError:
        return None, 'step text changed: it is not text'
    text = text[:-1] if text.endswith('\n') else text
    return (text, '') if G.tl_step_ok(text) else (None, 'step text changed: it is not one line with the base once as @B@')


def read_ledger(path=None):
    """The ledger -> ([its lines as dicts, in order], how many lines could not be read). A missing ledger is empty."""
    out, bad = [], 0
    try:
        with open(path or LEDGER, errors='replace') as fh:
            for ln in fh:
                if not ln.strip():
                    continue
                try:
                    d = json.loads(ln)
                    if isinstance(d, dict) and isinstance(d.get('pr'), int) and isinstance(d.get('head'), str) and isinstance(d.get('row'), str):
                        out.append(d)
                    else:
                        bad += 1
                except ValueError:
                    bad += 1
    except FileNotFoundError:
        pass
    return out, bad


def append_ledger(line, path=None):
    """One line to the ledger, written and synced before anything else happens. The time is read from the clock here."""
    d = dict({'t': utc()}, **line)
    with open(path or LEDGER, 'a') as fh:
        fh.write(json.dumps(d, sort_keys=True) + '\n')
        fh.flush()
        os.fsync(fh.fileno())
    return d


def row_state(entries):
    """Pure. Where ONE row at one commit stands, from its ledger lines in order -> (state, detail):
      'launched'  it was launched: never again
      'unknown'   an intent with no outcome, or an outcome "unknown": never again until settled; detail = the call's id
      'skipped'   skipped for good at this commit
      'gave-up'   it failed FAIL_MAX times
      'go'        it may be tried; detail = the number of this try
    A line a person adds with the outcome "settled" and the id of the unknown call lets the row be tried again."""
    done = {e.get('id') for e in entries if e.get('outcome') not in ('intent', None)}
    for e in entries:
        if e.get('outcome') == 'launched':
            return 'launched', e.get('tag') or ''
    for e in entries:
        if e.get('outcome') == 'skipped' and e.get('final'):
            return 'skipped', e.get('why') or ''
    settled = {e.get('id') for e in entries if e.get('outcome') == 'settled'}
    for e in entries:
        if e.get('id') in settled:
            continue
        if (e.get('outcome') == 'intent' and e.get('id') not in done) or e.get('outcome') == 'unknown':
            return 'unknown', e.get('id') or ''
    fails = sum(1 for e in entries if e.get('outcome') == 'failed')
    if fails >= FAIL_MAX:
        return 'gave-up', '%d tries failed' % fails
    return 'go', str(sum(1 for e in entries if e.get('outcome') == 'intent') + 1)


# ---------------------------------------------------------------------------------------------------------------------
# One round.

class Log:
    """The round's lines: printed, and appended to the log file when one is named. Every line is one line: other
    people's text goes through safe_line before it gets here."""

    def __init__(self, path=None, out=None):
        self.path, self.out, self.lines = path, out or sys.stdout, []

    def say(self, text):
        line = text.replace('\n', ' ').replace('\r', ' ')
        self.lines.append(line)
        print(line, file=self.out)
        if self.path:
            try:                                           # the log is capped: at LOG_MAX it moves to <log>.1 (one old copy kept)
                if os.path.getsize(self.path) >= LOG_MAX:
                    os.replace(self.path, self.path + '.1')
            except OSError:
                pass
            with open(self.path, 'a') as fh:
                fh.write(line + '\n')


def store_facts(conn, only_pr=None):
    """Read from the store, read-only: the open guest changes (or one change), the rows at each one's commit, and what
    is in flight for guests (rows queued or running that belong to a guest change or sit at a guest's commit)."""
    changes = G.store_changes(conn, only_pr)
    guests = [c for c in G.store_changes(conn) if GU.author_kind(c.get('author')) == 'guest']
    if not only_pr:
        changes = guests
    at = {c['pr']: G.store_rows_at(conn, c['head']) for c in changes if SHA40.match(str(c.get('head') or ''))}
    prs = {c['pr'] for c in guests}
    h8 = {str(c.get('head') or '')[:8]: c['pr'] for c in guests if c.get('head')}
    flying = {}
    for tag, pr, sha8 in conn.execute("select tag, pr, sha8 from rows where state in ('queued', 'running')"):
        owner = pr if pr in prs else h8.get(sha8)
        if owner is not None:
            flying.setdefault(owner, []).append(tag)
    return changes, at, flying


def same_work(row, item):
    """Is `item` (a hint waiting at the picker, or a running row's tag) another lane's row doing the work of this planned
    `row`? The same name; or, by kind: a whole-suite tests-lane row for scoped-tl (a hint naming check-tests-lane, or a
    lane row named l<N>..tl..<digits>), a gated row for gated, a Flutter row for fe-file/fe-analyze, a lane's own-tests row
    (l<N>r<digits>) for l1-rows, a gate row running scripts/check-cargo-blocked for gate-cargo-blocked. Anything else is not
    the same work: the XO, 9 Dec: "your guest path's a16099r and gated86099 go on as normal, with no duplicates"."""
    w = ((item.split() or [''])[0].split('-')[0]).split('|')[0]
    k = row['kind']
    if w == row['name']:
        return True
    if k == 'scoped-tl':
        return 'check-tests-lane' in item or re.fullmatch(r'l[0-9][a-z0-9]*tl[a-z]?[0-9]*', w) is not None
    if k == 'gated':
        return w.startswith('gated')
    if k in ('fe-file', 'fe-analyze'):
        return w.startswith(('gfe', 'gfa'))
    if k == 'l1-rows':
        return re.fullmatch(r'l[0-9]+r[0-9]+[a-z]?', w) is not None
    if k == 'gate-cargo-blocked':
        return 'check-cargo-blocked' in item
    return False


def waiting_for(pr, head, waiters_path=None):
    """Read only. Lines of the slot picker's waiter list (rr/slotpick-waiters.tsv) that ask for this change: a hint that
    carries "#<pr>" as a word, or the commit (its first 8 hex). A row waiting there is in no store table until it is
    picked, so without this a row placed by another lane and still waiting would be placed twice (the XO, 9 Dec:
    gst16099 beside l6gw16099). -> the hints (first 120 characters each), or None when the list cannot be read."""
    try:
        with open(waiters_path or WAITERS or os.path.join(G.RR, 'slotpick-waiters.tsv'), errors='replace') as fh:
            text = fh.read(4 * 1024 * 1024)
    except OSError:
        return None
    out = []
    for ln in text.split('\n'):
        h = ln.split('\t', 1)[0].rsplit('|', 1)[0]           # the hint, without the "|<pid>" the picker appends (9 Dec: "gated86099 #86099|3651285")
        if re.search(r'(?:^|\s)#%d(?:\s|$)' % pr, h) or (len(head) >= 8 and head[:8] in h):
            out.append(GU.safe_line(h, 120))
    return out


def round_(launch=False, log=None, cache=None, max_per_round=MAX_PER_ROUND, only_pr=None, launcher=None, look=None, ledger_path=None,
           switch_path=None, pin_path=None, append=None, store_path=None, waiters_path=None):
    """ONE round. -> {'mode', 'would', 'launched', 'not_yet', 'failed', 'skipped', 'unknown', 'errors', 'calls'}.
    launcher(call) -> (exit code, output): run_call by default. look: the planner's look(). append: the ledger writer.
    In dry mode nothing is written but the log (and the planner's cache, when one is named)."""
    log = log or Log()
    # the round's own launcher: each call, while it waits in the picker's line, stops if the switch no longer says "mode on"
    launcher = launcher or (lambda c: run_call(c, stop=lambda: read_switch(switch_path) != 'on'))
    look, append = look or G.look, append or (lambda line: append_ledger(line, ledger_path))
    mode = read_switch(switch_path) if launch else 'dry'
    rid = '%s-%d' % (time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()), os.getpid())
    n = {'mode': mode, 'would': 0, 'launched': 0, 'not_yet': 0, 'failed': 0, 'skipped': 0, 'unknown': 0, 'errors': 0, 'calls': 0, 'deferred': 0}
    pending = []                                                               # the round's calls, made together after the plan
    log.say('ROUND-START %s %s mode=%s%s' % (utc(), rid, mode, ' (asked to launch; the switch %s does not say "mode on")' % os.path.basename(switch_path or SWITCH) if launch and mode != 'on' else ''))
    try:
        conn = G.open_store(store_path)
        changes, at, flying = store_facts(conn, only_pr)
        conn.close()
    except sqlite3.Error as e:
        n['errors'] += 1
        log.say('ERROR the train\'s store could not be read (%s)' % GU.safe_line(e, 120))
        log.say('ROUND-END %s %s errors=%d would_launch=0 launched=0' % (utc(), rid, n['errors']))
        return n
    entries, bad = read_ledger(ledger_path)
    if bad:
        log.say('WARN %d line(s) of the ledger could not be read' % bad)
    caps = G.guest_caps()
    rows_flying = sum(len(v) for v in flying.values())
    log.say('FACTS %d %s; guest rows in flight %d in %d change(s); the guest cap: %s; at most %d launch(es) this round' % (
        len(changes), 'change' if only_pr else 'open guest change(s)', rows_flying, len(flying),
        'rows %d, changes in flight %d' % (caps['rows'], caps['inflight']) if caps else 'could not be read (taken as 0: nothing can be launched)', max_per_round))
    is_doc = G.load_is_doc()
    stop = False
    for ch in sorted(changes, key=lambda c: (c.get('head_since') or 0, c['pr'])):
        if stop:
            break
        pr, head = int(ch['pr']), str(ch.get('head') or '')
        try:
            res = look(ch, cache=cache, is_doc=is_doc, rows_at=at.get(pr))          # the plan, again, just before acting
        except Exception as e:   # noqa: BLE001  one change must not stop the others; the round ends with an error
            n['errors'] += 1
            log.say('ERROR #%d %s: the plan could not be made (%s)' % (pr, head[:8], type(e).__name__))
            continue
        if res.get('error'):
            n['errors'] += 1
            log.say('ERROR #%d %s: no plan: %s' % (pr, head[:8], GU.safe_line(res['error'], 200)))
            continue
        log.say('CHANGE #%d %s %s: %s; planned rows: %d (%s)' % (pr, head[:8], 'ELIGIBLE' if res['eligible'] else 'NOT ELIGIBLE', GU.safe_line(res['reason'], 300),
                                                               len(res['rows']), ', '.join(r['name'] for r in res['rows']) or 'none'))
        norow = G.no_row_files([f for nt in res['notes'] if nt.get('kind') in G.SAID_NO_ROW + G.NAMED_NOT_RUN for f in nt.get('files') or []], res['rows'], res['notes'])
        if norow:
            log.say('WARN #%d %s: the train has no row for %d of its files, for example %s: someone must say what tests them' % (
                pr, head[:8], len(norow), ', '.join(GU.safe_line(x, 80) for x in norow[:3])))
        if not res['eligible']:
            continue
        waits = waiting_for(pr, head, waiters_path)
        if waits is None:
            n['errors'] += 1
            log.say('ERROR #%d %s: the picker\'s waiter list cannot be read: nothing launched for it this round' % (pr, head[:8]))
            continue
        others = waits + [str(x) for x in (flying.get(pr) or [])]    # the change's rows waiting at the picker or running
        base = res.get('base')
        step_text, step_why = None, ''
        if any(r['kind'] == 'scoped-tl' for r in res['rows']):
            step_text, step_why = step_text_now(pin_path=pin_path)
        for row in res['rows']:
            name = row['name']
            mine = [e for e in entries if e['pr'] == pr and e['head'] == head and e['row'] == name]
            state, detail = row_state(mine)
            key = '#%d %s %s' % (pr, head[:8], name)
            if state == 'unknown' and any(str(r[0]).startswith(stem_of(row, head)) for r in at.get(pr) or []):
                state, detail = 'launched', next(str(r[0]) for r in at[pr] if str(r[0]).startswith(stem_of(row, head)))
                if mode == 'on':
                    entries.append(append({'pr': pr, 'head': head, 'row': name, 'kind': row['kind'], 'id': '', 'outcome': 'launched', 'tag': detail,
                                           'why': 'the store holds the row; the record of its launch was left unfinished'}))
            if state == 'launched':
                log.say('DONE %s: launched before (%s)' % (key, detail or 'tag not on record'))
                continue
            if state == 'skipped':
                log.say('SKIPPED-BEFORE %s: %s' % (key, GU.safe_line(detail, 200)))
                continue
            if state == 'unknown':
                n['unknown'] += 1
                log.say('WARN UNKNOWN %s: an earlier call (%s) has no outcome on record: whether the row was launched is not known. It is NOT launched again. '
                        'A person looks for the row on the train and settles it in the ledger.' % (key, detail))
                continue
            if state == 'gave-up':
                n['failed'] += 1
                log.say('WARN GAVE-UP %s: %s; it is left for a person' % (key, detail))
                continue
            try:
                if row['kind'] == 'scoped-tl' and step_text is None and not row.get('cannot_launch'):
                    raise Reject(step_why)
                labels = check_row(row, pr, head, base, step_text)
                call = build_call(row, pr, head, base)
            except Reject as e:
                why = str(e)
                final = not (why.startswith(('step text changed', 'no pinned sha256', 'the pinned sha256')) or bool(row.get('cannot_launch')))
                n['skipped'] += 1
                log.say('SKIP %s: skipped: %s' % (key, GU.safe_line(why, 200)))
                if mode == 'on' and not (mine and mine[-1].get('outcome') == 'skipped' and mine[-1].get('why') == why):
                    entries.append(append({'pr': pr, 'head': head, 'row': name, 'kind': row['kind'], 'id': '', 'outcome': 'skipped', 'why': why, 'final': final}))
                continue
            if row['kind'] in ('fe-file', 'fe-analyze'):
                log.say('WARN %s: lane 6\'s Flutter command names the row %s<slot>, which is NOT the form the guest verdict writer looks for '
                        '(<name>-<commit>-<slot>): its result will not show in the guest\'s verdict' % (key, stem_of(row, head)))
            busy = [x for x in others if same_work(row, x)][:3]
            if busy:
                n['deferred'] += 1
                log.say('DEFER %s: a row doing the same work for this change is already waiting at the picker or running (%s): nothing is '
                        'placed twice; the plan is made again next round' % (key, '; '.join(busy)))
                continue
            if n['calls'] + n['would'] >= max_per_round:
                n['deferred'] += 1
                log.say('DEFER %s: the round\'s %d launch(es) are used; next round' % (key, max_per_round))
                continue
            used = rows_flying + n['calls'] + n['would']             # the calls this round makes run after the plan, so count them as made
            if not caps or used >= caps['rows'] or (pr not in flying and len(flying) >= caps['inflight']):
                n['deferred'] += 1
                log.say('DEFER %s: the guest cap (%s; in flight now: %d rows in %d changes)' % (
                    key, 'rows %d, changes %d' % (caps['rows'], caps['inflight']) if caps else 'not readable', used, len(flying)))
                continue
            cid = '%s-%s-%s' % (name, head[:8], detail)
            shown = 'id=%s argv=%s env=%s' % (cid, json.dumps(call['argv']), json.dumps({k: v for k, v in sorted(call['env'].items()) if k not in BASE_ENV}))
            if mode != 'on':
                n['would'] += 1
                log.say('WOULD-LAUNCH %s (%s): %s' % (key, row['kind'], shown))
                continue
            if read_switch(switch_path) != 'on':                              # read again, immediately before the launch
                log.say('STOP %s: the switch no longer says "mode on": the round stops here, nothing more is launched' % key)
                stop = True
                break
            rec = {'pr': pr, 'head': head, 'row': name, 'kind': row['kind'], 'labels': labels, 'id': cid}
            entries.append(append(dict(rec, outcome='intent')))               # written and synced BEFORE the launcher is called
            log.say('LAUNCH %s (%s): %s' % (key, row['kind'], shown))
            n['calls'] += 1
            pending.append((rec, row, head, key, pr, call))                    # called with the round's others, side by side, below
            flying.setdefault(pr, [])                                          # the change counts as in flight for the cap of changes
    # The round's calls run side by side, each waiting in the picker's line (HOLD_WAIT_S), so a round's two rows queue
    # together; each intent line is already written and synced. The outcomes are written as each call ends.
    results = {}
    if pending and read_switch(switch_path) != 'on':                          # read again, immediately before the calls
        for rec, row, head, key, pr, call in pending:
            entries.append(append(dict(rec, outcome='not-yet', why='the switch no longer said "mode on" when the calls were to be made: not called', rc=-1)))
            n['not_yet'] += 1
            log.say('STOP %s: the switch no longer says "mode on": not called, nothing launched' % key)
        pending = []
    if pending:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(pending)) as pool:
            futs = {pool.submit(lambda c: (time.time(), launcher(c)), p[5]): i for i, p in enumerate(pending)}
            for f in concurrent.futures.as_completed(futs):
                results[futs[f]] = f.result()
    for i, (rec, row, head, key, pr, call) in enumerate(pending):
        since, (rc, out) = results[i]
        for _ in (1,):                                                         # (kept at the indent of the loop it came from)
            outcome, why, tag, final = classify(rc, out, stem_of(row, head), since)
            line = dict(rec, outcome=outcome, why=why, rc=rc)
            if tag:
                line['tag'] = tag
            if outcome == 'skipped':
                line['final'] = final
            entries.append(append(line))
            n[{'launched': 'launched', 'not-yet': 'not_yet', 'failed': 'failed', 'skipped': 'skipped', 'unknown': 'unknown'}[outcome]] += 1
            log.say('%s %s: %s%s' % ({'launched': 'LAUNCHED', 'not-yet': 'NOT-YET', 'failed': 'FAILED', 'skipped': 'SKIP', 'unknown': 'WARN UNKNOWN'}[outcome], key,
                                     GU.safe_line(why, 400), (' (%s)' % tag) if tag else ''))
            if outcome == 'launched':
                flying.setdefault(pr, []).append(tag)
    log.say('ROUND-END %s %s errors=%d would_launch=%d launched=%d not_yet=%d failed=%d skipped=%d unknown=%d deferred=%d' % (
        utc(), rid, n['errors'], n['would'], n['launched'], n['not_yet'], n['failed'], n['skipped'], n['unknown'], n['deferred']))
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description='Launch the own test rows of guest changes through lane 6\'s commands. Dry unless --launch AND the switch file says "mode on".')
    ap.add_argument('--dry', action='store_true', help='print what would be launched and launch nothing (the default)')
    ap.add_argument('--launch', action='store_true', help='launch, but only while <state>/GUEST-ROWS-MODE says "mode on"; otherwise this is a dry round')
    ap.add_argument('--dry-log', help='append the round\'s lines to this file (the one file a dry round writes)')
    ap.add_argument('--cache', help='the planner\'s cache folder for file lists and feature lists (without it GitHub is asked once for each change in each round)')
    ap.add_argument('--max-per-round', type=int, default=MAX_PER_ROUND, help='at most this many launches in one round (default %d)' % MAX_PER_ROUND)
    ap.add_argument('--pr', type=int, help='one change only')
    a = ap.parse_args(argv)
    if a.dry and a.launch:
        print('guest_launch: --dry and --launch together: say one', file=sys.stderr)
        return 2
    if a.max_per_round < 0:
        print('guest_launch: --max-per-round is not a number of launches', file=sys.stderr)
        return 2
    lock = None
    if a.launch and read_switch() == 'on':                    # two rounds must never launch side by side
        lock = open(LOCK, 'a')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print('guest_launch: another round holds %s: nothing done' % LOCK, file=sys.stderr)
            return 0
    n = round_(launch=a.launch, log=Log(a.dry_log), cache=a.cache, max_per_round=a.max_per_round, only_pr=a.pr)
    if lock:
        lock.close()
    return 1 if n['errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
