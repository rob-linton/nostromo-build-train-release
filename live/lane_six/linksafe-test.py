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
 ('(c) edit an html body line keeping its anchors [(c) passes; index.html is named by backend files so (f) launches]','LAUNCH-f', {FW: fw.replace('tabindex="-1">','tabindex="-1"><!-- l6 probe -->',1)}),
 ('(a) delete a docs file','LAUNCH', {SS: None}),
 ('(a) add a new docs file','DOCS-ONLY', {'docs/user-manual/src/l6probe-new.md': '# L6 probe page\n\nBody.\n'}),
 ('(b) change a heading','LAUNCH', {SS: ss.replace(h1, h1+' (renamed)',1)}),
 ('(b) edit a body line only','DOCS-ONLY', {SS: ss.replace(h1, h1+'\n\nAn added L6 probe sentence.',1)}),
 ('(c) remove an explicit anchor','LAUNCH', {AN: an.replace(anl, re.sub(r'\s*\{#[a-z0-9-]+\}','',anl),1)}),
 ('(c) add an explicit anchor','DOCS-ONLY', {SS: ss+'\n## L6 probe unique heading {#l6-probe-anchor}\n\nText.\n'}),
 ('(d) remove a SUMMARY.md line','LAUNCH', {SU: su.replace(sul+'\n','',1)}),
 ('(d) add a SUMMARY.md line [(d) passes; SUMMARY.md is named by a backend file so (f) launches]','LAUNCH-f', {SU: su.rstrip('\n')+'\n- [L6 probe](l6probe-new.md)\n', 'docs/admin-manual/src/l6probe-new.md':'# L6 probe\n'}),
 ('(e) add a heading that duplicates one in the file','LAUNCH', {SS: ss+'\n'+h1+'\n\nDup.\n'}),
 ('(e) add a unique heading','DOCS-ONLY', {SS: ss+'\n## L6 probe heading nobody else has\n\nText.\n'}),
]
fails=0
for name,want,edits in cases:
    c=commit(edits,name)
    r=subprocess.run(['python3','-I',f'{S}/docs_no_rows.py',c],capture_output=True,text=True,env=dict(os.environ,L6_DOCS_ERE=f'{S}/docs-at-once.ere.testcopy'))
    got='DOCS-ONLY' if r.returncode==0 else ('LAUNCH-f' if 'not link-safe: (f)' in r.stdout else 'LAUNCH'); ok=got==want or (want=='LAUNCH' and got=='LAUNCH-f' and False); fails+= not ok
    print(f'{"PASS" if ok else "FAIL"} want={want} {name} :: {r.stdout.strip()[:170]}')
print('FAILS', fails)
# --- (f) and the LOW (observer 14:59 AEDT) ---
sys.path.insert(0, S); os.environ['L6_DOCS_ERE']=f'{S}/docs-at-once.ere.testcopy'
import importlib; dnr=importlib.import_module('docs_no_rows')
MT='docs/admin-manual/src/instrumentation/metrics.md'; mt=show(MT)
more=[
 ('(f) edit a doc that a backend test names (metrics.md, include_str! in metrics_exposition_tests)','LAUNCH', {MT: mt.rstrip('\n')+'\n\nAn added L6 probe sentence.\n'}),
 ('(f) edit a doc no backend/tools file names','DOCS-ONLY', {SS: ss.replace(h1, h1+'\n\nAnother L6 probe sentence.',1)}),
]
for name,want,edits in more:
    c=commit(edits,name)
    r=subprocess.run(['python3','-I',f'{S}/docs_no_rows.py',c],capture_output=True,text=True,env=dict(os.environ))
    got='DOCS-ONLY' if r.returncode==0 else 'LAUNCH'; ok=got==want; fails+= not ok
    print(f'{"PASS" if ok else "FAIL"} want={want} {name} :: {r.stdout.strip()[:170]}')
# LOW: unquoted anchors, both halves, on a synthetic base that HAS the anchor (link_safe called with mb=P1, h=P2)
def chain(p, c1, c2):
    global M
    m0=M; P1=commit({p:c1},'low base'); M=P1; P2=commit({p:c2},'low head'); M=m0; return P1,P2
for name,want,c1,c2 in [
 ('LOW remove an unquoted <a name=x> anchor','LAUNCH','# L6 probe\n\n<a name=l6probe></a>\n\nText.\n','# L6 probe\n\nText.\n'),
 ('LOW remove an unquoted id=x anchor','LAUNCH','# L6 probe\n\n<div id=l6probe2></div>\n\nText.\n','# L6 probe\n\n<div></div>\n\nText.\n'),
 ('LOW keep an unquoted <a name=x> anchor while editing its line','DOCS-ONLY','# L6 probe\n\n<a name=l6probe></a> old\n','# L6 probe\n\n<a name=l6probe></a> new\n'),
]:
    P1,P2=chain('docs/user-manual/src/l6probe-low.md',c1,c2)
    ok_,why=dnr.link_safe(P1,P2)
    got='DOCS-ONLY' if ok_ else 'LAUNCH'; ok=got==want; fails+= not ok
    print(f'{"PASS" if ok else "FAIL"} want={want} {name} :: link_safe -> {ok_} {why[:120]}')
print('anchor_ids unit:', dnr.anchor_ids('<a name=x> <a name="y"> id=z id="w" {#v}'))
print('FAILS-TOTAL', fails)
