"""The timer's own choice line, taken out of the file given and run with a stand-in for gh: 200 changes, 75 of them on hold, over 30 rounds. test_rounds.py <autosign-timer.sh>"""
import os,re,subprocess,sys,tempfile,random
src=open(sys.argv[1]).read(); line=re.search(r"\n  prs=\$\(for b in .*",src)[0].split('   # optimiser')[0]
random.seed(7); nums=random.sample(range(18000,20700),200); held=set(nums[:75]); bad=[]
with tempfile.TemporaryDirectory() as t:
    g=open(t+'/gh','w'); g.write('#!/bin/bash\ncase "$*" in *integration*) ;; *) cat %s/list;; esac\n'%t); g.close(); os.chmod(t+'/gh',0o755)
    def rounds(H,n=30):
        open(t+'/list','w').write(''.join(f'{int(x in H)} {x}\n' for x in nums))
        o=subprocess.run(['bash','-c',f'for ((i=0;i<{n};i++)); do {line}\necho "$prs"; done'],capture_output=True,text=True,env=dict(os.environ,PATH=t+':'+os.environ['PATH'])).stdout
        return [set(map(int,l.split())) for l in o.splitlines()]
    R=rounds(held); free=set(nums)-held
    if not all(free<=r for r in R): bad.append('a change without a hold is missing from a round (its row may just have ended)')
    for h in held:
        for k in range(28):
            if sum(h in R[k+j] for j in range(3))!=1: bad.append(f'held {h} is not graded exactly once in rounds {k} to {k+2}'); break
    h=next(x for x in held if x not in R[4]); R2=rounds(held-{h})
    if h not in R2[4]: bad.append('a change whose hold is lifted is not in the very next round')
    big=max(len(r) for r in R)
    if big>len(free)+40: bad.append(f'the largest round has {big} changes: the held ones are not spread')
print('largest round',big,'smallest',min(len(r) for r in R),'| graded in 3 rounds',sum(len(r) for r in R[:3])); print('\n'.join(bad) or 'OK'); sys.exit(bool(bad))
