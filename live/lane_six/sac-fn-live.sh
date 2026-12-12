l6_strip_at_cut() {   # L6 12 Dec (Captain via the optimiser)
  local p=${1:-} t=${2:-} h=${3:-} k=${4:-rows} rr=${L6_SAC_RR:-/var/tmp/example-lane/rr} tag stem af pat out rc lg i=0 l
  if [ $# -ge 4 ]; then shift 4; else set --; fi
  L6_SAC_STEPS=("$@")
  [ -e "${L6_SAC_OFF_FILE:-$rr/STRIP-AT-CUT-OFF}" ] && return 0
  lg=${L6_SAC_LOG:-$rr/strip-at-cut.log}; tag=${t%%[ ]*}; stem=${tag%%-*}
  case "$stem" in cr*|gatedcr*|l6dnsched*) return 0;; esac
  [[ "$p" =~ ^[0-9]{1,6}$ ]] || return 0
  [ $# -gt 0 ] || return 0
  af=${L6_HEADGATE_ALLOW:-$rr/headgate-allow.txt}
  if [ -r "$af" ]; then
    while IFS= read -r pat || [ -n "$pat" ]; do
      pat=${pat%%[[:space:]]#*}; pat=${pat%"${pat##*[![:space:]]}"}; pat=${pat#"${pat%%[![:space:]]*}"}
      [ -n "$pat" ] && [[ "$pat" != \#* ]] || continue
      [[ "$stem" =~ $pat ]] && return 0
    done < "$af"
  fi
  out=$(L6_SAC_RR=$rr python3 -I - "$p" "$tag" "$h" "$k" "$@" <<'PY' 2>/dev/null
import fnmatch, os, re, subprocess, sys
p, tag, h, k, steps = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
E = os.environ.get; rr = E('L6_SAC_RR')
def keep_all(why): print('KEEPALL\t' + why); sys.exit(0)
try:
    for ln in open(f'{rr}/CUT3-KEEP.txt'):
        if (ln.split() or [''])[0] == p: keep_all('CUT3-KEEP')
except OSError: pass
rules = []
try:
    for ln in open(E('L6_SAC_LIST') or f'{rr}/moved-to-cut.txt'):
        ln = ln.rstrip('\n')
        if not ln.strip() or ln.lstrip().startswith('#'): continue
        cols = ln.split('\t'); rx = cols[0].strip(); keep, when, gk = [], None, None
        for c in cols[1:]:
            c = c.strip()
            if c.startswith('keep-if-edits:'): keep = [g for g in c[14:].split(',') if g]
            elif c.startswith('when:'): when = c[5:]
            elif c.startswith('keep-if-gated:'): gk = c[14:].strip() or None   # L6 12 Dec v2: the signer decides per PR (rr/gates34.py says)
        if when and not os.path.exists(os.path.join(rr, when)): continue
        if rx == '@gated-rows-labels':
            try:
                for g in open(f'{rr}/gated-rows.tsv'):
                    gc = g.rstrip('\n').split('\t')
                    if not g.startswith('#') and len(gc) >= 2 and gc[1].strip(): rules.append((re.compile('^T:' + re.escape(gc[1].strip()) + '$'), keep, 'T:' + gc[1].strip(), gc[1].strip() if gk == '@label' else gk))
            except OSError: pass
            continue
        try: rules.append((re.compile(rx), keep, None, gk))
        except re.error: pass
except OSError: keep_all('list unreadable')
SCR = re.compile(r'(?:^|[\s"\'=(])(?:\.\./|\./)*((?:scripts|deploy|Documentation|docs|tools|\.claude|keyservice)/[A-Za-z0-9_./-]+\.(?:sh|py))')
files = None
def edited(globs):
    global files
    if files is None:
        try:
            r = subprocess.run((E('L6_SAC_GH') or 'gh').split() + ['pr', 'diff', p, '--name-only', '-R', 'ExampleOrg/sample_project'], capture_output=True, text=True,
                               timeout=int(E('L6_SAC_TIMEOUT_S', '30')), stdin=subprocess.DEVNULL)
            if r.returncode != 0: raise ValueError(f'gh rc={r.returncode}')
            files = r.stdout.split()
        except Exception as e:
            files = False; print(f'LOOKFAIL\t{type(e).__name__}: {str(e)[:80]}')
    if files is False: return True        # fail open: a diff we cannot read keeps the step
    return any(fnmatch.fnmatchcase(f, g) for f in files for g in globs)
dec = []
for s in steps:
    if k == 'gates': cands = [s, s.split('+', 1)[0]]
    else:
        lab, cmd = (s.split('|', 1) if '|' in s else (s if s.startswith('T:') else '', s))
        # L6 12 Dec: drop the GATEEV snip's own comparison ([ "$G" = scripts/check-bin-target-tests.sh ]) before the scan, or every
        # row-form gate step reads as check-bin-target-tests and is falsely stripped (l6cm16348 g065, 14:26Z)
        cands = ([lab.strip()] if lab.strip() else []) + SCR.findall(re.sub(r'"\$G" = \S+', '', cmd))
    hit = gl = None
    for rx, keep, name, g in rules:
        x = next((c for c in cands if rx.search(c)), None)
        if x is None: continue
        if keep and edited(keep): hit = None; break
        hit = name or (s.split('|', 1)[0].strip() if k == 'rows' and '|' in s and s.split('|', 1)[0].strip().startswith('T:') else x); gl = g; break
    dec.append((hit, gl))
# L6 12 Dec v2 (keep-if-gated): a rule with keep-if-gated:<label> strips its step only when L9's signer says "no" for that exact label
# at this head (rr/gates34.py says -> signer_says_gated); "yes", "unknown", a bad head or a failed read KEEP it. One read per row.
need = sorted({g for x, g in dec if x and g})
says = {}
if need:
    try:
        if not re.fullmatch(r'[0-9a-f]{40}', h): raise ValueError('no 40-hex head')
        r = subprocess.run(['python3', E('L6_SAC_GATES34') or f'{rr}/gates34.py', 'says', p, h, *need], capture_output=True, text=True,
                           timeout=int(E('L6_SAC_GATED_TIMEOUT_S', '90')), stdin=subprocess.DEVNULL)
        if r.returncode != 0: raise ValueError(f'gates34 says rc={r.returncode}')
        for ln in r.stdout.splitlines():
            w = ln.split()
            if len(w) == 3 and w[0] == 'SAYS' and w[2] in ('yes', 'no', 'unknown'): says[w[1]] = w[2]
    except Exception as e:
        print(f'LOOKFAIL\tgated decide {type(e).__name__}: {str(e)[:80]}')
for x, g in dec:
    if x and g and says.get(g) != 'no': print(f'KG\t{x}\t{g}\t{says.get(g, "unknown")}'); continue
    print('K' if x is None else 'S\t' + x)
PY
)
  rc=$?
  [ $rc = 0 ] && [ -n "$out" ] || { echo "$(date -u +%FT%TZ) STRIP-LOOKFAIL pr=$p tag=$tag why=helper rc=$rc: nothing stripped" >> "$lg" 2>/dev/null; return 0; }
  case "$out" in KEEPALL*) return 0;; esac
  L6_SAC_STEPS=()
  while IFS= read -r l; do
    case "$l" in
      LOOKFAIL*) echo "$(date -u +%FT%TZ) STRIP-LOOKFAIL pr=$p tag=$tag why=${l#LOOKFAIL?}: keep-if-edits steps kept" >> "$lg" 2>/dev/null;;
      K) L6_SAC_STEPS+=("${1}"); shift;;
      KG$'\t'*) L6_SAC_STEPS+=("${1}"); shift; l=${l#KG?}
        echo "$(date -u +%FT%TZ) STRIP-KEPT-GATED ${l%%$'\t'*} $tag #$p head=${h:0:8} (signer_says_gated ${l##*$'\t'} for $(l=${l#*$'\t'}; echo "${l%%$'\t'*}"): per PR)" >> "$lg" 2>/dev/null;;
      S$'\t'*) echo "STRIPPED-AT-CUT ${l#S?} $tag #$p"; echo "$(date -u +%FT%TZ) STRIPPED-AT-CUT ${l#S?} $tag #$p head=${h:0:8}" >> "$lg" 2>/dev/null; shift;;
    esac
  done <<< "$out"
  if [ $# -gt 0 ]; then L6_SAC_STEPS+=("$@"); fi   # never drop a step the helper did not answer for
  if [ ${#L6_SAC_STEPS[@]} = 0 ]; then
    echo "STRIPPED-AT-CUT EMPTY $tag #$p ${h:0:8}: every step moved to the cut; nothing launched"
    echo "$(date -u +%FT%TZ) STRIPPED-AT-CUT EMPTY $tag #$p head=${h:0:8}" >> "$lg" 2>/dev/null; return 3
  fi
  return 0
}
