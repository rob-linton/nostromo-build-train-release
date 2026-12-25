#!/bin/bash
# buildcheck.sh: the local home of the CI security checks (GitHub Actions are disabled_manually, Captain 12 Dec).
# XO 12 Dec + observer rulings (a) CodeQL in, (b) cosign with an EPHEMERAL key. Owner: L4.
# Usage (inside a checkout, cwd backend/ or the repo root): buildcheck.sh <step> [<head40>, default: the checkout HEAD]
# Steps: tools trivy spdx cdx cosign audit fips osv dartfmt codeql codeqljs cleanup codeqlpart
# codeqlpart (25 Dec 2026, the GitHub full run): CodeQL Rust on ONE chunk, BUILDCHECK_CODEQL_PART=<id>, in its own job. It scans and grades nothing:
#  it leaves rust-<id>.sarif and part-<id>.tsv. Then codeql with BUILDCHECK_CODEQL_JOIN=<folder of the parts> scans nothing and gives the ONE verdict,
#  by the code below, and only when every chunk of the plan is there: a part that is missing, cut off, of another head or changed is a FAIL.
# (codeqljs gates on NEW high/critical in SHIPPED hand-written JS only, and prints one BUILDCHECK-REPORT line for the rest;
#  codeql's tests/*.rs results are MINOR unless they read a real secret source; observer ruling 12 Dec)
# Every step ends with ONE line:  BUILDCHECK-VERDICT step=<s> verdict=<PASS|FAIL> executed=<n> head=<h8> <detail>
# executed=0 is always FAIL. Exit 0 = PASS, 1 = FAIL, 2 = could not look (also FAIL).
set -u
STEP=${1:?step}; H=${2:-$(git rev-parse HEAD 2>/dev/null)}; [ ${#H} = 40 ] || { echo "BUILDCHECK-VERDICT step=$STEP verdict=FAIL executed=0 reason=no-head(not a git checkout and none given)"; exit 2; }; H8=${H:0:8}
OPT=${BUILDCHECK_OPT:-$HOME/opt/buildcheck}; RAWB=${BUILDCHECK_RAW:-$HOME/review_lane/raw/buildcheck}
export PATH="$HOME/.cargo/bin:$HOME/flutter/bin:$PATH"

v() { echo "BUILDCHECK-VERDICT step=$STEP verdict=$1 executed=$2 head=$H8 ${3:-}"; [ "$1" = PASS ] && exit 0; exit "${4:-1}"; }

# ---- the checkout: the repo root, at the head we were given
if R=$(git rev-parse --show-toplevel 2>/dev/null); then
  AT=$(git -C "$R" rev-parse HEAD 2>/dev/null)
  [ "$AT" = "$H" ] || v FAIL 0 "reason=checkout-at-${AT:0:8}-not-head" 2
else
  case "$PWD" in */backend) R=$(cd .. && pwd);; *) R=$PWD;; esac
  [ -f "$R/backend/Cargo.toml" ] || v FAIL 0 "reason=not-a-checkout($PWD)" 2
  echo "buildcheck: no .git here; head ${H8} taken from the launcher, not verified"
fi
cd "$R" || v FAIL 0 reason=cd 2

# ---- the run's artefact dir (made by step tools; the later steps read the pointer)
PTR="$RAWB/$H8.current"
if [ "$STEP" = tools ]; then
  mkdir -p "$RAWB" && A="$RAWB/$H8-$(date -u +%Y%m%dT%H%M%SZ)-$$" && mkdir -p "$A" && echo "$A" > "$PTR"
else
  A=$(cat "$PTR" 2>/dev/null); [ -n "$A" ] && [ -d "$A" ] || v FAIL 0 "reason=no-artefact-dir(step tools did not run)" 2
fi
echo "buildcheck $STEP head=$H artefacts=$(hostname -s):$A"

# ---- pinned tools: version, url, sha256 (GitHub release asset digests read 12 Dec 2026)
T_TRIVY=$OPT/trivy-0.76.2/trivy; T_OSV=$OPT/osv-scanner-2.7.1/osv-scanner; T_SYFT=$OPT/syft-1.57.2/syft
T_COSIGN=$OPT/cosign-2.6.6/cosign; T_CDXD=$OPT/cargo-cyclonedx-0.5.10; T_CODEQL=$OPT/codeql-2.27.6/codeql/codeql
PINS=(
"trivy-0.76.2|https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-64bit.tar.gz|bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf|tgz|trivy"
"osv-scanner-2.7.1|https://github.com/google/osv-scanner/releases/download/v2.7.1/osv-scanner_linux_amd64|fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8|bin|osv-scanner"
"syft-1.57.2|https://github.com/anchore/syft/releases/download/v1.57.2/syft_1.57.2_linux_amd64.tar.gz|ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b|tgz|syft"
"cosign-2.6.6|https://github.com/sigstore/cosign/releases/download/v2.6.6/cosign-linux-amd64|5fa3aa8eb78b8bdb29f129ee080a7581b411fa2240e270174f8b0ce18ef78905|bin|cosign"
"cargo-cyclonedx-0.5.10|https://github.com/CycloneDX/cyclonedx-rust-cargo/releases/download/cargo-cyclonedx-0.5.10/cargo-cyclonedx-x86_64-unknown-linux-gnu.tar.xz|2e4ef64a53c0a38d4b7d805c593b5f47ecd29821e98d81e484d03abaa0edb95f|txz-strip1|cargo-cyclonedx"
"codeql-2.27.6|https://github.com/github/codeql-action/releases/download/codeql-bundle-v2.27.6/codeql-bundle-linux64.tar.gz|89824352b54c92eaff54dfcd27cfada6cb579a4c09d6668eba01a32d5a63745d|tgz|codeql/codeql"
)

install_pin() {  # dir|url|sha|kind|relbin -> 0 when $OPT/dir/relbin is there and its archive digest matched
  local dir url sha kind rel; IFS='|' read -r dir url sha kind rel <<< "$1"
  local D=$OPT/$dir; [ -x "$D/$rel" ] && [ "$(cat "$D/.sha256" 2>/dev/null)" = "$sha" ] && return 0
  local W; W=$(mktemp -d "$OPT/.dl.XXXXXX") || return 1
  curl -fsSL --retry 3 --max-time 1800 -o "$W/a" "$url" || { rm -rf "$W"; echo "DOWNLOAD-FAILED $dir"; return 1; }
  local got; got=$(sha256sum < "$W/a" | cut -d' ' -f1)
  [ "$got" = "$sha" ] || { rm -rf "$W"; echo "SHA256-MISMATCH $dir got=$got want=$sha"; return 1; }
  mkdir -p "$W/x"
  case $kind in
    tgz) tar -xzf "$W/a" -C "$W/x" || { rm -rf "$W"; return 1; };;
    txz-strip1) tar -xJf "$W/a" -C "$W/x" --strip-components=1 || { rm -rf "$W"; return 1; };;
    bin) cp "$W/a" "$W/x/$rel" && chmod 755 "$W/x/$rel";;
  esac
  [ -x "$W/x/$rel" ] || { rm -rf "$W"; echo "NO-BINARY $dir/$rel"; return 1; }
  echo "$sha" > "$W/x/.sha256"; rm -rf "$D"; mv "$W/x" "$D"; rm -rf "$W"; echo "INSTALLED $dir (sha256 $sha)"
}

stage_locks() {  # the shipped lockfiles named by security.yml (lockstep with the workflow) -> $A/locks; sets NLOCK MINPKG
  local out; out=$(python3 - "$R/.github/workflows/security.yml" <<'PY'
import sys, yaml
j = (yaml.safe_load(open(sys.argv[1])) or {})['jobs']['dependency-scan']['env']
print(' '.join(str(j['LOCKFILES']).split())); print(int(j['MIN_PACKAGES']))
PY
) || return 1
  LOCKS=$(echo "$out" | sed -n 1p); MINPKG=$(echo "$out" | sed -n 2p); NLOCK=0
  rm -rf "$A/locks"; mkdir -p "$A/locks"
  for f in $LOCKS; do
    [ -f "$R/$f" ] || { echo "LOCKFILE-MISSING $f: the scan cannot cover that component"; return 1; }
    mkdir -p "$A/locks/$(dirname "$f")"; cp "$R/$f" "$A/locks/$f"; NLOCK=$((NLOCK + 1))
  done
  [ "$NLOCK" -gt 0 ] && [ "${MINPKG:-0}" -gt 0 ]
}

# newcrit <baseline.tsv> <out.tsv> <shipped-allowlist|-> <sarif>...: high/critical results (security-severity >= 7.0)
# vs the baseline's (rule, path) counts. A result past its (rule, path) baseline count is NEW, then classed (observer
# ruling 12 Dec):
#   NEW-BLOCK   blocks: Rust outside tests/; Rust in tests/ whose dataflow SOURCE line reads a real secret source
#               (env, SSM, the vault, a key file; matched by SECRET_SRC below, fail closed); JS/TS in the shipped allowlist
#   NEW-MINOR   Rust in a tests/*.rs file whose source is not a secret source (one MINOR line each, non-blocking)
#   NEW-REPORT  JS/TS outside the shipped allowlist (report only)
# Writes <out.tsv> (NEW-BLOCK, NEW-MINOR, NEW-REPORT, then EARLIER, each with the file's last commit as its owner).
# Exit 0 = no NEW-BLOCK, 3 = NEW-BLOCK found, anything else = could not look (a python crash exits 1).
newcrit() {
  python3 - "$R" "$@" <<'PY'
import json, os, re, sys, subprocess, collections
R, bl, out, allow, sarifs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
SECRET_SRC = re.compile(r'env::var|var_os\(|std::env|ssm|vault|\.pem\b|\.key\b|key_?file|read_to_string\(|fs::read\(|'
                        r'from_env|getenv|secret_?manager|keyring', re.I)
base = collections.Counter()
for l in open(bl):
    if l.startswith('#') or not l.strip(): continue
    rule, path, n = l.rstrip('\n').split('\t'); base[(rule, path)] += int(n)
shipped = None
if allow != '-':
    shipped = {l.strip() for l in open(allow) if l.strip() and not l.startswith('#')}
def sev(x):
    try: x = float(x)
    except (TypeError, ValueError): return None
    return 'critical' if x >= 9.0 else ('high' if x >= 7.0 else None)
def line_of(p, n):
    try: return open(os.path.join(R, p), errors='replace').read().splitlines()[n - 1]
    except Exception: return ''
hits = collections.defaultdict(list)
for sf in sarifs:
    d = json.load(open(sf))
    for run in d.get('runs') or []:
        lang = ((run.get('automationDetails') or {}).get('id') or 'language:?').split('language:')[-1].split('/')[0]
        rs = {r['id']: r for r in ((run.get('tool') or {}).get('driver') or {}).get('rules') or []}
        for res in run.get('results') or []:
            rid = res.get('ruleId'); s = sev(((rs.get(rid) or {}).get('properties') or {}).get('security-severity'))
            if not s: continue
            loc = ((res.get('locations') or [{}])[0].get('physicalLocation') or {})
            path = (loc.get('artifactLocation') or {}).get('uri', '?'); line = (loc.get('region') or {}).get('startLine', 0)
            src = ''
            for fl in (res.get('codeFlows') or [])[:1]:
                for tf in (fl.get('threadFlows') or [])[:1]:
                    sl = ((tf.get('locations') or [{}])[0].get('location') or {}).get('physicalLocation') or {}
                    src = line_of((sl.get('artifactLocation') or {}).get('uri', ''), (sl.get('region') or {}).get('startLine', 0))
            hits[(rid, path)].append((s, line, lang, src or line_of(path, line)))
def own(p):
    try: return subprocess.run(['git', '-C', R, 'log', '-1', '--format=%h %an: %s', '--', p], capture_output=True, text=True, timeout=30).stdout.strip()[:90]
    except Exception: return '?'
def klass(lang, path, src):
    if lang == 'rust':
        if '/tests/' in path and not SECRET_SRC.search(src): return 'NEW-MINOR'
        return 'NEW-BLOCK'
    if shipped is None: return 'NEW-REPORT'
    return 'NEW-BLOCK' if path in shipped else 'NEW-REPORT'
res = collections.defaultdict(list)
for k, xs in sorted(hits.items()):
    extra = max(len(xs) - base.get(k, 0), 0)
    xs = sorted(xs, key=lambda t: t[1])
    for i, (s, line, L, src) in enumerate(xs):
        c = klass(L, k[1], src) if i >= len(xs) - extra else 'EARLIER'
        res[c].append((s, k[0], k[1], line, L, src.strip()[:80]))
with open(out, 'w') as f:
    f.write('class\tseverity\trule\tpath:line\tlanguage\tlast_commit_on_file(owner)\tsource_line\n')
    for cls in ('NEW-BLOCK', 'NEW-MINOR', 'NEW-REPORT', 'EARLIER'):
        for s, rid, p, line, L, src in res[cls]: f.write(f'{cls}\t{s}\t{rid}\t{p}:{line}\t{L}\t{own(p)}\t{src}\n')
n = {c: len(res[c]) for c in ('NEW-BLOCK', 'NEW-MINOR', 'NEW-REPORT', 'EARLIER')}
print(f"codeql high/critical: NEW-BLOCK={n['NEW-BLOCK']} NEW-MINOR={n['NEW-MINOR']} NEW-REPORT={n['NEW-REPORT']} EARLIER={n['EARLIER']} (list {out})")
for s, rid, p, line, L, src in res['NEW-BLOCK'][:12]: print(f"  NEW-BLOCK {s} {rid} {p}:{line}")
for s, rid, p, line, L, src in res['NEW-MINOR'][:12]: print(f"  NEW-MINOR {s} {rid} {p}:{line}")
sys.exit(3 if res['NEW-BLOCK'] else 0)  # 3, not 1: a python crash also exits 1 and must not read as a block
PY
}

# shipped_js <out>: the hand-written JS/TS/HTML the .deb ships, derived from what scripts/build-sampleci-package.sh and
# the rust-embed folder put in it (observer ruling 12 Dec). Every web OUTPUT the package takes is mapped to its tracked
# SOURCE dir; an output this map does not know fails the derivation (exit 2), so a new shipped web dir cannot slip past.
# Compiled output (dart2js main.dart.js, *.min.js, anything under build/) is never source, and the files the package
# script deletes from the books (rm -f .../_brand/<f>) are left out.
shipped_js() {
  python3 - "$R" "$1" <<'PY'
import os, re, subprocess, sys
R, out = sys.argv[1:3]
pkg = open(f'{R}/scripts/build-sampleci-package.sh', errors='replace').read()
outputs = set()
for m in re.finditer(r'cp -r "\$ROOT_DIR/([^"]+?)/?(?:\.)?"\s', pkg): outputs.add(m.group(1).rstrip('/.'))
for m in re.finditer(r'(?m)^\s*[A-Z_]+_WEB_DIR="\$ROOT_DIR/([^"]+)"', pkg): outputs.add(m.group(1))
for f in subprocess.run(['git', '-C', R, 'ls-files', 'backend/crates/*.rs'], capture_output=True, text=True).stdout.split():
    for m in re.finditer(r'#\[folder\s*=\s*"([^"]+)"\]', open(f'{R}/{f}', errors='replace').read()):
        # rust-embed resolves a relative folder from the crate root (CARGO_MANIFEST_DIR), not from the source file
        crate = os.path.dirname(f)
        while crate and not os.path.isfile(f'{R}/{crate}/Cargo.toml'): crate = os.path.dirname(crate)
        outputs.add(os.path.normpath(os.path.join(crate, m.group(1))))
outputs = {o for o in outputs if re.search(r'build/web$|/book$', o)}
src, unknown = set(), []
for o in sorted(outputs):
    m = re.fullmatch(r'(.+)/build/web', o)
    b = re.fullmatch(r'docs/([^/]+)/book', o)
    if m: src.add(m.group(1) + '/web')
    elif b: src.update({f'docs/{b.group(1)}/src', f'docs/{b.group(1)}/theme', '_brand'})
    else: unknown.append(o)
if unknown or not outputs:
    print(f'SHIPPED-JS-DERIVATION-FAILED unknown={unknown} outputs={sorted(outputs)}'); sys.exit(2)
dropped = set(re.findall(r'rm -f "\$\{ROOT_DIR:\?\}/docs/\$b/book/_brand/([A-Za-z0-9_.-]+)"', pkg))
files = subprocess.run(['git', '-C', R, 'ls-files', '--'] + sorted(src), capture_output=True, text=True).stdout.split()
keep = [f for f in files if re.search(r'\.(m?js|ts|tsx|jsx|html?|hbs)$', f) and not re.search(r'(^|/)build/|\.min\.js$|main\.dart\.js$', f)
        and not (f.startswith('_brand/') and os.path.basename(f) in dropped)]
open(out, 'w').write('# shipped hand-written JS/TS/HTML, derived from scripts/build-sampleci-package.sh + rust-embed\n' +
                     f'# outputs: {" ".join(sorted(outputs))}\n# sources: {" ".join(sorted(src))}\n# dropped by the package: {" ".join(sorted(dropped)) or "-"}\n' +
                     '\n'.join(keep) + '\n')
print(f'SHIPPED-JS files={len(keep)} sources={",".join(sorted(src))}')
sys.exit(0 if keep else 2)
PY
}

case $STEP in
# ------------------------------------------------------------------------------------------------ tools
tools)
  mkdir -p "$OPT" || v FAIL 0 reason=opt-dir 2
  n=0; for p in "${PINS[@]}"; do install_pin "$p" && n=$((n + 1)); done
  "$T_TRIVY" --version 2>&1 | head -n 1; "$T_OSV" --version 2>&1 | head -n 1; "$T_SYFT" version 2>&1 | grep -m1 '^Version'
  "$T_COSIGN" version 2>&1 | grep -m1 GitVersion; "$T_CDXD/cargo-cyclonedx" cyclonedx --version 2>&1 | head -n 1
  "$T_CODEQL" version --format=terse 2>&1 | head -n 1; cargo audit --version 2>&1 | head -n 1; dart --version 2>&1 | head -n 1
  [ $n = ${#PINS[@]} ] && v PASS "$n" "tools=$n/${#PINS[@]} (sha256-pinned)"
  v FAIL "$n" "tools=$n/${#PINS[@]}" ;;

# ------------------------------------------------------------------------------------------------ trivy (security.yml dependency-scan)
trivy)
  stage_locks || v FAIL 0 reason=stage-lockfiles 2
  mkdir -p "$A/canary"
  # Oracle (as security.yml): two crate versions with known advisories (CVE-2022-24713 HIGH, CVE-2021-25900 CRITICAL).
  printf '%s\n' 'version = 3' '' '[[package]]' 'name = "canary"' 'version = "0.1.0"' \
    'dependencies = ["regex", "smallvec"]' '' '[[package]]' 'name = "regex"' 'version = "1.5.4"' \
    'source = "registry+https://github.com/rust-lang/crates.io-index"' '' '[[package]]' 'name = "smallvec"' \
    'version = "1.6.0"' 'source = "registry+https://github.com/rust-lang/crates.io-index"' > "$A/canary/Cargo.lock"
  TC="--cache-dir $OPT/trivy-cache --quiet --scanners vuln --exit-code 0"
  "$T_TRIVY" fs $TC --list-all-pkgs --format json --output "$A/trivy-locks.json" "$A/locks"; r1=$?
  "$T_TRIVY" fs $TC --severity CRITICAL,HIGH --format json --output "$A/trivy-canary.json" "$A/canary"; r2=$?
  "$T_TRIVY" fs $TC --severity CRITICAL,HIGH --format table --output "$A/trivy-table.txt" "$A/locks"
  "$T_TRIVY" fs $TC --severity CRITICAL,HIGH --format sarif --output "$A/trivy-results.sarif" "$A/locks"
  [ $r1 = 0 ] && [ $r2 = 0 ] || v FAIL 0 "reason=trivy-rc locks=$r1 canary=$r2" 2
  out=$(LOCKFILE_COUNT=$NLOCK MIN_PACKAGES=$MINPKG python3 - "$A" <<'PY'
import json, os, sys
A = sys.argv[1]
d = json.load(open(f"{A}/trivy-locks.json")); r = d.get("Results") or []
want = int(os.environ["LOCKFILE_COUNT"]); pkgs = sum(len(x.get("Packages") or []) for x in r)
vulns = [(x.get("Target"), v) for x in r for v in (x.get("Vulnerabilities") or [])]
sev = {}
for _, v in vulns: sev[v.get("Severity")] = sev.get(v.get("Severity"), 0) + 1
print(f"targets={len(r)} of {want} lockfiles, packages={pkgs}, vulnerabilities={len(vulns)} {sev}")
c = json.load(open(f"{A}/trivy-canary.json"))
got = {v["VulnerabilityID"] for x in c.get("Results") or [] for v in x.get("Vulnerabilities") or []}
print(f"canary caught: {sorted(got)}")
for t, v in sorted(vulns, key=lambda tv: (tv[1].get("Severity") != "CRITICAL", tv[1].get("PkgName", "")))[:15]:
    if v.get("Severity") in ("CRITICAL", "HIGH"):
        print(f"  {v.get('Severity')} {v.get('VulnerabilityID')} {v.get('PkgName')} {v.get('InstalledVersion')} -> {v.get('FixedVersion') or 'no fix'} ({t})")
bad = []
if len(r) != want: bad.append(f"trivy reported {len(r)} targets for {want} lockfiles")
if pkgs < int(os.environ["MIN_PACKAGES"]): bad.append(f"only {pkgs} packages parsed (floor {os.environ['MIN_PACKAGES']})")
if not {"CVE-2022-24713", "CVE-2021-25900"} <= got: bad.append("the canary's known advisories were NOT reported: the scanner or its database is blind")
for b in bad: print(f"BLIND: {b}")
print(f"RESULT {'BLIND' if bad else 'LOOKED'} {pkgs} {sev.get('CRITICAL', 0)} {sev.get('HIGH', 0)}")
PY
); echo "$out" | grep -v '^RESULT '
  set -- $(echo "$out" | grep '^RESULT '); st=${2:-BLIND}; np=${3:-0}
  [ "$st" = LOOKED ] && v PASS "$np" "packages=$np lockfiles=$NLOCK canary=2/2 CRITICAL=${4:-?} HIGH=${5:-?} (findings listed, not gating, as security.yml exit-code 0)"
  v FAIL "$np" "reason=scan-blind lockfiles=$NLOCK" ;;

# ------------------------------------------------------------------------------------------------ SPDX SBOM (security.yml, syft)
spdx)
  stage_locks || v FAIL 0 reason=stage-lockfiles 2
  "$T_SYFT" scan "dir:$A/locks" -q -o "spdx-json=$A/sampleci-components.spdx.json" || v FAIL 0 reason=syft-rc 2
  out=$(python3 - "$A/sampleci-components.spdx.json" "$MINPKG" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); floor = int(sys.argv[2]); bad = []
if not str(d.get("spdxVersion", "")).startswith("SPDX-2."): bad.append(f"spdxVersion={d.get('spdxVersion')}")
for k in ("SPDXID", "name", "documentNamespace", "creationInfo"):
    if not d.get(k): bad.append(f"no {k}")
p = d.get("packages") or []
noname = [x for x in p if not x.get("name") or not x.get("SPDXID")]
nover = [x for x in p if not x.get("versionInfo")]
purl = [x for x in p if any(r.get("referenceType") == "purl" for r in x.get("externalRefs") or [])]
if len(p) < floor: bad.append(f"only {len(p)} packages (floor {floor})")
if noname: bad.append(f"{len(noname)} packages without name/SPDXID")
if len(nover) > len(p) // 100: bad.append(f"{len(nover)} packages without versionInfo")
if not d.get("relationships"): bad.append("no relationships")
print(f"spdx {d.get('spdxVersion')} packages={len(p)} with-purl={len(purl)} without-version={len(nover)} relationships={len(d.get('relationships') or [])}")
for b in bad: print(f"INVALID: {b}")
print(f"RESULT {'BAD' if bad else 'OK'} {len(p)}")
PY
); echo "$out" | grep -v '^RESULT '; set -- $(echo "$out" | grep '^RESULT ')
  [ "${2:-BAD}" = OK ] && v PASS "${3:-0}" "spdx-packages=${3:-0} floor=$MINPKG file=sampleci-components.spdx.json"
  v FAIL "${3:-0}" reason=spdx-invalid ;;

# ------------------------------------------------------------------------------------------------ CycloneDX SBOMs (security.yml sbom)
cdx)
  M=$(mktemp); touch "$M"; rm -rf "$A/cdx"; mkdir -p "$A/cdx"
  ( cd "$R/backend" && PATH="$T_CDXD:$PATH" cargo cyclonedx --all --format json -q && PATH="$T_CDXD:$PATH" cargo cyclonedx --all --format xml -q ) > "$A/cdx.out" 2>&1; rc=$?
  tail -n 5 "$A/cdx.out"
  # cargo-cyclonedx writes beside each crate's Cargo.toml: move them out so the checkout stays clean
  ( cd "$R/backend" && find . -path ./target -prune -o \( -name '*.cdx.json' -o -name '*.cdx.xml' \) -newer "$M" -print0 | xargs -0 -r cp --parents -t "$A/cdx/" && \
    find . -path ./target -prune -o \( -name '*.cdx.json' -o -name '*.cdx.xml' \) -newer "$M" -print0 | xargs -0 -r rm -f ); rm -f "$M"
  [ $rc = 0 ] || v FAIL 0 "reason=cargo-cyclonedx-rc=$rc" 2
  nm=$(cd "$R/backend" && cargo metadata --no-deps --format-version 1 --locked 2>/dev/null | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["workspace_members"]))')
  out=$(python3 - "$A/cdx" "${nm:-0}" <<'PY'
import json, sys, os, xml.etree.ElementTree as ET
root, want = sys.argv[1], int(sys.argv[2]); js, xs, bad, comps = [], [], [], 0
for dp, _, fs in os.walk(root):
    for f in fs:
        p = os.path.join(dp, f)
        if f.endswith('.cdx.json'): js.append(p)
        elif f.endswith('.cdx.xml'): xs.append(p)
for p in js:
    d = json.load(open(p))
    if d.get('bomFormat') != 'CycloneDX' or not str(d.get('specVersion', '')).startswith('1.'): bad.append(f"{p}: bomFormat/specVersion")
    if not ((d.get('metadata') or {}).get('component') or {}).get('name'): bad.append(f"{p}: no metadata.component.name")
    comps += len(d.get('components') or [])
for p in xs:
    try:
        t = ET.parse(p).getroot()
        if not t.tag.endswith('}bom'): bad.append(f"{p}: root {t.tag}")
    except ET.ParseError as e: bad.append(f"{p}: {e}")
if len(js) != want: bad.append(f"{len(js)} JSON SBOMs for {want} workspace members")
if len(xs) != want: bad.append(f"{len(xs)} XML SBOMs for {want} workspace members")
if comps == 0: bad.append("no components in any SBOM")
print(f"cyclonedx json={len(js)} xml={len(xs)} members={want} components(total, per-crate)={comps}")
for b in bad[:12]: print(f"INVALID: {b}")
print(f"RESULT {'BAD' if bad else 'OK'} {len(js)}")
PY
); echo "$out" | grep -v '^RESULT '; set -- $(echo "$out" | grep '^RESULT ')
  [ "${2:-BAD}" = OK ] && [ "${3:-0}" -gt 0 ] && v PASS "${3:-0}" "cdx-sboms=${3:-0} json+xml, one per workspace member"
  v FAIL "${3:-0}" reason=cdx-invalid ;;

# ------------------------------------------------------------------------------------------------ cosign, EPHEMERAL key (observer ruling b)
cosign)
  mapfile -t F < <(find "$A" -maxdepth 4 -type f \( -name '*.spdx.json' -o -name '*.cdx.json' -o -name 'trivy-locks.json' \) | sort)
  [ ${#F[@]} -gt 0 ] || v FAIL 0 "reason=nothing-to-sign(spdx/cdx/trivy steps made no files)" 2
  K=$(mktemp -d) || v FAIL 0 reason=mktemp 2
  trap 'rm -rf "$K"' EXIT
  export COSIGN_PASSWORD; COSIGN_PASSWORD=$(head -c 32 /dev/urandom | base64)
  ( cd "$K" && "$T_COSIGN" generate-key-pair --output-key-prefix buildcheck ) > "$K/gen.out" 2>&1 || { cat "$K/gen.out"; v FAIL 0 reason=keygen 2; }
  mkdir -p "$A/sig"; s=0; ok=0; neg=0
  for f in "${F[@]}"; do
    b=$(echo "${f#$A/}" | tr '/' '_')
    "$T_COSIGN" sign-blob --yes --key "$K/buildcheck.key" --tlog-upload=false --output-signature "$A/sig/$b.sig" "$f" > "$K/s.out" 2>&1 && s=$((s + 1)) || { tail -n 3 "$K/s.out"; continue; }
    "$T_COSIGN" verify-blob --key "$K/buildcheck.pub" --insecure-ignore-tlog=true --signature "$A/sig/$b.sig" "$f" > "$K/v.out" 2>&1 && ok=$((ok + 1)) || tail -n 3 "$K/v.out"
    # oracle: the same signature over a one-byte-changed copy must be refused
    cp "$f" "$K/t"; printf 'x' >> "$K/t"
    "$T_COSIGN" verify-blob --key "$K/buildcheck.pub" --insecure-ignore-tlog=true --signature "$A/sig/$b.sig" "$K/t" > /dev/null 2>&1 || neg=$((neg + 1))
  done
  cp "$K/buildcheck.pub" "$A/sig/ephemeral.pub"; rm -rf "$K"; trap - EXIT; unset COSIGN_PASSWORD
  [ -d "$K" ] && v FAIL "$s" reason=key-dir-not-removed
  echo "cosign signed=$s verified=$ok tamper-refused=$neg of ${#F[@]}; ephemeral key dir removed; public key kept as sig/ephemeral.pub; no transparency-log upload"
  [ $s = ${#F[@]} ] && [ $ok = $s ] && [ $neg = $s ] && v PASS "$s" "signed=$s verified=$ok tamper-refused=$neg (ephemeral key, deleted)"
  v FAIL "$s" "signed=$s verified=$ok tamper-refused=$neg of ${#F[@]}" ;;

# ------------------------------------------------------------------------------------------------ cargo audit (ci-nightly.yml audit: its own step text)
audit)
  mkdir -p "$A/audit"
  python3 - "$R/.github/workflows/ci-nightly.yml" "$A/audit" <<'PY' || v FAIL 0 reason=step-text-missing 2
import sys, yaml
st = {s.get('name'): s.get('run') for s in yaml.safe_load(open(sys.argv[1]))['jobs']['audit']['steps']}
a, b = st.get('cargo audit'), st.get('Assert the advisory scan ACTUALLY RAN')
if not a or not b: sys.exit(1)
open(sys.argv[2] + '/scan.sh', 'w').write(a); open(sys.argv[2] + '/assert.sh', 'w').write(b)
PY
  ( cd "$R/backend" && RUNNER_TEMP="$A/audit" bash -e "$A/audit/scan.sh" ) > "$A/audit/run.out" 2>&1; r1=$?
  ( RUNNER_TEMP="$A/audit" bash "$A/audit/assert.sh" ) 2>&1 | tail -n 3; r2=${PIPESTATUS[0]}
  grep -E '^(Crate|Version|Title|ID|warning|error):?' "$A/audit/run.out" | head -n 20
  n=$(sed 's/\x1b\[[0-9;]*m//g' "$A/audit/cargo-audit.log" 2>/dev/null | grep -oE '\(([0-9]+) crate dependencies\)' | grep -oE '[0-9]+' | head -n 1)
  [ $r1 = 0 ] && [ $r2 = 0 ] && [ "${n:-0}" -gt 0 ] && v PASS "$n" "crate-dependencies=$n advisories=0 (ci-nightly ignore list)"
  v FAIL "${n:-0}" "audit-rc=$r1 scan-ran-rc=$r2" ;;

# ------------------------------------------------------------------------------------------------ FIPS (ci-nightly.yml fips-check, the OpenSSL half made gating)
fips)
  cd "$R/backend" || v FAIL 0 reason=cd 2
  # L6 15 Dec (optimiser): stdout only. Under 2>&1 cargo's "Blocking waiting for file lock on package cache" came first and the
  # case below graded a lock wait as FAIL. A tree that could not be read is exit 2 (could not look), never FAIL or PASS.
  fe=$(mktemp); pt=$(cargo tree --locked -p sample_project-api -e normal -i aws-lc-fips-sys 2>"$fe"); prc=$?
  pos=$(printf '%s\n' "$pt" | head -n 1)
  # aws-lc-fips-sys absent ("did not match any packages") is a real FIPS FAIL: pos stays empty and the case below grades it.
  # rc 0 + empty stdout + "nothing to print": the crate is in the workspace lock but not under sample_project-api (optimiser 15 Dec,
  # measured): the real regression this step exists for, so FAIL too.
  if { [ $prc != 0 ] && grep -q 'did not match any packages' "$fe"; } || { [ $prc = 0 ] && [ -z "$pos" ] && grep -q 'nothing to print' "$fe"; }; then pos=""; elif [ $prc != 0 ] || [ -z "$pos" ]; then echo "FIPS-TREE-COULD-NOT-LOOK rc=$prc"; grep -vE '^\s*(Blocking|Updating|Downloading|Locking)' "$fe" | tail -n 5; rm -f "$fe"; v COULD-NOT-LOOK 0 "reason=FIPS-TREE-COULD-NOT-LOOK rc=$prc" 2; fi
  echo "positive: sample_project-api -> ${pos:-NOTHING}"
  # The normal+build tree of every workspace member, all features: which members reach openssl-sys?
  ht=$(cargo tree --locked --workspace --all-features -e normal,build -i openssl-sys --prefix none 2>"$fe"); hrc=$?
  # openssl-sys absent from the whole tree makes cargo tree -i fail with "did not match any packages": that is a clean tree, not a failure to look
  if [ $hrc != 0 ] && ! grep -q 'did not match any packages' "$fe"; then echo "FIPS-TREE-COULD-NOT-LOOK openssl-sys rc=$hrc"; grep -vE '^\s*(Blocking|Updating|Downloading|Locking)' "$fe" | tail -n 5; rm -f "$fe"; v COULD-NOT-LOOK 0 "reason=FIPS-TREE-COULD-NOT-LOOK-openssl rc=$hrc" 2; fi
  rm -f "$fe"
  hits=$(printf '%s\n' "$ht" | grep -E ' \(/' | sed 's/ (.*//; s/ v[0-9].*//' | sort -u)
  # ALLOW: sample_project-model-cli is the offline vendor-side model-signing CLI; scripts/build-sampleci-package.sh does not ship it.
  ALLOW='^sample_project-model-cli$'
  bad=$(echo "$hits" | grep -v '^$' | grep -vE "$ALLOW")
  nm=$(cargo metadata --no-deps --format-version 1 --locked 2>/dev/null | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["workspace_members"]))')
  echo "openssl-sys reached (normal/build, all features) by: $(echo $hits | tr ' ' ',') ; allowed: sample_project-model-cli (offline signing CLI, not shipped)"
  cargo tree --locked -p sample_project-api -e normal -i aws-lc-sys --prefix none 2>/dev/null | head -n 1 | sed 's/^/INFO aws-lc-sys also present (feature unification; FIPS selected at compile time): /'
  case "$pos" in aws-lc-fips-sys*) ;; *) v FAIL "${nm:-0}" "reason=aws-lc-fips-sys-NOT-in-sample_project-api-tree";; esac
  [ -z "$bad" ] && [ "${nm:-0}" -gt 0 ] && v PASS "$nm" "members=$nm aws-lc-fips-sys=present openssl-sys=only-allowed($(echo $hits | tr ' ' ','))"
  v FAIL "${nm:-0}" "reason=openssl-sys-in:$(echo $bad | tr ' ' ',')" ;;

# ------------------------------------------------------------------------------------------------ osv-scanner (supply-chain-nightly.yml osv-scan)
osv)
  "$T_OSV" scan source --recursive --format json --output "$A/osv.json" "$R" > "$A/osv.out" 2>&1; rc=$?
  tail -n 3 "$A/osv.out"
  out=$(python3 - "$A/osv.json" <<'PY'
import json, sys
try: d = json.load(open(sys.argv[1]))
except Exception as e: print(f"RESULT BAD 0 0 0 ({e})"); sys.exit()
res = d.get('results') or []; pk = 0; vul = {}; srcs = []
for r in res:
    srcs.append(r.get('source', {}).get('path', '?'))
    for p in r.get('packages') or []:
        pk += 1
        for v in p.get('vulnerabilities') or []: vul[v.get('id')] = p.get('package', {}).get('name')
print(f"osv sources-with-findings={len(res)} vulnerable-packages={pk} distinct-advisories={len(vul)}")
for i, (k, n) in enumerate(sorted(vul.items())):
    if i < 12: print(f"  {k} {n}")
print(f"RESULT OK {len(res)} {pk} {len(vul)}")
PY
); echo "$out" | grep -v '^RESULT '; set -- $(echo "$out" | grep '^RESULT ')
  ns=$(grep -cE '^Scanned .* file and found [0-9]+ package' "$A/osv.out"); np=$(grep -oE 'found [0-9]+ package' "$A/osv.out" | awk '{s+=$2} END{print s+0}')
  echo "osv lockfiles-scanned=$ns packages-scanned=$np rc=$rc (0 none, 1 findings, 128 no packages)"
  { [ $rc = 0 ] || [ $rc = 1 ]; } && [ "$np" -gt 0 ] && [ "${2:-BAD}" = OK ] && v PASS "$np" "lockfiles=$ns packages=$np advisories=${5:-?} (advisory, as supply-chain-nightly continue-on-error)"
  v FAIL "$np" "reason=osv-rc=$rc-or-nothing-scanned" ;;

# ------------------------------------------------------------------------------------------------ dart format (ci-nightly.yml dart-format, advisory baseline)
dartfmt)
  dart format --output=none --set-exit-if-changed frontend packages/sampleci_core > "$A/dartfmt.out" 2>&1; rc=$?
  s=$(grep -E '^Formatted [0-9]+ files? \([0-9]+ changed\)' "$A/dartfmt.out" | tail -n 1); echo "${s:-no summary line}"
  n=$(echo "$s" | grep -oE '^Formatted [0-9]+' | grep -oE '[0-9]+'); c=$(echo "$s" | grep -oE '\([0-9]+ changed' | grep -oE '[0-9]+')
  grep '^Changed ' "$A/dartfmt.out" | head -n 5
  { [ $rc = 0 ] || [ $rc = 1 ]; } && [ "${n:-0}" -gt 0 ] && v PASS "$n" "files=$n would-change=${c:-?} (advisory baseline as ci-nightly: drift is listed, not gating)"
  v FAIL "${n:-0}" "reason=dart-format-rc=$rc-or-0-files" ;;

# ------------------------------------------------------------------------------------------------ CodeQL, Rust (GATING; observer ruling 12 Dec)
# Like-for-like with .github/workflows/codeql.yml: language rust, build-mode none, the chunks codeql-chunk-plan.py makes
# (CODEQL_CHUNKS / CODEQL_SPLIT read from the workflow), .github/codeql/codeql-config.yml plus that chunk's paths, the
# security-and-quality suite, category /language:rust/chunk-<id>. The verdict is judged against codeql-baseline.tsv
# (rule, path, count of every CodeQL alert of any state created up to the last CI analysis, 2026-12-11T08:25:45Z): a
# high/critical result whose (rule, path) count exceeds the baseline count is NEW and FAILS. No credential, no upload.
codeql|codeqlpart)
  PART=${BUILDCHECK_CODEQL_PART:-}; JOIN=${BUILDCHECK_CODEQL_JOIN:-}
  if [ $STEP = codeqlpart ]; then [ -n "$PART" ] && [ -z "$JOIN" ] || v FAIL 0 "reason=codeqlpart-needs-BUILDCHECK_CODEQL_PART-alone" 2
  else [ -z "$PART" ] || v FAIL 0 "reason=a-part-has-no-verdict(use codeqlpart)" 2; fi
  CQ=$T_CODEQL; TH=${BUILDCHECK_CODEQL_THREADS:-16}; mkdir -p "$A/codeql"; C=$A/codeql; BL=$(dirname "$0")/codeql-baseline.tsv
  [ -s "$BL" ] || v FAIL 0 "reason=no-baseline($BL)" 2
  python3 - "$R" "$C" <<'PY' > "$C/plan.out" 2>&1 || { tail -n 5 "$C/plan.out"; v FAIL 0 reason=chunk-plan 2; }
import json, subprocess, sys, yaml
R, C = sys.argv[1:3]
wf = yaml.safe_load(open(f'{R}/.github/workflows/codeql.yml'))
env = wf.get('env') or {}
n = str(env['CODEQL_CHUNKS']); split = str(env.get('CODEQL_SPLIT') or '').split()
args = ['python3', f'{R}/.github/codeql/codeql-chunk-plan.py', 'matrix', '--chunks', n] + sum((['--split', s] for s in split), [])
m = json.loads(subprocess.run(args, cwd=R, capture_output=True, text=True, check=True).stdout)
base = yaml.safe_load(open(f'{R}/.github/codeql/codeql-config.yml')) or {}
ids = []
for ch in m['include']:
    cfg = dict(base); cfg['queries'] = [{'uses': 'security-and-quality'}]
    p = ch['paths']; cfg['paths'] = p.split() if isinstance(p, str) else list(p)
    yaml.safe_dump(cfg, open(f"{C}/chunk-{ch['id']}.yml", 'w')); ids.append(str(ch['id']))
print('CHUNKS ' + ' '.join(ids))
PY
  CH=$(grep '^CHUNKS ' "$C/plan.out" | cut -d' ' -f2-); [ -n "$CH" ] || v FAIL 0 reason=no-chunks 2
  if [ -n "$PART" ]; then case " $CH " in *" $PART "*) CH=$PART ;; *) v FAIL 0 "reason=no-chunk-$PART-in-the-plan($CH)" 2 ;; esac; fi
  tot=0; fails=""; sarifs=""; rm -f "$C"/rust-*.sarif "$C"/part-*.tsv "$C/high-critical-rust.tsv"   # never grade a stale file from an earlier run
  for id in $CH; do
    if [ -n "$JOIN" ]; then # the part's own line must say: this head, this chunk, this chunk's plan, some source files, this very result file
      nf=""; for m in $(find "$JOIN" -name "part-$id.tsv" -type f | sort -V); do sf=$(dirname "$m")/rust-$id.sarif; [ -s "$sf" ] || continue
        IFS=$'\t' read -r mh mi mp mn ms < "$m"
        [ "$mh" = "$H" ] && [ "$mi" = "$id" ] && [ "$mp" = "$(sha256sum < "$C/chunk-$id.yml" | cut -d' ' -f1)" ] && [ "$ms" = "$(sha256sum < "$sf" | cut -d' ' -f1)" ] || continue
        case $mn in ''|*[!0-9]*) continue ;; esac; nf=$mn; cp "$sf" "$C/rust-$id.sarif"; done
      [ -n "$nf" ] || { echo "codeql rust chunk $id: NO RESULT from its job (missing, cut off, of another head, or changed)"; fails="$fails part-$id-missing"; continue; }
    else
    db=$C/db-rust-$id; rm -rf "$db"
    "$CQ" database create "$db" --language=rust --build-mode=none --source-root="$R" --codescanning-config="$C/chunk-$id.yml" --threads=$TH --quiet > "$C/create-rust-$id.out" 2>&1 || { tail -n 5 "$C/create-rust-$id.out"; fails="$fails create-$id"; continue; }
    nf=$(python3 -c 'import zipfile,sys; w=sys.argv[2].strip("/")+"/backend/crates/"; print(sum(1 for n in zipfile.ZipFile(sys.argv[1]).namelist() if not n.endswith("/") and n.lstrip("/").startswith(w)))' "$db/src.zip" "$R" 2>/dev/null)
    "$CQ" database analyze "$db" --format=sarif-latest --output="$C/rust-$id.sarif" --sarif-category="/language:rust/chunk-$id" --threads=$TH --quiet > "$C/analyze-rust-$id.out" 2>&1 || { tail -n 5 "$C/analyze-rust-$id.out"; fails="$fails analyze-$id"; continue; }
    fi
    set -- $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); rs=d.get("runs") or [{}]; print(sum(len(((r.get("tool") or {}).get("driver") or {}).get("rules") or []) for r in rs), sum(len(r.get("results") or []) for r in rs))' "$C/rust-$id.sarif")
    echo "codeql rust chunk $id: our-source-files=${nf:-0} rules=${1:-0} results=${2:-0}"
    [ "${nf:-0}" -gt 0 ] && [ "${1:-0}" -gt 0 ] || fails="$fails empty-$id"
    tot=$((tot + ${nf:-0})); sarifs="$sarifs $C/rust-$id.sarif"
  done
  [ -z "$fails" ] && [ "$tot" -gt 0 ] || v FAIL "$tot" "reason=$fails"
  if [ -n "$PART" ]; then printf '%s\t%s\t%s\t%s\t%s\n' "$H" "$PART" "$(sha256sum < "$C/chunk-$PART.yml" | cut -d' ' -f1)" "$tot" "$(sha256sum < "$C/rust-$PART.sarif" | cut -d' ' -f1)" > "$C/part-$PART.tsv"
    v PASS "$tot" "part=$PART scanned, NOT GRADED: the verdict is step=codeql, in the job that joins the parts"; fi
  newcrit "$BL" "$C/high-critical-rust.tsv" - $sarifs; prc=$?
  [ -s "$C/high-critical-rust.tsv" ] || prc=2
  [ $prc = 0 ] && v PASS "$tot" "rust-source-files=$tot chunks=$(echo $CH | wc -w) suite=security-and-quality NEW-BLOCK=0 minor-in-tests=$(grep -c '^NEW-MINOR' "$C/high-critical-rust.tsv") (tests/*.rs not reading a secret source are MINOR; list codeql/high-critical-rust.tsv; not uploaded)"
  [ $prc = 3 ] && v FAIL "$tot" "reason=NEW-BLOCK-high-or-critical-rust-results(outside tests/, or in tests/ reading a secret source; blocks the cut)"
  v FAIL "$tot" "reason=verdict-script-failed" 2 ;;

# ------------------------------------------------------------------------------------------------ CodeQL, JavaScript/TypeScript (GATES on shipped source only)
# Observer ruling 12 Dec (1): a NEW high/critical in the SHIPPED hand-written JS/TS/HTML (shipped_js: derived from
# scripts/build-sampleci-package.sh and the rust-embed folder; compiled output excluded) FAILS. Everything else (scripts/,
# e2e/, reports/, tooling) is REPORT ONLY: counted on one BUILDCHECK-REPORT line, never blocking. A shipped list that cannot
# be derived FAILS (fail closed). Prints the BUILDCHECK-REPORT line, then the BUILDCHECK-VERDICT line.
codeqljs)
  CQ=$T_CODEQL; TH=${BUILDCHECK_CODEQL_THREADS:-16}; mkdir -p "$A/codeql"; C=$A/codeql; BL=$(dirname "$0")/codeql-baseline.tsv
  [ -s "$BL" ] || v FAIL 0 "reason=no-baseline($BL)" 2
  shipped_js "$C/shipped-js.txt" || v FAIL 0 "reason=shipped-js-derivation-failed(see above)" 2
  ns=$(grep -vc '^#' "$C/shipped-js.txt")
  python3 -c 'import yaml,sys; yaml.safe_dump({"name":"buildcheck js","queries":[{"uses":"security-extended"}],"paths-ignore":["**/node_modules",".flutter-pub-cache","Documentation","**/build","backend/target","backend/vendor","site","docs/*/book","**/*.min.js"]}, open(sys.argv[1],"w"))' "$C/js.yml" || v FAIL 0 reason=config 2
  rm -rf "$C/db-js"; rm -f "$C/javascript-typescript.sarif" "$C/high-critical-js.tsv"   # never grade a stale file
  "$CQ" database create "$C/db-js" --language=javascript-typescript --build-mode=none --source-root="$R" --codescanning-config="$C/js.yml" --threads=$TH --quiet > "$C/create-js.out" 2>&1 || { tail -n 3 "$C/create-js.out"; v FAIL 0 reason=create 2; }
  # the shipped files must be IN the database, or a clean verdict would prove nothing about them
  inz=$(python3 -c 'import zipfile,sys; names={n.lstrip("/") for n in zipfile.ZipFile(sys.argv[1]).namelist()}; R=sys.argv[2].strip("/"); want=[l.strip() for l in open(sys.argv[3]) if l.strip() and not l.startswith("#")]; print(sum(1 for w in want if R+"/"+w in names), len(want))' "$C/db-js/src.zip" "$R" "$C/shipped-js.txt" 2>/dev/null)
  echo "codeql js: shipped files in the database: ${inz:-? ?} (in / listed; .hbs templates are not JS sources and may read as absent)"
  "$CQ" database analyze "$C/db-js" --format=sarif-latest --output="$C/javascript-typescript.sarif" --sarif-category="/language:javascript-typescript/buildcheck" --threads=$TH --quiet > "$C/analyze-js.out" 2>&1 || { tail -n 3 "$C/analyze-js.out"; v FAIL 0 reason=analyze 2; }
  newcrit "$BL" "$C/high-critical-js.tsv" "$C/shipped-js.txt" "$C/javascript-typescript.sarif"; prc=$?
  set -- $inz
  [ -s "$C/high-critical-js.tsv" ] || { echo "BUILDCHECK-REPORT step=codeqljs head=$H8 status=COULD-NOT-LOOK reason=verdict-script-failed"; v FAIL "${1:-0}" "reason=verdict-script-failed" 2; }
  echo "BUILDCHECK-REPORT step=codeqljs head=$H8 status=LOOKED new-report=$(grep -c '^NEW-REPORT' "$C/high-critical-js.tsv") earlier=$(grep -c '^EARLIER' "$C/high-critical-js.tsv") list=codeql/high-critical-js.tsv (tooling: report only)"
  [ "${1:-0}" -gt 0 ] || v FAIL 0 "reason=no-shipped-file-in-the-database"
  [ $prc = 0 ] && v PASS "${1:-0}" "shipped-files=${1:-0}/${2:-?} NEW-BLOCK=0 (shipped list codeql/shipped-js.txt, from build-sampleci-package.sh)"
  [ $prc = 3 ] && v FAIL "${1:-0}" "reason=NEW-high-or-critical-in-SHIPPED-js(blocks the cut)"
  v FAIL "${1:-0}" "reason=verdict-script-failed" 2 ;;

# ------------------------------------------------------------------------------------------------ cleanup
cleanup)
  n=$(find "$A" -type f | wc -l); du -sh "$A" 2>/dev/null | cut -f1 | sed 's/^/artefacts size /'
  [ "$n" -gt 0 ] && v PASS "$n" "artefact-files=$n dir=$A"
  v FAIL 0 reason=no-artefacts ;;
*) v FAIL 0 "reason=unknown-step" 2 ;;
esac
