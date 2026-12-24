#!/usr/bin/env python3
"""pick.py: the build train's slot picker as one tested decision engine (train v3, 6 Dec 2026).

An exact behavioural port of rr/slotpick.sh (the union0 version, sha256 97b3c0d2...): same arguments, environment
variables and defaults, control files, ledger and waiter-file formats, stdout, stderr text and exit codes
(0 picked or nothing to pick, 3 no slot or paused, 4 held). "bash:NNN" comments name the line of
/var/tmp/lane_six/stage-union0/slotpick.sh.new that the code below ports.

Shape:  read inputs  ->  decide (PURE: decide_steps / decide)  ->  apply effects (as late and as atomically as possible).

Run it through slotpick.sh (the shim) or the hand-over lines in the bash picker: both set SCHED_V3_DIR (the directory
of the slotpick.sh that was called: every control file is looked up there, as `$(dirname "$0")` in the bash picker)
and SCHED_V3_PPID (the caller's pid). Any internal error exits 111 with nothing on stdout.

Extra environment (none of it read by the bash picker):
  SCHED_V3_DIR           directory of the called slotpick.sh (required)
  SCHED_V3_PPID          pid of the picker's caller (bash's $PPID); default: this process's parent
  SCHED_V3_HANDOVER=1    set by the hand-over lines: a data self-revert is NOT performed, exit 111 instead
  SCHED_V3_DRY=1         shadow mode: decide only, write nothing but one line in the shadow log, never fail
  SCHED_V3_DECISION_LOG  decision log path ("off" = none). Default ~/train-v3/sched-decisions.jsonl, but OFF
                         when SLOTPICK_LEDGER names anything other than the live ledger (tests never write the real one)
  SCHED_V3_SHADOW_LOG    shadow log path, same rule (default ~/train-v3/sched-shadow.jsonl)
  SCHED_V3_DEADLINE_S    the engine's own deadline (default 280 s): past it, exit 111
  SCHED_V3_TEST_NOW      tests only: stands in for every `date +%s` the bash picker runs
  SCHED_V3_FAULT         tests only: 1 = exit 111 at once, hang = sleep until killed
  SCHED_V3_BASH_PID      set by the hand-over lines ($$): that bash must still exist when the effects are written
  SCHED_V3_HOSTREADS=1   shadow mode: SCHED_V3_HOSTREAD_<host> hold the bash picker's own host readings (no ssh)

The one rule that is NOT the bash picker's: rr/SCHED-V3-PLACE (operator's order, 6 Dec; docs/SCHEDULER.md). ABSENT, every
answer is the bash picker's. Present with "mode observe" (the default), the answers are still the bash picker's and each
log line also carries what the rule saw on each host. Present with "mode on", a host is a candidate when its projected
load (the larger of its 1-minute and 5-minute loads + the charges of the rows started there in the last 300 s that are
still running, by the slot's own queue count) plus this
pick's charge is at or under the target and nothing started there in the last mingap seconds (the per-host start gap and
the 300 s charge are not asked; the load hold is, on the 5-minute load alone and on it plus those same charges), and when both hosts are candidates the pick goes to the lower projected load. The
engine sets this file aside itself when a host's 5-minute load passes its revert-over (also in hand-over mode: the file
is the engine's own), and goes on answering as the bash picker does.
"""
import os
import re
import sys
import time

LIVE_LEDGER = '/var/tmp/example-lane/rr/slotpick-recent.txt'
LIVE_BH = '/var/tmp/lane-fleet/bh.sh'
HOSTS = ('worker_a', 'worker_b')            # bash:128; also the order bash walks "${!L5[@]}" and "${!HOT[@]}" (measured, bash 5.3)
I1 = frozenset('h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e'.split())                 # bash:23
I2 = frozenset('l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u'.split())
REFUSE = ('REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, '
          'moved, started or read there; no third build machine unless the Captain directs it')
DEFAULT_LETTERS = 'b c d e f g h i j k l m n o p q r s t u v w x y z a 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 1b 1c 1d 1e 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u'.split()
DEFAULT_HEAVY = 'g a c 0 1 n b d 2c 2g h i p x 2h 2i 2l'                                           # bash:32
DEFAULT_HEAVY_OK = 'j k q r s y z e f 2j 2k 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u'                                                    # bash:37
EXIT_FAULT = 111


# ---------------------------------------------------------------------------------------------------------------
# bash and awk semantics, reproduced where they decide a comparison or a printed number
# ---------------------------------------------------------------------------------------------------------------
_DIGITS = re.compile(r'[0-9]+\Z')
_DECIMAL = re.compile(r'[0-9]+(\.[0-9]+)?\Z')
_AWK_NUM = re.compile(r'[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?')
_AWK_WS = ' \t\n\r\f\v'
_TEST_INT = re.compile(r'[ \t\n]*([-+]?[0-9]+)[ \t\n]*\Z')
_IFS_SPLIT = re.compile(r'[ \t\n]+')


def is_digits(s):
    """bash [[ $s =~ ^[0-9]+$ ]]"""
    return _DIGITS.match(s) is not None


def is_decimal(s):
    """bash [[ $s =~ ^[0-9]+(\\.[0-9]+)?$ ]]"""
    return _DECIMAL.match(s) is not None


def awk_looks_numeric(s):
    """awk's "strnum" test for a field or a -v value: decimal only, optional sign, surrounding blanks allowed."""
    t = s.strip(_AWK_WS)
    m = _AWK_NUM.match(t)
    if m is not None and m.end() == len(t) and t:
        return True
    return t.lower() in ('+inf', '-inf', '+nan', '-nan')


def awk_num(s):
    """awk string -> number: the leading numeric prefix, else 0."""
    t = s.lstrip(_AWK_WS)
    m = _AWK_NUM.match(t)
    if m is None:
        low = t.lower()
        if low[:4] in ('+inf', '-inf', '+nan', '-nan'):
            return float(low[:4])
        return 0.0
    try:
        return float(m.group(0))
    except ValueError:
        return 0.0


def awk_cmp(a, b):
    """awk comparison of two strnum-capable strings: numeric when both look numeric, else as strings (bytes)."""
    if awk_looks_numeric(a) and awk_looks_numeric(b):
        x, y = awk_num(a), awk_num(b)
    else:
        x, y = a.encode('utf-8', 'surrogateescape'), b.encode('utf-8', 'surrogateescape')
    return (x > y) - (x < y)


def awk_fmt(x):
    """awk number -> output string (integral values print as integers, the rest with %.6g)."""
    if x == int(x) and abs(x) < 1e16:
        return '%d' % int(x)
    return '%.6g' % x


def awk_fields(rec):
    """awk default field splitting."""
    t = rec.strip(' \t\n')
    return _IFS_SPLIT.split(t) if t else []


def awk_records(text):
    """the lines awk (and grep, tail) see in a file."""
    if not text:
        return []
    recs = text.split('\n')
    if recs[-1] == '':
        recs.pop()
    return recs


def awk_v(s):
    """the value awk gives `-v name=s`: backslash escapes are processed (gawk's warnings are not reproduced)."""
    if '\\' not in s:
        return s
    out, i, n = [], 0, len(s)
    simple = {'\\': '\\', '"': '"', '/': '/', 'a': '\a', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\v'}
    while i < n:
        c = s[i]
        if c != '\\' or i + 1 >= n:
            out.append(c)
            i += 1
            continue
        d = s[i + 1]
        if d in simple:
            out.append(simple[d])
            i += 2
        elif d in '01234567':
            j = i + 1
            while j < n and j < i + 4 and s[j] in '01234567':
                j += 1
            out.append(chr(int(s[i + 1:j], 8) & 0xff))
            i = j
        else:
            out.append(d)
            i += 2
    return ''.join(out)


def test_int(s):
    """the integer bash's `[ a -gt b ]` reads from a string; None where bash says "integer expression expected"."""
    m = _TEST_INT.match(s)
    if m is None:
        return None
    v = int(m.group(1))
    return v if -2 ** 63 <= v < 2 ** 63 else None


def arith(s):
    """a validated number as bash arithmetic $(( )) reads it: a leading 0 means octal."""
    neg = s.startswith('-')
    t = s[1:] if neg else s
    if len(t) > 1 and t[0] == '0' and re.match(r'[0-7]+\Z', t):
        v = int(t, 8)
    else:
        v = int(t) if is_digits(t) else 0        # 08/09 and non-numbers: bash errors here; see README "unsure"
    return -v if neg else v


def ifs_split(s):
    """unquoted $var word splitting (pathname expansion is not reproduced)."""
    t = s.strip(' \t\n')
    return _IFS_SPLIT.split(t) if t else []


def read_fields(line, n, ifs=' \t\n'):
    """bash `read -r v1 .. vn` on one line: the last variable takes the rest, trailing IFS blanks dropped."""
    t = line.strip(ifs)
    out = []
    for _ in range(n - 1):
        i = 0
        while i < len(t) and t[i] not in ifs:
            i += 1
        out.append(t[:i])
        t = t[i:].lstrip(ifs)
    out.append(t)
    return out


def terminated_lines(text):
    """the lines a `while read; done < file` loop runs its body for: a last line with no newline is skipped."""
    if not text:
        return []
    return text.split('\n')[:-1]


def cmdsub(text):
    """$(command) on text: NULs dropped, trailing newlines removed."""
    return text.replace('\0', '').rstrip('\n')


_libc = None


def ere_search(pattern, text):
    """bash `[[ text =~ $pattern ]]`: the C library's POSIX ERE, the engine bash itself calls; an invalid pattern is no match."""
    global _libc
    try:
        import ctypes
        if _libc is None:
            _libc = ctypes.CDLL(None)
            _libc.setlocale.restype = ctypes.c_char_p
            for cat in (0, 3):                    # LC_CTYPE, LC_COLLATE from the environment, as bash has them
                _libc.setlocale(cat, b'')
        buf = ctypes.create_string_buffer(512)
        if _libc.regcomp(buf, pattern.encode('utf-8', 'surrogateescape'), 1 | 8) != 0:     # REG_EXTENDED | REG_NOSUB
            return False
        try:
            return _libc.regexec(buf, text.encode('utf-8', 'surrogateescape'), 0, None, 0) == 0
        finally:
            _libc.regfree(buf)
    except Exception:
        try:
            return re.search(pattern, text) is not None
        except re.error:
            return False


# ---------------------------------------------------------------------------------------------------------------
# inputs and the decision record
# ---------------------------------------------------------------------------------------------------------------
class Inputs(object):
    """Everything known before the hosts are read."""

    def __init__(self, args=(), env=None, **kw):
        self.args = list(args)
        self.env = dict(env or {})
        self.pause = None            # text of rr/SLOTPICK-PAUSE (first 120 bytes), None = absent
        self.avoid = ''              # $(cat rr/SLOTPICK-AVOID)
        self.avoid_db = ''           # $(cat rr/SLOTPICK-AVOID-DB rr/SLOTPICK-AVOID-DB.d/*)
        self.exclusive = None        # text of rr/SLOT-EXCLUSIVE
        self.ordered = False         # rr/PICKER-ORDERED exists
        self.class_files = {}        # class-release.txt / class-members.txt / class-onething.txt -> text or None
        self.hintnum = None          # text of rr/SCHED-V3-HINTNUM when readable (v3 only: a change number from the first hint word)
        self.c4 = None               # (mtime, text) of class-ready-prs.json when readable
        self.now0 = 0                # date +%s at the class-4 age test
        self.real_now = 0.0          # time.time() for the class-4 "updated in the last 36 h" test
        self.ppid = 0                # the caller ($PPID)
        self.gppid = ''              # the caller's caller: `ps -o ppid= -p $PPID`
        self.handover = False        # SCHED_V3_HANDOVER=1: no data self-revert, fault instead
        self.shadow_enq = None       # shadow only: the enqueue time the bash picker's dropped head had
        self.__dict__.update(kw)


class HostState(object):
    """What the host reads returned, and the two files bash reads right after them."""

    def __init__(self, outs=None, load_hold=None, tl_cap=None, tl_name=None):
        self.outs = dict(outs or {})     # host -> (text or None when both tries failed, date +%s after the read)
        self.load_hold = load_hold       # text of rr/LOAD-HOLD or None
        self.tl_cap = tl_cap             # text of rr/TL-CAP or None
        self.tl_name = tl_name           # text of rr/SCHED-V3-TLNAME when readable (v3 only: a lane's row named ...tl asks the cap)


class Locked(object):
    """What is read under the ledger lock."""

    def __init__(self, **kw):
        self.lock_ok = True
        self.now = 0
        self.ledger = None               # text of the ledger or None
        self.waiters = None              # text of the waiter file when readable, else None
        self.alive = None                # callable(pid string) -> bool, the `[ -d /proc/<pid> ]` test
        self.pick_gap = None             # text of rr/PICK-GAP when readable
        self.charge_by_kind = None       # text of rr/PICK-CHARGE-BY-KIND when readable
        self.prio = None                 # text of rr/PRIO-PRS.txt
        self.load_weight = None          # text of rr/PICK-LOAD-WEIGHT when readable
        self.i3cap = None                # text of rr/SLOTPICK-I3-DBCAP
        self.place = None                # text of rr/SCHED-V3-PLACE when readable (v3 only: the load-aware host choice)
        self.head = None                 # text of rr/SCHED-V3-HEAD when readable (v3 only: the asking head)
        self.floor = None                # text of rr/SCHED-V3-FLOOR when readable (v3 only: the class floor)
        self.caphead = None              # text of rr/SCHED-V3-CAPHEAD when readable (v3 only: the confined head)
        self.nxt = None                  # text of rr/SCHED-V3-NEXT when readable (v3 only: the fast poll for the rows next to start)
        self.load1 = None                # text of rr/SCHED-V3-LOAD1 when readable (v3 only: the hold reads the 1-minute load)
        self.upsert_now = None           # shadow only: the clock value of the bash picker's own list update (handed over)
        self.__dict__.update(kw)


class Decision(object):
    """The ordered effects of one call and its answer. Effects:
       ('err', text)                 one stderr line
       ('say', text, epoch)          stderr "slotpick: text" and ledger "# epoch text"
       ('ledger', line)              one raw ledger line
       ('revert', name, text, epoch) set the control file rr/<name> aside; on success say text
       ('waiters', [lines])          the waiter file's new content
       ('trim', cutoff)              the ledger is cut here: lines whose second field is an epoch <= cutoff are dropped,
                                     then at most the last 20000 lines are kept (lane 6's age rule, 7 Dec)
    """

    def __init__(self):
        self.effects = []
        self.out = None        # stdout line, None = nothing
        self.rc = 0
        self.fault = None      # a reason to exit 111 instead (hand-over mode: a data self-revert is due)
        self.info = {'class': None, 'host': None, 'slot': None, 'reason': '', 'loads': {}, 'charged': {},
                     'waiters_ahead': None, 'waiters_behind': None, 'pace': None}

    def err(self, text):
        self.effects.append(('err', text))

    def say(self, text, t):
        self.effects.append(('say', text, t))

    def stderr_lines(self):
        out = []
        for e in self.effects:
            if e[0] == 'err':
                out.append(e[1])
            elif e[0] == 'say':
                out.append('slotpick: ' + e[1])
        return out

    def says(self):
        return [e[1] for e in self.effects if e[0] == 'say']


# ---------------------------------------------------------------------------------------------------------------
# the decision: pure. It asks for the host reads and for the state under the lock when it reaches them.
# ---------------------------------------------------------------------------------------------------------------
def decide_steps(inp):
    """Generator. Yields ('hosts', [(host, [slots])]) and expects a HostState; yields ('lock', upsert_only) and
    expects a Locked. Returns the Decision. No side effects."""
    d = Decision()
    env = inp.env

    def E(name, default=''):
        """${name:-default}"""
        return env.get(name) or default

    def host_of(x):                                                                       # bash:23
        if x in I1:
            return 'worker_a'
        if x in I2:
            return 'worker_b'
        if len(x) == 2 and x[0] == '3' and 'a' <= x[1] <= 'x':
            d.err(REFUSE)
        return ''

    # bash:24-26 the letters
    L = []
    for a in inp.args:
        for x in ifs_split(a):
            if host_of(x):
                L.append(x)
            else:
                d.err("slotpick: ignoring unknown slot letter '%s'" % x)
    if not inp.args:
        L = list(DEFAULT_LETTERS)
    HEAVY = ifs_split(E('SLOTPICK_HEAVY_SLOTS', DEFAULT_HEAVY))                             # bash:32
    HEAVY_OK = ifs_split(E('SLOTPICK_HEAVY_OK', DEFAULT_HEAVY_OK))                          # bash:37
    lightpick = True
    if E('SLOTPICK_HEAVY', '0') == '1':                                                    # bash:38
        L = HEAVY + HEAVY_OK
        lightpick = False
    hint = env.get('SLOTPICK_TAGHINT', '')
    kind = env.get('SLOTPICK_KIND', '')
    hold_ok = E('SLOTPICK_HOLD_OK', '0') == '1'
    fallback = E('SLOTPICK_HOLD_FALLBACK', '0') == '1'
    DB = E('SLOTPICK_DB', '1') == '1'

    # bash:43 PAUSE
    if inp.pause is not None:
        d.err('slotpick: PAUSED: disk (%s)' % inp.pause)
        d.out, d.rc = 'PAUSED', 3
        d.info['reason'] = 'PAUSED'
        return d
    # bash:46-53 AVOID
    AVL = inp.avoid
    if DB:
        AVL = AVL + '\n' + inp.avoid_db
    if AVL != '':
        avl = AVL.split('\n')
        K = [x for x in L if host_of(x) not in avl]
        if not K:
            d.err('slotpick: every candidate host is in SLOTPICK-AVOID')
            d.info['reason'] = 'every candidate host is in SLOTPICK-AVOID'
            return d
        L = K
    # bash:56-58 EXCLUSIVE
    exl = []
    for rec in awk_records(inp.exclusive or ''):
        f = awk_fields(rec)
        if f and not f[0].startswith('#'):
            exl.append(f[0])
    if exl:
        L = [x for x in L if x not in exl]
    if not L:
        d.err('slotpick: no known slot letter in: %s; printing nothing (queue-X default applies)' % ' '.join(inp.args))
        d.info['reason'] = 'no known slot letter'
        return d
    # bash:63-65
    JM = E('SLOTPICK_JOB_MIN', '15')
    if not is_digits(JM):
        JM = '15'
    CM, CM2 = cold_penalties(env)

    # bash:74-124 the ordered picker: this caller's class and identity
    ORD = bool(inp.ordered)
    O = {}
    if ORD:
        OC4AGE = E('SLOTPICK_CLASS4_MAX_AGE_S', '1800')
        OSTALE = E('SLOTPICK_WAITER_STALE_S', '120')
        OAGE = E('SLOTPICK_AGE_UP_S', '10800')
        OWLOG = E('SLOTPICK_WAIT_LOG_S', '60')
        if not is_digits(OC4AGE):
            OC4AGE = '1800'
        if not is_digits(OSTALE):
            OSTALE = '120'
        if not is_digits(OAGE):
            OAGE = '10800'
        if not is_digits(OWLOG):
            OWLOG = '60'
        m = re.search(r'#[0-9]+', hint)                                                   # bash:80
        OPR = m.group(0)[1:] if m else ''
        if not OPR:                                                                       # bash:81
            for tok in re.split(r'[ \n]', hint):
                if re.match(r'[0-9]{4,6}\Z', tok):
                    OPR = tok
                    break
        HNC = hintnum_params(getattr(inp, 'hintnum', None))
        if not OPR and HNC is not None and HNC['mode'] == 'on':
            # rr/SCHED-V3-HINTNUM on (absent or observe: as the bash picker before the change). Lane 6's line in rr/slotpick.sh (9 Dec 07:1xZ, the observer's order via the XO; -54's replay: 11 release rows
            # answered class 5 with the change number only in the row name, l3tls16100 for 115 min): with no "#N" and no
            # bare number word, the first 4-6 digit run of the FIRST hint word, cut at its first "-" (l3tls16100 -> 16100).
            # awk '{print $1; exit}': the first line's first field (blanks and tabs split it); ${w%%-*}; grep -oE '[0-9]+'
            # then the first run of length 4 to 6 (a longer run, a date, is passed over, not taken).
            first = re.split(r'[ \t]+', hint.split('\n', 1)[0].strip(' \t'))[0]
            for run_ in re.findall(r'[0-9]+', first.split('-', 1)[0]):
                if 4 <= len(run_) <= 6:
                    OPR = run_
                    break

        def oin(name):                                                                    # bash:82
            text = inp.class_files.get(name)
            if text is None:
                return False
            for rec in awk_records(text):
                f = awk_fields(rec)
                if f and not f[0].startswith('#') and awk_cmp(f[0], OPR) == 0:
                    return True
            return False

        OHINT0 = hint.replace('\t', ' ').replace('\n', ' ')                               # bash:88

        def otag(name):                                                                   # bash:89
            text = inp.class_files.get(name)
            if text is None:
                return False
            h = awk_v(' ' + OHINT0 + ' ')
            for rec in awk_records(text):
                f = awk_fields(rec)
                if f and f[0].startswith('tag:') and len(f[0]) > 4 and (' ' + f[0][4:]) in h:
                    return True
            return False

        OCLS = 5
        if OHINT0.split(' ', 1)[0] == 'queue-X-l9union.sh':                               # bash:92 (union0: class 0)
            OCLS = 0
        elif oin('class-release.txt') or otag('class-release.txt'):
            OCLS = 1
        elif oin('class-members.txt') or otag('class-members.txt'):
            OCLS = 2
        elif oin('class-onething.txt') or otag('class-onething.txt'):
            OCLS = 3
        elif OPR:                                                                         # bash:95-100
            if inp.c4 is not None and inp.now0 - inp.c4[0] <= int(OC4AGE) and _class4(inp.c4[1], OPR, inp.real_now):
                OCLS = 4
        OPID = env.get('SLOTPICK_WAITER_PID') or inp.gppid                                # bash:104
        if not is_digits(OPID):
            OPID = str(inp.ppid)
        OID = env.get('SLOTPICK_WAITER_ID') or ((hint or 'nohint') + '|' + OPID)          # bash:105
        OID = OID.replace('\t', ' ').replace('\n', ' ')
        OHINT = hint.replace('\t', ' ').replace('\n', ' ')
        O.update(HEAD='', HEADC='', HEADW='', MEC=str(OCLS), RANK='0', LW='0', lines=None, ranked=[], byid={})
        d.info['class'] = OCLS
        me_awk = awk_v(OID)

        def ord_upsert(lk):                                                               # bash:109-118
            t = lk.now if lk.upsert_now is None else lk.upsert_now
            out, me = [], None
            if lk.waiters is not None:
                for line in terminated_lines(lk.waiters):
                    wid, c, e, sn, pd, lw, h = read_fields(line, 7, '\t')
                    if not wid:
                        continue
                    if not is_digits(c + e + sn + pd):
                        continue
                    sni = test_int(sn)
                    if sni is None or not sni >= t - arith(OSTALE):
                        continue
                    if not lk.alive(pd):
                        continue
                    if wid == OID:
                        me = '\t'.join((wid, str(OCLS), e, str(t), OPID, lw or '0', OHINT))
                        O['LW'] = lw or '0'
                    else:
                        out.append('\t'.join((wid, c, e, sn, pd, lw or '0', h)))
            if me is None:
                enq = t if inp.shadow_enq is None else inp.shadow_enq
                me = '\t'.join((OID, str(OCLS), str(enq), str(t), OPID, '0', OHINT))
            out.append(me)
            O['lines'] = out
            d.effects.append(('waiters', list(out)))
            rows = []                                                                     # bash:116 rank
            for line in out:
                f = line.split('\t')
                f += [''] * (3 - len(f))
                c = f[1]
                over3 = (awk_num(c) > 3) if awk_looks_numeric(c) else (c.encode('utf-8', 'surrogateescape') > b'3')
                if over3 and t - awk_num(f[2]) >= awk_num(OAGE):
                    c = awk_fmt(awk_num(c) - 1)
                rows.append(c + '\t' + f[2] + '\t' + f[0])
            rows.sort(key=lambda r: (_sort_n(r.split('\t')[0]), _sort_n(r.split('\t')[1]),
                                     r.split('\t')[2].encode('utf-8', 'surrogateescape'), r.encode('utf-8', 'surrogateescape')))
            hd = hc = hw = rk = mc = ''
            for nr, r in enumerate(rows, 1):                                              # bash:117
                f = r.split('\t')
                if nr == 1:
                    hd, hc, hw = f[2], f[0], awk_fmt(t - awk_num(f[1]))
                if awk_cmp(f[2], me_awk) == 0:
                    rk, mc = str(nr), f[0]
            O['HEADC'], O['HEADW'], O['RANK'], O['MEC'], O['HEAD'] = read_fields(
                '\t'.join((hc, hw, rk, mc, hd)), 5, '\t')                                 # bash:118
            O['ranked'] = [r.split('\t')[2] for r in rows]          # v3 head rule only: ids, best first
            O['byid'] = {ln.split('\t')[0]: ln.split('\t') for ln in out}
            d.info['waiters_ahead'] = (int(O['RANK']) - 1) if is_digits(O['RANK']) else None
            d.info['waiters_behind'] = (len(rows) - int(O['RANK'])) if is_digits(O['RANK']) else None   # logged only

        def ord_is_head():                                                                # bash:119
            return O['HEAD'] == OID

        def ord_drop():                                                                   # bash:120
            if O['lines'] is None:
                return
            O['lines'] = [ln for ln in O['lines'] if awk_cmp(ln.split('\t')[0], me_awk) != 0]
            d.effects.append(('waiters', list(O['lines'])))

        def wait_text():
            return ('WAIT: head is %s (class %s, waiting %ss); you are %s (class %s), %sth (ordered picker)'
                    % (O['HEAD'], O['HEADC'], O['HEADW'], OID, O['MEC'], O['RANK']))

        def ord_wait(lk):                                                                 # bash:121-123
            t = lk.now
            d.info['reason'] = wait_text()[:200]
            if not t - arith(O['LW']) >= int(OWLOG):
                return
            d.say(wait_text(), t)
            new = []
            for ln in O['lines'] or []:
                f = ln.split('\t')
                if awk_cmp(f[0], me_awk) == 0:
                    f += [''] * (6 - len(f))
                    f[5] = str(t)
                    ln = '\t'.join(f)
                new.append(ln)
            O['lines'] = new
            d.effects.append(('waiters', list(new)))

    # bash:128-146 read the hosts
    req = []
    for host in HOSTS:
        mine = [x for x in L if host_of(x) == host]
        if mine:
            req.append((host, mine))
    hs = yield ('hosts', req)
    N, W, A, HOT, L5, TLC = {}, {}, {}, {}, {}, {}
    L1 = {}                          # v3 placement only: the host's 1-minute load (HOSTLOAD's first figure)
    last_t = inp.now0
    for host, mine in req:
        out, t_read = hs.outs.get(host, (None, last_t))
        last_t = t_read
        if out is None:                                                                   # bash:137
            d.say("WARN: could not read %s's slot queues (2 tries); its slots %s are NOT scored this pick"
                  % (host, ' '.join(mine)), t_read)
            out = ''
        lines = out.split('\n')
        for line in lines:                                                                # bash:138
            x, c, w, a = read_fields(line, 4)
            if re.match(r'[a-z0-9]{1,2}\Z', x) and is_digits(c):
                N[x], W[x], A[x] = c, (w or '0'), (a or '-1')
        hl = hn = hw = h5 = tlc = ''
        for line in lines:                                                                # bash:141
            if line.startswith('HOSTLOAD '):
                _, hl, hn, hw, h5 = read_fields(line, 5)
                break
        for line in lines:                                                                # bash:142
            if line.startswith('TLCOUNT '):
                _, tlc = read_fields(line, 2)
                break
        if is_digits(tlc):
            TLC[host] = tlc
        for line in lines:               # v3 lean read only: the kernel's pressure figures. Logged, never acted on.
            if line.startswith('PSI '):
                d.info.setdefault('psi', {})[host] = [float(v) if is_decimal(v) else None for v in line.split()[1:4]]
                break
        l5 = h5 or hl                                                                     # bash:143
        if is_decimal(l5):
            L5[host] = l5
        if is_decimal(hl):
            L1[host] = hl
        if is_digits(hn) and is_digits(hw):                                               # bash:144
            x10 = E('SLOTPICK_HOT_LOAD_X10', '13')
            iw = E('SLOTPICK_HOT_IOWAIT', '20')
            if awk_num(hl or '0') * 10 > awk_num(hn) * awk_num(x10) or awk_cmp(hw, iw) >= 0:
                HOT[host] = 'load %s on %s cores, iowait %s%%' % (hl, hn, hw)
    now = last_t
    if getattr(hs, 'lean', False):
        d.info['read'] = 'lean'
    for h in HOSTS:
        if h in L5:
            d.info['loads'][h] = float(L5[h])

    CAND0 = {place_slot_host(x) for x in L if x in N}       # v3 named rows only: the hosts this caller has a slot on, before any load rule
    # bash:155-170 LOAD-HOLD
    LH = ''
    for rec in awk_records(hs.load_hold or ''):
        f = awk_fields(rec)
        if f and not f[0].startswith('#'):
            LH = f[0]
            break
    if not is_decimal(LH):
        LH = '90'
    if float(LH) < 1:
        LH = '1'
    LO = ''
    for h in HOSTS:
        if h in L5 and (not LO or float(L5[h]) < float(L5[LO])):
            LO = h
    OVER, KEEP = '', False
    for h in HOSTS:
        if h in L5:
            if float(L5[h]) > float(LH):
                OVER += ' ' + h
            else:
                KEEP = True
    LOADS = ''.join(' %s=%s' % (h, L5.get(h, '?')) for h in HOSTS)

    def hold_exit(reason):
        """bash:167-168 and 184-185: a HOLD decided before the lock; an ordered caller is still upserted under it."""
        d.info['reason'] = reason[:200]
        if ORD:
            lk = yield ('lock', True)
            if lk.lock_ok:
                ord_upsert(lk)
        if hold_ok:
            d.out = 'HOLD'
        d.rc = 4

    if OVER:
        if not KEEP and fallback:
            d.say('HOLD-FALLBACK: LOAD-HOLD %s: load5%s; every read host is over; SLOTPICK_HOLD_FALLBACK=1 -> picking '
                  'anyway (the mover places it later)' % (LH, LOADS), now)
        elif not KEEP:
            text = ('HOLD: LOAD-HOLD %s: load5%s; every read host is over: no start anywhere (exit 4; retry next round)'
                    % (LH, LOADS))
            d.say(text, now)
            yield from hold_exit(text)
            return d
        else:
            for x in L:
                if (' ' + host_of(x) + ' ') in (' ' + OVER + ' '):
                    N.pop(x, None)
            d.say('LOAD-HOLD %s: load5%s; over:%s' % (LH, LOADS, OVER), now)
    # bash:176-186 TL-CAP
    TLCAP = ''
    for rec in awk_records(hs.tl_cap or ''):
        f = awk_fields(rec)
        if f and not f[0].startswith('#'):
            TLCAP = f[0]
            break
    if not is_digits(TLCAP):
        TLCAP = '0'
    TLKIND = kind == 'tests-lane'
    if re.search(r'check-tests-lane|[ \t\n\r\f\v]l[0-9]tl[0-9]{4,6}[a-z]?[ \t\n\r\f\v]', ' ' + hint + ' '):
        TLKIND = True
    # v3 named rows (rr/SCHED-V3-TLNAME; ABSENT = as the bash picker). The host counts every running row whose script
    # runs check-tests-lane. The picker asks the cap only for a caller whose HINT names that script (or the old lNtlNNNN
    # form). A row whose hint does not name it is counted and never asked. 9 Dec 2026, 04:40Z and 04:42Z: l2lktl and
    # l3tls14961, both with the hint '<name> mcp', started on a host already at its cap of six: eight sat under six.
    # With this rule on, a caller whose row NAME (the hint's first word) is a lane name ending in tl, or tl and one
    # letter (l3s1tl, l3s1tlf, l4lotl, l2lktl), or a lane's scoped row l<N>tls<digits>, asks the cap like the others.
    # Never a row whose hint carries the word tlscope=none: that is lane 6's uncapped form, a row that runs no crate.
    TNC = tlname_params(getattr(hs, 'tl_name', None))
    TNON = TNC is not None and TNC['mode'] == 'on'
    TSMARK = bool(re.search(r'(^|[ \t\n\r\f\v])tlscope=none([ \t\n\r\f\v]|$)', hint))
    TLNAME = (not TLKIND) and (not TSMARK) and bool(re.match(r'^(?:l[0-9][a-z0-9]*tl[a-z]?|l[0-9]tls[0-9]{4,6}[a-z]?)$', (hint.split() or [''])[0]))
    if TNC is not None:
        d.info['tlname'] = {'mode': TNC['mode'], 'named': TLNAME, 'cap': int(TLCAP),
                            'at_cap': sorted(h for h in CAND0 if h is not None and int(TLCAP) > 0 and (h not in TLC or int(TLC[h]) >= int(TLCAP))) if TLNAME else []}
    TLASK = TLKIND or (TNON and TLNAME)        # this caller is a full test-suite row for the cap
    if int(TLCAP) > 0 and TLASK:
        TLOVER, TLKEEP = '', False
        for h in HOSTS:
            hs_any = False
            for x in L:
                if x in N and host_of(x) == h:
                    hs_any = True
                    break
            if not hs_any:
                continue
            if h not in TLC or int(TLC[h]) >= int(TLCAP):
                TLOVER += ' %s(%s/%s)' % (h, TLC.get(h, 'unread'), TLCAP)
                for x in L:
                    if host_of(x) == h:
                        N.pop(x, None)
            else:
                TLKEEP = True
        if TLOVER and not TLKEEP:
            text = ('HOLD: TL-CAP:%s: every host already runs its check-tests-lane rows; no start (exit 4; retry next '
                    'round)' % TLOVER)
            d.say(text, now)
            yield from hold_exit(text)
            return d
        elif TLOVER:
            d.say('TL-CAP:%s: no more check-tests-lane rows there' % TLOVER, now)

    # bash:187-188 the ledger lock
    lk = yield ('lock', False)
    if not lk.lock_ok:
        d.say('WARN: ledger lock busy %s s; picking without it' % E('SLOTPICK_LOCK_WAIT', '90'), lk.now)
    if ORD:
        ord_upsert(lk)
    now = lk.now                                                                          # bash:196

    def led_view():
        """The ledger's records as the bash picker sees them at this point of the call. bash appends every `say` line to
        the ledger as it goes, so each later read of the file includes this call's own lines; the engine writes its lines
        at the end. The two differ only for a ledger whose last line has no newline: the first line said lands on the END
        of that line (a start "1d <epoch>" becomes "1d <epoch># <epoch> LOAD-HOLD ..." and is no longer a start: its
        second field is not a number). Found by the differential on 7 Dec (seed 91, scenario 278): a start 29 s old was
        not counted by bash and was counted here. A live ledger always ends in a newline; a torn write is the exception."""
        text = lk.ledger or ''
        if not text or text.endswith('\n'):
            if _lv[0] is None:                    # the usual case: parsed once for the whole call
                _lv[0] = [awk_fields(r) for r in awk_records(text)]
            return _lv[0]
        # the lines said so far, in order: a `say`, and the line a revert says when it sets its file aside (GAP-REVERT,
        # CHARGE-REVERT: said between the lock and the pacing read; found by the led-open scenarios, seed 5 nos 28 and 175)
        text += ''.join('# %d %s\n' % ((e[2], e[1]) if e[0] == 'say' else (e[3], e[2])) for e in d.effects if e[0] in ('say', 'revert'))
        return [awk_fields(r) for r in awk_records(text)]

    _lv = [None]
    PGAP = E('SLOTPICK_HOST_GAP_S', '120')
    PCHS = E('SLOTPICK_CHARGE_S', '300')
    PCHG = E('SLOTPICK_PICK_CHARGE', '10')
    PFLOOR = E('SLOTPICK_GAP_FLOOR_LOAD', '48')
    PGAPLO = E('SLOTPICK_HOST_GAP_LOW_S', '20')
    if not is_decimal(PFLOOR):
        PFLOOR = '48'
    if not is_digits(PGAPLO):
        PGAPLO = '20'
    if not is_digits(PGAP):
        PGAP = '120'
    if not is_digits(PCHS):
        PCHS = '300'
    if not is_decimal(PCHG):
        PCHG = '10'
    # bash:223-236 rr/PICK-GAP (PGAPMID and PGAPCEIL are never initialised in the bash: an exported variable shows through)
    PGAPMID, PGAPCEIL = env.get('PGAPMID', ''), env.get('PGAPCEIL', '')
    if lk.pick_gap is not None:
        pgv = pgr = pgc = ''
        recs = [awk_fields(r) for r in awk_records(lk.pick_gap)]
        for f in recs:
            if len(f) > 1 and f[0] == 'gap' and is_digits(f[1]):
                pgv = f[1]
                break
        for f in recs:
            if len(f) > 1 and f[0] == 'revert-over' and is_decimal(f[1]):
                pgr = f[1]
                break
        for f in recs:
            if len(f) > 1 and f[0] == 'above' and is_decimal(f[1]):
                pgc = f[1]
                break
        if pgv and int(pgv) >= int(PGAPLO) and int(pgv) < int(PGAP):
            pgo = False
            if pgr:
                for h in HOSTS:
                    if h in L5 and float(L5[h]) > float(pgr):
                        if inp.handover:
                            d.fault = "SCHED-V3 overload: %s load5 %s over rr/PICK-GAP's revert-over %s" % (h, L5[h], pgr)
                            return d
                        d.effects.append(('revert', 'PICK-GAP', 'GAP-REVERT: %s load5 %s is over revert-over %s: '
                                          'rr/PICK-GAP set aside; the start gap is %ss again' % (h, L5[h], pgr, PGAP), now))
                        pgo = True
                        break
            if not pgo:
                PGAPMID, PGAPCEIL = pgv, pgc
    # bash:237-248 rr/PICK-CHARGE-BY-KIND
    MYCHG, CBKON, CBKREV, CBKHIT = PCHG, False, '', False
    if lk.charge_by_kind is not None:
        CBKON = True
        subject = ' %s %s ' % (hint, ('kind:' + kind) if kind else '')
        for line in terminated_lines(lk.charge_by_kind):
            kc, kre = read_fields(line, 2)
            m = re.search(r'[ \t\n\r\f\v]#', kre)                                         # bash:239
            if m:
                kre = kre[:m.start()]
            kre = kre.rstrip(_AWK_WS)
            if kc == '' or kc.startswith('#'):
                continue
            if kc == 'revert-over':
                if is_decimal(kre):
                    CBKREV = kre
                continue
            if not (is_decimal(kc) and kre):
                continue
            if not CBKHIT and ere_search(kre, subject):
                MYCHG, CBKHIT = kc, True
        if CBKREV:
            for h in HOSTS:
                if h in L5 and float(L5[h]) > float(CBKREV):
                    if inp.handover:
                        d.fault = ("SCHED-V3 overload: %s load5 %s over rr/PICK-CHARGE-BY-KIND's revert-over %s"
                                   % (h, L5[h], CBKREV))
                        return d
                    d.effects.append(('revert', 'PICK-CHARGE-BY-KIND', 'CHARGE-REVERT: %s load5 %s is over revert-over '
                                      '%s: rr/PICK-CHARGE-BY-KIND set aside; the flat charge %s applies again'
                                      % (h, L5[h], CBKREV, PCHG), now))
                    CBKON, MYCHG = False, PCHG
                    break
    # bash:252-258 PRIO-PRS (logged only)
    PPRIO = ''
    if hint:
        toks = (hint.replace(' ', '\n') + '\n').split('\n')[:-1]
        phint = ' ' + ''.join(tok + ' ' for tok in toks if not re.match(r'[0-9a-f]{40}\Z', tok)) + ' '
        for rec in awk_records(lk.prio or ''):
            f = awk_fields(rec)
            if f and not f[0].startswith('#') and is_digits(f[0]):
                if re.search('[^0-9\n]' + f[0] + '([^0-9\n]|$)', phint, re.M):
                    PPRIO = f[0]
                    break
    if PPRIO:
        d.say('PACE-PRIO: the launch names PRIO-PRS #%s: gap and charge apply as for every pick (bypass removed 5 Dec)'
              % PPRIO, now)
    # v3 placement (rr/SCHED-V3-PLACE; ABSENT = everything below is exactly the bash picker's PACE)
    PLC = place_params(lk.place)
    if PLC is not None:
        for h in HOSTS:
            if h in L5 and float(L5[h]) > PLC['revert']:
                d.effects.append(('revert', 'SCHED-V3-PLACE', 'PLACE-REVERT: %s load5 %s is over revert-over %s: '
                                  'rr/SCHED-V3-PLACE set aside; hosts are chosen as the bash picker chooses them again'
                                  % (h, L5[h], awk_fmt(PLC['revert'])), now))
                PLC = None
                break
    PLON = PLC is not None and PLC['mode'] == 'on'
    # v3 1-minute start (rr/SCHED-V3-LOAD1; ABSENT = the hold below is exactly the bash picker's). docs/LOAD1-RULE.md.
    # The bash picker asks 5-minute load + charges against the hold. The 5-minute load answers five minutes late both
    # ways: it let hosts climb over their cores (8 Dec 23:13Z, 23:43Z, 23:48Z: starts at 1-minute loads of 77 to 97
    # against 5-minute loads of 58 to 74) and it refused starts on a host gone quiet (23:56Z: 1-minute 46, 5-minute 67).
    # With the rule on, a host takes a start when its 1-MINUTE load + the charges of its starts in the window is at or
    # under the hold. The 5-minute load over the hold still shuts the host (LOAD-HOLD above), and the start gap stands.
    S1C = load1_params(lk.load1)
    if S1C is not None and S1C['mode'] == 'on':
        for h in HOSTS:
            if h in L5 and float(L5[h]) > S1C['revert']:
                d.effects.append(('revert', 'SCHED-V3-LOAD1', 'LOAD1-REVERT: %s load5 %s is over revert-over %s: '
                                  'rr/SCHED-V3-LOAD1 set aside; the hold reads the 5-minute load again'
                                  % (h, L5[h], awk_fmt(S1C['revert'])), now))
                S1C = None
                break
    S1ON = S1C is not None and S1C['mode'] == 'on'
    S1W = None if S1C is None else (S1C['window'] if S1C['window'] is not None else arith(PCHS))
    S1H, S1OK5, S1OK1 = {}, [], []    # host -> what the rule saw; hosts open under the 5-minute hold; under the rule
    PLH = {}                         # host -> {'pl': projected load, 'cand': bool, 'why': text, 'parity_cand': bool}
    # bash:259-273 PACE
    PACE, PKEEP = '', False
    WHY = {}                         # host -> why it cannot take this pick ('' = it can); used by the placement rule
    PWIN = max(arith(PGAP), arith(PCHS))
    pace_rows = []                                                                        # bash:266
    ch = {}
    tcut = float(now - PWIN)
    for f in led_view():
        f1 = f[0] if f else ''
        f2 = f[1] if len(f) > 1 else ''
        if f1 == '#' and len(f) > 2 and f[2] == 'CHARGE':
            ch[(f[3] if len(f) > 3 else '') + ' ' + f2] = f[4] if len(f) > 4 else ''
            continue
        if not f1.startswith('#') and is_digits(f2) and float(f2) > tcut:
            k = f1 + ' ' + f2
            pace_rows.append((f1, f2, ch[k] if k in ch else PCHG))
    for h in HOSTS:
        hs_any = False
        for x in L:
            if x in N and host_of(x) == h:
                hs_any = True
                break
        if not hs_any:
            continue
        hg = PGAP                                                                         # bash:262
        if h in L5 and float(L5[h]) < float(PFLOOR) and int(PGAPLO) < int(PGAP):
            hg = PGAPLO
        if PGAPMID and hg == PGAP and h in L5:                                            # bash:263-264
            if not PGAPCEIL or awk_cmp(L5[h], PGAPCEIL) <= 0:
                hg = PGAPMID
        rg = rc = 0
        cs = '0'
        for x, t, c in pace_rows:                                                         # bash:265
            if host_of(x) != h:
                continue
            ti = test_int(t)
            if ti is not None and ti > now - arith(hg):
                rg += 1
            if ti is not None and ti > now - arith(PCHS):
                rc += 1
                cs = '%.2f' % (awk_num(cs) + awk_num(awk_v(c)))
        why = ''
        if rg > 0:
            why = '%d start(s) in the last %ss' % (rg, hg)
        if h in L5:                                                                       # bash:268-271
            if CBKON:
                eff = '%.2f' % (float(L5[h]) + awk_num(cs))
                cht = '%d pick(s) charged %s by kind' % (rc, cs)
                d.info['charged'][h] = awk_num(cs)
            else:
                eff = '%.2f' % (float(L5[h]) + rc * float(PCHG))
                cht = '%d pick(s) x %s' % (rc, PCHG)
                d.info['charged'][h] = rc * float(PCHG)
            over_hold = float(eff) > float(LH)
            hold_why = 'load5 %s + %s = %s over hold %s' % (L5[h], cht, eff, LH) if over_hold else ''
            if S1C is not None:
                # every start on this host inside the charge window, as (age in seconds, its charge), newest first
                picks = []
                for x, t, c in pace_rows:
                    ti = test_int(t)
                    if place_slot_host(x) == h and ti is not None and ti > now - arith(PCHS):
                        picks.append([now - ti, awk_num(awk_v(c)) if CBKON else float(PCHG)])
                picks.sort()
                inw = [p_ for p_ in picks if p_[0] < S1W]
                c1 = sum(p_[1] for p_ in inw)
                base1, name1 = (float(L1[h]), 'load1 %s' % L1[h]) if h in L1 else (float(L5[h]), 'load5 %s' % L5[h])
                eff1 = '%.2f' % (base1 + c1)
                over1 = float(eff1) > float(LH)
                S1H[h] = {'load1': float(L1[h]) if h in L1 else None, 'load5': float(L5[h]), 'eff5': float(eff),
                          'eff1': float(eff1), 'gap': rg > 0, 'picks': picks}
                if rg == 0 and not over_hold:
                    S1OK5.append(h)
                if rg == 0 and not over1:
                    S1OK1.append(h)
                if S1ON:             # the rule decides the hold on this host
                    cht1 = ('%d pick(s) charged %.2f by kind' % (len(inw), c1)) if CBKON else ('%d pick(s) x %s' % (len(inw), PCHG))
                    hold_why = '%s + %s in the last %ds = %s over hold %s' % (name1, cht1, S1W, eff1, LH) if over1 else ''
            if hold_why:
                why = (why + '; ' if why else '') + hold_why
            if PLC is not None:
                # The rule charges a row only while it runs: the bash picker reserves every start for 300 s, so a host
                # that ran many short rows looked full (6 Dec: worker_a at 50 carried 44 points for rows that had
                # ended). A slot's queue count says how many of its recent picks are still there; a pick under
                # PLACE_GRACE seconds old counts anyway (its row may not have reached the slot yet); a slot that was
                # not read counts in full.
                ages, per_slot, act = [], {}, 0.0
                for x, t, c in pace_rows:
                    ti = test_int(t)
                    if place_slot_host(x) != h or ti is None:
                        continue
                    ages.append(now - ti)
                    if ti > now - arith(PCHS):
                        per_slot.setdefault(x, []).append((ti, awk_num(awk_v(c)) if CBKON else float(PCHG)))
                for x in per_slot:
                    held = int(N[x]) if x in N and is_digits(N[x]) else None
                    for k, (ti, cv) in enumerate(sorted(per_slot[x], reverse=True)):
                        if held is None or k < held or now - ti < PLACE_GRACE:
                            act += cv
                pl, pcand, pwhy, pspace = place_host(PLC, float(L1[h]) if h in L1 else None, float(L5[h]), act, ages,
                                                    awk_num(MYCHG))
                # the hold, with the same charges (a host whose 5-minute load alone is over it was dropped above)
                ov = float(L5[h]) + act > float(LH)
                if ov:
                    pwhy = (pwhy + '; ' if pwhy else '') + ('load5 %s + %s charged for rows still running = %.2f over hold %s'
                                                            % (L5[h], awk_fmt(act), float(L5[h]) + act, LH))
                PLH[h] = {'pl': round(pl, 2), 'cand': pcand and not ov, 'why': pwhy, 'parity_cand': not why,
                          'spacing_only': pspace and not ov, 'charged': round(act, 2),
                          'load1': float(L1[h]) if h in L1 else None, 'load5': float(L5[h]),
                          'recent': len([a_ for a_ in ages if a_ < PLC['mingap']]), 'over_hold': ov}
                if PLON:             # the rule decides this host: neither the start gap nor the 300 s charge is asked
                    why = pwhy
        WHY[h] = why
        if why:
            PACE += ' %s(%s)' % (h, why)
        else:
            PKEEP = True
    if PLON:
        # A host that has the room but started a row inside its spacing will be free in seconds. A host more than
        # the margin busier does not take the pick meanwhile: the caller polls again (the cause of 6 Dec 09:58Z:
        # 30 of 38 rows went to the busier host because the lighter one had started a row a moment before).
        for g in list(WHY):
            if g in PLH and PLH[g]['spacing_only']:
                for o in list(WHY):
                    if o != g and not WHY[o] and o in PLH and PLH[o]['pl'] - PLH[g]['pl'] > PLC['margin']:
                        WHY[o] = ('%s is in its %ds spacing and lighter (projected %.2f against %.2f here): waiting for it'
                                  % (g, PLC['mingap'], PLH[g]['pl'], PLH[o]['pl']))
                        PLH[o]['cand'] = False
                        PLH[o]['why'] = WHY[o]
        PACE = ''.join(' %s(%s)' % (h, WHY[h]) for h in HOSTS if WHY.get(h))
        PKEEP = any(not WHY[h] for h in WHY)
    # v3 next rows (rr/SCHED-V3-NEXT; ABSENT = every answer as without it). docs/NEXT-RULE.md. The head is told to re-poll
    # in 5 s when only the pace holds it (HEAD-FASTPOLL). The row that BECOMES the head when the one ahead starts learns
    # it only at its next ordinary poll, 30 or 60 s later (8 Dec: a host stood open for that 52% of the time). This
    # gives the same answer, HOLD-FASTPOLL, to the first `rows` ASKING waiters in the picker's own order, at a pacing
    # hold and at a wait behind the head, and only to a caller that asks for it (SLOTPICK_FASTPOLL_OK=1). It changes how
    # soon a row asks again, never who may start. A waiter line that cannot be read: nobody is told.
    NXC = next_params(lk.nxt) if ORD else None

    def next_fast(is_head):
        if NXC is None:
            return False
        nr = next_rows(O['ranked'], O['byid'], now, (head_params(lk.head) or {'asking': 105})['asking'], NXC['rows'])
        pos = nr.index(OID) + 1 if OID in nr else 0
        d.info['next'] = {'mode': NXC['mode'], 'rows': NXC['rows'], 'pos': pos, 'would_fastpoll': bool(pos) and not is_head}
        return bool(pos) and not is_head and NXC['mode'] == 'on'

    d.info['pace'] = PACE.strip()[:400]      # logged only: what held which host, in the picker's own wording
    if S1C is not None:              # recorded for every answer that reaches the pace step, a hold included
        d.info['load1'] = {'mode': S1C['mode'], 'window': S1W, 'hold': float(LH), 'hosts': S1H, 'ok5': S1OK5, 'ok1': S1OK1}
    if PLC is not None:              # recorded for every answer, a hold included: what the rule saw on each host
        d.info['place'] = {'mode': PLC['mode'], 'target': PLC['target'], 'mingap': PLC['mingap'], 'margin': PLC['margin'],
                           'my': awk_num(MYCHG), 'hold': float(LH), 'hosts': PLH, 'prefer': None,
                           'would': place_would(PLC, PLH)}
    if PACE:                                                                              # bash:274-278
        if not PKEEP and fallback:
            d.say('PACE-FALLBACK:%s; SLOTPICK_HOLD_FALLBACK=1 -> picking anyway' % PACE, now)
        elif not PKEEP:
            ofast = ORD and ord_is_head()
            nfast = next_fast(ofast)
            text = 'HOLD: PACE:%s: no start anywhere (exit 4; retry next round)' % PACE
            if ofast:
                text += '; HEAD-FASTPOLL: %s is the head (class %s), re-poll in 5 s' % (OID, O['MEC'])
            elif nfast and E('SLOTPICK_FASTPOLL_OK', '0') == '1':
                # said only to a caller that asks for the word: a launcher that does not ask gets the same line as before,
                # byte for byte (the differential with the rule on and no asking caller found the line otherwise differed)
                text += '; NEXT-FASTPOLL: %s is asking row %d of the %d next to start, re-poll in 5 s' % (OID, d.info['next']['pos'], NXC['rows'])
            d.say(text, now)
            d.info['reason'] = text[:200]
            if hold_ok:                                                                   # bash:126-127
                d.out = 'HOLD-FASTPOLL' if ((ofast or nfast) and E('SLOTPICK_FASTPOLL_OK', '0') == '1') else 'HOLD'
            d.rc = 4
            return d
        else:
            for x in L:
                if (' ' + host_of(x) + '(') in PACE:
                    N.pop(x, None)
            d.say('PACE:%s' % PACE, now)
    # v3 asking head (rr/SCHED-V3-HEAD; ABSENT = the bash picker's rule exactly: only the best-ranked waiter may start).
    # docs/HEAD-RULE.md. A better-ranked waiter is passed over only when it is not asking (the picker last saw it more
    # than `asking` seconds ago) or cannot start for a reason of its own (it is a full test-suite row, by the picker's
    # own reading of its hint, and every host was read and is at the cap for such rows). Missing data never lets a
    # caller jump. This caller has already passed the pause, the load hold, its own cap check and the pace.
    HDC = head_params(lk.head) if ORD else None
    head_go = False
    if HDC is not None:
        cap_full = int(TLCAP) > 0 and all(h in TLC and int(TLC[h]) >= int(TLCAP) for h in HOSTS)
        eff, passed = head_effective(O['ranked'], O['byid'], OID, now, HDC['asking'], cap_full)
        head_go = eff == OID and not ord_is_head()
        d.info['head'] = {'mode': HDC['mode'], 'asking': HDC['asking'], 'head': O['HEAD'][:120], 'eff_head': (eff or '')[:120],
                          'passed': [[w[:120], why] for w, why in passed][:20], 'n_passed': len(passed),
                          'cap_full': cap_full, 'would_go_on': head_go,
                          'slots_left': len([x for x in L if x in N])}
    # v3 class floor (rr/SCHED-V3-FLOOR; ABSENT = today's order exactly). docs/FLOOR-RULE.md. Of every N starts one may
    # go to the longest-waiting row of class 2 or lower priority that has waited over the set time, ahead of
    # better-ranked waiters. Never while a class 0 or 1 row waits; never on missing data. This caller has already passed
    # the pause, the load hold, its own cap check and the pace, exactly as a head does.
    FLC = floor_params(lk.floor) if ORD else None
    floor_go = False
    if FLC is not None:
        fl_due, fl_since = floor_due(led_view(), FLC['every'])
        fl_cap = int(TLCAP) > 0 and all(h in TLC and int(TLC[h]) >= int(TLCAP) for h in HOSTS)
        fl_row, fl_passed = floor_row(O['ranked'], O['byid'], now, FLC['over'], HDC['asking'] if HDC is not None else 105, fl_cap)
        floor_go = fl_due and fl_row == OID and not ord_is_head() and not (head_go and HDC['mode'] == 'on')
        d.info['floor'] = {'mode': FLC['mode'], 'every': FLC['every'], 'over': FLC['over'], 'due': fl_due,
                           'since': fl_since, 'row': (fl_row or '')[:120],
                           'passed': [[w[:120], why] for w, why in fl_passed][:10], 'would_go_on': floor_go}
    floor_on = floor_go and FLC['mode'] == 'on'
    # v3 confined head (rr/SCHED-V3-CAPHEAD; ABSENT = the rules above exactly). docs/CAPHEAD-RULE.md. A full test-suite
    # row is kept off a host that already runs its cap of such rows. When it is the head and the other host is paced,
    # it is refused, and the host at its cap, which the pace would let take a start, stays shut to every other row
    # (8 Dec: 591 s of 130 min). The asking-head rule passes over full test-suite rows only when EVERY host is at the
    # cap. This rule does the same for a caller whose own open hosts are ALL at the cap: no full test-suite row can use
    # any host this caller could start on, so none of them is ahead of it there. Only with the asking-head rule
    # present; a full test-suite caller never; a host whose count was not read is not "at the cap".
    CHC = caphead_params(lk.caphead) if (ORD and HDC is not None) else None
    cap_go = False
    if CHC is not None:
        ch_open = sorted({host_of(x) for x in L if x in N})
        ch_capped = [h for h in ch_open if int(TLCAP) > 0 and h in TLC and is_digits(str(TLC[h])) and int(TLC[h]) >= int(TLCAP)]
        ch_conf = bool(ch_open) and len(ch_capped) == len(ch_open) and not TLKIND and not cap_full
        ch_eff, ch_passed = (head_effective(O['ranked'], O['byid'], OID, now, HDC['asking'], True) if ch_conf else (None, []))
        cap_go = ch_conf and ch_eff == OID and not ord_is_head() and not head_go
        d.info['caphead'] = {'mode': CHC['mode'], 'open': ch_open, 'capped': ch_capped, 'confined': ch_conf,
                             'eff_head': (ch_eff or '')[:120], 'n_passed': len(ch_passed), 'would_go_on': cap_go}
    cap_on = cap_go and CHC['mode'] == 'on' and HDC['mode'] == 'on'
    if ORD and not ord_is_head() and not (head_go and HDC['mode'] == 'on') and not floor_on and not cap_on:   # bash:279
        ord_wait(lk)
        nfast = next_fast(False)
        if hold_ok:
            d.out = 'HOLD-FASTPOLL' if (nfast and E('SLOTPICK_FASTPOLL_OK', '0') == '1') else 'HOLD'
        d.rc = 4
        return d
    if floor_on:
        d.say('FLOOR-TURN: %s (waiting %ss) takes the 1-in-%d start ahead of %s better-ranked waiter(s); head is %s'
              % (OID[:80], now - int(O['byid'][OID][2]), FLC['every'], d.info.get('waiters_ahead'), O['HEAD'][:80]), now)
    if cap_on and not floor_on:
        d.say('CAPHEAD: %s starts on %s, at its cap for full test-suite rows; the head %s cannot use it (%d full test-suite '
              'or not-asking waiter(s) passed over)' % (OID[:80], '+'.join(ch_open), O['HEAD'][:80], len(ch_passed)), now)
    if head_go and HDC['mode'] == 'on':
        d.say('HEAD: %s goes ahead of %d better-ranked waiter(s): %s' % (
            OID[:80], len(passed), '; '.join('%s (%s)' % (w[:40], why) for w, why in passed[:4])), now)
    if PLC is not None:
        live = [h for h in HOSTS if h in PLH and any(place_slot_host(x) == h for x in L if x in N)]
        if PLON and len(live) == 2:
            a, b = PLH[live[0]]['pl'], PLH[live[1]]['pl']
            busier = live[0] if a - b > PLC['margin'] else (live[1] if b - a > PLC['margin'] else None)
            if busier:
                other = live[1] if busier == live[0] else live[0]
                for x in L:
                    if place_slot_host(x) == busier:
                        N.pop(x, None)
                d.info['place']['prefer'] = other
                d.say('PLACE: %s projected %.2f is more than %s over %s (%.2f): its slots are not candidates'
                      % (busier, PLH[busier]['pl'], awk_fmt(PLC['margin']), other, PLH[other]['pl']), now)
        elif not PLON:               # observe: what the rule would have preferred, from every host it would admit
            adm = [h for h in HOSTS if h in PLH and PLH[h]['cand']]
            if len(adm) == 2:
                a, b = PLH[adm[0]]['pl'], PLH[adm[1]]['pl']
                d.info['place']['prefer'] = adm[1] if a - b > PLC['margin'] else (adm[0] if b - a > PLC['margin'] else None)
            elif len(adm) == 1:
                d.info['place']['prefer'] = adm[0]
    # bash:285-292 rr/PICK-LOAD-WEIGHT
    if lk.load_weight is not None:
        lwre = lwp = ''
        for f in (awk_fields(r) for r in awk_records(lk.load_weight)):
            if f and is_decimal(f[0]):
                lwp, lwre = f[0], (f[1] if len(f) > 1 else '')
                break
        if not lightpick or TLKIND or (lwre and ere_search(lwre, ' ' + hint + ' ')):
            if lwp and 'worker_a' in L5 and 'worker_b' in L5:
                lw1 = lw2 = False
                for x in L:
                    if x not in N:
                        continue
                    hx = host_of(x)
                    if hx == 'worker_a':
                        lw1 = True
                    elif hx == 'worker_b':
                        lw2 = True
                if lw1 and lw2:
                    a, b, p = float(L5['worker_a']), float(L5['worker_b']), float(lwp)
                    lwb = 'worker_a' if a - b > p else ('worker_b' if b - a > p else '')
                    if lwb:
                        for x in L:
                            if host_of(x) == lwb:
                                N.pop(x, None)
                        d.say('LOAD-WEIGHT: heavy pick: %s is more than %s over the other host (load5%s): its slots are '
                              'not candidates' % (lwb, lwp, LOADS), now)
    # bash:293-307
    HOT_MIN = E('SLOTPICK_HOT_MIN', '600')
    I3CAP = re.sub(r'[^0-9]', '', lk.i3cap or '') or E('SLOTPICK_I3_DBCAP', '12')          # bash:304
    if not is_digits(I3CAP):
        I3CAP = '12'
    for x in L:                                                                           # bash:305 (worker_c is gone: never busy)
        host_of(x)
    i3busy = 0
    i3c = test_int(I3CAP)
    I3PREF = DB and i3c is not None and i3busy < i3c
    t90 = str(now - 90)

    def score(x):                                                                         # bash:294-299
        r = 0
        for f in led_view():
            if f and awk_cmp(f[0], x) == 0 and awk_cmp(f[1] if len(f) > 1 else '', t90) > 0:
                r += 1
        cm = CM
        if host_of(x) == 'worker_b' or host_of(x) == 'worker_c':
            cm = CM2
        n = (arith(N[x]) + r) * arith(JM)
        wi = test_int(W.get(x, '0'))
        if not (wi is not None and wi >= 1000):
            n += arith(cm)
        q = arith(N[x]) + r
        if I3PREF:
            host_of(x)
        if DB and HOT.get(host_of(x)):
            n += arith(HOT_MIN)
        hx = host_of(x)
        if LO and hx in L5 and float(L5[hx]) > float(L5[LO]):
            n += 1
        return n, q

    SM = E('SLOTPICK_STALE_MIN', '45')                                                    # bash:310
    if not is_digits(SM):
        SM = '45'

    def stale(x):
        a = test_int(A.get(x, '-1'))
        return a is not None and a > int(SM)

    fresh = False
    for x in L:
        if x in N and not stale(x):
            fresh = True
            break

    def skipst(x):
        return fresh and stale(x)

    st = ''
    for x in L:
        if x in N and skipst(x):
            st += ' %s(%sm)' % (x, A[x])
    if st:
        d.say('skipping slots held over %s min:%s' % (SM, st), now)
    lightempty = False
    if lightpick:                                                                         # bash:316-317
        for x in L:
            if x not in N:
                continue
            if skipst(x):
                continue
            if x in HEAVY:
                continue
            if DB and HOT.get(host_of(x)):
                continue
            _, q = score(x)
            if q == 0:
                lightempty = True
                break
    best, bestn = '', 0
    for x in L:                                                                           # bash:318-324
        if x not in N:
            continue
        if skipst(x):
            continue
        if lightempty and x in HEAVY:
            continue
        n, _ = score(x)
        if not lightpick and x in HEAVY_OK:
            n += 1
        if not best or n < bestn:
            best, bestn = x, n
    if lightempty:
        d.say('light pick: a light slot is empty, so heavy slots (%s) were not candidates' % ' '.join(HEAVY), now)
    if not best:                                                                          # bash:326
        d.say('WARN: could not read any queue for: %s; printing NO slot (no fixed-letter fallback, XO 2 Dec)'
              % ' '.join(L), now)
        d.rc = 3
        d.info['reason'] = 'no slot: no queue could be read'
        return d
    if CBKON:                                                                             # bash:327
        d.effects.append(('ledger', '# %d CHARGE %s %s' % (now, best, MYCHG)))
    d.effects.append(('ledger', '%s %d' % (best, now)))                                   # bash:328
    if ORD and floor_on:             # after the start line, so that this start is not counted towards the next floor start
        d.effects.append(('ledger', '# %d FLOOR %s' % (now, OID[:120])))
    if ORD:
        ord_drop()
    # bash:380-385 (lane 6, 7 Dec): the ledger is cut by AGE, not by line count: every line whose second field is an epoch
    # newer than now - SLOTPICK_LEDGER_KEEP_S (1800; a value that is not digits or is under the pacing window keeps 1800)
    # stays, a line with no epoch stays, and a 20000-line backstop bounds the file.
    LKEEP = E('SLOTPICK_LEDGER_KEEP_S', '1800')
    lk_ok = is_digits(LKEEP)
    if lk_ok:
        li = test_int(LKEEP)
        lk_ok = li is not None and li >= PWIN
    if not lk_ok:
        LKEEP = '1800'
    # A keep written with a leading zero and an 8 or 9 in it (0900) passes the picker's test above and then stops its
    # arithmetic ("value too great for base"): the awk is not run, an empty ledger.tmp is left and the ledger is NOT cut.
    # Mirrored as it is (cutoff None), and reported to lane 6; nobody sets this variable today.
    lbad = len(LKEEP) > 1 and LKEEP[0] == '0' and not re.match(r'[0-7]+\Z', LKEEP)
    d.effects.append(('trim', None if lbad else now - arith(LKEEP)))
    summary = ' '.join('%s=%s/%s' % (x, N.get(x, '?'), W.get(x, '?')) for x in L)
    for h in HOSTS:                                                                       # bash:332
        if h in HOT and DB:
            d.say('HOT host %s (%s): DB rows +%s min there' % (h, HOT[h], HOT_MIN), now)
    d.say('%s (score %d min) [load5%s hold %s] of queue/deps %s%s'
          % (best, bestn, LOADS, LH, summary,
             (' [worker_c DB preference: %d/%s busy]' % (i3busy, I3CAP)) if I3PREF else ''), now)
    d.out, d.rc = best, 0
    d.info['slot'] = best
    d.info['host'] = 'worker_a' if best in I1 else ('worker_b' if best in I2 else None)
    return d


PLACE_GRACE = 30      # seconds a pick is charged whatever its slot shows (the row is still on its way to the slot)


TL_HINT = re.compile(r'check-tests-lane|[ \t\n\r\f\v]l[0-9]tl[0-9]{4,6}[a-z]?[ \t\n\r\f\v]')   # the picker's own test (bash:178)


def head_params(text):
    """rr/SCHED-V3-HEAD -> its settings, or None when the file is absent. Lines "<name> <value>", # comments:
    mode observe|on (default observe: answer as the bash picker does, record what the rule would do), asking (seconds
    since the picker last saw a waiter after which it is not asking; default 105, measured 6 Dec: the longest gap
    between two polls of a live waiter was 96 s; it must stay under the picker's 120 s prune). Out-of-range or
    unreadable values keep the default."""
    if text is None:
        return None
    p = {'mode': 'observe', 'asking': 105}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) < 2:
            continue
        if f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
        elif f[0] == 'asking' and is_digits(f[1]) and 60 <= int(f[1]) <= 119:
            p['asking'] = int(f[1])
    return p


def caphead_params(text):
    """rr/SCHED-V3-CAPHEAD -> its settings, or None when the file is absent (then every answer is as without the rule).
    Lines "<name> <value>", # comments: mode observe|on (default observe: answer as without the rule, record what it
    would do). The rule has no numbers of its own: it reads rr/TL-CAP and the asking-head rule's `asking`."""
    if text is None:
        return None
    p = {'mode': 'observe'}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
    return p


def tlname_params(text):
    """rr/SCHED-V3-TLNAME -> its settings, or None when the file is absent (then only a hint that names the script asks
    the cap, as in the bash picker). One line: mode observe|on (default observe: answer as without the rule, record
    whether the caller is such a named row and which of its hosts are at the cap)."""
    if text is None:
        return None
    p = {'mode': 'observe'}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
    return p


def hintnum_params(text):
    """rr/SCHED-V3-HINTNUM -> {'mode': 'observe'|'on'}, or None when the file is absent (then a hint with no "#N" and no
    bare number word gives no change number, as the bash picker before lane 6's change of 9 Dec). Turned on the same
    minute lane 6 installs that change in rr/slotpick.sh, so both pickers class rows alike."""
    if text is None:
        return None
    p = {'mode': 'observe'}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
    return p


def load1_params(text):
    """rr/SCHED-V3-LOAD1 -> its settings, or None when the file is absent (then every answer is as without the rule).
    Lines "<name> <value>", # comments: mode observe|on (default observe: answer as without the rule, record what the
    rule would do on each host); window (seconds: the charges of a host's starts this recent are added to its 1-minute
    load; 30 to 300; default the picker's charge window, 300); revert-over (5-minute load at which the engine sets this
    file aside while the mode is on; 80 to 96, default 92). Out-of-range or unreadable values keep the default."""
    if text is None:
        return None
    p = {'mode': 'observe', 'window': None, 'revert': 92.0}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) < 2:
            continue
        if f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
        elif f[0] == 'window' and is_digits(f[1]) and 30 <= int(f[1]) <= 300:
            p['window'] = int(f[1])
        elif f[0] == 'revert-over' and is_decimal(f[1]) and 80.0 <= float(f[1]) <= 96.0:
            p['revert'] = float(f[1])
    return p


def next_params(text):
    """rr/SCHED-V3-NEXT -> its settings, or None when the file is absent (then every answer is as without the rule).
    Lines "<name> <value>", # comments: mode observe|on (default observe: answer as without the rule, record who would
    be told); rows N (how many asking waiters from the head down are told to re-poll soon; 1 to 8, default 4: with
    starts 20 to 30 s apart and ordinary polls 34 or 64 s apart the head changes up to three times inside one poll).
    Out-of-range or unreadable values keep the default."""
    if text is None:
        return None
    p = {'mode': 'observe', 'rows': 4}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) < 2:
            continue
        if f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
        elif f[0] == 'rows' and is_digits(f[1]) and 1 <= int(f[1]) <= 8:
            p['rows'] = int(f[1])
    return p


def next_rows(ranked, byid, now, asking, n):
    """The first `n` ASKING waiters in the picker's own order -> their ids. A waiter is asking when the picker last saw it
    no more than `asking` seconds ago (the asking-head rule's own test). A line that cannot be read -> [] (nobody is told:
    missing data never changes an answer). Pure."""
    out = []
    for wid in ranked:
        f = byid.get(wid)
        if not f or len(f) < 4 or not is_digits(f[3]):
            return []
        if now - int(f[3]) <= asking:
            out.append(wid)
            if len(out) >= n:
                break
    return out


def head_effective(ranked, byid, me, now, asking, cap_full):
    """Who may start, under the asking-head rule -> (id of the effective head, [(id passed over, why)]).
    `ranked` is the waiter ids best first (the picker's own order), `byid` each waiter's line fields (id, class, enqueue
    time, last seen, pid, last wait log, hint), `me` this caller. Walking from the best: a waiter is passed over when it
    was last seen more than `asking` seconds ago, or when `cap_full` (every host read and at the cap for full test-suite
    rows) and its own hint marks it as such a row. The first waiter that is neither is the effective head; nobody past
    it is looked at. A waiter whose line cannot be read is never passed over. Pure."""
    passed = []
    for wid in ranked:
        if wid == me:
            return wid, passed
        f = byid.get(wid)
        if not f or len(f) < 7 or not is_digits(f[3]):
            return wid, passed                       # could not look: it stays the head
        unseen = now - int(f[3])
        if unseen > asking:
            passed.append((wid, 'not asking: last seen %ds ago' % unseen))
            continue
        if cap_full and TL_HINT.search(' ' + f[6] + ' '):
            passed.append((wid, 'a full test-suite row and every host is at the cap'))
            continue
        return wid, passed
    return (ranked[0] if ranked else None), passed   # this caller is not in the list: nothing changes


def floor_params(text):
    """rr/SCHED-V3-FLOOR -> its settings, or None when the file is absent (then every answer is today's). Lines
    "<name> <value>", # comments: mode observe|on (default observe: answer as today, record what the rule would do);
    every N (of every N starts one is a floor start; 2 to 20, default 3); over S (a row counts once it has waited more
    than S seconds; 1800 to 14400, default 7200). Out-of-range or unreadable values keep the default. The defaults are
    the replay's (docs/FLOOR-RULE.md, 8 Dec 2026): one start in three, rows waiting over two hours."""
    if text is None:
        return None
    p = {'mode': 'observe', 'every': 3, 'over': 7200}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) < 2:
            continue
        if f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
        elif f[0] == 'every' and is_digits(f[1]) and 2 <= int(f[1]) <= 20:
            p['every'] = int(f[1])
        elif f[0] == 'over' and is_digits(f[1]) and 1800 <= int(f[1]) <= 14400:
            p['over'] = int(f[1])
    return p


def floor_due(led, every):
    """Is a floor start due? `led` is the ledger's records in file order (lists of fields). A start is a line whose
    first field is a slot and whose second is an epoch; a floor start also leaves the comment line "# <epoch> FLOOR
    <id>" AFTER its start line. Due when at least every-1 starts have been recorded since the last FLOOR line (or since
    the oldest line the ledger still holds, when it holds none). -> (due, starts counted). Pure."""
    n = 0
    for f in led:
        if not f:
            continue
        if f[0] == '#':
            if len(f) > 2 and f[2] == 'FLOOR':
                n = 0
        elif not f[0].startswith('#') and len(f) > 1 and is_digits(f[1]):
            n += 1
    return n >= every - 1, n


def floor_row(ranked, byid, now, over, asking, cap_full):
    """Which waiting row a floor start goes to -> (id or None, [(id passed over, why)]). The oldest waiter (by its
    enqueue time) of class 2 or lower priority that has waited more than `over` seconds, is asking (seen within
    `asking` seconds) and is not a full test-suite row while `cap_full`. NOBODY (None) when any class 0 or class 1 row
    is waiting: a release row is never passed over by a floor start. NOBODY when any waiter's line cannot be read:
    missing data never lets a row jump. Pure."""
    cand = []
    for wid in ranked:
        f = byid.get(wid)
        if not f or len(f) < 7 or not is_digits(f[1]) or not is_digits(f[2]) or not is_digits(f[3]):
            return None, [(wid, 'its line could not be read: no floor start')]
        if int(f[1]) < 2:
            return None, [(wid, 'a release row (class %s) is waiting: no floor start' % f[1])]
        if now - int(f[2]) > over:
            cand.append((int(f[2]), wid))
    passed = []
    for enq, wid in sorted(cand):
        f = byid[wid]
        quiet = now - int(f[3])
        if quiet > asking:
            passed.append((wid, 'not asking: last seen %ds ago' % quiet))
            continue
        if TL_HINT.search(' ' + f[6] + ' ') and cap_full:
            passed.append((wid, 'a full test-suite row and every host is at the cap'))
            continue
        return wid, passed
    return None, passed


def place_params(text):
    """rr/SCHED-V3-PLACE -> its settings, or None when the file is absent. Lines "<name> <value>", # comments:
    mode observe|on (default observe: decide as the bash picker does, record what the rule would do), target (projected
    load a host may reach with this pick, default 80), mingap (seconds since the host's last start, default 15), margin
    (points of projected load inside which the slot score decides, default 5), revert-over (5-minute load at which the
    engine sets this file aside, default 92). Out-of-range or unreadable values keep the default."""
    if text is None:
        return None
    p = {'mode': 'observe', 'target': 80.0, 'mingap': 15, 'margin': 5.0, 'revert': 92.0}
    lim = {'target': (40.0, 90.0), 'margin': (0.0, 30.0), 'revert': (80.0, 96.0)}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) < 2:
            continue
        k = 'revert' if f[0] == 'revert-over' else f[0]
        if k == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
        elif k in lim and is_decimal(f[1]) and lim[k][0] <= float(f[1]) <= lim[k][1]:
            p[k] = float(f[1])
        elif k == 'mingap' and is_digits(f[1]) and 5 <= int(f[1]) <= 120:
            p['mingap'] = int(f[1])
    return p


def place_host(plc, load1, load5, charged, start_ages, my_charge):
    """One host under the placement rule -> (projected load, candidate?, why not). Projected load = the larger of the
    1-minute and 5-minute loads + the charges of the rows started there in the charge window. The host can take this
    pick when no row started there in the last mingap seconds and projected load + this pick's charge is at or under
    the target. The fourth value: the spacing ALONE keeps it out (it has the room, and will be free within mingap)."""
    pl = max(load5 if load1 is None else load1, load5) + charged
    recent = len([a for a in start_ages if a < plc['mingap']])
    why = ''
    if recent:
        why = '%d start(s) in the last %ds' % (recent, plc['mingap'])
    if pl + my_charge > plc['target']:
        why = (why + '; ' if why else '') + ('projected %.2f (load1 %s, load5 %s, + %s charged) + this pick %s over target %s'
                                             % (pl, '?' if load1 is None else awk_fmt(load1), awk_fmt(load5), awk_fmt(charged),
                                                awk_fmt(my_charge), awk_fmt(plc['target'])))
    return pl, not why, why, bool(recent) and pl + my_charge <= plc['target']


def place_slot_host(x):
    """The build host a slot letter belongs to, or None. For the placement rule only: the bash picker's host_of() prints
    its worker_c refusal every time it is asked about such a slot, and the engine reproduces each of those lines; the
    rule must not add any (found by the observe-mode differential, 6 Dec: 19 of 250 scenarios differed by that line)."""
    return 'worker_a' if x in I1 else ('worker_b' if x in I2 else None)


def place_would(plc, ph):
    """What the rule answers for one call, from its per-host facts (host -> {'pl', 'cand', 'spacing_only'}, the hosts
    with a slot on offer): 'HOLD', a host name, or 'either' (both can take it and are within the margin, so the slot
    score decides). The same three steps the engine takes in mode on: a host that is only inside its spacing is waited
    for by a host more than the margin busier; then every host that can take the pick; then the lower projected load."""
    waits = set()
    for g in ph:
        if ph[g].get('spacing_only'):
            for o in ph:
                if o != g and ph[o].get('cand') and ph[o]['pl'] - ph[g]['pl'] > plc['margin']:
                    waits.add(o)
    live = [h for h in HOSTS if h in ph and ph[h].get('cand') and h not in waits]
    if not live:
        return 'HOLD'
    if len(live) == 1:
        return live[0]
    a, b = ph[live[0]]['pl'], ph[live[1]]['pl']
    return live[1] if a - b > plc['margin'] else (live[0] if b - a > plc['margin'] else 'either')


def _sort_n(s):
    """the number `sort -n` reads at the start of a key."""
    m = re.match(r'[ \t]*(-?[0-9]*\.?[0-9]*)', s)
    t = m.group(1) if m else ''
    if t in ('', '-', '.', '-.'):
        return 0
    try:
        return int(t)
    except ValueError:
        return float(t)


def _class4(text, opr, real_now):
    """bash:96-100: the PR is in the ready cache, not a draft, updated within 36 h; any error is "no"."""
    try:
        import calendar
        import json
        for x in json.loads(text):
            if (str(x.get('number')) == opr and not x.get('isDraft')
                    and real_now - calendar.timegm(time.strptime(x['updatedAt'], '%Y-%m-%dT%H:%M:%SZ')) <= 36 * 3600):
                return True
        return False
    except Exception:
        return False


def decide(inp, hosts, locked):
    """The whole decision from complete state (for tests and the shadow): inp Inputs, hosts HostState, locked Locked."""
    gen = decide_steps(inp)
    try:
        req = next(gen)
        while True:
            req = gen.send(hosts if req[0] == 'hosts' else locked)
    except StopIteration as stop:
        return stop.value


# ---------------------------------------------------------------------------------------------------------------
# reading the inputs (the only code that touches the machine before the decision is complete)
# ---------------------------------------------------------------------------------------------------------------
RCMD = ("for x in %s; do f=~/locks/BUILD-VM-IN-USE-${x^^}.lock; c=0; [ -e $f ] && c=$(grep -cE '^(HOLDER|WAITING)' $f); "
        "a=-1; h=$(grep -m1 '^HOLDER' $f 2>/dev/null | grep -o 'since_utc\":\"[^\"]*' | cut -d'\"' -f3); "
        "[ -n \"$h\" ] && a=$(( ($(date +%%s) - $(date -d \"$h\" +%%s 2>/dev/null || date +%%s)) / 60 )); "
        "echo $x $c $(ls ~/review_lane-$x/remote-target-l6/debug/deps 2>/dev/null | wc -l) $a; done; "
        "if [ -r ~/.slotpick-hostload ]; then cat ~/.slotpick-hostload; else echo HOSTLOAD $(cut -d' ' -f1 /proc/loadavg) "
        "$(nproc) $(vmstat 1 2 | tail -n 1 | awk '{print $16}') $(cut -d' ' -f2 /proc/loadavg); fi; n=0; "
        "for f in $(find ~/review_lane/detached -maxdepth 1 -name '*.sh' -mmin -${TLWIN:-300} 2>/dev/null); do "
        "grep -q check-tests-lane $f || continue; grep -q DETACHED-END ${f%%.sh}.log 2>/dev/null || n=$((n+1)); done; "
        "echo TLCOUNT $n; echo SLOTPICK-READ-OK")                                         # bash:134

# The LEAN read (rr/SCHED-V3-READ "mode lean", and only for a call whose two cold penalties are both 0; 7 Dec 2026,
# docs/HOST-READ.md). Measured that day: listing every slot's build folder was about 70% of a 9 to 12 s decision (3.5
# million directory entries across the two hosts), and its count feeds one thing, the cold-slot penalty, which is 0.
# Three differences from RCMD and no other: (1) the count column is 0, no listing; (2) the cached load file is used only
# when it is 15 s old or less (RCMD takes it at any age); (3) one more line, PSI, the kernel's pressure figures.
_LS = "$(ls ~/review_lane-$x/remote-target-l6/debug/deps 2>/dev/null | wc -l)"
_CACHE = "if [ -r ~/.slotpick-hostload ]; then"
_END = "echo TLCOUNT $n; echo SLOTPICK-READ-OK"
assert RCMD.count(_LS) == 1 and RCMD.count(_CACHE) == 1 and RCMD.count(_END) == 1
RCMD_LEAN = (RCMD.replace(_LS, "0")
             .replace(_CACHE, "if [ -r ~/.slotpick-hostload ] && [ $(( $(date +%%s) - $(stat -c %%Y ~/.slotpick-hostload "
                              "2>/dev/null || echo 0) )) -le 15 ]; then")
             .replace(_END, "echo TLCOUNT $n; echo PSI $(sed -n 's/^some avg10=\\([0-9.]*\\) avg60=\\([0-9.]*\\).*/\\1 \\2/p' "
                            "/proc/pressure/cpu 2>/dev/null) $(sed -n 's/^some avg10=\\([0-9.]*\\).*/\\1/p' /proc/pressure/io "
                            "2>/dev/null); echo SLOTPICK-READ-OK"))


def cold_penalties(env):
    """bash:63-65. The two cold-slot penalties of THIS call, as the decision uses them: SLOTPICK_COLD_MIN (worker_a;
    default 0, a non-number reads as 30) and SLOTPICK_COLD_MIN_WORKER_B (default 0, a non-number reads as 0). One
    function, so the read and the decision cannot disagree about whether the listing can matter."""
    cm = env.get('SLOTPICK_COLD_MIN') or '0'
    if not is_digits(cm):
        cm = '30'
    cm2 = env.get('SLOTPICK_COLD_MIN_WORKER_B') or '0'
    if not is_digits(cm2):
        cm2 = '0'
    return cm, cm2


def read_params(text):
    """rr/SCHED-V3-READ -> 'lean' or None. Only a first non-comment line reading exactly "mode lean" turns it on; an
    absent, empty or unreadable file, or any other word, means today's full read."""
    for rec in (text or '').split('\n'):
        f = rec.split('#', 1)[0].split()
        if not f:
            continue
        return 'lean' if f == ['mode', 'lean'] else None
    return None


def read_is_lean(base, env):
    """The lean read applies to this call: the settings file says so AND both of the call's cold penalties are 0."""
    if read_params(_text(os.path.join(base, 'SCHED-V3-READ'))) != 'lean':
        return False
    cm, cm2 = cold_penalties(env)
    return int(cm) == 0 and int(cm2) == 0


def _text(path):
    try:
        with open(path, 'rb') as f:
            return f.read().decode('utf-8', 'surrogateescape')
    except OSError:
        return None


def _readable_text(path):
    """`[ -r path ]` and then its text."""
    return _text(path) if os.access(path, os.R_OK) else None


def clock():
    v = os.environ.get('SCHED_V3_TEST_NOW', '')
    return int(v) if is_digits(v) else int(time.time())


def _parent_of(pid):
    """`ps -o ppid= -p pid`"""
    try:
        with open('/proc/%d/stat' % pid, 'rb') as f:
            s = f.read().decode('ascii', 'replace')
        return s[s.rindex(')') + 2:].split()[1]
    except (OSError, ValueError, IndexError):
        return ''


_child = None


def read_host(bh, host, mine, lean=False):
    """bash:135-137: the host's slot state through the helper, one retry; None when neither try ends with the OK line."""
    global _child
    import subprocess
    rcmd = (RCMD_LEAN if lean else RCMD) % ' '.join(mine)
    for _ in range(2):
        try:
            _child = subprocess.Popen(['timeout', '40', 'bash', bh, host, 'run', rcmd], stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            raw = _child.communicate()[0]
            _child = None
        except OSError:
            raw = b''
        out = cmdsub(raw.decode('utf-8', 'surrogateescape'))
        if 'SLOTPICK-READ-OK' in out.split('\n'):
            return out
    return None


def gather(base, env, argv):
    inp = Inputs(args=argv, env=env)
    p = os.path.join(base, 'SLOTPICK-PAUSE')
    if os.path.exists(p):
        try:
            with open(p, 'rb') as f:
                inp.pause = cmdsub(f.read(120).decode('utf-8', 'surrogateescape'))
        except OSError:
            inp.pause = ''
    av = os.path.join(base, 'SLOTPICK-AVOID')
    inp.avoid = cmdsub(_text(av) or '')
    parts = [_text(av + '-DB') or '']
    try:
        for name in sorted(os.listdir(av + '-DB.d')):
            if not name.startswith('.'):
                parts.append(_text(os.path.join(av + '-DB.d', name)) or '')
    except OSError:
        pass
    inp.avoid_db = cmdsub(''.join(parts))
    inp.exclusive = _text(os.path.join(base, 'SLOT-EXCLUSIVE'))
    ordf = env.get('SLOTPICK_ORDERED_FLAG') or os.path.join(base, 'PICKER-ORDERED')
    inp.ordered = os.path.exists(ordf)
    ppid = env.get('SCHED_V3_PPID', '')
    inp.ppid = int(ppid) if is_digits(ppid) else os.getppid()
    inp.now0 = clock()
    inp.real_now = time.time()
    if inp.ordered:
        ocd = env.get('SLOTPICK_CLASS_DIR') or base
        for name in ('class-release.txt', 'class-members.txt', 'class-onething.txt'):
            inp.class_files[name] = _text(os.path.join(ocd, name))
        inp.hintnum = _readable_text(os.path.join(base, 'SCHED-V3-HINTNUM'))
        oc4 = env.get('SLOTPICK_CLASS4_JSON') or os.path.join(base, 'class-ready-prs.json')
        if os.access(oc4, os.R_OK):
            try:
                mtime = int(os.stat(oc4).st_mtime)
            except OSError:
                mtime = 0
            text = _text(oc4)
            if text is not None:
                inp.c4 = (mtime, text)
        if not env.get('SLOTPICK_WAITER_PID'):
            inp.gppid = _parent_of(inp.ppid)
    return inp


def read_hosts(base, env, req):
    bh = env.get('SLOTPICK_BH') or LIVE_BH
    hs = HostState()
    hs.lean = read_is_lean(base, env)
    for host, mine in req:
        out = read_host(bh, host, mine, hs.lean)
        hs.outs[host] = (out, clock())
    hs.load_hold = _text(os.path.join(base, 'LOAD-HOLD'))
    hs.tl_cap = _text(os.path.join(base, 'TL-CAP'))
    hs.tl_name = _readable_text(os.path.join(base, 'SCHED-V3-TLNAME'))
    return hs


def shadow_hosts(base, env, req):
    """L6 review M2 (6 Dec): the shadow makes NO host read of its own (no ssh, no child). It decides on the very
    readings the bash picker used for this call, handed over as SCHED_V3_HOSTREAD_<host> (the helper's output after
    the picker's own retry; empty = the picker could not read that host). So a difference between the two answers is
    never a difference in what they saw of the hosts."""
    hs = HostState()
    for host, _mine in req:
        raw = env.get('SCHED_V3_HOSTREAD_' + host)
        out = cmdsub(raw) if raw else None
        if out is not None and 'SLOTPICK-READ-OK' not in out.split('\n'):
            out = None
        hs.outs[host] = (out, clock())
    hs.load_hold = _text(os.path.join(base, 'LOAD-HOLD'))
    hs.tl_cap = _text(os.path.join(base, 'TL-CAP'))
    hs.tl_name = _readable_text(os.path.join(base, 'SCHED-V3-TLNAME'))
    return hs


def read_locked(base, env, led, lock_ok):
    lk = Locked(lock_ok=lock_ok)
    lk.ledger = _text(led)
    lk.waiters = _readable_text(env.get('SLOTPICK_WAITERS') or os.path.join(base, 'slotpick-waiters.tsv'))
    lk.alive = lambda pd: os.path.isdir('/proc/' + pd)
    lk.pick_gap = _readable_text(os.path.join(base, 'PICK-GAP'))
    lk.charge_by_kind = _readable_text(os.path.join(base, 'PICK-CHARGE-BY-KIND'))
    lk.prio = _text(env.get('SLOTPICK_PRIO_FILE') or os.path.join(base, 'PRIO-PRS.txt'))
    lk.load_weight = _readable_text(os.path.join(base, 'PICK-LOAD-WEIGHT'))
    lk.i3cap = _text(os.path.join(base, 'SLOTPICK-I3-DBCAP'))
    lk.place = _readable_text(os.path.join(base, 'SCHED-V3-PLACE'))
    lk.head = _readable_text(os.path.join(base, 'SCHED-V3-HEAD'))
    lk.floor = _readable_text(os.path.join(base, 'SCHED-V3-FLOOR'))
    lk.caphead = _readable_text(os.path.join(base, 'SCHED-V3-CAPHEAD'))
    lk.nxt = _readable_text(os.path.join(base, 'SCHED-V3-NEXT'))
    lk.load1 = _readable_text(os.path.join(base, 'SCHED-V3-LOAD1'))
    lk.now = clock()
    return lk


class _LockTimeout(Exception):
    pass


class _Deadline(Exception):
    pass


_deadlines = {}


def _arm():
    import signal
    if _deadlines:
        signal.setitimer(signal.ITIMER_REAL, max(min(_deadlines.values()) - time.monotonic(), 0.001))
    else:
        signal.setitimer(signal.ITIMER_REAL, 0)


def _on_alarm(signum, frame):
    now = time.monotonic()
    for name in sorted(_deadlines, key=_deadlines.get):
        if now >= _deadlines[name] - 0.0005:
            del _deadlines[name]
            _arm()
            if name == 'lock':
                raise _LockTimeout()
            raise _Deadline('the engine passed its own deadline')
    _arm()


def take_lock(led, wait):
    """bash:187 `exec 9>>"$LED.lock"; flock -w wait 9`. Returns (fd or None, got it)."""
    import fcntl
    try:
        fd = os.open(led + '.lock', os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
    except OSError:
        return None, False
    if not re.match(r'[0-9]+(\.[0-9]*)?\Z', wait):
        return fd, False
    w = float(wait)
    try:
        if w <= 0:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd, True
        _deadlines['lock'] = time.monotonic() + w
        _arm()
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
        finally:
            _deadlines.pop('lock', None)
            _arm()
        return fd, True
    except (_LockTimeout, OSError):
        return fd, False


# ---------------------------------------------------------------------------------------------------------------
# effects: every write of the call happens here, after the decision is complete
# ---------------------------------------------------------------------------------------------------------------
_EPOCH2 = re.compile(rb'[0-9]+\Z')


def ledger_keep(data, cutoff):
    """bash:385 `awk -v t=<cutoff> '$2 !~ /^[0-9]+$/ || $2 > t' ledger | tail -n 20000` -> the lines kept, each ending in a
    newline (awk prints every record with one, so a last line that had none gains it). Records are split on newlines, fields
    on runs of blanks, as awk does; a line with fewer than two fields has no epoch and is kept."""
    if not data:
        return []
    recs = data.split(b'\n')
    if recs and recs[-1] == b'':
        recs.pop()
    out = []
    for rec in recs:
        f = [x for x in re.split(rb'[ \t]+', rec) if x]      # awk's default field split: runs of spaces and tabs
        f2 = f[1] if len(f) > 1 else b''
        if not _EPOCH2.match(f2) or int(f2) > cutoff:
            out.append(rec + b'\n')
    return out[-20000:]


def apply_effects(d, base, env, led):
    """Returns the stderr lines. Order: control-file reverts, the ledger (ONE append, or ONE replace when the pick
    trims it), then the waiter file (ONE replace). A failed write is reported on stderr and the pick still answers,
    as in the bash picker."""
    err, batch, after_trim, trim, waiters, cutoff = [], [], [], False, None, 0
    for e in d.effects:
        k = e[0]
        if k == 'err':
            err.append(e[1])
        elif k == 'say':
            err.append('slotpick: ' + e[1])
            (after_trim if trim else batch).append('# %d %s' % (e[2], e[1]))
        elif k == 'ledger':
            (after_trim if trim else batch).append(e[1])
        elif k == 'revert':
            path = os.path.join(base, e[1])
            try:
                os.rename(path, path + '.reverted-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(clock())))
            except OSError:
                continue
            err.append('slotpick: ' + e[2])
            batch.append('# %d %s' % (e[3], e[2]))
        elif k == 'waiters':
            waiters = e[1]
        elif k == 'trim':
            trim = True
            cutoff = e[1]

    def enc(lines):
        return ''.join(ln + '\n' for ln in lines).encode('utf-8', 'surrogateescape')

    try:
        if trim:                                                                          # bash:330
            try:
                with open(led, 'rb') as f:
                    cur = f.read()
            except OSError:
                cur = b''
            if cutoff is None:                    # the picker's cut did not run (see the 'trim' effect): nothing is dropped
                open(led + '.tmp', 'wb').close()
                with open(led, 'ab') as f:
                    f.write(enc(batch) + enc(after_trim))
            else:
                kept = ledger_keep(cur + enc(batch), cutoff)
                with open(led + '.tmp', 'wb') as f:
                    f.write(b''.join(kept) + enc(after_trim))
                os.replace(led + '.tmp', led)
        elif batch:
            fd = os.open(led, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
            try:
                os.write(fd, enc(batch))
            finally:
                os.close(fd)
    except OSError as ex:
        err.append('slotpick: cannot write the ledger %s: %s' % (led, ex.strerror))
    if waiters is not None:
        owf = env.get('SLOTPICK_WAITERS') or os.path.join(base, 'slotpick-waiters.tsv')
        tmp = '%s.tmp.%d' % (owf, os.getpid())
        try:
            with open(tmp, 'wb') as f:
                f.write(enc(waiters))
            os.replace(tmp, owf)
        except OSError as ex:
            err.append('slotpick: cannot write the waiter file %s: %s' % (owf, ex.strerror))
    return err


def _log_path(env, name, default_file, led):
    v = env.get(name)
    if v is not None:
        return None if v in ('', 'off') else v
    if led != LIVE_LEDGER:
        return None
    return os.path.join(os.path.expanduser('~'), 'train-v3', default_file)


def _append_json(path, obj):
    try:
        import json
        line = (json.dumps(obj, sort_keys=False, ensure_ascii=True) + '\n').encode('ascii')
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except Exception:
        pass


def _proc_start(pid):
    """The kernel's start time of a process (field 22 of /proc/<pid>/stat), or None when it does not exist."""
    try:
        with open('/proc/%d/stat' % pid, 'rb') as f:
            return f.read().rsplit(b')', 1)[1].split()[19]
    except (OSError, IndexError, ValueError):
        return None


class CallerGone(Exception):
    """The hand-over bash that asked for this decision is no longer there: nothing may be written for it."""


def caller_mark(env):
    """Hand-over mode: (pid, start time) of the bash that runs the hand-over lines (SCHED_V3_BASH_PID = its $$), read
    once at the start. Without the variable (the shim, the suites): None, and no check is made."""
    pid = env.get('SCHED_V3_BASH_PID', '')
    if env.get('SCHED_V3_HANDOVER') != '1' or not is_digits(pid):
        return None
    st = _proc_start(int(pid))
    if st is None:
        raise CallerGone('the hand-over bash (pid %s) was gone before the engine started' % pid)
    return (int(pid), st)


def caller_alive(mark):
    """L6 review H1 (6 Dec): a caller that gives up (slot-mover's subprocess timeout SIGKILLs its bash; a launcher's
    `timeout` TERMs its group) leaves this engine running in `timeout`'s own process group. The bash picker in that
    case writes nothing, because it is dead. So just before the writes: the same bash (same pid AND start time) must
    still exist, and the pipe it reads the answer from must still have its reader."""
    if mark is None:
        return True
    if _proc_start(mark[0]) != mark[1]:
        return False
    try:
        import select
        po = select.poll()
        po.register(1, select.POLLOUT)
        for _fd, ev in po.poll(0):
            if ev & (select.POLLERR | select.POLLHUP | select.POLLNVAL):
                return False
    except Exception:
        pass
    return True


def run(argv, env):
    t0 = time.monotonic()
    mark = caller_mark(env)
    fault = env.get('SCHED_V3_FAULT', '')
    if fault == 'hang':
        time.sleep(86400)
    if fault:
        raise RuntimeError('SCHED_V3_FAULT=%s (test switch)' % fault)
    base = env.get('SCHED_V3_DIR')
    if not base:
        raise RuntimeError('SCHED_V3_DIR is not set: run pick.py through slotpick.sh, never directly')
    led = env.get('SLOTPICK_LEDGER') or LIVE_LEDGER
    inp = gather(base, env, argv)
    inp.handover = env.get('SCHED_V3_HANDOVER') == '1'
    gen = decide_steps(inp)
    lock_fd = None
    d = None
    try:
        req = next(gen)
        while True:
            if req[0] == 'hosts':
                reply = read_hosts(base, env, req[1])
            else:
                if lock_fd is None:
                    lock_fd, ok = take_lock(led, env.get('SLOTPICK_LOCK_WAIT') or '90')
                else:
                    ok = True
                reply = read_locked(base, env, led, ok)
            req = gen.send(reply)
    except StopIteration as stop:
        d = stop.value
    if d.fault:
        raise RuntimeError(d.fault)
    _deadlines.pop('engine', None)              # the decision is complete: nothing interrupts the writes below
    _arm()
    if env.get('SCHED_V3_FAULT_AT') == 'before-effects':      # tests only: hold here so a test can remove the caller
        time.sleep(float(env.get('SCHED_V3_FAULT_SLEEP', '5')))
    if not caller_alive(mark):
        raise CallerGone('the hand-over bash (pid %d) went away during the decision: nothing written' % mark[0])
    err = apply_effects(d, base, env, led)
    path = _log_path(env, 'SCHED_V3_DECISION_LOG', 'sched-decisions.jsonl', led)
    if path:
        i = d.info
        _append_json(path, {'t': int(time.time()), 'hint': env.get('SLOTPICK_TAGHINT', ''), 'kind': env.get('SLOTPICK_KIND', ''),
                            'class': i['class'], 'out': d.out or '', 'rc': d.rc, 'host': i['host'], 'slot': i['slot'],
                            'reason': i['reason'], 'loads': i['loads'], 'charged': i['charged'],
                            'waiters_ahead': i['waiters_ahead'], 'waiters_behind': i.get('waiters_behind'), 'place': i.get('place'), 'head': i.get('head'), 'floor': i.get('floor'), 'caphead': i.get('caphead'), 'load1': i.get('load1'), 'tlname': i.get('tlname'), 'next': i.get('next'),
                            'pace': i.get('pace'),
                            'ms': int((time.monotonic() - t0) * 1000),
                            # the lean read only (absent otherwise, so a full read's line is unchanged): logged, never acted on
                            **({'read': i['read'], 'psi': i.get('psi')} if i.get('read') else {})})
    return d, err


def _sweep_snapshots(owf):
    """remove waiter-list copies (<waiter file>.v3pre.<pid>, .v3post.<pid>) left by a shadowed call whose engine never read
    them (the picker was killed, or the shadow was): anything older than 10 minutes. Bounded: a handful of small files."""
    try:
        d, b = os.path.dirname(owf) or '.', os.path.basename(owf)
        cut = time.time() - 600
        for n in os.listdir(d):
            if n.startswith(b + '.v3pre.') or n.startswith(b + '.v3post.'):
                p = os.path.join(d, n)
                try:
                    if os.stat(p).st_mtime < cut:
                        os.unlink(p)
                except OSError:
                    pass
    except OSError:
        pass


def run_shadow(argv, env):
    """SCHED_V3_DRY=1: what would the engine have answered to the call the bash picker has just answered? Reads
    only; the one write is the line in the shadow log. The state is put back to what the bash picker decided on:
    the ledger is cut after the bash picker's last line and its own pick line is taken out; an ordered head that
    the bash picker dropped is put back with the enqueue time it had; the clock is the bash picker's."""
    t0 = time.monotonic()
    if env.get('SCHED_V3_FAULT') == 'hang':
        time.sleep(86400)
    if env.get('SCHED_V3_FAULT'):
        raise RuntimeError('SCHED_V3_FAULT (test switch)')
    base = env['SCHED_V3_DIR']
    led = env.get('SLOTPICK_LEDGER') or LIVE_LEDGER
    path = _log_path(env, 'SCHED_V3_SHADOW_LOG', 'sched-shadow.jsonl', led)
    if not path or env.get('SCHED_V3_HOSTREADS') != '1':       # no readings handed over: no comparison (never an ssh)
        return
    b_out, b_rc, b_now = env.get('SCHED_V3_BASH_OUT', ''), env.get('SCHED_V3_BASH_RC', ''), env.get('SCHED_V3_BASH_NOW', '')
    b_last, b_headw = env.get('SCHED_V3_BASH_LAST', ''), env.get('SCHED_V3_BASH_HEADW', '')
    picked = b_rc == '0' and b_out != ''
    inp = gather(base, env, argv)
    owf = env.get('SLOTPICK_WAITERS') or os.path.join(base, 'slotpick-waiters.tsv')
    handed = (is_digits(env.get('SCHED_V3_BASH_UPSERT_T', '')) and env.get('SCHED_V3_BASH_WPRE', '').startswith(owf + '.v3pre.')
              and env.get('SCHED_V3_BASH_WPOST', '').startswith(owf + '.v3post.'))
    post_text = [None]
    if not handed and picked and is_digits(b_now) and is_digits(b_headw):
        inp.shadow_enq = int(b_now) - int(b_headw)      # an older picker: the dropped head's enqueue time has to be rebuilt
    _sweep_snapshots(owf)
    gen = decide_steps(inp)
    d = None
    try:
        req = next(gen)
        while True:
            if req[0] == 'hosts':
                reply = shadow_hosts(base, env, req[1])
            else:
                reply = read_locked(base, env, led, True)
                if is_digits(b_now):
                    reply.now = int(b_now)
                lines = awk_records(reply.ledger or '')
                led_n = len(lines)
                led_first = next((int(m.group(1)) for m in (re.search(r'(?:^| )(1[0-9]{9})(?: |$)', ln) for ln in lines[:40]) if m), None)
                if b_last and b_last in lines:
                    lines = lines[:len(lines) - lines[::-1].index(b_last)]
                if picked and is_digits(b_now):
                    mine = '%s %s' % (b_out, b_now)
                    if mine in lines:
                        i = len(lines) - 1 - lines[::-1].index(mine)
                        del lines[i]
                        if i > 0 and lines[i - 1].startswith('# %s CHARGE %s ' % (b_now, b_out)):
                            del lines[i - 1]
                reply.ledger = ''.join(ln + '\n' for ln in lines)
                wpre, wpost = env.get('SCHED_V3_BASH_WPRE', ''), env.get('SCHED_V3_BASH_WPOST', '')
                if handed:
                    # The picker handed over the waiter list AS IT SAW IT: the file before its own list update, the file
                    # after it (who survived its prune), and that update's clock value. The engine's update then runs on
                    # the picker's exact input with the picker's own view of which waiting processes were alive, and no
                    # enqueue time is rebuilt (the cause of the same-second differences of 6 to 7 Dec).
                    reply.waiters = _readable_text(wpre)
                    post = _text(wpost) or ''
                    alive = {ln.split('\t')[4] for ln in terminated_lines(post) if len(ln.split('\t')) > 4}
                    reply.alive = lambda pd, _a=alive: pd in _a
                    reply.upsert_now = int(env['SCHED_V3_BASH_UPSERT_T'])
                    post_text[0] = post
                    for fn in (wpre, wpost):
                        try:
                            os.unlink(fn)
                        except OSError:
                            pass
                elif reply.waiters is not None and is_digits(b_now):      # waiters that arrived after the bash decision
                    keep = []
                    for ln in terminated_lines(reply.waiters):
                        f = ln.split('\t')
                        if len(f) > 2 and is_digits(f[2]) and int(f[2]) > int(b_now):
                            continue
                        keep.append(ln)
                    reply.waiters = ''.join(ln + '\n' for ln in keep)
            req = gen.send(reply)
    except StopIteration as stop:
        d = stop.value
    first_waiters = [next((e[1] for e in d.effects if e[0] == 'waiters'), None)]      # the engine's own list update
    v_out, v_rc = d.out or '', d.rc
    if d.fault:
        v_out, v_rc = '', EXIT_FAULT
    b_reason = ''
    led_info = None
    try:                                     # how far back the ledger this decision read reaches (logged only)
        led_info = {'lines': led_n, 'reach_s': (int(b_now) - led_first) if (led_first and is_digits(b_now)) else None,
'bash_picked': picked}
    except NameError:                        # the decision ended before the ledger was read
        pass
    if b_rc == '4':        # the bash picker's own HOLD or WAIT line: the newest in the ledger's tail that can be this call's
        me = env.get('SLOTPICK_WAITER_ID', '')
        for ln in reversed(awk_records(_text(led) or '')[-80:]):
            m = re.match(r'# ([0-9]+) ((HOLD|WAIT): .*)', ln)
            if not m or (is_digits(b_now) and int(m.group(1)) < int(b_now)):
                continue
            if m.group(3) == 'WAIT' and ('; you are %s (class ' % me) not in ln:
                continue
            b_reason = m.group(2)[:200]
            break
    b_loads = {}
    for h, v in re.findall(r'(interim[12])=([0-9.]+|\?)', env.get('SCHED_V3_BASH_LOADS', '')):
        b_loads[h] = float(v) if is_decimal(v) else None
    try:
        b_rci = int(b_rc)
    except ValueError:
        b_rci = None
    _append_json(path, {'t': int(time.time()), 'hint': env.get('SLOTPICK_TAGHINT', ''), 'kind': env.get('SLOTPICK_KIND', ''),
                        'bash': {'out': b_out, 'rc': b_rci, 'reason': b_reason},
                        'v3': {'out': v_out, 'rc': v_rc, 'reason': (d.fault or d.info['reason'] or '')[:200],
                               'ms': int((time.monotonic() - t0) * 1000)},
                        'same': (v_out == b_out and v_rc == b_rci),
                        'loads': {'bash': b_loads, 'v3': d.info['loads']},
                        'class': d.info['class'], 'place': d.info.get('place'), 'head': d.info.get('head'), 'floor': d.info.get('floor'), 'caphead': d.info.get('caphead'), 'load1': d.info.get('load1'), 'tlname': d.info.get('tlname'), 'next': d.info.get('next'),
                        'waiters_ahead': d.info.get('waiters_ahead'), 'waiters_behind': d.info.get('waiters_behind'),
                        'args': list(argv)[:60], 'pace': d.info.get('pace'), 'ledger': led_info,
                        'enq_handed': bool(handed),
                        'upsert_same': (None if not handed or post_text[0] is None or first_waiters[0] is None
                                        else ''.join(x + '\n' for x in first_waiters[0]) == post_text[0]),
                        'env': {k: env[k][:80] for k in sorted(env) if k.startswith('SLOTPICK_') and k not in ('SLOTPICK_TAGHINT', 'SLOTPICK_KIND')}})


def main():
    env = os.environ
    if env.get('SCHED_V3_DRY') == '1':
        try:                                    # the shadow never answers anyone and never fails
            import signal
            signal.signal(signal.SIGALRM, signal.SIG_DFL)
            signal.alarm(20)
            fd = os.open(os.devnull, os.O_RDWR)
            for i in (0, 1, 2):
                os.dup2(fd, i)
            run_shadow(sys.argv[1:], dict(env))
        except BaseException:
            pass
        os._exit(0)
    try:
        import signal
        signal.signal(signal.SIGALRM, _on_alarm)
        dl = env.get('SCHED_V3_DEADLINE_S', '')
        _deadlines['engine'] = time.monotonic() + (float(dl) if is_decimal(dl) and float(dl) > 0 else 280.0)
        _arm()
        d, err = run(sys.argv[1:], dict(env))
        rc = d.rc
        text = ''.join(ln + '\n' for ln in err)
        for fd, data in ((2, text), (1, '' if d.out is None else d.out + '\n')):
            try:                                # the decision is made and recorded: a caller that has gone is not a fault
                if data:
                    os.write(fd, data.encode('utf-8', 'surrogateescape'))
            except OSError:
                pass
    except Exception as ex:
        try:
            if _child is not None:
                _child.terminate()              # `timeout` passes the signal on to the host read
        except Exception:
            pass
        why = str(ex) if str(ex).startswith('SCHED-V3 overload') else ('SCHED-V3 caller gone: ' + str(ex)) if isinstance(ex, CallerGone) else (
            'SCHED-V3 engine fault: %s: %s' % (type(ex).__name__, ' '.join(str(ex).split())[:160]))
        try:
            os.write(2, (why + '\n').encode('utf-8', 'replace'))
        except OSError:
            pass
        if env.get('SCHED_V3_HANDOVER') == '1':
            try:                                # the hand-over lines read the reason on fd 3 (a pipe) for the fallback log
                import stat
                if stat.S_ISFIFO(os.fstat(3).st_mode):
                    os.write(3, (why + '\n').encode('utf-8', 'replace'))
            except OSError:
                pass
        os._exit(EXIT_FAULT)
    os._exit(rc)


if __name__ == '__main__':
    main()
