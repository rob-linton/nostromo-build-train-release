import subprocess,sys
bad=0
for name in ('slot2u-q.sh','slotw-q.sh','slot26a-q.sh'):
    s=open(sys.argv[1]+'/'+name).read(); i=s.index('l6c=${L6_CAP:-}'); j=s.index('echo DISK-AT-START',i); t=s[i:j].replace('\\"','"').replace('\\$','$')
    for used,free,cap,want in ((62,1501,'',120),(70,1199,'',60),(80,799,'',30),(45,2100,'',175),(80,700,'200',200),(62,'','',120),(62,1200,'',120),(62,800,'',60)):
        sh=f'set -eu; l6a={free}; df(){{ echo "Use%"; echo " {used}%"; }}; '+t.replace('${L6_CAP:-}',cap)+' echo $l6c'
        r=subprocess.run(['bash','-c',sh],capture_output=True,text=True); ok=r.stdout.strip()==str(want); bad+=not ok
        print(name,'used',used,'free',free,'L6_CAP',repr(cap),'->',r.stdout.strip(),'OK' if ok else 'WRONG want %s %s'%(want,r.stderr[:90]))
sys.exit(1 if bad else 0)
