import subprocess, sys, os, re, tempfile
C='/home/reviewer/src/sample_project6'; M=sys.argv[1]; S=sys.argv[2]
def g(*a, inp=None, env=None):
    r=subprocess.run(['git','-C',C,*a],capture_output=True,text=True,input=inp,env=env); return r.stdout.strip()
def commit(edits, msg):
    """edits: {path: new_content or None(delete)}; returns a commit on top of M, never pushed."""
    idx=tempfile.mktemp(); env=dict(os.environ, GIT_INDEX_FILE=idx)
    g('read-tree', M, env=env)
    for p,c in edits.items():
        if c is None: g('update-index','--force-remove',p, env=env)
        else:
            b=g('hash-object','-w','--stdin', inp=c); g('update-index','--add','--cacheinfo',f'100644,{b},{p}', env=env)
    t=g('write-tree', env=env); os.unlink(idx)
    return g('commit-tree', t, '-p', M, '-m', f'l6 link-safety probe: {msg} (never pushed)')
show=lambda p: g('show', f'{M}:{p}')+'\n'
SS='docs/user-manual/src/files/semantic-search.md'; ss=show(SS)
AN='docs/user-manual/src/security/access-denied.md'; an=show(AN)
SU='docs/admin-manual/src/SUMMARY.md'; su=show(SU)
h1=[l for l in ss.splitlines() if re.match(r'^## ',l)][0]
anl=[l for l in an.splitlines() if re.search(r'\{#[a-z0-9-]+\}',l)][0]
sul=[l for l in su.splitlines() if l.strip().startswith('- [')][-1]
FW='Documentation/Board-Deliverables/site/framework/index.html'; fw=show(FW)
cases=[
 ('(c) remove an explicit anchor on a non-heading line (html id=)','LAUNCH', {FW: fw.replace(' id="main-content"','',1)}),
 ('(c) edit an html body line keeping its anchors','DOCS-ONLY', {FW: fw.replace('tabindex="-1">','tabindex="-1"><!-- l6 probe -->',1)}),
 ('(a) delete a docs file','LAUNCH', {SS: None}),
 ('(a) add a new docs file','DOCS-ONLY', {'docs/user-manual/src/l6probe-new.md': '# L6 probe page\n\nBody.\n'}),
 ('(b) change a heading','LAUNCH', {SS: ss.replace(h1, h1+' (renamed)',1)}),
 ('(b) edit a body line only','DOCS-ONLY', {SS: ss.replace(h1, h1+'\n\nAn added L6 probe sentence.',1)}),
 ('(c) remove an explicit anchor','LAUNCH', {AN: an.replace(anl, re.sub(r'\s*\{#[a-z0-9-]+\}','',anl),1)}),
 ('(c) add an explicit anchor','DOCS-ONLY', {SS: ss+'\n## L6 probe unique heading {#l6-probe-anchor}\n\nText.\n'}),
 ('(d) remove a SUMMARY.md line','LAUNCH', {SU: su.replace(sul+'\n','',1)}),
 ('(d) add a SUMMARY.md line','DOCS-ONLY', {SU: su.rstrip('\n')+'\n- [L6 probe](l6probe-new.md)\n', 'docs/admin-manual/src/l6probe-new.md':'# L6 probe\n'}),
 ('(e) add a heading that duplicates one in the file','LAUNCH', {SS: ss+'\n'+h1+'\n\nDup.\n'}),
 ('(e) add a unique heading','DOCS-ONLY', {SS: ss+'\n## L6 probe heading nobody else has\n\nText.\n'}),
]
fails=0
for name,want,edits in cases:
    c=commit(edits,name)
    r=subprocess.run(['python3','-I',f'{S}/docs_no_rows.py',c],capture_output=True,text=True,env=dict(os.environ,L6_DOCS_ERE=f'{S}/docs-at-once.ere.testcopy'))
    got='DOCS-ONLY' if r.returncode==0 else 'LAUNCH'; ok=got==want; fails+= not ok
    print(f'{"PASS" if ok else "FAIL"} want={want} {name} :: {r.stdout.strip()[:170]}')
print('FAILS', fails)
