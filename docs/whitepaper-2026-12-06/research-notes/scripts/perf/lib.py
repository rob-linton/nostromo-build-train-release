"""Shared helpers for the build-train performance analysis (read-only over the train's logs)."""
import datetime, os, re, json, statistics, math
UTC = datetime.timezone.utc
AEDT = datetime.timezone(datetime.timedelta(hours=11))
W0 = datetime.datetime(2026, 10, 6, 0, 0, tzinfo=AEDT)      # window start
S = os.path.dirname(os.path.abspath(__file__))
TS = re.compile(r"^(\d\d):(\d\d):(\d\d)Z ")

def iso(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))

def pct(xs, p):
    """Nearest-rank-with-interpolation percentile (linear, inclusive), xs need not be sorted."""
    xs = sorted(xs)
    if not xs: return float("nan")
    if len(xs) == 1: return xs[0]
    k = (len(xs) - 1) * p / 100.0
    f = math.floor(k); c = math.ceil(k)
    return xs[f] + (xs[c] - xs[f]) * (k - f)

def stats(xs, ps=(50, 75, 90, 99)):
    return [len(xs)] + [pct(xs, p) for p in ps]

def dated_lines(path, drop_s=12 * 3600):
    """Yield (datetime_utc, line) for a log whose lines start 'HH:MM:SSZ ' with no date.
    A new UTC day starts when the time of day falls by more than drop_s against the running maximum of the day.
    The last line is pinned to the file's mtime date (or the day before if its time of day is later than the mtime)."""
    recs = []; day = 0; mx = -1
    for l in open(path, errors="replace"):
        m = TS.match(l)
        if not m: continue
        t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if mx >= 0 and t < mx - drop_s:
            day += 1; mx = t
        mx = max(mx, t)
        recs.append((day, t, l.rstrip("\n")))
    if not recs: return []
    mt = datetime.datetime.fromtimestamp(os.path.getmtime(path), UTC)
    lastday, lastt = recs[-1][0], recs[-1][1]
    # last in-order line: use the running max of the last day for pinning
    lastmax = max(t for d, t, _ in recs if d == lastday)
    end_date = mt.date()
    if lastmax > mt.hour * 3600 + mt.minute * 60 + mt.second + 120:
        end_date -= datetime.timedelta(days=1)
    out = []
    for d, t, l in recs:
        dt = datetime.datetime.combine(end_date - datetime.timedelta(days=lastday - d), datetime.time(0), UTC) + datetime.timedelta(seconds=t)
        out.append((dt, l))
    return out

def week_of(dt):
    """Monday (AEDT) of the week containing dt."""
    d = dt.astimezone(AEDT).date()
    return d - datetime.timedelta(days=d.weekday())

def fmt(x, nd=0):
    if x != x: return "-"
    return f"{x:.{nd}f}"

def dated_lines_anchored(path, anchor, drop_s=600):
    """Like dated_lines, for sparse logs: a new day on any fall of more than drop_s in time of day, and every line for which
    anchor(line) returns an absolute UTC datetime re-pins the date (forward pass); a backward pass from the mtime-pinned end
    does the same, and a line takes the forward date unless only the backward pass has passed an anchor. Returns
    (records, n_disagree) where n_disagree counts lines whose forward and backward dates differ (ambiguous day)."""
    recs = []
    for l in open(path, errors="replace"):
        m = TS.match(l)
        if not m: continue
        t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        recs.append([t, l.rstrip("\n"), anchor(l)])
    if not recs: return [], 0
    mt = datetime.datetime.fromtimestamp(os.path.getmtime(path), UTC)
    def near(t, a):  # date d such that d+t is closest to anchor a
        best = None
        for dd in (-1, 0, 1):
            d = a.date() + datetime.timedelta(days=dd)
            x = datetime.datetime.combine(d, datetime.time(0), UTC) + datetime.timedelta(seconds=t)
            if best is None or abs((x - a).total_seconds()) < best[0]: best = (abs((x - a).total_seconds()), d)
        return best[1]
    # backward pass
    bd = [None] * len(recs)
    end_date = mt.date()
    if recs[-1][0] > mt.hour * 3600 + mt.minute * 60 + mt.second + 120: end_date -= datetime.timedelta(days=1)
    cur = end_date; prev_t = None
    for i in range(len(recs) - 1, -1, -1):
        t, l, a = recs[i]
        if prev_t is not None and t > prev_t + drop_s: cur -= datetime.timedelta(days=1)
        if a is not None: cur = near(t, a)
        bd[i] = cur; prev_t = t
    # forward pass
    fd = [None] * len(recs); cur = bd[0]; prev_t = None; seen_anchor = False
    for i, (t, l, a) in enumerate(recs):
        if prev_t is not None and t < prev_t - drop_s: cur += datetime.timedelta(days=1)
        if a is not None: cur = near(t, a); seen_anchor = True
        fd[i] = (cur, seen_anchor); prev_t = t
    out = []; dis = 0
    for i, (t, l, a) in enumerate(recs):
        d = fd[i][0] if fd[i][1] else bd[i]
        if fd[i][0] != bd[i]: dis += 1
        out.append((datetime.datetime.combine(d, datetime.time(0), UTC) + datetime.timedelta(seconds=t), l))
    return out, dis

def load_anchors():
    merge = {}
    for f in ("main-log.tsv", "int-log.tsv"):
        for l in open(f"{S}/{f}"):
            p = l.rstrip("\n").split("\t"); merge[p[0]] = iso(p[2]).astimezone(UTC)
    launch = {}
    for l in open(f"{S}/launch-json-files.tsv"):
        n, t = l.rstrip("\n").split("\t"); launch[n[:-5]] = float(t)
    def anchor(l):
        m = re.search(r"AUTOMERGED #\d+ \w+ -> \S+ ([0-9a-f]{40})", l)
        if m and m.group(1) in merge and re.match(r"\d\d:\d\d:\d\dZ AUTOMERGED", l): return merge[m.group(1)]
        m = re.search(r"UNION-TREE [0-9a-f]{40} TAG (\S+)$", l) or re.search(r"-> (cover\S+) DETACHED", l)
        if m and m.group(1) in launch and re.match(r"\d\d:\d\d:\d\dZ LAUNCH", l): return datetime.datetime.fromtimestamp(launch[m.group(1)], UTC)
        return None
    return anchor, merge, launch
