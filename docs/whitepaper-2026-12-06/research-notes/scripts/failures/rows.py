import re,sys,collections
S=sys.argv[1]
merged={}
for fn in ('/var/tmp/example-lane/rr/automerge.log','/var/tmp/example-lane/rr/automerge-l9.log'):
    for ln in open(fn,errors='replace'):
        m=re.match(r'\S+ AUTOMERGED #(\d+) ([0-9a-f]{8}) -> (\S+)',ln)
        if m: merged[m.group(1)]=m.group(2)
print("distinct PRs AUTOMERGED in both logs:",len(merged))
kinds=collections.Counter(); cov=collections.defaultdict(lambda: collections.Counter()); un=collections.defaultdict(set)
for n in open(S+'/launch-names.txt'):
    n=n.strip()[:-len('.launch.out')]
    m=re.match(r'^(cover|gated|gate|l9unionc|l9unionhc|l9union|l9unionforeign|l9uniontip)(\d{4,5})([a-z0-9]*)-([0-9a-f]{8})-([0-9a-z]+)$',n)
    if not m:
        kinds[re.sub(r'\d+.*','',n)[:14]]+=1; continue
    kind,pr,gate,sha,slot=m.groups(); kinds[kind]+=1
    if kind=='cover': cov[pr][sha]+=1
    if kind.startswith('l9union'): un[pr].add(sha)
print("row launch records by kind (top):",kinds.most_common(22))
tot=sum(sum(c.values()) for c in cov.values()); prs=len(cov); heads=sum(len(c) for c in cov.values())
print(f"cover rows {tot}; PRs {prs}; distinct (PR,head) {heads}; heads/PR mean {heads/prs:.2f}; rows/head mean {tot/heads:.2f}")
hd=collections.Counter(len(c) for c in cov.values()); print("PRs by number of covered heads:",sorted(hd.items()))
mrows=orows=0; mp=0
for pr,c in cov.items():
    if pr in merged:
        mp+=1
        for sha,k in c.items():
            if sha==merged[pr]: mrows+=k
            else: orows+=k
print(f"merged PRs with cover rows: {mp}; their cover rows on the merged head: {mrows}; on other (superseded) heads: {orows} ({100*orows/(mrows+orows):.1f}%)")
unm=sum(sum(c.values()) for pr,c in cov.items() if pr not in merged)
print("cover rows of PRs not (yet) merged by the loops:",unm)
ut=sum(len(v) for v in un.values()); print("union rows: PRs",len(un),"distinct (PR,sim-head) rows",ut)
