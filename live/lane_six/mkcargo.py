import sys
# mkcargo.py <label> <raw> <bar> <pre> <cargo-args...>: cargo-form step with summed-passed bar guard
label,raw,bar,pre=sys.argv[1:5]; args=' '.join(sys.argv[5:])
pre=(pre+' ') if pre!='-' else ''
s=(f"T:{label}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{raw}.out; {pre}cargo test --locked --no-fail-fast {args} > $R 2>&1; r=$?; "
   f"echo \"RAW=$R rc=$r\"; grep -aE '^test .*(FAILED|ignored)$|^test result:|SELF-SKIP|OPT-IN|^error' $R | cut -c1-240 | head -n 40; "
   f"grep -aE -A6 'panicked at' $R | cut -c1-300 | head -n 60; n=$(grep -aoE 'test result: [a-zA-Z]+\\. [0-9]+ passed' $R | awk '{{s+=$4}} END{{print s+0}}'); "
   f"echo \"PASSED=$n bar={bar}\"; [ \"$n\" -ge {bar} ] || {{ echo \"BAR-MISS want {bar} got $n\"; r=1; }}; exit $r )")
print(s)
