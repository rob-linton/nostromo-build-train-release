# rule2-tok.sh (L6 12 Dec; CAPTAIN ORDER 02:29 AEDT, rule 2 on hand runs): sourced by the six launch seams next to rr/rule2.sh.
# l6_r2tok <step>...: prints the space-separated tokens rr/rule2.sh's l6_rule2 judges, read from each step's COMMAND (the text
# after the first "|" of "T:<label>|<cmd>"; a step with no "|" is read whole):
#   - every crate a cargo command names (-p X, -pX, --package X, --package=X), read only inside cargo segments (so "mkdir -p" is not a crate);
#   - a bare --workspace or --all on a cargo command (--all-targets / --all-features are not wide);
#   - every scripts/, deploy/, Documentation/ or tools/ *.sh|*.py path, and check-tests-lane;
#   - the app dir of a Flutter step: chat/, frontend/ or packages/sampleci_core/ (from "cd ../chat", "cd ../frontend", "packages/sampleci_core");
#   - a standalone tools crate's dir, tools/<x>/, from cargo --manifest-path [../]tools/<x>/Cargo.toml (optimiser 12 Dec, L9 MINOR);
#   - nothing found: the step's label (T:<label>), so the helper judges it (an unknown gate stem is refused on a draft hand row).
# In plain English: turns a row's commands into the list of crates, scripts and app folders it would test.
l6_r2tok() {
  python3 -I - "$@" <<'PY'
import re, sys
out, hit = [], []
def add(t):
    if t: hit.append(t)
    if t and t not in out: out.append(t)
for s in sys.argv[1:]:
    lab, cmd = (s.split('|', 1) + [''])[:2] if '|' in s else ('', s)
    # L6 12 Dec (L9 (c), XO standing ruling): the signer's exact CI-DISABLED rustfmt literal formats-checks the tree without a
    # compile; it is a required check on every head, so it yields no token (its --all is not a wide test set).
    # L6 12 Dec (L9 + optimiser, observer agreed; PR-hour cut): normalised compare against BOTH signer-pinned CI literals, the
    # signer's ci_pin_norm (whitespace collapsed, one wrapping ( ) dropped), so rule 2 lets through exactly what the signer credits.
    def _pn(c):
        t = ' '.join((c or '').split())
        if t.startswith('(') and t.endswith(')'): t = ' '.join(t[1:-1].split())
        return t
    FLUTTER_PIN = '(set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | grep 3.44.2 > /dev/null || { echo NO-FLUTTER-3.44.2; exit 7; }; cd ../frontend/ && flutter pub get > /dev/null || exit 9; flutter analyze --no-fatal-infos)'
    if _pn(cmd) in {_pn('cargo fmt --all -- --check'), _pn(FLUTTER_PIN)}: continue
    hit.clear()
    for seg in re.split(r'[;&|()]|\$\(|`', cmd):
        w = seg.split()
        if 'cargo' not in w: continue
        w = w[w.index('cargo'):]
        for i, x in enumerate(w):
            if x in ('-p', '--package') and i + 1 < len(w): add(w[i + 1])
            elif x.startswith('--package='): add(x.split('=', 1)[1])
            elif re.fullmatch(r'-p[A-Za-z0-9_-]+', x): add(x[2:])
            elif x in ('--workspace', '--all'): add(x)
            elif x == '--manifest-path' or x.startswith('--manifest-path='):   # optimiser 12 Dec (L9 MINOR, L4 #85440): a standalone tools/<x>
                mp = x.split('=', 1)[1] if '=' in x else (w[i + 1] if i + 1 < len(w) else '')   # crate (own Cargo.lock, no workspace)
                m = re.fullmatch(r'(?:\.\./|\./)*(tools/[A-Za-z0-9_.-]+)/Cargo\.toml', mp)      # is its dir token tools/<x>/, admitted
                if m: add(m.group(1) + '/')                                              # when a changed file is under it (as chat/)
    for m in re.finditer(r'(?:^|[\s"\'=/.])((?:scripts|deploy|Documentation|tools)/[A-Za-z0-9_./-]+\.(?:sh|py))', cmd): add(m.group(1))
    if 'check-tests-lane' in cmd: add('check-tests-lane')
    if re.search(r'cd\s+(\.\./)?chat(/|\s|;|&|$)', cmd): add('chat/')
    if re.search(r'cd\s+(\.\./)?frontend(/|\s|;|&|$)', cmd): add('frontend/')
    if 'packages/sampleci_core' in cmd: add('packages/sampleci_core/')
    if not hit and lab: add(lab)
print(' '.join(out))
PY
}
