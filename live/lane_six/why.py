#!/usr/bin/env python3
# L6 24 Dec: why.py <PR> ... : the newest full (not SKIPPED-UNCHANGED) signer block per PR, reasons that block only.
import re,sys
f=open('/var/tmp/lane-nine/autosign-timer.log','rb'); f.seek(0,2); n=f.tell(); f.seek(max(0,n-6_000_000)); L=f.read().decode('utf8','replace').splitlines()
for p in sys.argv[1:]:
    best=None
    for i,l in enumerate(L):
        if re.match(rf'#{p} [0-9a-f]{{8}} base=',l) and 'SKIPPED-UNCHANGED' not in l: best=i
    if best is None: print('#'+p,'NO-BLOCK'); continue
    print(L[best][:150])
    for l in L[best+1:best+80]:
        if not l.startswith('  '): break
        if re.match(r'\s+(R|T|A|B|V|M|O|H|F|NAME|OBS|[A-Z]): ',l) or re.match(r'\s+(KILLED|\(cont|FEATURE-GATE)',l): print('  ',l.strip()[:420])
