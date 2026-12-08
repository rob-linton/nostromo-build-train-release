import json,collections,datetime
R='/var/tmp/lane-nine/'; D=json.load(open(R+'census-data.json')); P=D['prs']; I={r['n']:r for r in P}
INT='integration/ExampleOrg-agents'
kids=collections.defaultdict(list)
for r in P:
    if r['parent']: kids[r['parent']].append(r['n'])
def root(n):
    while I[n]['parent'] in I: n=I[n]['parent']
    return n
def desc(n):
    o=[]; s=[n]
    while s:
        x=s.pop(0); o.append(x); s+=sorted(kids[x])
    return o
def depth(n): return 1+max([depth(k) for k in kids[n]] or [0])
LN={14111:'?',15366:'?'}
MAINR={15985,15937,15931,15645,15614,15366,14152,14111,14053,14021}
main=[r['n'] for r in P if root(r['n']) in MAINR]
A={15411:15410,15556:15391,15571:15570,15573:15572}
Bc=[15308,15313,15317,15319,15325,15328,15331,15339,15342,15354,15358,15367,15372,15428,15433,15707,15712,15386]
C={14021:'its base PR #84015 was closed on main; last touched 22 Nov',14053:'its base branch has no open PR; #83562 under it merged 21 Nov; last touched 21 Nov',15015:'its base PR #85013 was closed and ported into #85871; this small fix is not in #85871, so L5 re-makes it there first'}
close=set(A)|set(Bc)|set(C)
orph=[r['n'] for r in P if r['base']!=INT and not r['parent'] and r['n'] not in MAINR]
surv=sorted(x for n in Bc for x in desc(n) if x not in Bc); surv=sorted(set(surv))
L=[]; w=L.append
w(f"# Open chat-branch PRs: census and proposal\n\nMade by L9 on {datetime.datetime.utcnow():%Y-%m-%d %H:%MZ}. Read-only: nothing on GitHub was changed. PR list taken 14:52Z, compared with integration `{D['tip'][:8]}`. A few heads have moved since (#85755, #84984 and #85838 were pushed around then).\n")
tot=len(P); dr=sum(r['draft'] for r in P); oni=[r for r in P if r['base']==INT]
w(f"## The numbers\n\n- **{tot}** open PRs do not target main: {dr} drafts, {tot-dr} ready.\n- **{len(oni)}** target integration directly; **{tot-len(oni)}** are stacked on another branch.\n- **{len(main)}** of the stacked ones are main work (keyservice, health checks, NAS and so on), not chat work.\n- **{sum(r['conf'] for r in P)}** conflict with integration, **{sum(r['conf_code']>0 for r in P)}** of them in code. A stacked PR counts its parents' conflicts too, so the number to fix by hand is much smaller: 30 ready PRs on integration.\n- **{sum(bool(r['mig']) for r in P)}** carry at least one migration.\n- **{sum(r['upd']<'2026-12-05' for r in P)}** have not been touched since before 5 Dec.\n")
w("## Per lane\n\nThe lane comes from the branch name. `?` means the name has none.\n\n| Lane | Open | Draft | On integration | Stacked | Code conflicts | With a migration | Untouched since before 5 Dec | Proposed close |\n|---|---|---|---|---|---|---|---|---|")
for l in sorted({r['lane'] for r in P},key=lambda x:(x=='?',x)):
    x=[r for r in P if r['lane']==l]; w(f"| {l} | {len(x)} | {sum(r['draft'] for r in x)} | {sum(r['base']==INT for r in x)} | {sum(r['base']!=INT for r in x)} | {sum(r['conf_code']>0 for r in x)} | {sum(bool(r['mig']) for r in x)} | {sum(r['upd']<'2026-12-05' for r in x)} | {sum(r['n'] in close for r in x)} |")
def t(n): return I[n]['title'].replace('|','/')[:90]
w(f"\n## 1. Close list ({len(close)})\n\nKeep every branch when closing: other PRs use some of them as a base.\n\n### Already on integration ({len(A)}): close now\n\nEach is a copy of a main PR that merged and then came across in a main sync. I checked that the main merge commit is in integration.\n\n| PR | Lane | Came in with | Title |\n|---|---|---|---|")
for n,m in A.items(): w(f"| #{n} | {I[n]['lane']} | #{m} | {t(n)} |")
w(f"\n### Folded into #85942 ({len(Bc)}): close now, pointing at #85942\n\n#85942's body lists these as included. I compared their added code lines with its head. For 17 of them all but a few lines are there (at most 92 missing of 8331, in #85308); #85386 has 129 missing of 18236. Missing lines are what a merge rewrites, but I did not read them one by one.\n\nL5's body says to close each when #85942 merges, not before. Closing now loses nothing as long as the branches stay. **L5 should confirm first.**\n\n| PR | Lane | Title |\n|---|---|---|")
for n in Bc: w(f"| #{n} | {I[n]['lane']} | {t(n)} |")
w(f"\nThese {len(surv)} are stacked on that group but are **not** in #85942, so they stay open and get rebuilt on it: "+', '.join('#%d'%n for n in surv)+".\n")
w(f"### Dead or orphaned ({len(C)}): close, with a comment\n\n| PR | Lane | Why | Title |\n|---|---|---|---|")
for n,y in C.items(): w(f"| #{n} | {I[n]['lane']} | {y} | {t(n)} |")
w("\n### Not proposed, but the owner should say keep or close\n\n- **Base PR closed, so no way to land as they are:** "+', '.join(f"#{n} ({I[n]['lane']})" for n in orph if n not in close)+".\n- **Main-work stacks:** "+', '.join(f"#{n} ({len(desc(n))} PR{'s' if len(desc(n))>1 else ''})" for n in sorted(MAINR) if n not in close)+". They do not belong to the chat branch.\n")
W0=sorted([r for r in oni if not r['draft'] and not r['conf'] and r['n'] not in close],key=lambda r:r['n']); W1=sorted([r for r in oni if not r['draft'] and r['conf'] and not r['conf_code'] and r['n'] not in close],key=lambda r:-len(desc(r['n']))); W2=sorted([r for r in oni if not r['draft'] and r['conf_code'] and r['n'] not in close],key=lambda r:-len(desc(r['n'])))
def row(r): return f"| #{r['n']} | {r['lane']} | {len(desc(r['n']))-1} | {r['conf_n']} ({r['conf_code']}) | {'yes' if r['mig'] else ''} | {t(r['n'])} |"
H="| PR | Lane | PRs stacked on it | Conflicting files (code) | Migration | Title |\n|---|---|---|---|---|---|"
w(f"## 2. Restack order\n\nMigrations keep the agreed landing order: #85662, #85518, #85755, #84984, #85849, #85045, #85097, #85684, #85871.\n\n### Step 1: land what needs no restack ({len(W0)})\n\nReady, on integration, no conflict. Some still need rows, a new migration number or a hold lifted.\n\n{H}")
for r in W0: w(row(r))
w(f"\n### Step 2: conflicts in docs only ({len(W1)})\n\nMostly line citations, so these should be quick. Largest stack first.\n\n{H}")
for r in W1: w(row(r))
w(f"\n### Step 3: code conflicts ({len(W2)})\n\nThe owner has to resolve these. Largest stack first.\n\n{H}")
for r in W2: w(row(r))
big=[n for n in sorted({root(r['n']) for r in P if r['base']!=INT},key=lambda n:-len(desc(n))) if len(desc(n))>=6]
w("\n### Step 4: collapse the deep stacks, do not restack them one by one\n\nL5 already did this once: #85942 replaces 18 PRs with one merge. Each stack below would become one to three PRs after its first PR lands.\n\n| First PR | Lane | PRs in the stack | Deepest | By lane | First PR's title |\n|---|---|---|---|---|---|")
for n in big:
    d=desc(n); c=collections.Counter(I[x]['lane'] for x in d); w(f"| #{n} | {I[n]['lane']} | {len(d)} | {depth(n)} | {', '.join(f'{k} {v}' for k,v in c.most_common())} | {t(n)} |")
w(f"\n## 3. Every open PR\n\n`Conflict`: files that conflict with integration, code files in brackets. `Behind`: integration commits the head lacks.\n\n| PR | Lane | Base | State | Updated | Migration | Conflict | Behind | Proposal | Title |\n|---|---|---|---|---|---|---|---|---|---|")
for r in sorted(P,key=lambda r:(root(r['n']),r['n'])):
    n=r['n']; b='integration' if r['base']==INT else (f"#{r['parent']}" if r['parent'] else r['base'].replace('PR/',''))
    p='close' if n in close else 'rebuild on #85942' if n in surv else 'main work' if n in main else 'base closed: owner' if root(n) in orph else 'land' if r in W0 else 'step 2' if r in W1 else 'step 3' if r in W2 else 'draft' if r['base']==INT else f"with #{root(n)}"
    w(f"| #{n} | {r['lane']} | {b} | {'draft' if r['draft'] else 'ready'} | {r['upd'][5:]} | {len(r['mig']) or ''} | {str(r['conf_n'])+' ('+str(r['conf_code'])+')' if r['conf'] else 'no'} | {r['behind']} | {p} | {t(n)} |")
open(R+'census-open-chat-prs.md','w').write('\n'.join(L)+'\n')
print('close',len(close),'surv',len(surv),'orph',orph,'main',len(main),'W',len(W0),len(W1),len(W2)); print('big',[(n,len(desc(n))) for n in big],sum(len(desc(n)) for n in big))
