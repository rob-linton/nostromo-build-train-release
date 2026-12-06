#!/bin/bash
# test-l5cg-printer.sh <helper>: the l5cg helper prints HEAD and BASE from separate runs, each read from its own log
# (XO MAJOR, 2 Dec). Runs the real helper locally against a fake gate in a throwaway git repo: no cargo, no network,
# a stub psql. FAILS when the two printed sections are byte-identical, when one section carries the other run's lines,
# or when a section's counts disagree with its own raw log. A negative control proves the identical-excerpt warning.
set -u
H=$(readlink -f "${1:?helper}"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fail=0; ok(){ echo "PASS $1"; }; bad(){ echo "FAIL $1"; fail=1; }
mkdir -p "$T/bin" "$T/home" "$T/tgt"; printf '#!/bin/sh\necho 0\n' > "$T/bin/psql"; chmod +x "$T/bin/psql"
mkrepo(){ # mkrepo <dir> <base passed> <base failed> <head passed> <head failed>
  local d=$1; git init -q "$d"; git -C "$d" config user.email t@t; git -C "$d" config user.name t; mkdir -p "$d/scripts"
  cat > "$d/scripts/fake-gate.sh" <<'G'
#!/bin/bash
read p f tag < counts.txt
echo "  FAIL tools/sampleci-ctl   $p passed, $f FAILED (rc=101)"
echo "thread '$tag' (4242) panicked at src/x.rs:1:1:"
echo "  test result: FAILED. $p passed; $f failed; 0 ignored; finished in 1.00s"
exit 1
G
  echo "$2 $3 base-panic" > "$d/counts.txt"; git -C "$d" add -A; git -C "$d" commit -qm base
  echo "$4 $5 head-panic" > "$d/counts.txt"; git -C "$d" commit -qam head
}
runh(){ (cd "$1" && PATH="$T/bin:$PATH" HOME="$T/home" CARGO_TARGET_DIR="$T/tgt" bash "$H" scripts/fake-gate.sh "$(git rev-parse HEAD~1)" 2>&1); }
section(){ grep "^$1| " "$2" | sed "s/^$1| //" | grep -v -- '^----'; }

# 1. HEAD and BASE differ (the l2cg-l4f115146 shape): 1103/1 at head, 1068/36 at base.
mkrepo "$T/r1" 1068 36 1103 1; runh "$T/r1" > "$T/o1"
section H "$T/o1" > "$T/h1"; section B "$T/o1" > "$T/b1"
[ -s "$T/h1" ] && [ -s "$T/b1" ] && ok "both sections printed" || bad "a section is missing"
cmp -s "$T/h1" "$T/b1" && bad "HEAD and BASE sections are byte-identical" || ok "sections differ"
grep -q '1068\|base-panic' "$T/h1" && bad "HEAD section carries BASE's lines" || ok "HEAD section has only HEAD's lines"
grep -q '1103\|head-panic' "$T/b1" && bad "BASE section carries HEAD's lines" || ok "BASE section has only BASE's lines"
for t in H B; do
  raw=$(grep -oE "^RAW=[^ ]+\.$( [ $t = H ] && echo head || echo base )\.out" "$T/o1" | cut -d= -f2)
  want=$(grep -oE '[0-9]+ passed; [0-9]+ failed' "$raw" | tail -n 1)
  got=$(grep -oE "^$t\| COUNT\| .*" "$T/o1" | grep -oE '[0-9]+ passed; [0-9]+ failed' | tail -n 1)
  [ -n "$want" ] && [ "$want" = "$got" ] && ok "$t counts match its own log ($got)" || bad "$t counts '$got' != own log '$want'"
done
grep -q 'BASE-EXCERPT-IDENTICAL' "$T/o1" && bad "identical-excerpt warning on different runs" || ok "no false identical warning"
# 2. Negative control: two runs that print the same lines are flagged, never silently passed.
mkrepo "$T/r2" 1103 1 1103 1; sed -i 's/head-panic/base-panic/' "$T/r2/counts.txt"; git -C "$T/r2" commit -qam same
(cd "$T/r2" && PATH="$T/bin:$PATH" HOME="$T/home" CARGO_TARGET_DIR="$T/tgt" bash "$H" scripts/fake-gate.sh "$(git rev-parse HEAD~2)" > "$T/o2" 2>&1)
grep -q 'B| WARN BASE-EXCERPT-IDENTICAL-TO-HEAD' "$T/o2" && ok "identical excerpts are flagged" || bad "identical excerpts not flagged"
[ $fail = 0 ] && echo "L5CG-PRINTER-TEST PASS" || { echo "L5CG-PRINTER-TEST FAIL"; exit 1; }
