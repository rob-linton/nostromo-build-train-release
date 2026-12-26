#!/usr/bin/env python3
"""signed_on_hold.py: open changes the signer has signed at their present head and that a hold keeps from merging (the observer, 26 Dec 2026 09:15 AEDT:
"when you see a signed head whose hold names me, one line with the id is welcome"). One line each: change, head, minutes since the hold file was last
written, who its text names (OBSERVER, XO, ORDER with the numbers and whether they are merged, else TEXT), the text. A hold file written for an
older head says STALE-HEAD. MET: the text asks only for what a signature proves (green rows, lane 9's line) or for changes that are on main: lane 6 may lift it. Read only: the signer's log, rr/HOLD-<n>.txt and two GitHub lists. It names what the file says, not what was agreed elsewhere.
READY-ON-HOLD (26 Dec 2026, the flow review: 11 such changes, the oldest 2.3 h): a change with a hold label gets no arm, so it is never signed and was in no
list. Shown: the label, lane 9's CLEAN at this head, ended rows only, and the signer's last round refusing for the missing arm alone. CONFLICTS is said too."""
import json, os, re, sqlite3, subprocess, sys, time
LOG = os.environ.get("SIGNER_LOG", "/var/tmp/lane-nine/autosign-timer.log"); RR = os.environ.get("RR", "/var/tmp/example-lane/rr")
STAGE89 = "/var/tmp/lane-nine"


def signed(text):
    """the last verdict per change in the last four rounds (a held change is graded every third): {number: head8} where it is SIGN"""
    parts = re.split(r"(?m)^(?=== \S+ round \d+ ready)", text)[-4:]; v = {}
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
    if (not w or len(w) == 1 and w[0].startswith("ORDER ") and "=open" not in w[0]) and met(last): w.append("MET")
    return " ".join(w) or "TEXT", last


def met(text):
    """does the text ask only for what a signature already proves (green rows, lane 9's line, the name it says it has)? 26 Dec 2026, flow review 31: four changes
    stood signed 1 to 4.7 h like that, 13 PR-hours of the last two hours' merges. An order counts as met only when judge() found every number merged."""
    t = re.sub(r"^.*?L6(?:, XO GO)?(?:; DRAFT)?\):|reader: L\d+", " ", text); b = re.findall(r"\(([^()]*)\)", t); t = re.sub(r"\([^()]*\)", "", t)
    parts = lambda x: [y for y in (z.strip(" .") for z in re.split(r"[;,.]|\band (?=its)", x)) if y]
    return bool(text) and not re.search(r"[()]", t) and all(re.fullmatch(MET, x) for x in parts(t)) and all(re.fullmatch(IN_BRACKETS, x) for y in b for x in parts(y))


# what a bracket may say: who gave a name and when, a commit, that no product line moved. Anything else is a condition (the observer, 26 Dec 2026: "(and the Captain's word on q99)")
IN_BRACKETS = (r"(?ix) (?:observer|XO|L\d+)?\ ?\d\d:\d[\dx](?:\ through\ the\ XO)? | through\ the\ XO | observer | a | [0-9a-f]{7,10} | address:\ the\ XO | no\ name\ owed"
               r"| one\ test\ line | no\ product\ line\ moved | read | no\ HIGH | it\ files\ itself")


# every part of the text must be one of these (a list of what may be there, not of what may not: the first try let "landing order by number: ..., then #89706" through)
MET = (r"(?ix) INTERNAL(?:\ docs)?(?::\ waits\ for\ L9's\ line\ on\ this\ id)? | 44\ BLOCKER | L\d+ | XO\ GO | order:\ none | (?:named|name\ carries|the\ name\ carries)(?:\ from\ \w+)?(?:\ \d\d:\d\d)? | carried\ \d\d:\d\d | words\ YES | no\ name\ owed"
       r"| (?:only\ )?(?:after|behind)\ (?:\#\d{5}(?:\ and)?\s*)+ | (?:(?:waits?(?:\ for|:)|off\ when)\ )?(?:its\ |the\ |then\ )*(?:L9's\ line|L9\ line)(?:\ (?:here|at\ this\ head|on\ this\ id))?"
       r"| (?:(?:waits?(?:\ for|:)|off\ when|then|and)\ )*(?:its|the|a)?\ ?(?:whole\ |green\ |automatic\ )*rows?(?:\ l\d\w+)?(?:\ (?:is|are)\ green)?"
       r"| its\ one\ file\ first | one\ import\ line\ joined\ by\ hand | L\d+'s\ test\ red\ on\ main\ and\ green\ here | its\ Rust\ was\ never\ compiled:\ the\ automatic\ row")


def ready(p, verdicts, rows):
    """may be ready: on the hold label, CLEAN at this head as its last verdict, and at least one row ended with none still to come"""
    v = [l for l in verdicts if p["headRefOid"] in l]
    return (not p["isDraft"] and any(l["name"] == "hold" for l in p["labels"]) and bool(v) and "\tCLEAN" in v[-1]
            and "ended" in rows and not {"running", "queued", "waiting"} & set(rows))


def only_the_arm(why): return bool(why) and all(w.startswith("A: no arm result") for w in why)


def refused(text):
    """{number: (head8, [reasons])} of the signer's last verdict in its last four rounds, where it is REFUSE; a reason starts with one letter, a note with a word"""
    parts = re.split(r"(?m)^(?=== \S+ round \d+ ready)", text)[-4:]; v = {}
    for n, h, w, b in re.findall(r"(?m)^#(\d{5}) ([0-9a-f]{8}) base=\S+ (SIGN|REFUSE)[^\n]*\n((?:   [^\n]*\n)*)", "".join(parts)):
        v[int(n)] = (h, re.findall(r"(?m)^   ([A-Z]: .*)$", b) if w == "REFUSE" else [])
    return v


def condition(body):
    """the description's own line on its hold ("" when it names none): 26 Dec 2026, three of four READY-ON-HOLD changes had one"""
    m = re.search(r"(?im)^.*(?:\bon hold (?:for|until)\b|`?hold`? label waits|\bit waits for\b|\bwaiting for \(label|\blands? (?:only |last|after )|\bonly after #).*$", body or "")
    return re.sub(r"[*`]", "", m[0]).strip()[:200] if m else ""


def on_label(P, done, R):
    V = open(STAGE89 + "/review-verdicts.tsv", errors="replace").read().splitlines(); k = 0
    c = sqlite3.connect("file:%s?mode=ro" % os.path.expanduser("~/train-v3/state.db"), uri=True)
    for n, p in sorted(P.items()):
        h = p["headRefOid"]; r = c.execute("select state, ended_at from rows where sha=?", (h,)).fetchall()
        if n in done or not ready(p, V, [x[0] for x in r]): continue
        if R.get(n, ("",))[0] != h[:8] or not only_the_arm(R[n][1]): continue
        f = "%s/HOLD-%d.txt" % (RR, n); t = " ".join(open(f, errors="replace").read().split())[-200:] if os.path.exists(f) else "no hold file"; k += 1
        print("#%d %s %4d min  READY-ON-HOLD %s%s" % (n, h[:8], (time.time() - max(x[1] or 0 for x in r)) / 60, "CONFLICTS " if p.get("mergeable") == "CONFLICTING" else "", t + "; its description: " + (condition(p.get("body")) or "names no condition")))
    print("READY-ON-HOLD %s: %d changes wait only for their hold to be lifted, no arm and no signature yet; read each one's own condition first" % (time.strftime("%H:%M"), k))


def gh(state, limit, fields):
    return json.loads(subprocess.run(["gh", "pr", "list", "-R", "ExampleOrg/sample_project", "--state", state, "--limit", str(limit), "--json", fields], capture_output=True, text=True, check=True).stdout)


def main():
    with open(LOG, "rb") as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 6_000_000)); t = f.read().decode(errors="replace"); s = signed(t); R = refused(t)
    P = {p["number"]: p for p in gh("open", 200, "number,headRefOid,labels,isDraft,mergeable,body")}; M = {p["number"] for p in gh("merged", 200, "number")}; k = 0; done = set()
    for n, h in sorted(s.items()):
        p = P.get(n); f = "%s/HOLD-%d.txt" % (RR, n)
        if not p or not p["headRefOid"].startswith(h) or not any(l["name"] == "hold" for l in p["labels"]): continue
        done.add(n); t = open(f, errors="replace").read() if os.path.exists(f) else ""; w, last = judge(n, h, t, M); k += 1
        print("#%d %s %4d min  %-22s %s" % (n, h, (time.time() - os.path.getmtime(f)) / 60 if t else -1, w, last[:230] or "no hold file"))
    print("SIGNED-ON-HOLD %s: %d signed changes stand on a hold" % (time.strftime("%H:%M"), k))
    on_label(P, done, R)


if __name__ == "__main__": sys.exit(main())
