# mkchat.py <out> <head40> <stem> <items...>: chat/frontend step lines from templates (no T:chat-suite, Captain 23 Dec)
# items: c:<chat test path> | d:<chat test dir, runs --concurrency=4> | f:<frontend test path or dir> | analyze | fanalyze | i18n | fi18n | ratchet | prlines:<base40>:<chat-rel files,comma>
import re,sys,subprocess
out,head,stem=sys.argv[1:4]; h8=head[:8]
def tl(f,pfx):
    return [l for l in open('/tmp/lane_six/'+f).read().split('\n') if l.startswith(pfx)][0]
CF=tl('s-l6f7-652e5387.txt','T:chat-file-s28_4_new_chat_examples|')
RAT=tl('s-l6f7-652e5387.txt','T:frontend-file-sentence_case_ratchet|')
lines=[]
def slug(p): return re.sub(r'[^a-z0-9]','',p.split('/')[-1].replace('_test.dart','').lower())[:14]
for it in sys.argv[4:]:
    if it.startswith('c:'):
        p=it[2:]; lab=p.split('/')[-1].replace('_test.dart','')
        x=CF.replace('T:chat-file-s28_4_new_chat_examples','T:chat-file-'+lab).replace('test/chat/s28_4_new_chat_examples_test.dart',p).replace('l6f5-s284newchatexa-652e5387.out',f'{stem}-{slug(p)}-{h8}.out')
        assert p in x and f'{stem}-' in x; lines.append(x)
    elif it.startswith('f:'):
        p=it[2:]; lab=p.rstrip('/').split('/')[-1].replace('_test.dart','')
        m=re.search(r'test/[^ ]*sentence_case_ratchet_test\.dart',RAT); assert m
        x=RAT.replace('T:frontend-file-sentence_case_ratchet','T:frontend-file-'+lab).replace(m.group(0),p)
        x=re.sub(r'[A-Za-z0-9_.-]*sentence[A-Za-z0-9_.-]*\.out',f'{stem}-f{slug(p.rstrip(chr(47)))}-{h8}.out',x)
        if not p.endswith('.dart'): x=x.replace('flutter test ','flutter test --concurrency=4 ',1)  # observer 23 Dec load brake: multi-file runs at 4
        assert p in x; lines.append(x)
    elif it.startswith('d:'):
        p=it[2:].rstrip('/')+'/'; lab=p.rstrip('/').split('/')[-1]
        x=CF.replace('T:chat-file-s28_4_new_chat_examples','T:chat-dir-'+lab).replace('test/chat/s28_4_new_chat_examples_test.dart',p).replace('l6f5-s284newchatexa-652e5387.out',f'{stem}-d{slug(lab)}-{h8}.out').replace('flutter test ','flutter test --concurrency=4 ',1)
        assert p in x and '--concurrency=4' in x; lines.append(x)
    elif it=='analyze': lines.append(tl('s-l6f7-652e5387.txt','T:chat-analyze|'))
    elif it=='fanalyze': lines.append(tl('s-l6wm5f-3073a011.txt','T:flutter-analyze|'))
    elif it=='ratchet': lines.append(RAT)
    elif it=='i18n':
        for l in ('de','it','sv'): lines.append(tl('s-l6f7-652e5387.txt',f'T:i18n-chat-{l}|'))
    elif it=='fi18n':
        for l in ('de','it','sv'): lines.append(tl('s-l6rx18705-5243caab.txt',f'T:i18n-frontend-{l}|'))
    elif it.startswith('prlines:'):
        _,base,files=it.split(':',2)
        p=tl('s-l6q35-1a81ce41.txt','T:chat-dart-format-prlines|')
        p=re.sub(r'F="[^"]*"','F="'+files.replace(',',' ')+'"',p).replace('1a81ce41-chat-fmt',h8+'-chat-fmt')
        lines.append(p)
        open(out,'w').write('\n'.join(lines)+'\n')
        subprocess.run(['python3','-I','/tmp/lane_six/prlines-regen.py',out,head,base],check=True)
        lines=open(out).read().rstrip('\n').split('\n')
    else: raise SystemExit('bad item '+it)
olds={'665cc269cc0841e54f0ea5105882bbf4d3b57531':None,'8c5dfdee8ba3a977d1448272212c303e98764559':None,'5243caab':None,'d517a485c0eb1aebe20d9f2aad0925478f1b9917':None}
for o in list(olds):
    lines=[l.replace(o,head) for l in lines]
for o in ('652e5387','3073a011','5243caab','1a81ce41'):
    lines=[l.replace(o,h8) for l in lines]
open(out,'w').write('\n'.join(lines)+'\n')
print(out,len(lines),[re.match(r'T:[^|]+',l).group(0) for l in lines])
