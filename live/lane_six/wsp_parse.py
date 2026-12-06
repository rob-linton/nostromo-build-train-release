import sys,re,shlex
def logical(path):
    out=[];cur=''
    for ln in open(path,errors='replace').read().split('\n'):
        if not cur and re.match(r'^\s*(#|$)',ln): continue
        cur += (ln if not cur else '\n'+ln)
        s=cur
        # quote state naive
        inq=None;i=0;esc=False
        while i<len(s):
            c=s[i]
            if inq:
                if inq=='"' and c=='\\': i+=2;continue
                if c==inq: inq=None
            else:
                if c=='\\': i+=2;continue
                if c in '"\'': inq=c
                elif c=='#' and (i==0 or s[i-1] in ' \t\n'):
                    while i<len(s) and s[i]!='\n': i+=1
            i+=1
        if inq: continue
        if s.rstrip().endswith('\\'): cur=s.rstrip()[:-1]+' '; continue
        out.append(s); cur=''
    return out
def first(l):
    t=l.strip()
    while True:
        m=re.match(r'^[A-Za-z_][A-Za-z0-9_]*=("[^"]*"|\'[^\']*\'|\S*)\s+',t)
        if not m: break
        t=t[m.end():]
    return t
if __name__=='__main__':
    from collections import Counter
    c=Counter()
    for p in sys.argv[1:]:
        for l in logical(p):
            w=re.split(r'\s',first(l),1)[0]
            c[w[:30]]+=1
    for k,v in c.most_common(80): print(v,k)
