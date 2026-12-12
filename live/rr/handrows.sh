# handrows.sh (NEW; installs as rr/handrows.sh). L6 12 Dec (XO minute 10:55:23Z, leak (d): autocover's gate cover cover15942one-d54773f1
# went at 10:37:25Z onto a head that held l6one15942, l6onx15942 and gatedw15942; launch-missing.sh's gated86333gd992-32de8c9c went at
# 10:52:58Z onto a head that held l6one16333 and l6cx16333). SOURCED by rr/autocover.sh (gate cover) and /var/tmp/lane-nine/launch-missing.sh
# (gated<PR>g<h4> rows). v2 (XO): hand rows only, auto-one being live is no reason. v4 (observer option (a)): a hand row holds the head
# only while it is NOT FINISHED (launched and not ended, or waiting in a launcher); once every hand row has finished the hold lapses and
# the placer places what is still missing. A gate a hand row CARRIES stays covered by it even after it ends (v3's reads).
#   hand_rows <PR> <h8> <head40> gates|gated <item>...: one line per finding:
#     "CARRIED <item> <tag>"  a hand row's launch record carries the item (any state);
#     "LIVE <tag> <why>"      a hand row is launched and not finished, or waits in a launcher (tag waiting:<launcher>/<stem>);
#     "DONE <tag> <state>"    a hand row that has finished (shown, holds nothing);
#     "UNREADABLE <tag>"      a hand record that cannot be read (carries nothing, holds nothing);
#     "DBDOWN <why>"          state.db could not be read: every hand record counts as LIVE (a hold, retried next pass; never a strand).
#   A hand record: $RR/launch/<tag>-<h8>-<slot>.json whose "sha" is <head40> (exact head) and whose tag is l6<letters><PR><letters>,
#   gatedw<PR><letters> or lc<letters> (lc rows carry no PR number); auto-one's OWN l6one (a "<tag> DETACHED-LAUNCH rc=0" line in
#   $RR/launch/.autoone-<PR>-<h8>.out) is not a hand row.
#   FINISHED: the train's state.db rows.state (train-evlog.service fills it each 60 s round from the hosts' row logs, the DETACHED-END
#   "== rc=" end line; about 1-3 min behind) is ended, notrun or lost. queued or running = LIVE. A tag state.db does not hold yet is LIVE
#   while its record is under HANDROWS_UNSEEN_S (900 s) old (evlog has not read it yet), then DONE ("unseen"), so no record holds for ever.
#   CARRIED (args and env parsed like the shell, shlex, as auto-one ee60b807 reads records): gates: a non-step argument holds the exact
#   gate token (gaterow form "scripts/a.sh scripts/b.sh"), or, for a gate with no "+args", a T:<basename without .sh/.py>| step is in the
#   args (as T:check-tests-lane| for scripts/check-tests-lane.sh). gated: a T:<label>| step, or L6_GATED_ONLY matching "T:<label>"
#   (queue-X-gated-nx.sh's own test).
#   WAITING: a LIVE line of /tmp/lane_six/live-dup-check.sh <h8> naming l6<letters><PR>, a "gated <PR> ... w<PR>" call or an lc tag, that holds
#   this h8, or a variable head ($H, $R) and no 40-hex sha (a row for another head does not count). A waiting row carries nothing here.
# Overrides (tests): HANDROWS_DB (state.db), HANDROWS_UNSEEN_S, HANDROWS_NOW, HANDROWS_DUPCHK (else AUTOCOVER_DUPCHK).
# In plain English: while a lane 6 row is still running on this commit, the automatic row waits; when it ends, the automatic row
# runs whatever that lane 6 row did not.
hand_rows() { local p=$1 h8=$2 H=$3 m=$4 l t o; shift 4
  python3 -I - "$RR/launch" "$p" "$h8" "$H" "$m" "${HANDROWS_DB:-/home/reviewer/train-v3/state.db}" "${HANDROWS_UNSEEN_S:-900}" "${HANDROWS_NOW:-}" "$@" 2>/dev/null </dev/null 8>&- <<'PY'
import glob, json, os, re, shlex, sqlite3, sys, time
d, p, h8, H, m, db, unseen, now = sys.argv[1:9]; items = sys.argv[9:]
now = float(now) if now else time.time()
stem = re.compile(r'^(l6[a-z]*%s[a-z]*|gatedw%s[a-z]*|lc[a-z]*)$' % (p, p))
def rx_hit(rx, s):
    try:
        return re.search(rx, s) is not None
    except re.error:
        return False
own = set()
try:
    for l in open(os.path.join(d, '.autoone-%s-%s.out' % (p, h8)), errors='replace'):
        mm = re.match(r'^([a-z0-9]+-[0-9a-f]{8}-[a-z0-9]+) DETACHED-LAUNCH rc=0', l)
        if mm:
            own.add(mm.group(1))
except OSError:
    pass
recs = []
for f in sorted(glob.glob(os.path.join(d, '*-' + h8 + '-*.json'))):
    tag = os.path.basename(f)[:-5]
    if not stem.match(tag.split('-')[0]) or tag in own:
        continue
    try:
        r = json.load(open(f))
        if r.get('sha') != H:
            continue
        toks = shlex.split(r.get('args') or ''); env = shlex.split(r.get('env') or '')
    except Exception:
        print('UNREADABLE ' + tag); continue
    recs.append((tag, r.get('t')))
    words = set(w for t in toks if not t.startswith('T:') for w in t.split())
    labs = set(t[2:].split('|', 1)[0] for t in toks if t.startswith('T:') and '|' in t)
    rxs = [e.split('=', 1)[1] for e in env if e.startswith('L6_GATED_ONLY=')]
    for it in items:
        if m == 'gates':
            c = it in words or ('+' not in it and os.path.splitext(os.path.basename(it))[0] in labs)
        else:
            c = it in labs or any(rx_hit(rx, 'T:' + it) for rx in rxs)
        if c:
            print('CARRIED %s %s' % (it, tag))
if recs:
    try:
        if not os.path.exists(db):
            raise OSError('no file ' + db)
        c = sqlite3.connect('file:' + db + '?mode=ro', uri=True, timeout=20)
        st = {t: s for (t, s) in c.execute('select tag, state from rows where tag in (%s)' % ','.join('?' * len(recs)), [t for t, _ in recs])}
    except Exception as e:
        print('DBDOWN %s' % str(e)[:80].replace('\n', ' '))
        for t, _ in recs:
            print('LIVE %s state.db-unreadable' % t)
        sys.exit(0)
    for t, lt in recs:
        s = st.get(t)
        if s in ('ended', 'notrun', 'lost'):
            print('DONE %s %s' % (t, s))
        elif s in ('queued', 'running'):
            print('LIVE %s %s' % (t, s))
        else:
            try:
                age = now - float(lt)
            except (TypeError, ValueError):
                age = float('inf')
            print(('LIVE %s unseen-%ds' if age < float(unseen) else 'DONE %s unseen-%ds') % (t, min(age, 10**9)))
PY
  o=$(timeout 60 bash "${HANDROWS_DUPCHK:-${AUTOCOVER_DUPCHK:-/tmp/lane_six/live-dup-check.sh}}" "$h8" "l6[a-z]*$p|w$p|lc[a-z]*" 2>/dev/null </dev/null 8>&-)
  while IFS= read -r l; do
    t=$(grep -oE "(^|[^0-9A-Za-z])l6[a-z]*${p}[a-z]*([^0-9A-Za-z]|\$)" <<< "$l" | head -n 1 | tr -dc 'a-z0-9')
    [ -n "$t" ] || { grep -qE "(^|[^0-9A-Za-z])gated ${p} " <<< "$l" && grep -qE "(^|[^0-9A-Za-z])w${p}[a-z]*([^0-9A-Za-z]|\$)" <<< "$l" && t=gatedw$p; }
    [ -n "$t" ] || t=$(grep -oE "(^|[ (;])lc[a-z]*( |;|\$)" <<< "$l" | head -n 1 | tr -dc 'a-z')
    [ -n "$t" ] || continue
    if ! grep -qF "$h8" <<< "$l"; then grep -qE '[$][A-Z]' <<< "$l" || continue; grep -qE '[0-9a-f]{40}' <<< "$l" && continue; fi
    echo "LIVE waiting:$(awk '{print $2}' <<< "$l" | tr -d :)/$t waiting"
  done < <(grep '^LIVE' <<< "$o"); return 0; }
