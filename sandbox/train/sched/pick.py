"""In-memory slot selection. Call decide(Inputs(...), HostState(...), Locked(...)).

All readings, timestamps and options are supplied by the caller. Effects are
returned as data. The review fixture has two synthetic workers.
"""
import re
import time

HOSTS = ('worker-a', 'worker-b')
I1 = frozenset('abcdefj')
I2 = frozenset('45789')
DEFAULT_LETTERS = list('abcdefj45789')
DEFAULT_HEAVY = 'b c'
DEFAULT_HEAVY_OK = 'd e f j'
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
        v = int(t) if is_digits(t) else 0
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


def ere_search(pattern, text):
    """Use the Python regex subset for trusted fixtures, including the space class."""
    try:
        return re.search(pattern.replace('[[:space:]]', r'\s'), text) is not None
    except re.error:
        return False


class Inputs(object):
    """Caller options and queue metadata. env is an ordinary dictionary."""

    def __init__(self, args=(), env=None, **kw):
        self.args = list(args)
        self.env = dict(env or {})
        self.pause = None
        self.avoid = ''
        self.avoid_db = ''
        self.exclusive = None
        self.ordered = False
        self.class_files = {}
        self.hintnum = None
        self.c4 = None
        self.now0 = 0
        self.real_now = 0.0
        self.ppid = 0
        self.gppid = ''
        self.handover = False
        self.shadow_enq = None
        self.__dict__.update(kw)


class HostState(object):
    """Map each worker to (snapshot text or None, sample time) in outs."""

    def __init__(self, outs=None, load_hold=None, tl_cap=None, tl_name=None):
        self.outs = dict(outs or {})
        self.load_hold = load_hold
        self.tl_cap = tl_cap
        self.tl_name = tl_name


class Locked(object):
    """Ledger and waiting rows at decision time. alive(pid) is supplied by the caller."""

    def __init__(self, **kw):
        self.lock_ok = True
        self.now = 0
        self.ledger = None
        self.waiters = None
        self.alive = None
        self.pick_gap = None
        self.charge_by_kind = None
        self.prio = None
        self.load_weight = None
        self.place = None
        self.head = None
        self.floor = None
        self.caphead = None
        self.nxt = None
        self.load1 = None
        self.upsert_now = None
        self.__dict__.update(kw)


class Decision(object):
    """Answer, diagnostics and proposed effects in the order they would occur."""

    def __init__(self):
        self.effects = []
        self.out = None
        self.rc = 0
        self.fault = None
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
                out.append('pick: ' + e[1])
        return out

    def says(self):
        return [e[1] for e in self.effects if e[0] == 'say']


def decide_steps(inp):
    """Yield requests for host and ledger snapshots, then return a Decision."""
    d = Decision()
    env = inp.env

    def E(name, default=''):
        """${name:-default}"""
        return env.get(name) or default

    def host_of(x):
        if x in I1:
            return 'worker-a'
        if x in I2:
            return 'worker-b'
        return ''


    # Select eligible slots before asking for worker state.
    L = []
    for a in inp.args:
        for x in ifs_split(a):
            if host_of(x):
                L.append(x)
            else:
                d.err("pick: ignoring unknown slot letter '%s'" % x)
    if not inp.args:
        L = list(DEFAULT_LETTERS)
    HEAVY = ifs_split(E('PICK_HEAVY_SLOTS', DEFAULT_HEAVY))
    HEAVY_OK = ifs_split(E('PICK_HEAVY_OK', DEFAULT_HEAVY_OK))
    lightpick = True
    if E('PICK_HEAVY', '0') == '1':
        L = HEAVY + HEAVY_OK
        lightpick = False
    hint = env.get('PICK_TAGHINT', '')
    kind = env.get('PICK_KIND', '')
    hold_ok = E('PICK_HOLD_OK', '0') == '1'
    fallback = E('PICK_HOLD_FALLBACK', '0') == '1'
    DB = E('PICK_DB', '1') == '1'

    if inp.pause is not None:
        d.err('pick: PAUSED: disk (%s)' % inp.pause)
        d.out, d.rc = 'PAUSED', 3
        d.info['reason'] = 'PAUSED'
        return d
    AVL = inp.avoid
    if DB:
        AVL = AVL + '\n' + inp.avoid_db
    if AVL != '':
        avl = AVL.split('\n')
        K = [x for x in L if host_of(x) not in avl]
        if not K:
            d.err('pick: every candidate host is in PICK-AVOID')
            d.info['reason'] = 'every candidate host is in PICK-AVOID'
            return d
        L = K
    exl = []
    for rec in awk_records(inp.exclusive or ''):
        f = awk_fields(rec)
        if f and not f[0].startswith('#'):
            exl.append(f[0])
    if exl:
        L = [x for x in L if x not in exl]
    if not L:
        d.err('pick: no known slot letter in: %s; printing nothing (no assignment)' % ' '.join(inp.args))
        d.info['reason'] = 'no known slot letter'
        return d
    JM = E('PICK_JOB_MIN', '15')
    if not is_digits(JM):
        JM = '15'
    CM, CM2 = cold_penalties(env)


    # Rank waiters by class, enqueue time and identity.
    ORD = bool(inp.ordered)
    O = {}
    if ORD:
        OC4AGE = E('PICK_CLASS4_MAX_AGE_S', '1800')
        OSTALE = E('PICK_WAITER_STALE_S', '120')
        OAGE = E('PICK_AGE_UP_S', '10800')
        OWLOG = E('PICK_WAIT_LOG_S', '60')
        if not is_digits(OC4AGE):
            OC4AGE = '1800'
        if not is_digits(OSTALE):
            OSTALE = '120'
        if not is_digits(OAGE):
            OAGE = '10800'
        if not is_digits(OWLOG):
            OWLOG = '60'
        m = re.search(r'#[0-9]+', hint)
        OPR = m.group(0)[1:] if m else ''
        if not OPR:
            for tok in re.split(r'[ \n]', hint):
                if re.match(r'[0-9]{4,6}\Z', tok):
                    OPR = tok
                    break
        HNC = hintnum_params(getattr(inp, 'hintnum', None))
        if not OPR and HNC is not None and HNC['mode'] == 'on':
            first = re.split(r'[ \t]+', hint.split('\n', 1)[0].strip(' \t'))[0]
            for run_ in re.findall(r'[0-9]+', first.split('-', 1)[0]):
                if 4 <= len(run_) <= 6:
                    OPR = run_
                    break

        def oin(name):
            text = inp.class_files.get(name)
            if text is None:
                return False
            for rec in awk_records(text):
                f = awk_fields(rec)
                if f and not f[0].startswith('#') and awk_cmp(f[0], OPR) == 0:
                    return True
            return False

        OHINT0 = hint.replace('\t', ' ').replace('\n', ' ')

        def otag(name):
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
        if OHINT0.split(' ', 1)[0] == 'urgent':
            OCLS = 0
        elif oin('priority-1') or otag('priority-1'):
            OCLS = 1
        elif oin('priority-2') or otag('priority-2'):
            OCLS = 2
        elif oin('priority-3') or otag('priority-3'):
            OCLS = 3
        elif OPR:
            if inp.c4 is not None and inp.now0 - inp.c4[0] <= int(OC4AGE) and _class4(inp.c4[1], OPR, inp.real_now):
                OCLS = 4
        OPID = env.get('PICK_WAITER_PID') or inp.gppid
        if not is_digits(OPID):
            OPID = str(inp.ppid)
        OID = env.get('PICK_WAITER_ID') or ((hint or 'nohint') + '|' + OPID)
        OID = OID.replace('\t', ' ').replace('\n', ' ')
        OHINT = hint.replace('\t', ' ').replace('\n', ' ')
        O.update(HEAD='', HEADC='', HEADW='', MEC=str(OCLS), RANK='0', LW='0', lines=None, ranked=[], byid={})
        d.info['class'] = OCLS
        me_awk = awk_v(OID)

        def ord_upsert(lk):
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
            rows = []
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
            for nr, r in enumerate(rows, 1):
                f = r.split('\t')
                if nr == 1:
                    hd, hc, hw = f[2], f[0], awk_fmt(t - awk_num(f[1]))
                if awk_cmp(f[2], me_awk) == 0:
                    rk, mc = str(nr), f[0]
            O['HEADC'], O['HEADW'], O['RANK'], O['MEC'], O['HEAD'] = read_fields(
                '\t'.join((hc, hw, rk, mc, hd)), 5, '\t')
            O['ranked'] = [r.split('\t')[2] for r in rows]
            O['byid'] = {ln.split('\t')[0]: ln.split('\t') for ln in out}
            d.info['waiters_ahead'] = (int(O['RANK']) - 1) if is_digits(O['RANK']) else None
            d.info['waiters_behind'] = (len(rows) - int(O['RANK'])) if is_digits(O['RANK']) else None

        def ord_is_head():
            return O['HEAD'] == OID

        def ord_drop():
            if O['lines'] is None:
                return
            O['lines'] = [ln for ln in O['lines'] if awk_cmp(ln.split('\t')[0], me_awk) != 0]
            d.effects.append(('waiters', list(O['lines'])))

        def wait_text():
            return ('WAIT: head is %s (class %s, waiting %ss); you are %s (class %s), rank %s (ordered picker)'
                    % (O['HEAD'], O['HEADC'], O['HEADW'], OID, O['MEC'], O['RANK']))

        def ord_wait(lk):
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


    # Read the supplied queue, load and test-suite snapshots.
    req = []
    for host in HOSTS:
        mine = [x for x in L if host_of(x) == host]
        if mine:
            req.append((host, mine))
    hs = yield ('hosts', req)
    N, W, A, HOT, L5, TLC = {}, {}, {}, {}, {}, {}
    L1 = {}
    last_t = inp.now0
    for host, mine in req:
        out, t_read = hs.outs.get(host, (None, last_t))
        last_t = t_read
        if out is None:
            d.say("WARN: could not read %s's slot queues (2 tries); its slots %s are NOT scored this pick"
                  % (host, ' '.join(mine)), t_read)
            out = ''
        lines = out.split('\n')
        for line in lines:
            x, c, w, a = read_fields(line, 4)
            if re.match(r'[a-z0-9]{1,2}\Z', x) and is_digits(c):
                N[x], W[x], A[x] = c, (w or '0'), (a or '-1')
        hl = hn = hw = h5 = tlc = ''
        for line in lines:
            if line.startswith('HOSTLOAD '):
                _, hl, hn, hw, h5 = read_fields(line, 5)
                break
        for line in lines:
            if line.startswith('SUITECOUNT '):
                _, tlc = read_fields(line, 2)
                break
        if is_digits(tlc):
            TLC[host] = tlc
        for line in lines:
            if line.startswith('PSI '):
                d.info.setdefault('psi', {})[host] = [float(v) if is_decimal(v) else None for v in line.split()[1:4]]
                break
        l5 = h5 or hl
        if is_decimal(l5):
            L5[host] = l5
        if is_decimal(hl):
            L1[host] = hl
        if is_digits(hn) and is_digits(hw):
            x10 = E('PICK_HOT_LOAD_X10', '13')
            iw = E('PICK_HOT_IOWAIT', '20')
            if awk_num(hl or '0') * 10 > awk_num(hn) * awk_num(x10) or awk_cmp(hw, iw) >= 0:
                HOT[host] = 'load %s on %s cores, iowait %s%%' % (hl, hn, hw)
    now = last_t
    if getattr(hs, 'lean', False):
        d.info['read'] = 'lean'
    for h in HOSTS:
        if h in L5:
            d.info['loads'][h] = float(L5[h])

    CAND0 = {place_slot_host(x) for x in L if x in N}

    # Apply the load ceiling before the per-suite cap.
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
        """An ordered caller can still join the queue on a hold."""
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
            d.say('HOLD-FALLBACK: LOAD-HOLD %s: load5%s; every read host is over; PICK_HOLD_FALLBACK=1 -> picking '
                  'anyway' % (LH, LOADS), now)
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
    TLCAP = ''
    for rec in awk_records(hs.tl_cap or ''):
        f = awk_fields(rec)
        if f and not f[0].startswith('#'):
            TLCAP = f[0]
            break
    if not is_digits(TLCAP):
        TLCAP = '0'
    TLKIND = kind == 'suite'
    if re.search(r'full-suite|[ \t\n\r\f\v]w[0-9]qa[0-9]{4,6}[a-z]?[ \t\n\r\f\v]', ' ' + hint + ' '):
        TLKIND = True
    TNC = tlname_params(getattr(hs, 'tl_name', None))
    TNON = TNC is not None and TNC['mode'] == 'on'
    TSMARK = bool(re.search(r'(^|[ \t\n\r\f\v])scope=none([ \t\n\r\f\v]|$)', hint))
    TLNAME = (not TLKIND) and (not TSMARK) and bool(re.match(r'^(?:w[0-9][a-z0-9]*qa[a-z]?|w[0-9]qas[0-9]{4,6}[a-z]?)$', (hint.split() or [''])[0]))
    if TNC is not None:
        d.info['tlname'] = {'mode': TNC['mode'], 'named': TLNAME, 'cap': int(TLCAP),
                            'at_cap': sorted(h for h in CAND0 if h is not None and int(TLCAP) > 0 and (h not in TLC or int(TLC[h]) >= int(TLCAP))) if TLNAME else []}
    TLASK = TLKIND or (TNON and TLNAME)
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
            text = ('HOLD: SUITE-CAP:%s: every host already runs its full-suite rows; no start (exit 4; retry next '
                    'round)' % TLOVER)
            d.say(text, now)
            yield from hold_exit(text)
            return d
        elif TLOVER:
            d.say('SUITE-CAP:%s: no more full-suite rows there' % TLOVER, now)


    # Use one ledger snapshot for pacing, ordering and scoring.
    lk = yield ('lock', False)
    if not lk.lock_ok:
        d.say('WARN: ledger lock busy %s s; picking without it' % E('PICK_LOCK_WAIT', '90'), lk.now)
    if ORD:
        ord_upsert(lk)
    now = lk.now

    def led_view():
        """Include earlier diagnostics when a trailing ledger record lacks a newline."""
        text = lk.ledger or ''
        if not text or text.endswith('\n'):
            if _lv[0] is None:
                _lv[0] = [awk_fields(r) for r in awk_records(text)]
            return _lv[0]
        text += ''.join('# %d %s\n' % ((e[2], e[1]) if e[0] == 'say' else (e[3], e[2])) for e in d.effects if e[0] in ('say', 'revert'))
        return [awk_fields(r) for r in awk_records(text)]

    _lv = [None]
    PGAP = E('PICK_HOST_GAP_S', '120')
    PCHS = E('PICK_CHARGE_S', '300')
    PCHG = E('PICK_PICK_CHARGE', '10')
    PFLOOR = E('PICK_GAP_FLOOR_LOAD', '48')
    PGAPLO = E('PICK_HOST_GAP_LOW_S', '20')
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
                            d.fault = "POLICY overload: %s load5 %s over PICK-GAP's revert-over %s" % (h, L5[h], pgr)
                            return d
                        d.effects.append(('revert', 'PICK-GAP', 'GAP-REVERT: %s load5 %s is over revert-over %s: '
                                          'PICK-GAP set aside; the start gap is %ss again' % (h, L5[h], pgr, PGAP), now))
                        pgo = True
                        break
            if not pgo:
                PGAPMID, PGAPCEIL = pgv, pgc
    MYCHG, CBKON, CBKREV, CBKHIT = PCHG, False, '', False
    if lk.charge_by_kind is not None:
        CBKON = True
        subject = ' %s %s ' % (hint, ('kind:' + kind) if kind else '')
        for line in terminated_lines(lk.charge_by_kind):
            kc, kre = read_fields(line, 2)
            m = re.search(r'[ \t\n\r\f\v]#', kre)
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
                        d.fault = ("POLICY overload: %s load5 %s over PICK-CHARGE-BY-KIND's revert-over %s"
                                   % (h, L5[h], CBKREV))
                        return d
                    d.effects.append(('revert', 'PICK-CHARGE-BY-KIND', 'CHARGE-REVERT: %s load5 %s is over revert-over '
                                      '%s: PICK-CHARGE-BY-KIND set aside; the flat charge %s applies again'
                                      % (h, L5[h], CBKREV, PCHG), now))
                    CBKON, MYCHG = False, PCHG
                    break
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
        d.say('PACE-PRIO: the launch names PRIORITY #%s: gap and charge apply as for every pick'
              % PPRIO, now)
    PLC = place_params(lk.place)
    if PLC is not None:
        for h in HOSTS:
            if h in L5 and float(L5[h]) > PLC['revert']:
                d.effects.append(('revert', 'POLICY-PLACE', 'PLACE-REVERT: %s load5 %s is over revert-over %s: '
                                  'POLICY-PLACE set aside; hosts are chosen as the baseline picker chooses them again'
                                  % (h, L5[h], awk_fmt(PLC['revert'])), now))
                PLC = None
                break
    PLON = PLC is not None and PLC['mode'] == 'on'
    S1C = load1_params(lk.load1)
    if S1C is not None and S1C['mode'] == 'on':
        for h in HOSTS:
            if h in L5 and float(L5[h]) > S1C['revert']:
                d.effects.append(('revert', 'POLICY-LOAD1', 'LOAD1-REVERT: %s load5 %s is over revert-over %s: '
                                  'POLICY-LOAD1 set aside; the hold reads the 5-minute load again'
                                  % (h, L5[h], awk_fmt(S1C['revert'])), now))
                S1C = None
                break
    S1ON = S1C is not None and S1C['mode'] == 'on'
    S1W = None if S1C is None else (S1C['window'] if S1C['window'] is not None else arith(PCHS))
    S1H, S1OK5, S1OK1 = {}, [], []
    PLH = {}
    PACE, PKEEP = '', False
    WHY = {}
    PWIN = max(arith(PGAP), arith(PCHS))

    # Pair recent starts with their recorded or default charges.
    pace_rows = []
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
        hg = PGAP
        if h in L5 and float(L5[h]) < float(PFLOOR) and int(PGAPLO) < int(PGAP):
            hg = PGAPLO
        if PGAPMID and hg == PGAP and h in L5:
            if not PGAPCEIL or awk_cmp(L5[h], PGAPCEIL) <= 0:
                hg = PGAPMID
        rg = rc = 0
        cs = '0'
        for x, t, c in pace_rows:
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
        if h in L5:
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
                if S1ON:
                    cht1 = ('%d pick(s) charged %.2f by kind' % (len(inw), c1)) if CBKON else ('%d pick(s) x %s' % (len(inw), PCHG))
                    hold_why = '%s + %s in the last %ds = %s over hold %s' % (name1, cht1, S1W, eff1, LH) if over1 else ''
            if hold_why:
                why = (why + '; ' if why else '') + hold_why
            if PLC is not None:

                # Reserve the newest starts up to the queue depth and all starts inside the grace period.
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
                ov = float(L5[h]) + act > float(LH)
                if ov:
                    pwhy = (pwhy + '; ' if pwhy else '') + ('load5 %s + %s charged for rows still running = %.2f over hold %s'
                                                            % (L5[h], awk_fmt(act), float(L5[h]) + act, LH))
                PLH[h] = {'pl': round(pl, 2), 'cand': pcand and not ov, 'why': pwhy, 'parity_cand': not why,
                          'spacing_only': pspace and not ov, 'charged': round(act, 2),
                          'load1': float(L1[h]) if h in L1 else None, 'load5': float(L5[h]),
                          'recent': len([a_ for a_ in ages if a_ < PLC['mingap']]), 'over_hold': ov}
                if PLON:
                    why = pwhy
        WHY[h] = why
        if why:
            PACE += ' %s(%s)' % (h, why)
        else:
            PKEEP = True
    if PLON:

        # Wait for a lighter worker when only its minimum spacing blocks it.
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
    NXC = next_params(lk.nxt) if ORD else None

    def next_fast(is_head):
        if NXC is None:
            return False
        nr = next_rows(O['ranked'], O['byid'], now, (head_params(lk.head) or {'asking': 105})['asking'], NXC['rows'])
        pos = nr.index(OID) + 1 if OID in nr else 0
        d.info['next'] = {'mode': NXC['mode'], 'rows': NXC['rows'], 'pos': pos, 'would_fastpoll': bool(pos) and not is_head}
        return bool(pos) and not is_head and NXC['mode'] == 'on'

    d.info['pace'] = PACE.strip()[:400]
    if S1C is not None:
        d.info['load1'] = {'mode': S1C['mode'], 'window': S1W, 'hold': float(LH), 'hosts': S1H, 'ok5': S1OK5, 'ok1': S1OK1}
    if PLC is not None:
        d.info['place'] = {'mode': PLC['mode'], 'target': PLC['target'], 'mingap': PLC['mingap'], 'margin': PLC['margin'],
                           'my': awk_num(MYCHG), 'hold': float(LH), 'hosts': PLH, 'prefer': None,
                           'would': place_would(PLC, PLH)}
    if PACE:
        if not PKEEP and fallback:
            d.say('PACE-FALLBACK:%s; PICK_HOLD_FALLBACK=1 -> picking anyway' % PACE, now)
        elif not PKEEP:
            ofast = ORD and ord_is_head()
            nfast = next_fast(ofast)
            text = 'HOLD: PACE:%s: no start anywhere (exit 4; retry next round)' % PACE
            if ofast:
                text += '; HEAD-FASTPOLL: %s is the head (class %s), re-poll in 5 s' % (OID, O['MEC'])
            elif nfast and E('PICK_FASTPOLL_OK', '0') == '1':
                text += '; NEXT-FASTPOLL: %s is asking row %d of the %d next to start, re-poll in 5 s' % (OID, d.info['next']['pos'], NXC['rows'])
            d.say(text, now)
            d.info['reason'] = text[:200]
            if hold_ok:
                d.out = 'HOLD-FASTPOLL' if ((ofast or nfast) and E('PICK_FASTPOLL_OK', '0') == '1') else 'HOLD'
            d.rc = 4
            return d
        else:
            for x in L:
                if (' ' + host_of(x) + '(') in PACE:
                    N.pop(x, None)
            d.say('PACE:%s' % PACE, now)

    # Evaluate the optional exceptions to strict queue order.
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
    if ORD and not ord_is_head() and not (head_go and HDC['mode'] == 'on') and not floor_on and not cap_on:
        ord_wait(lk)
        nfast = next_fast(False)
        if hold_ok:
            d.out = 'HOLD-FASTPOLL' if (nfast and E('PICK_FASTPOLL_OK', '0') == '1') else 'HOLD'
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
        elif not PLON:
            adm = [h for h in HOSTS if h in PLH and PLH[h]['cand']]
            if len(adm) == 2:
                a, b = PLH[adm[0]]['pl'], PLH[adm[1]]['pl']
                d.info['place']['prefer'] = adm[1] if a - b > PLC['margin'] else (adm[0] if b - a > PLC['margin'] else None)
            elif len(adm) == 1:
                d.info['place']['prefer'] = adm[0]
    if lk.load_weight is not None:
        lwre = lwp = ''
        for f in (awk_fields(r) for r in awk_records(lk.load_weight)):
            if f and is_decimal(f[0]):
                lwp, lwre = f[0], (f[1] if len(f) > 1 else '')
                break
        if not lightpick or TLKIND or (lwre and ere_search(lwre, ' ' + hint + ' ')):
            if lwp and 'worker-a' in L5 and 'worker-b' in L5:
                lw1 = lw2 = False
                for x in L:
                    if x not in N:
                        continue
                    hx = host_of(x)
                    if hx == 'worker-a':
                        lw1 = True
                    elif hx == 'worker-b':
                        lw2 = True
                if lw1 and lw2:
                    a, b, p = float(L5['worker-a']), float(L5['worker-b']), float(lwp)
                    lwb = 'worker-a' if a - b > p else ('worker-b' if b - a > p else '')
                    if lwb:
                        for x in L:
                            if host_of(x) == lwb:
                                N.pop(x, None)
                        d.say('LOAD-WEIGHT: heavy pick: %s is more than %s over the other host (load5%s): its slots are '
                              'not candidates' % (lwb, lwp, LOADS), now)
    HOT_MIN = E('PICK_HOT_MIN', '600')
    t90 = str(now - 90)


    # Estimate queue cost, then apply cache and host penalties.
    def score(x):
        r = 0
        for f in led_view():
            if f and awk_cmp(f[0], x) == 0 and awk_cmp(f[1] if len(f) > 1 else '', t90) > 0:
                r += 1
        cm = CM
        if host_of(x) == 'worker-b':
            cm = CM2
        n = (arith(N[x]) + r) * arith(JM)
        wi = test_int(W.get(x, '0'))
        if not (wi is not None and wi >= 1000):
            n += arith(cm)
        q = arith(N[x]) + r
        if DB and HOT.get(host_of(x)):
            n += arith(HOT_MIN)
        hx = host_of(x)
        if LO and hx in L5 and float(L5[hx]) > float(L5[LO]):
            n += 1
        return n, q

    SM = E('PICK_STALE_MIN', '45')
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
    if lightpick:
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
    for x in L:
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
    if not best:
        d.say('WARN: could not read any queue for: %s; printing NO slot'
              % ' '.join(L), now)
        d.rc = 3
        d.info['reason'] = 'no slot: no queue could be read'
        return d
    if CBKON:
        d.effects.append(('ledger', '# %d CHARGE %s %s' % (now, best, MYCHG)))
    d.effects.append(('ledger', '%s %d' % (best, now)))
    if ORD and floor_on:
        d.effects.append(('ledger', '# %d FLOOR %s' % (now, OID[:120])))
    if ORD:
        ord_drop()
    LKEEP = E('PICK_LEDGER_KEEP_S', '1800')
    lk_ok = is_digits(LKEEP)
    if lk_ok:
        li = test_int(LKEEP)
        lk_ok = li is not None and li >= PWIN
    if not lk_ok:
        LKEEP = '1800'
    lbad = len(LKEEP) > 1 and LKEEP[0] == '0' and not re.match(r'[0-7]+\Z', LKEEP)
    d.effects.append(('trim', None if lbad else now - arith(LKEEP)))
    summary = ' '.join('%s=%s/%s' % (x, N.get(x, '?'), W.get(x, '?')) for x in L)
    for h in HOSTS:
        if h in HOT and DB:
            d.say('HOT host %s (%s): DB rows +%s min there' % (h, HOT[h], HOT_MIN), now)
    d.say('%s (score %d min) [load5%s hold %s] of queue/deps %s' % (best, bestn, LOADS, LH, summary), now)
    d.out, d.rc = best, 0
    d.info['slot'] = best
    d.info['host'] = 'worker-a' if best in I1 else ('worker-b' if best in I2 else None)
    return d


PLACE_GRACE = 30
TL_HINT = re.compile(r'full-suite|[ \t\n\r\f\v]w[0-9]qa[0-9]{4,6}[a-z]?[ \t\n\r\f\v]')


def head_params(text):
    """Read the time limit for considering a waiter active."""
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
    """Read the rule for passing a head barred from every open worker."""
    if text is None:
        return None
    p = {'mode': 'observe'}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
    return p


def tlname_params(text):
    """Read the switch for recognizing full-suite requests from their names."""
    if text is None:
        return None
    p = {'mode': 'observe'}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
    return p


def hintnum_params(text):
    """Read the fallback for extracting a change number from the first hint word."""
    if text is None:
        return None
    p = {'mode': 'observe'}
    for line in text.split('\n'):
        f = line.split('#', 1)[0].split()
        if len(f) >= 2 and f[0] == 'mode' and f[1] in ('observe', 'on'):
            p['mode'] = f[1]
    return p


def load1_params(text):
    """Read the short-term load rule and charge window."""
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
    """Read how many active waiters are eligible for a faster retry."""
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
            return wid, passed
        unseen = now - int(f[3])
        if unseen > asking:
            passed.append((wid, 'not asking: last seen %ds ago' % unseen))
            continue
        if cap_full and TL_HINT.search(' ' + f[6] + ' '):
            passed.append((wid, 'a full test-suite row and every host is at the cap'))
            continue
        return wid, passed
    return (ranked[0] if ranked else None), passed


def floor_params(text):
    """Read the interval and minimum wait for a priority exception."""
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
    """Parse the placement options. Missing options retain the defaults."""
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
    """Return the worker for a slot or None."""
    return 'worker-a' if x in I1 else ('worker-b' if x in I2 else None)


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
    """Test for a non-draft change updated within 36 hours. Reject malformed data."""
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
    """Compute a Decision from complete, in-memory snapshots."""
    gen = decide_steps(inp)
    try:
        req = next(gen)
        while True:
            req = gen.send(hosts if req[0] == 'hosts' else locked)
    except StopIteration as stop:
        return stop.value


def cold_penalties(env):
    """Read the two cold-slot penalties with their original fallback values."""
    cm = env.get('PICK_COLD_MIN') or '0'
    if not is_digits(cm):
        cm = '30'
    cm2 = env.get('PICK_COLD_MIN_B') or '0'
    if not is_digits(cm2):
        cm2 = '0'
    return cm, cm2
