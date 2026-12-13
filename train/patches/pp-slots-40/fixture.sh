#!/bin/bash
# fixture: PP-SLOTS-40. Extracts the default line + NXR() from a cut33pp copy and checks --slots per tag; checks the serial tail.
F=${1:?cut33pp path}; pass=0; fail=0
blk=$(awk '/PP-SLOTS-40 / {print; next} /^NXR\(\) \{/ {p=1} p {print} p && /\}[[:space:]]*$/ {exit}' "$F")
t() { local tag=$1 env=$2 want=$3 got
  got=$(env -i PATH=$PATH bash -c "$env L6_PPTAG='$tag'; D=/x; S=s; $blk"$'\n'"NXR T:api-full api '-p x'" | grep -oE -- '--slots [0-9]+' | awk '{print $2}')
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "ok   $tag ${env:-<no env>} -> $got"; else fail=$((fail+1)); echo "FAIL $tag ${env:-<no env>} -> ${got:-none} want $want"; fi; }
t crapi4h '' 40; t crapisched '' 40; t crapischedi '' 40; t cra5int '' 40
t l6hf16478 '' 40; t cut33pp '' 40; t l6wf16058 '' 40; t crapi4hx '' 40
t l6hf16478 'export L6_PP_SLOTS=80;' 80; t crapi4h 'export L6_PP_SLOTS=80;' 80; t cut33pp 'export L6_PP_SLOTS=24;' 24
c() { if eval "$2"; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1"; fi; }
c "serial tail still --slots 1" "grep -q 'nextest-lanes.sh --slots 1 --fresh test -- --locked -p sample_project-api' '$F'"
c "serial tail count check kept" "grep -q 'SERIAL-TAIL COUNT OK par=' '$F'"
c "no PP-SLOTS-SCHED case left" "! grep -q 'PP-SLOTS-SCHED\$' '$F'"
echo "PASS=$pass FAIL=$fail"; [ $fail = 0 ]
