import subprocess,re,sys,tempfile,os
R='/home/reviewer/src/sample_project6'
def g(*a,i=None,e=None):
    p=subprocess.run(['git','-C',R,*a],input=i,capture_output=True,env=e); return p.returncode,p.stdout
M=g('rev-parse','refs/l2sim/main')[1].decode().strip()
def commit(tree,H,msg):
    c=g('commit-tree',tree,'-p',H,'-p',M,'-m',msg)[1].decode().strip(); return c
def put(tree,path,data):
    blob=g('hash-object','-w','--stdin',i=data)[1].decode().strip(); mode=g('ls-tree',tree,path)[1].decode().split()[0]
    ix=tempfile.mktemp(dir='/var/tmp/l6rd'); e=dict(os.environ,GIT_INDEX_FILE=ix); g('read-tree',tree,e=e); g('update-index','--cacheinfo',f'{mode},{blob},{path}',e=e)
    t=g('write-tree',e=e)[1].decode().strip(); os.unlink(ix); return t
def mt(H,*x):
    return g('merge-tree','--write-tree',*x,M,H)[1].decode().split('\n')[0]
rp=lambda s:g('rev-parse',s)[1].decode().strip()
sh=lambda c,p:g('show',c+':'+p)[1]
# 20109
H=rp('43bef8d8'); t=mt(H,'-X','theirs'); print('20109',commit(t,H,'Merge main (#90084) into the filled template'))
# 19929: both added files in the one row
H=rp('69a400b4'); p='scripts/local-gates.tsv'; t=mt(H); d=sh(t,p).decode()
m=re.search(r'<<<<<<< [^\n]*\n([^\n]*)\n=======\n([^\n]*)\n>>>>>>> [^\n]*\n',d); a,b=m.group(1).split('\t'),m.group(2).split('\t')
n='chat/lib/features/chat/services/context_compactor.dart'; pb=b[2].split(','); q=pb.index(n); prev=pb[q-1]; pa=a[2].split(','); assert prev in pa and n not in pa
pa.insert(pa.index(prev)+1,n); a[2]=','.join(pa); assert a[:2]+a[3:]==b[:2]+b[3:]
d=d[:m.start()]+'\t'.join(a)+'\n'+d[m.end():]; assert '<<<<<<<' not in d; print('19929',commit(put(t,p,d.encode()),H,'Merge main into the skill in one card: the gate row keeps both new files'))
# 19881: both notes stay
H=rp('c7e4552f'); p='backend/crates/sample_project-api/tests/goldens/w1-off-is-main-bodies.RECORDING.txt'; t=mt(H); d=sh(t,p).decode()
d2=re.sub(r'<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n',r'\2\1',d,flags=re.S); assert '<<<<<<<' not in d2 and d2.count('\n')==d.count('\n')-3
print('19881',commit(put(t,p,d2.encode()),H,'Merge main into the password form rules: both recording notes stay'))
