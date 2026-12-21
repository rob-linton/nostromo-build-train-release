import sys,re
# mknx.py <template-file> <template-label> <label> <bin> <module> <bar> <sha8>  -> one step line
tf,tl,lab,b,mod,bar,sha=sys.argv[1:8]
s=[l for l in open(tf) if l.startswith(tl+'|')][0].rstrip('\n')
ob=re.search(r'binary\(=(api_[a-z0-9_]+)\)',s).group(1)
om=re.search(r'test\(/\^([a-z0-9_:]+?)::/\)',s).group(1)
osha=re.search(r'([0-9a-f]{8})-api',s).group(1)
s=s.replace(tl+'|',lab+'|',1).replace('--test '+ob,'--test '+b).replace('binary(='+ob+')','binary(='+b+')').replace('test(/^'+om+'::/)','test(/^'+mod+'::/)').replace(osha+'-api',sha+'-api')
s=re.sub(r'bar=\d+"','bar=%s"'%bar,s); s=re.sub(r'-ge \d+ \]','-ge %s ]'%bar,s)
assert '--test '+b in s and 'binary(='+b+')' in s
print(s)
