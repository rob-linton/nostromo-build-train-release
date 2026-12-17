import importlib.util,subprocess,sys
sys.argv=['x']
sp=importlib.util.spec_from_file_location('sg','/var/tmp/lane-nine/autosign-l9.py'); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
R='/home/reviewer/src/sample_project6'; U='backend/crates/sample_project-api'; P=U+'/src/tasks/classification/budgets.rs'
toml=subprocess.run(['git','-C',R,'show','0960b33c:'+U+'/Cargo.toml'],capture_output=True,text=True).stdout
lib='( ../scripts/nextest-lanes.sh --slots 2 --fresh test -- --locked -p sample_project-api --features test-license-injection,dev-mock-storage --lib --no-fail-fast )'
cands={'nextest lib':lib,'cargo test lib default':'cargo test --locked -p sample_project-api --lib -- x','check no-default':'cargo check --locked -p sample_project-api --no-default-features','check default':'cargo check --locked -p sample_project-api','check all-targets':'cargo check --locked -p sample_project-api --all-targets','check all-features':'cargo check --locked -p sample_project-api --all-features'}
for e in ('feature = "block_compression_zstd"','not(feature = "block_compression_zstd")','FG_H1'):
    e=m.FG_H1+'feature = "block_compression_zstd"' if e=='FG_H1' else e
    info=m.fg_crate(U,{P:e},toml); print(e[:75],'=>',None if info is None else (info if isinstance(info,str) else {k:str(v)[:80] for k,v in info['files'].items() if 'budgets' in k}))
    if isinstance(info,dict) and P in info['files']:
        for n,c in cands.items():
            why=m.fg_build_why(U,info,[P],{'f':{'steps':[('L',0)]}},lambda f,l:c); print('   ',n,'OK' if why is None else 'NO')
