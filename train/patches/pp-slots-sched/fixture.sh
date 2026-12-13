#!/bin/bash
# fixture: PP-SLOTS-SCHED. Extracts the case line + NXR() from a cut33pp copy and checks the --slots value per tag.
F=${1:?cut33pp path}; pass=0; fail=0
blk=$(awk '/PP-SLOTS-SCHED$/ {print; next} /^NXR\(\) \{/ {p=1} p {print} p && /\}[[:space:]]*$/ {exit}' "$F")
t() { local tag=$1 env=$2 want=$3 got
  got=$(env -i PATH=$PATH bash -c "$env L6_PPTAG='$tag'; D=/x; S=s; $blk"$'\n'"NXR T:api-full api '-p x'" | grep -oE -- '--slots [0-9]+' | awk '{print $2}')
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "ok   $tag ${env:-<no env>} -> $got"; else fail=$((fail+1)); echo "FAIL $tag ${env:-<no env>} -> ${got:-none} want $want"; fi; }
t crapi4h '' 40; t crapisched '' 40; t crapischedi '' 40; t cra5int '' 40
t l6hf16478 '' 80; t cut33pp '' 80; t l6wf16058 '' 80; t crapi4hx '' 80
t crapi4h 'export L6_PP_SLOTS=24;' 24; t l6hf16478 'export L6_PP_SLOTS=60;' 60
echo "PASS=$pass FAIL=$fail"; [ $fail = 0 ]
