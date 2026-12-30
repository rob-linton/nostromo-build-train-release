import subprocess,re,sys
t=subprocess.run("date '+%-d %b %Y %H:%M AEDT'",shell=True,capture_output=True,text=True).stdout.strip()
s=open('/tmp/lane_six/ckpt.md').read()
a=s.index('## State '); b=s.index('L9 holds main',a)
s=s[:a]+f'## State {t}\n'+open('/tmp/lane_six/state.txt').read()+s[b:]
if len(sys.argv)>1: s=re.sub(r'Rows used to 192\d\d.*?\n',sys.argv[1]+'\n',s,count=1)
open('/tmp/lane_six/ckpt.md','w').write(s)
for p in ('/home/reviewer/.nostromo/checkpoints/sample_project6.md','/home/reviewer/.observer-term/lane-state/sample_project6-9e3fa4b5.md'): open(p,'w').write(s)
print(s[a:a+300])
