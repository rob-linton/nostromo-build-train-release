import re,sys
s=open(sys.argv[1]).read()
s=re.sub(r'(?ms)^## Review\b.*?(?=^## |\Z)','',s)
s=re.sub(r'(?ms)^(Review MED|Review: |PILOT_REVIEW).*?(?=\n\n|\n(?:PILOT_REVIEW|Review|## )|\Z)','',s)
s=re.sub(r'(?m)^PILOT_REVIEW.*$','',s); s=re.sub(r'(?ms)^## Words for the observer\n.*?(?=^## )','',s)
s=re.sub(r'^\s*# .*\n+','',s); s=re.sub(r'\n{3,}','\n\n',s)
open(sys.argv[2],'w').write(s.strip()+'\n')
