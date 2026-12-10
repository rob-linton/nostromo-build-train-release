#!/bin/bash
# a79-guard.sh: watch rr/slotpick-timing.log after the A79 install (20:47:21Z 10 Dec) every 120 s.
# Exits (so the harness wakes L6) on a TRIP:
#  G1 (-54's rolling form; thresholds = the WORSE pre-install hour 19:47-20:47Z median 264 / p90 837, pending the XO's word): class-1 head picks (cls=1 or mec=1, head=1) in the last 60 min, n >= 10,
#     median hwait > 144 s or p90 > 813 s (A82 baseline 18:43:26Z-20:47:21Z: median 144, p90 813, max 3798).
#  G1b (the XO's literal rule, logged only, never exits): any single class-1 head pick with hwait > 813 s.
#  G2 load1/load2 (per-host load fields on PICK lines) > 96 on 2 consecutive samples for the same host.
# Read-only: it never touches slotpick.sh; the UNDO is done by hand.
L=/var/tmp/example-lane/rr/slotpick-timing.log; INST=$(date -u -d '2026-12-10T20:47:21Z' +%s)000
prev1=0; prev2=0
while :; do
  now=$(date -u +%s)000
  python3 - "$L" "$INST" "$now" <<'EOF'
import sys,re,statistics
L,inst,now=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
w=[];single=[];loads=[]
for ln in open(L,errors='replace'):
    if 'why=PICK' not in ln: continue
    d=dict(re.findall(r'(\w+)=(\S*)',ln))
    try: t0=int(d.get('t0','0'))
    except: continue
    if t0<inst: continue
    try: loads.append((t0,float(d.get('load1','nan')),float(d.get('load2','nan'))))
    except: pass
    if d.get('head')=='1' and ('1' in (d.get('cls'),d.get('mec'))):
        try: hw=int(d.get('hwait','x'))
        except: continue
        if t0>=now-3600000: w.append(hw)
        if hw>813: single.append((d.get('wid','?'),hw))
st='n=%d'%len(w)
if w:
    s=sorted(w); med=statistics.median(s); p90=s[min(len(s)-1,int(round(0.9*(len(s)-1))))]
    st+=' median=%s p90=%s'%(med,p90)
    if len(w)>=10 and (med>264 or p90>837): print('TRIP-G1',st); sys.exit(3)
for wid,hw in single: print('NOTE-G1b single class-1 head pick over 813 s: wid=%s hwait=%s'%(wid,hw))
last=loads[-2:] if len(loads)>=2 else []
if len(last)==2 and ((last[0][1]>96 and last[1][1]>96) or (last[0][2]>96 and last[1][2]>96)): print('TRIP-G2 load',last); sys.exit(3)
print('OK',st,'loads',loads[-1][1:] if loads else '-')
EOF
  rc=$?; date -u +%TZ
  [ $rc = 3 ] && { echo "A79-GUARD TRIP $(date -u +%TZ)"; exit 0; }
  sleep 120
done
