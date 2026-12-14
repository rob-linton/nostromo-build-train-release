SIGNER=/var/tmp/lane-nine/autosign-l9.py
why_read() {
  if [ -n "${AUTOONE_WHY_CMD:-}" ]; then timeout "${AUTOONE_WHY_TIMEOUT_S:-300}" $AUTOONE_WHY_CMD "$1" "$2" 2>/dev/null </dev/null; return; fi
  timeout "${AUTOONE_WHY_TIMEOUT_S:-300}" python3 -I - "$SIGNER" "$1" "$2" 2>/dev/null </dev/null 7>&- 8>&- <<'PY'
import contextlib, importlib.util, io, json, re, sys
path, p, H = sys.argv[1:4]; argv = sys.argv
def done(*l): print('\n'.join(l)); sys.exit(0)
try:   # as wholecrate-due.py loads it: the signer's top level must not read our arguments
    sys.argv = ['x']; sp = importlib.util.spec_from_file_location('autosign', path); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
except BaseException as e: done(f'LOOK fail the signer could not be loaded ({type(e).__name__})')
priv = getattr(m, '_wc_private_sh', None)
if not callable(priv) or not callable(getattr(m, 'main', None)) or not callable(getattr(m, 'sh', None)): done('LOOK fail the signer has no _wc_private_sh/main/sh')
refused, reused, buf, real = [], [], io.StringIO(), m.sh
try:   # = whole_crate_view: back-test grade, refs/l9wc/, no FETCH_HEAD, a writer script refused
    sys.argv = ['autosign-l9', f'{p}:{H}', '--json']; m.sh = priv(real, refused, reused, p, H)
    with contextlib.redirect_stdout(buf): m.main()
except SystemExit: pass
except BaseException as e: done(f'LOOK fail the grade raised {type(e).__name__}')
finally: m.sh = real; sys.argv = argv
t = buf.getvalue(); i = t.find('{')
try: r = json.JSONDecoder().raw_decode(t[i:])[0].get(p) if i >= 0 else None
except (ValueError, AttributeError): r = None
if refused: done('LOOK fail a writer was needed: ' + '; '.join(x[:80] for x in refused[:2]))
if not isinstance(r, dict) or r.get('head') != H or 'verdict' not in r: done('LOOK fail no grade of this head in the output')
o = [f"LOOK ok verdict={r['verdict']} reasons={len(r.get('why') or [])}"]
o += ['WHY ' + ' '.join(str(w).split()) for w in r.get('why') or []]
for x in r.get('ignored') or []:
    k = re.match(r'GATE-PER-PR: (\S+) kept: (.*)', str(x))
    if k: o.append(f'KEPT {k.group(1)} ' + ' '.join(k.group(2).split()))
o += ['FGM ' + json.dumps(x, sort_keys=True) for x in r.get('fgmissing') or [] if isinstance(x, dict)]
done(*o)
PY
}
why_read "$1" "$2"
