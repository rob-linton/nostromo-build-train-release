# Two heads of a small project through the REAL remote_run_script + the REAL queue program's lock file, in a scratch root. Touches no row.
import importlib.util,sys,os,shlex,json
os.environ['BUILD_TRAIN_VM_OWN_ROOT']='/home/builduser/opt-rowtest/slot'
sp=importlib.util.spec_from_file_location('bt',sys.argv[1]); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
m.REMOTE_RUN_TARGET='/home/builduser/opt-rowtest/slot/remote-target-x'; m.REMOTE_RUN_CLONE='opt-rowtest/slot/remote-clone'; m.REMOTE_RUN_WT_BASE='/home/builduser/opt-rowtest/slot/remote-wt'; m.REMOTE_RUN_KEPT=False
def s(sha,pre=0,post=0): return m.remote_run_script(sha,['bash','-c','sleep %d; cargo run -q --offline; cargo test -q --offline 2>&1 | grep -E "test result" | head -1; sleep %d'%(pre,post)],'2')
print(s(sys.argv[2],int(sys.argv[3]),int(sys.argv[4])))
