import importlib.util,sys
sys.argv=['x']
s=importlib.util.spec_from_file_location('a','/var/tmp/lane-nine/autosign-l9.py');m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)
t=open('/tmp/lane_six/'+sys.argv[0]) if 0 else None
for f in ('s-l9Vh-d69a9431.txt','s-opFW-c50e8933.txt'):
    c=open('/tmp/lane_six/'+f).read().split('\n')[0].split('|',1)[1]
    for d in m.fg_invocations(c): print(f,{k:v for k,v in d.items() if k!='feats'})
