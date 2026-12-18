import sys,re
t=open(sys.argv[1]).read()
t=re.sub(r"'(\"'\"')+'?","Q",t)
for m in re.finditer(r"\bsed\b.{0,140}",t): print("SED@%d:"%m.start(), m.group(0)[:170])
print("LEN",len(t),"named@",[m.start() for m in re.finditer("T:sampleci-gss-named",t)])
