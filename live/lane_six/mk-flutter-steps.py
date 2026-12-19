# mk-flutter-steps.py <stem> <sha8> <out> item...   item = f:<frontend test path> | c:<chat test path> | s:<ExampleOrg_ui test path> | T:<label copied from template file:label>
import sys,re
stem,sha,out=sys.argv[1:4]; items=sys.argv[4:]
FT=[l for l in open('/tmp/lane_six/s-l2b58s17801-cfd0.txt') if l.startswith('T:frontend-file-s23_b58|')][0].rstrip('\n')
CT=[l for l in open('/tmp/lane_six/s-l2b58s17801-cfd0.txt') if l.startswith('T:chat-file-s16_4_project_export|')][0].rstrip('\n')
def lib(fn,label):
    for l in open(fn):
        if l.startswith(label+'|'): return l.rstrip('\n')
    raise SystemExit(f'no {label} in {fn}')
res=[]
for it in items:
    k,v=it.split(':',1)
    base=v.split('/')[-1].replace('_test.dart','')
    short=re.sub(r'[^a-z0-9]','',base)[:14]
    if k=='f':
        s=FT.replace('T:frontend-file-s23_b58|',f'T:frontend-file-{base}|').replace('test/features/s23_b58_test.dart',v).replace('l2b58s-s23_b58-86e058b7.out',f'{stem}-{short}-{sha}.out')
    elif k=='c':
        s=CT.replace('T:chat-file-s16_4_project_export|',f'T:chat-file-{base}|').replace('test/projects/s16_4_project_export_test.dart',v).replace('l2b58s-s164-86e058b7.out',f'{stem}-{short}-{sha}.out')
    elif k=='L':
        fn,label=v.split('@'); s=lib(fn,label)
        s=re.sub(r'(raw/named/|R=\$D/|o=\$D/)[a-z0-9]+-([a-z0-9_-]+)-[0-9a-f]{8}\.out',lambda m:f'{m.group(1)}{stem}-{m.group(2)}-{sha}.out',s)
    res.append(s)
open(out,'w').write('\n'.join(res)+'\n')
for s in res: print(s.split('|')[0], ' raw:', ','.join(re.findall(r'[a-z0-9_-]+-[0-9a-f]{8}\.out',s)), ' path:', ','.join(re.findall(r'test/\S+_test\.dart',s)))
