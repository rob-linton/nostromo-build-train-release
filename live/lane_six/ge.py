import sys,runpy,importlib.util
sp=importlib.util.spec_from_file_location('as9','/var/tmp/lane-nine/autosign-l9.py'); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
g=m.gate_evidence
def dbg(ev):
    r=g(ev)
    if 'sampleci-llm-addon' in str(ev.get('script')): print('DBG',r,{k:(str(v)[:200]) for k,v in ev.items()},file=sys.stderr)
    return r
m.gate_evidence=dbg
sys.argv=['autosign-l9',sys.argv[1]]
m.main()
