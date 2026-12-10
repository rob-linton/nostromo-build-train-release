#!/bin/bash
# a79-guard2.sh: guard for the A79 fastpoll3 RE-install (161db20a, 21:40:08Z 10 Dec), every 120 s over rr/slotpick-timing.log.
# XO minute + observer-bb YES (21:4xZ): the same thresholds and load rule as a79-guard.sh, but G1 counts only waiters
# that held class 1 for their whole wait (any wid seen anywhere in the log with cls>=2 or mec>=2 is excluded), plus two
# checks so the exclusion cannot hide harm (observer):
#  G1 class-1-whole-wait head picks, last 60 min, n >= 10: median hwait > 255 s or p90 > 726 s (XO: re-based on the busier pre hour 19:47-20:47Z with the class-2 stems excluded, -54).
#  G2 load1/load2 > 96 on 2 consecutive PICK samples.
#  G3 (from +60 min) all picks in the last 60 min < 91 (the before-window rate, 76 per 50 min).
#  G4 (from +60 min) median hwait over ALL head picks (every class) in the last 60 min > the same median over the
#     60 min before the first A79 install (19:47:21-20:47:21Z), computed from this log.
# Exits (so the harness wakes L6) on any TRIP. Read-only: the UNDO is done by hand
# (cp -p rr/slotpick.sh.bak-pre-fastpoll3b-20261210T214008Z via tmp+mv).
L=/var/tmp/example-lane/rr/slotpick-timing.log
INST=$(date -u -d '2026-12-10T21:40:08Z' +%s)000; B0=$(date -u -d '2026-12-10T19:47:21Z' +%s)000; B1=$(date -u -d '2026-12-10T20:47:21Z' +%s)000
while :; do
  now=$(date -u +%s)000
  python3 - "$L" "$INST" "$now" "$B0" "$B1" <<'EOF'
import sys,re,statistics
L,inst,now,b0,b1=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5])
def q(s):
    s=sorted(s); return statistics.median(s), s[min(len(s)-1,int(round(0.9*(len(s)-1))))]
def lvl(v):
    try: return int(v)
    except: return 0
rows=[]; low=set()
for ln in open(L,errors='replace'):
    d=dict(re.findall(r'(\w+)=(\S*)',ln)); wid=d.get('wid')
    if wid and (lvl(d.get('cls'))>=2 or lvl(d.get('mec'))>=2): low.add(wid)
    if 'why=PICK' in ln: rows.append(d)
c1=[];allh=[];base=[];picks=0;loads=[]
for d in rows:
    try: t0=int(d.get('t0','0'))
    except: continue
    hw=None
    if d.get('head')=='1':
        try: hw=int(d.get('hwait','x'))
        except: hw=None
    if b0<=t0<b1 and hw is not None: base.append(hw)
    if t0<inst: continue
    try: loads.append((t0,float(d.get('load1','nan')),float(d.get('load2','nan'))))
    except: pass
    if t0<now-3600000: continue
    picks+=1
    if hw is None: continue
    allh.append(hw)
    if '1' in (d.get('cls'),d.get('mec')) and d.get('wid') not in low: c1.append(hw)
st='c1 n=%d'%len(c1)
if c1:
    med,p90=q(c1); st+=' median=%s p90=%s'%(med,p90)
    if len(c1)>=10 and (med>255 or p90>726): print('TRIP-G1',st); sys.exit(3)
last=loads[-2:] if len(loads)>=2 else []
if len(last)==2 and ((last[0][1]>96 and last[1][1]>96) or (last[0][2]>96 and last[1][2]>96)): print('TRIP-G2 load',last); sys.exit(3)
bmed=statistics.median(base) if base else None
amed=statistics.median(allh) if allh else None
st+=' | picks60=%d all-class median=%s (before %s, n %d) excluded-wids=%d'%(picks,amed,bmed,len(base),len(low))
if now-inst>=3600000:
    if picks<91: print('TRIP-G3 starts',st); sys.exit(3)
    if bmed is not None and amed is not None and amed>bmed: print('TRIP-G4 all-class median',st); sys.exit(3)
print('OK',st,'loads',loads[-1][1:] if loads else '-')
EOF
  rc=$?; date -u +%TZ
  [ $rc = 3 ] && { echo "A79-GUARD2 TRIP $(date -u +%TZ)"; exit 0; }
  sleep 120
done
