import json,sys,re,os
sys.path.insert(0,'/tmp/lane_six')
from wsp_cls import classify
R=json.load(open('/tmp/lane_six/wsp_rows.json'))
def short(l,n=200): return ' '.join(l.split())[:n]
# overrides for OTHER rows: (unit,substring)->(waiting,class,tag,reason)
OV={
 ('rows-176','gated-split'):[('gated85779fa/fb/fc','NARROW','diff-selected gated split x3')],
 ('rows-203dt','gated-split'):[('gated84040fa/fb/fc','NARROW','diff-selected gated split x3')],
 ('rows-282t','gated-split'):[('gated84040fa/fb/fc','NARROW','diff-selected gated split x3')],
 ('rows-203dt','queue-X-fe.sh'):[('l5fe14040','WHOLE','queue-X-fe.sh full = whole frontend flutter test')],
 ('rows-282t','queue-X-fe.sh'):[('l5fe14040','WHOLE','queue-X-fe.sh full = whole frontend flutter test')],
 ('rows-340','queue-X-fe.sh'):[('l5f14040','WHOLE','queue-X-fe.sh full = whole frontend flutter test')],
 ('rows-452','gatedd1'):[('gatedd1','NARROW','plain gated (diff-selected, no --all)')],
 ('rows-452','l3d1lab'):[('l3d1lab','NARROW','lab deb/build set, no test suite')],
 ('rows-455','l7cb15836n'):[('l7cb15836n','NARROW','gate test-build-train.sh')],
 ('rows-470','l4b3'):[('l4b3','NARROW','B-3 measurement build/run, not a test suite')],
}
RQ={'queue-X-l7-15423lic.sh':('WHOLE','cargo test -p sample_project-license-cli whole crate (small crate)'),
    'queue-X-l3-d1.sh':('WHOLE','step nas-all: cargo test -p sampleci-nas whole crate')}
data=[]
for r in R:
    u=r['unit'][len('l6-postcut-'):]
    items=[]
    for k,tag,w,l in r['rows']:
        if w is False: continue
        if k=='OTHER':
            hit=None
            for (uu,sub),v in OV.items():
                if uu==u and sub in l: hit=v
            if hit is None: continue  # already logged / not a waiting row
            # only keep if no out line (verified by hand for non-listed)
            for t,c,why in hit: items.append((t,c,why,l))
            continue
        c,why=classify(k,tag,l)
        if k=='rq':
            for sc,(cc,ww) in RQ.items():
                if sc in l: c,why=cc,ww; break
            else: c,why='NARROW','script steps checked (clippy/filtered tests)'
        if k=='gated' and 'L6_GATED_MODE' in l:
            c='WHOLE'; why=('GATED-ALL: --all, every label ($4 is ^T:)' if re.search(r"'\^T:'",l) else 'GATED-LABEL: --all, filtered to named feature-set label(s) = whole-crate nextest run per label')
        if k=='dump': c,why='NARROW','style_dump filtered test'
        if tag is None: tag='?'
        items.append((tag,c,why,l))
    # header trigger/wait notes
    txt=open(r['script'],errors='replace').read()
    notes=[]
    for m in re.finditer(r'while systemctl --user is-active --quiet (\S+)',txt): notes.append('waits unit '+m.group(1))
    for m in re.finditer(r'(TRIGGER[^\s;"]*|/tmp/lane_six/[A-Za-z0-9_.-]*(?:cut|CUT)[A-Za-z0-9_.-]*)',txt): notes.append('mentions '+m.group(1))
    notes=sorted(set(notes))
    data.append(dict(unit=u,script=r['script'],items=items,notes=notes))
json.dump(data,open('/tmp/lane_six/wsp_final.json','w'))
lines=['# Whole-suite WAITING rows inventory (read-only, '+os.popen('date -u +%FT%TZ').read().strip()+')','',
 'Method: parsed each active l6-postcut-* launcher (125 units), matched every row tag against its .out; a row with no line in .out is WAITING (includes the one in slot-pick wait). Classes: SIGNER-GATE (gate row with scripts/check-tests-lane.sh), WHOLE, NARROW. Parser and classifier: /tmp/lane_six/wsp_*.py; machine data /tmp/lane_six/wsp_final.json.','',
 'Judgment calls (flagged, not hidden): (a) plain `gated` rows (diff-selected by gated-rows.py, run via nextest-lanes) are NARROW; only `L6_GATED_MODE=--all` gated rows are WHOLE. (b) `cargo test -p crate` with a positional/after-`--` name filter is NARROW; with no filter, or `--lib` with no name filter, WHOLE. (c) tools crates (sampleci-console, sampleci-ctl via --manifest-path, no filter) are counted WHOLE as whole-crate runs. (d) `queue-X-fe.sh full` (whole frontend flutter test) is WHOLE. (e) rq rows classified by reading their script (queue-X-l7-15423lic.sh, queue-X-l3-d1.sh WHOLE; others narrow). (f) a for-loop launcher (393s7c) lists its per-PR rows once.','',
 '| unit | launcher | WAITING rows (tag : class : reason) | WHOLE | other WAITING | all WHOLE/SIGNER? |','|---|---|---|---|---|---|']
allw=[];mixed=[];wunits=0;sigonly=[]
for d in sorted(data,key=lambda d:d['unit']):
    its=d['items']
    if not its: continue
    nw=sum(1 for i in its if i[1]=='WHOLE'); ns=sum(1 for i in its if i[1]=='SIGNER-GATE'); nn=sum(1 for i in its if i[1]=='NARROW')
    # compress listing
    def fmt(i):
        return f"{i[0]}:{i[1][0] if i[1]!='SIGNER-GATE' else 'S'}"
    lst='; '.join(f"{i[0]}:{i[1]}:{i[2][:40]}" for i in its if i[1]=='WHOLE')
    nar=', '.join(i[0] for i in its if i[1]=='NARROW')
    sg=', '.join(i[0] for i in its if i[1]=='SIGNER-GATE')
    cell=(f"WHOLE[{lst}] " if lst else '')+(f"SIGNER[{sg}] " if sg else '')+(f"NARROW[{nar}]" if nar else '')
    allok='YES' if nn==0 else 'NO'
    lines.append(f"| {d['unit']} | {os.path.basename(d['script'])} | {cell} | {nw} | {ns+nn} (signer {ns}, narrow {nn}) | {allok} |")
    if nw>0:
        wunits+=1
        (allw if nn==0 else mixed).append(d)
    if nw==0 and nn==0: sigonly.append(d['unit'])
lines+=['',f'## Units with WAITING WHOLE rows: {wunits}','',f'### ALL waiting rows WHOLE or SIGNER-GATE ({len(allw)} units): stopping loses nothing else','']
for d in allw:
    its=d['items']; lines.append(f"- {d['unit']} ({os.path.basename(d['script'])}): "+', '.join(f"{i[0]}={i[1]}" for i in its)+(' ; notes: '+'; '.join(d['notes']) if d['notes'] else ''))
lines+=['',f'### MIXED: WHOLE with NARROW waiting rows ({len(mixed)} units)','']
for d in mixed:
    lines.append(f"#### {d['unit']} ({os.path.basename(d['script'])})"+(' ; notes: '+'; '.join(d['notes']) if d['notes'] else ''))
    for i in d['items']:
        if i[1]=='WHOLE': lines.append(f"- WHOLE {i[0]} [{i[2][:70]}]: `{short(i[3])}`")
    for i in d['items']:
        if i[1]=='NARROW': lines.append(f"- NARROW {i[0]}: `{short(i[3],200)}`")
    for i in d['items']:
        if i[1]=='SIGNER-GATE': lines.append(f"- SIGNER {i[0]}: `{short(i[3],120)}`")
lines+=['',f'## Units with only SIGNER-GATE waiting rows (no WHOLE, no NARROW): {len(sigonly)}',', '.join(sigonly)]
nonw=[d['unit'] for d in data if d['items'] and not any(i[1]=='WHOLE' for i in d['items'])]
lines+=['',f'## Units with waiting rows but no WHOLE: {len(nonw)}',', '.join(nonw)]
lines+=['','## Launcher waits/triggers (units whose scripts wait on another unit or mention TRIGGER/cut)']
for d in data:
    if d['notes'] and d['items']: lines.append(f"- {d['unit']}: "+'; '.join(d['notes']))
gonly=[d['unit'] for d in data if any(i[1]=='WHOLE' for i in d['items']) and all((i[1]!='WHOLE') or i[2].startswith('GATED-LABEL') for i in d['items'])]
lines+=['','## Units whose ONLY WHOLE rows are GATED-LABEL (weakest WHOLE call: named feature-set label under --all, a whole-crate nextest run; the Captain order may or may not mean these)',', '.join(gonly)]
open('/tmp/lane_six/wholesuite-pending.md','w').write('\n'.join(lines)+'\n')
print(wunits,len(allw),len(mixed),len(sigonly),len(nonw))
