#!/usr/bin/env python3
# L6 27 Dec: fl3.py <stem> <sha8> <label>:<dir under repo>:<flutter args...>  steps in any flutter package, appended
import sys
st,s8=sys.argv[1:3]; o=open(f'/tmp/lane_six/s-{st}-{s8}.txt','a')
for i,it in enumerate(sys.argv[3:]):
    lab,d,a=it.split(':',2); r=f'$HOME/review_lane/raw/named/{s8}-{st}-f{i}.out'
    FL=f'export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || {{ echo NO-FLUTTER-3.44.2; exit 7; }}; mkdir -p $HOME/review_lane/raw/named; cd ../{d} && flutter pub get > /dev/null || exit 9'
    c=f"{FL}; flutter {a} > {r} 2>&1; r=$?; echo RAW={r}; grep -aE \"\\[E\\]|Expected:|Actual:|Which:|Error:|error •|warning •|info •\" {r} | cut -c1-300 | head -n 60; tail -n 2 {r}; exit $r"
    assert "'" not in c; o.write(f"T:{lab}|bash -o pipefail -c '{c}'\n"); print(lab)
