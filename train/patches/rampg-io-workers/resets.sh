cd ~/review_lane/detached
find . -maxdepth 1 -name "*.log" -mmin -2880 | python3 -c "
import sys,re,os,time,collections
H=collections.defaultdict(lambda:[0,0.0,0,0.0,0,[]]); nd=collections.Counter()
for f in sys.stdin:
    f=f.strip()
    try: t=os.stat(f).st_mtime; s=open(f,errors='ignore').read()
    except OSError: continue
    k=time.strftime('%d.%H',time.gmtime(t)); seen=set(); hit=False
    for m in re.finditer(r'nextest-lanes: fresh test: (\d+) resets, median (\d+) ms, p95 (\d+) ms, max (\d+) ms, total ([0-9.]+) s',s):
        if m.group(0) in seen: continue
        seen.add(m.group(0)); a=H[k]; a[0]+=int(m.group(1)); a[1]+=float(m.group(5)); a[3]=max(a[3],int(m.group(4))/1000); a[5].append(int(m.group(2))); hit=True
    if hit: H[k][2]+=1
    if 'pool timed out' in s and 'NO DATA: no test ran' in s: nd[k]+=1
tot=0;n=0
print('hour(UTC) rows resets mean_ms median_of_medians worst_s total_min nodata')
for k in sorted(H):
    a=H[k]; m=sorted(a[5]); tot+=a[1]; n+=a[0]
    print(k,a[2],a[0],round(1000*a[1]/a[0]),m[len(m)//2],round(a[3],1),round(a[1]/60),nd[k])
print('all',n,'resets',round(tot/3600,1),'h; if each took 250 ms:',round(n*0.25/3600,1),'h')
"
