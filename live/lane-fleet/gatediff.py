import json, sys
a = {r["key"]: r for r in json.load(open(sys.argv[1]))}   # node_c reference
b = {r["key"]: r for r in json.load(open(sys.argv[2]))}   # host run
print(f"ref ran={len(a)} rc0={sum(r['rc']==0 for r in a.values())} secs={round(sum(r['secs'] for r in a.values()))} | host ran={len(b)} rc0={sum(r['rc']==0 for r in b.values())} secs={round(sum(r['secs'] for r in b.values()))}")
for k in sorted(set(a) | set(b)):
    ra, rb = a.get(k, {}).get("rc", "ABSENT"), b.get(k, {}).get("rc", "ABSENT")
    if ra != rb: print(f"DIFF {k}: node_c rc={ra} host rc={rb}\n   host tail: {b.get(k,{}).get('tail','')[-400:]!r}")
