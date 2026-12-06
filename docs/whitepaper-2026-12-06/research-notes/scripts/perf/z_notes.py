#!/usr/bin/env python3
"""Assemble the notes file: copy notes-template.md, replacing {{T|out-file|marker|nth}} with the nth markdown table after the marker."""
import sys, os, re
S = os.path.dirname(os.path.abspath(__file__))
def grab(out, marker, nth):
    L = open(f"{S}/{out}").read().split("\n"); i = next(k for k, l in enumerate(L) if marker in l); seen = 0
    while True:
        while not L[i].startswith("|"): i += 1
        seen += 1; j = i
        while j < len(L) and L[j].startswith("|"): j += 1
        if seen == nth: return "\n".join(L[i:j])
        i = j
t = open(f"{S}/notes-template.md").read()
t = re.sub(r"\{\{T\|([^|]+)\|([^|]+(?:\|[^|}]+)*?)\|(\d+)\}\}", lambda m: grab(m.group(1), m.group(2), int(m.group(3))), t)
open(sys.argv[1], "w").write(t); print("wrote", sys.argv[1], len(t), "bytes;", t.count("\n"), "lines; unresolved placeholders:", t.count("{{T|"))
