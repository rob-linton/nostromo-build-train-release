# keepboth.py <file> [<file>...]: resolve every conflict hunk by keeping HEAD's lines then the incoming lines (both sides).
import re, sys
for p in sys.argv[1:]:
    s = open(p).read()
    s, n = re.subn(r'<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n', lambda m: m.group(1) + m.group(2), s, flags=re.S)
    open(p, 'w').write(s); print(p, "hunks kept-both:", n)
