import re,subprocess,sys
H=sys.argv[1]
def tests(path,prefix):
    src=subprocess.run(['git','show',f'{H}:{path}'],capture_output=True,text=True).stdout.split('\n')
    modstack=[];depth=0;pend=False;out=[];ign=False
    for l in src:
        m=re.match(r'\s*(pub(\(crate\))? )?mod (\w+)\s*\{',l)
        if m: modstack.append((m.group(3),depth))
        if re.match(r'\s*#\[(tokio::)?test',l): pend=True
        elif re.match(r'\s*#\[ignore',l) and pend: ign=True
        elif pend:
            m2=re.match(r'\s*(pub )?(async )?fn (\w+)',l)
            if m2:
                out.append(('::'.join(prefix+[x[0] for x in modstack]+[m2.group(3)]),ign)); pend=False; ign=False
        depth+=l.count('{')-l.count('}')
        while modstack and depth<=modstack[-1][1]: modstack.pop()
    return out
def show(label,path,prefix,sub):
    t=tests(path,prefix); h=[x for x in t if sub in x[0]]
    print(label,'match',len(h),'ignored',sum(1 for x in h if x[1]),'total',len(t))
show('trust','backend/crates/sampleci-agent/src/trust.rs',['trust'],'trust::')
show('engine','backend/crates/sampleci-agent/tests/engine.rs',[],'s28_7_7')
show('inside','backend/crates/sampleci-agent/tests/pr_2026_12_22_s28_7_7_runner_inside_reads_tests.rs',[],'')
show('l12','backend/crates/sampleci-agent/tests/pr_2026_12_14_l12_runner_memory_tests.rs',[],'')
show('control_pg','backend/crates/sampleci-agent/tests/control_pg.rs',[],'s16_2_a_saved_exchange_that_read_a_lost_file')
