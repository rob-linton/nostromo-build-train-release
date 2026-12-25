#!/usr/bin/env python3
"""signed_on_hold.py: open changes the signer has signed at their present head and that a hold keeps from merging (the observer, 26 Dec 2026 09:15 AEDT:
"when you see a signed head whose hold names me, one line with the id is welcome"). One line each: change, head, minutes since the hold file was last
written, who its text names (OBSERVER, XO, ORDER with the numbers and whether they are merged, else TEXT), the text. A hold file written for an
older head says STALE-HEAD. Read only: the signer's log, rr/HOLD-<n>.txt and two GitHub lists. It names what the file says, not what was agreed elsewhere."""
import json, os, re, subprocess, sys, time
LOG = os.environ.get("SIGNER_LOG", "/var/tmp/lane-nine/autosign-timer.log"); RR = os.environ.get("RR", "/var/tmp/example-lane/rr")


def signed(text):
    """the last verdict per change in the last two rounds: {number: head8} where it is SIGN"""
    parts = re.split(r"(?m)^(?=== \S+ round \d+ ready)", text)[-2:]; v = {}
    for n, h, w in re.findall(r"(?m)^#(\d{5}) ([0-9a-f]{8}) base=\S+ (SIGN|REFUSE)", "".join(parts)): v[int(n)] = (h, w)
    return {n: h for n, (h, w) in v.items() if w == "SIGN"}


def judge(n, head, text, merged):
    last = re.split(r"(?=\d{4}-\d\d-\d\dT\S+Z L6)", " ".join(text.split()))[-1]; w = []
    m = re.search(r"HOLD #\d+ at ([0-9a-f]{7,8})", text)
    if m and not head.startswith(m[1][:7]) and head[:7] not in text: w.append("STALE-HEAD")
    if re.search(r"observer", last, re.I) and not re.search(r"\bNAMED\b|name (?:carries|CARRIES)|YES BY NAME|named (?:\(\w\) )?(?:for this head|by the observer)|words YES", last): w.append("OBSERVER")
    if re.search(r"XO names|XO's word|waits for the XO", last): w.append("XO")
    o = [int(x) for x in re.findall(r"#(\d{5})", " ".join(re.findall(r"(?:after|behind)\s+((?:#\d{5}(?:,| and)?\s*)+)", last, re.I))) if int(x) != n]
    if o: w.append("ORDER " + ",".join("#%d=%s" % (x, "merged" if x in merged else "open") for x in o))
    return " ".join(w) or "TEXT", last


def gh(state, limit, fields):
    return json.loads(subprocess.run(["gh", "pr", "list", "-R", "ExampleOrg/sample_project", "--state", state, "--limit", str(limit), "--json", fields], capture_output=True, text=True, check=True).stdout)


def main():
    with open(LOG, "rb") as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 6_000_000)); s = signed(f.read().decode(errors="replace"))
    P = {p["number"]: p for p in gh("open", 200, "number,headRefOid,labels,isDraft")}; M = {p["number"] for p in gh("merged", 200, "number")}; k = 0
    for n, h in sorted(s.items()):
        p = P.get(n); f = "%s/HOLD-%d.txt" % (RR, n)
        if not p or not p["headRefOid"].startswith(h) or not any(l["name"] == "hold" for l in p["labels"]): continue
        t = open(f, errors="replace").read() if os.path.exists(f) else ""; w, last = judge(n, h, t, M); k += 1
        print("#%d %s %4d min  %-22s %s" % (n, h, (time.time() - os.path.getmtime(f)) / 60 if t else -1, w, last[:230] or "no hold file"))
    print("SIGNED-ON-HOLD %s: %d signed changes stand on a hold" % (time.strftime("%H:%M"), k))


if __name__ == "__main__": sys.exit(main())
