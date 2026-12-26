import re,sys
s=sys.stdin.read(); i=s.index('LIST: &['); j=s.index('\n];',i); b=re.sub(r'//[^\n]*','',s[i:j]); e=re.findall(r'\(\s*"(\w+)",\s*"([^"]+)",\s*([^,]+),\s*(\d+),?\s*\)',b); z=[x for x in e if x[3]=='0']; print(len(z)-3, re.findall(r'\.count\(\),\s*(\d+)',s))
if len(sys.argv)>1: print('\n'.join(sorted(x[0]+' '+x[1] for x in z)),file=open(sys.argv[1],'w'))
