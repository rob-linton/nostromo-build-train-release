def segs(cmd): return [s.split() for s in re.split(r'[;&|()]|\$\(|`', cmd)]
def named(cmd):
    seen = False
    for w in segs(cmd):
        if 'cargo' in w:
            w = w[w.index('cargo'):]; sub = next((x for x in w[1:] if not x.startswith(('+', '-'))), '')
            if sub == 'fmt': continue
            if sub not in ('test', 'nextest'): return False
            pre = w[:w.index('--')] if '--' in w else w
            if not any(x in ('--test', '--lib', '--bin', '--doc') or x.startswith(('--test=', '--bin=')) for x in pre): return False
            seen = True
        elif any(x.endswith('nextest-lanes.sh') for x in w):
            # L6 14 Dec (nextest-v1, XO): a named nextest step is ../scripts/nextest-lanes.sh ... -- ... -E 'binary(...)/test(...)';
            # segs() splits at '(' so the -E word is followed by its 'binary / 'test token. No -E filter = a whole crate: refused.
            post = w[w.index('--') + 1:] if '--' in w else []
            e = post[post.index('-E') + 1] if '-E' in post and post.index('-E') + 1 < len(post) else ''
            if not e.strip('\'"').startswith(('binary', 'test')): return False
            seen = True
        elif 'flutter' in w and 'test' in w:
            if not any(x.endswith('_test.dart') for x in w): return False
            seen = True
    return seen
