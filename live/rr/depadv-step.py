#!/usr/bin/env python3
"""Generate the L6 build-train step `T:dependency-advisory-new|( ... )`.

Usage: depadv-step.py <head40> <base40>

The printed body runs in a slot worktree with cwd=backend/ via bash -c '<body>', so it holds no
single quote. It compares OSV advisories in every lockfile (Cargo.lock, pubspec.lock,
package-lock.json) that changed between base and head, and fails only on advisories that are NEW at
head. Exit codes: 0 PASS, 1 FAIL (new advisories), 2 FAIL closed (scanner missing or erroring,
commit missing, unreadable JSON).

Test-only env hooks (both can only make the step fail; the sha256 is fixed in the body):
  DEPADV_OPT  install root instead of $HOME/opt/depadv
  DEPADV_URL  download URL instead of the pinned GitHub release asset
"""
import base64
import re
import sys

OSV_VER = "2.7.1"
OSV_URL = "https://github.com/google/osv-scanner/releases/download/v2.7.1/osv-scanner_linux_amd64"
OSV_SHA = "0000000000000000000000000000000000000000000000000000000000000000"
MAX_NEW_LINES = 20
MAX_FILE_LINES = 100

# Compares the head and base scan results. argv: manifest h8 b8 nfiles.
# Manifest lines: path <TAB> head-json-or-dash <TAB> base-json-or-dash ("-" = empty set).
PY = r'''
import json, sys
man, h8, b8 = sys.argv[1], sys.argv[2], sys.argv[3]
def groups(p):
    """[(name, eco, versions, frozenset(ids+aliases))] for one osv-scanner JSON file."""
    if p == "-":
        return []
    d = json.load(open(p))
    acc = {}
    for r in d.get("results") or []:
        for pk in r.get("packages") or []:
            P = pk.get("package") or {}
            name, eco, ver = P.get("name", "?"), P.get("ecosystem", "?"), P.get("version", "?")
            vul = {v.get("id"): v for v in pk.get("vulnerabilities") or []}
            gs = pk.get("groups") or [{"ids": [i]} for i in vul]
            for g in gs:
                ids = set(g.get("ids") or []) | set(g.get("aliases") or [])
                for i in g.get("ids") or []:
                    ids |= set((vul.get(i) or {}).get("aliases") or [])
                ids.discard(None)
                if ids:
                    acc.setdefault((name, eco, frozenset(ids)), set()).add(ver)
    return [(n, e, sorted(v), k) for (n, e, k), v in acc.items()]
rows, total, newl = [], 0, []
try:
    for line in open(man):
        f, hj, bj = line.rstrip("\n").split("\t")
        hg, bg = groups(hj), groups(bj)
        seen = {}
        for n, e, _, k in bg:
            seen.setdefault((n, e), set()).update(k)
        new = [(n, e, v, k) for n, e, v, k in hg if not (k & seen.get((n, e), set()))]
        new.sort(key=lambda x: (x[0], sorted(x[3])))
        total += len(new)
        rows.append(f"DEPADV file={f} head={len(hg)} base={len(bg)} new={len(new)}")
        newl += [f"DEPADV-NEW {f} {n} {'/'.join(v)} {','.join(sorted(k))}" for n, e, v, k in new]
except Exception as ex:
    print(f"DEPADV verdict=FAIL reason=json-parse ({type(ex).__name__}: {ex}) head={h8} base={b8}")
    sys.exit(2)
MF, MN = int(sys.argv[5]), int(sys.argv[6])
for r in rows[:MF]:
    print(r)
if len(rows) > MF:
    print(f"DEPADV ... and {len(rows) - MF} more files")
for r in newl[:MN]:
    print(r)
if len(newl) > MN:
    print(f"DEPADV-NEW ... and {len(newl) - MN} more")
v = "FAIL" if total else "PASS"
print(f"DEPADV verdict={v} lockfiles={sys.argv[4]} new={total} head={h8} base={b8}")
sys.exit(1 if total else 0)
'''


def body(head: str, base: str) -> str:
    blob = base64.b64encode(PY.encode()).decode()
    d = f"$OPT/osv-scanner-{OSV_VER}"
    parts = [
        "( set -u;",
        f"H={head}; B={base}; H8=${{H:0:8}}; B8=${{B:0:8}};",
        "R=$(git -C .. rev-parse --show-toplevel 2>/dev/null) || "
        "{ echo \"DEPADV verdict=FAIL reason=no-repo head=$H8 base=$B8\"; exit 2; };",
        "git -C \"$R\" cat-file -e \"$H^{commit}\" 2>/dev/null && git -C \"$R\" cat-file -e \"$B^{commit}\" 2>/dev/null || "
        "{ echo \"DEPADV verdict=FAIL reason=commit-missing head=$H8 base=$B8\"; exit 2; };",
        "[ \"$(git -C \"$R\" rev-parse HEAD)\" = \"$H\" ] || "
        "echo \"DEPADV note: worktree HEAD is not $H8; comparing commit objects $H8 vs $B8\";",
        "D=$(git -C \"$R\" diff --name-only \"$B\" \"$H\") || "
        "{ echo \"DEPADV verdict=FAIL reason=git-diff head=$H8 base=$B8\"; exit 2; };",
        "A=(); N=0; while IFS= read -r f; do case \"${f##*/}\" in "
        "Cargo.lock|pubspec.lock|package-lock.json) A+=(\"$f\"); N=$((N+1));; esac; done <<< \"$D\";",
        "[ \"$N\" -gt 0 ] || { echo \"DEPADV verdict=PASS lockfiles=0 (no lockfile changed) head=$H8 base=$B8\"; exit 0; };",
        # scanner: install if missing, verify the binary sha256 on every run, fail closed
        f"OPT=${{DEPADV_OPT:-$HOME/opt/depadv}}; X={d}/osv-scanner; S={OSV_SHA}; U=${{DEPADV_URL:-{OSV_URL}}};",
        "ok() { [ -x \"$X\" ] && [ \"$(sha256sum < \"$X\" | cut -d\" \" -f1)\" = \"$S\" ]; };",
        f"if ! ok; then W=; mkdir -p \"{d}\" 2>/dev/null && W=$(mktemp \"{d}/.dl.XXXXXX\" 2>/dev/null) && "
        "curl -fsSL --retry 3 --max-time 600 -o \"$W\" \"$U\" && G=$(sha256sum < \"$W\" | cut -d\" \" -f1) && "
        "{ [ \"$G\" = \"$S\" ] || { echo \"DEPADV sha256 mismatch got=$G\"; false; }; } && chmod 755 \"$W\" && mv -f \"$W\" \"$X\" && "
        f"echo \"DEPADV installed osv-scanner {OSV_VER} sha256=$S\"; [ -n \"$W\" ] && rm -f \"$W\";",
        "ok || { echo \"DEPADV verdict=FAIL reason=scanner-unavailable head=$H8 base=$B8\"; exit 2; }; fi;",
        # scan head and base copy of each changed lockfile under its own basename
        "T=$(mktemp -d) || exit 2; trap \"rm -rf $T\" EXIT; : > \"$T/m\"; i=0;",
        "sc() { J=-; git -C \"$R\" cat-file -e \"$2:$3\" 2>/dev/null || return 0; mkdir -p \"$T/$1$i\";"
        " git -C \"$R\" show \"$2:$3\" > \"$T/$1$i/${3##*/}\" || { echo \"DEPADV verdict=FAIL reason=git-show file=$3 head=$H8 base=$B8\"; exit 2; };"
        " \"$X\" scan source -L \"$T/$1$i/${3##*/}\" --format json --output-file \"$T/$1$i.json\" > \"$T/$1$i.log\" 2>&1; rc=$?;"
        " case $rc in 0|1) J=$T/$1$i.json;; 128) ;; *) tail -n 3 \"$T/$1$i.log\";"
        " echo \"DEPADV verdict=FAIL reason=scanner-error-rc$rc file=$3 side=$1 head=$H8 base=$B8\"; exit 2;; esac; };",
        "for f in \"${A[@]}\"; do i=$((i+1)); sc h \"$H\" \"$f\"; HJ=$J; sc b \"$B\" \"$f\"; BJ=$J;"
        " printf \"%s\\t%s\\t%s\\n\" \"$f\" \"$HJ\" \"$BJ\" >> \"$T/m\"; done;",
        f"echo {blob} | base64 -d > \"$T/c.py\" && python3 -I \"$T/c.py\" \"$T/m\" \"$H8\" \"$B8\" \"$N\" {MAX_FILE_LINES} {MAX_NEW_LINES}; exit $? )",
    ]
    return " ".join(parts)


def main() -> int:
    if len(sys.argv) != 3 or not all(re.fullmatch(r"[0-9a-f]{40}", a) for a in sys.argv[1:]):
        print("usage: depadv-step.py <head40> <base40>", file=sys.stderr)
        return 2
    b = body(sys.argv[1], sys.argv[2])
    if "'" in b or "\n" in b:
        print("internal error: body holds a single quote or newline", file=sys.stderr)
        return 2
    print(f"T:dependency-advisory-new|{b}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
