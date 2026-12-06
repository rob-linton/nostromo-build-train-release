import json, sys, glob
def dup_hook(pairs):
    keys=[k for k,_ in pairs]; d=set(k for k in keys if keys.count(k)>1)
    if d: raise ValueError(f"duplicate keys {sorted(d)[:5]}")
    return dict(pairs)
bad=0
for f in glob.glob('frontend/assets/i18n/*.json')+glob.glob('chat/assets/i18n/*.json'):
    try: json.load(open(f), object_pairs_hook=dup_hook)
    except Exception as e: bad+=1; print("BAD", f, str(e)[:200])
print("i18n json ok" if not bad else f"{bad} bad")
