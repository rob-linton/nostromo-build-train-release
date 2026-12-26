#!/usr/bin/env python3
# L6 25 Dec: mkfr.py <stem> <sha8> [dirs:<paths> | pics:<ENV>:<flutter test args> | an:]  first-run frontend steps, appended to s-<stem>-<sha8>.txt ; pictures land in raw/named as PNG-BEGIN/base64
import sys
st,s8=sys.argv[1:3]; o=open(f'/tmp/lane_six/s-{st}-{s8}.txt','a')
FL='export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }; mkdir -p $HOME/review_lane/raw/named; cd ../frontend && flutter pub get --enforce-lockfile > /dev/null || exit 9'
for i,it in enumerate(sys.argv[3:]):
    k,_,v=it.partition(':'); r=f'$HOME/review_lane/raw/named/{s8}-{st}-f{i}.out'
    if k=='an': c=f"{FL}; flutter analyze > {r} 2>&1; r=$?; tail -n 25 {r}; exit $r"; lab='T:frontend-analyze-fatal-infos'
    elif k=='dirs': c=f"{FL}; flutter test --reporter expanded {v} > {r} 2>&1; r=$?; echo RAW={r}; grep -aE \"\\[E\\]|Expected:|Actual:|Which:|Error:\" {r} | cut -c1-300 | head -n 60; tail -n 2 {r}; exit $r"; lab=f'T:frontend-dirs-{i}'
    else:
        e,_,a=v.partition(':')
        c=f"{FL}; D=$(mktemp -d /tmp/{st}pics.XXXXXX); export {e}=$D; flutter test --reporter expanded {a} > {r} 2>&1; r=$?; n=0; for f in $(find $D -name \"*.png\"); do [ -f \"$f\" ] && {{ n=$((n+1)); echo \"PNG-BEGIN $(basename $f)\"; base64 -w0 $f; echo; }}; done >> {r}; rm -rf \"$D\"; echo RAW={r} tests-rc=$r pictures=$n; grep -aE \"\\[E\\]|Expected:|Actual:|Which:|All tests passed|Some tests failed\" {r} | cut -c1-300 | head -n 40; [ $n -gt 0 ] && exit $r; exit 8"; lab=f'T:frontend-pictures-{i}'
    assert "'" not in c; o.write(f"{lab}|bash -o pipefail -c '{c}'\n"); print(lab)
