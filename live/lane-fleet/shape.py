import sys, re
# prints only the SHAPE of each line (labels and lengths), never a value
for i, l in enumerate(sys.stdin.read().splitlines(), 1):
    s = l.strip()
    lab = re.split(r'[:=]', s, 1)[0].strip() if re.search(r'[:=]', s) and len(re.split(r'[:=]', s, 1)[0]) < 40 else ''
    kind = 'AKID' if re.search(r'\b(AKIA|ASIA)[A-Z0-9]{16}\b', s) else ('40ch' if re.search(r'(?<![A-Za-z0-9/+=])[A-Za-z0-9/+=]{40}(?![A-Za-z0-9/+=])', s) else '')
    print(i, repr(lab) if lab and not re.search(r'(AKIA|ASIA)', lab) else '-', kind, len(s))
