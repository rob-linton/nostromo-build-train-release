#!/usr/bin/env python3
"""A302: the step is put into a REAL row script at one place, and the whole script stays valid shell. usage: <patched detached-rr.py> <a real row .sh>"""
import re, subprocess, sys
s = open(sys.argv[1]).read(); row = open(sys.argv[2], errors="replace").read()
g = {"sys": sys, "tag": "t", "__name__": "x"}; exec(s[s.index("# A302"):s.index("def popen(")], g)
row = row[row.index("exec 3< <(sleep"):] if "exec 3< <(sleep" in row else row
new = g["vendor_cure"](row)
def ok(n, c): print("ok  " if c else "FAIL", n); ok.bad |= not c
ok.bad = False
ok("put in once", new.count("L6_VENDOR_EOF") == 2 and new != row)
i = new.index("L6_VENDOR_EOF"); ok("after the checkout and its guard", new.index("REMOTE-RUN GUARD FAILED") < i < new.index("REMOTE-RUN START"))
ok("the build folder is set before it", 0 < new.index("L6_LO_TGT=/") < i)
ok("the rest is the same", new.replace(g["L6_VENDOR"], "\n") == row)
ok("the whole script is valid shell", subprocess.run(["bash", "-n"], input=new, text=True, capture_output=True).returncode == 0)
c = new[new.index("BVM_CMD="):]; ok("no single quote in the step", "'" not in g["L6_VENDOR"])
ok("another shape is left alone", g["vendor_cure"]("echo hi") == "echo hi")
ok("too long is left alone", g["vendor_cure"](row + "x" * 131072) == row + "x" * 131072)
print("BAD" if ok.bad else "OK"); sys.exit(ok.bad)
