#!/usr/bin/env python3
"""open_now.py: write the "OPEN NOW" table at the top of the lanes' list (the XO's yes, 27 Dec 2026 05:02 AEDT).

  open_now.py [--jobs FILE] [--list FILE] [--dry]

FILE of jobs: one line a lane, `L5<TAB>newest job; next job; ...`, and as many lines `ALL<TAB>sentence` as are for everybody: they stand above the
table. The table goes above `## Rules` and replaces the one before it; no other line of the
list changes. Refused, and nothing written: a lane missing or twice, a `|` in a job, no single `## Rules` line, or a list that moved meanwhile.
The rows read `| L5: |`, so a search for `| L5 |` still finds the lane's long row. Keeps a backup beside the jobs file.
"""
import argparse, hashlib, os, re, shutil, sys, time

LANES = [f"L{n}" for n in range(1, 22)]
HEAD = ('## OPEN NOW ({hm}, kept by the optimiser on the XO\'s yes of 27 December 05:02)\n'
        'Start here. Newest first. The long text of a job is at the END of your row below. When these are done, read your row below to its end before you say '
        '"nothing open": what stands there counts until you have reported it done. Your report is enough to take a job out.\n\n| Lane | Open now |\n|---|---|\n')


def jobs(text):
    out, every = {}, []
    for l in text.splitlines():
        if not l.strip() or l.startswith("#"):
            continue
        k, _, v = l.partition("\t")
        if k == "ALL" and v.strip() and "|" not in v:
            every.append(v.strip()); continue
        if k not in LANES or k in out or not v.strip() or "|" in v:
            raise ValueError(f"bad job line: {l[:80]!r}")
        out[k] = v.strip()
    if len(out) != len(LANES):
        raise ValueError("no line for " + ", ".join(k for k in LANES if k not in out))
    return out, every


def with_table(s, j, hm):
    j, every = j
    s = re.sub(r"^## OPEN NOW .*?(?=^## Rules$)", "", s, flags=re.S | re.M)
    if len(re.findall(r"^## Rules$", s, flags=re.M)) != 1:
        raise ValueError("the list has not exactly one '## Rules' line")
    head = HEAD.format(hm=hm)
    if every:
        head = head.replace("\n\n| Lane |", "\n\n" + "\n".join(f"**For everybody: {x}**" for x in every) + "\n\n| Lane |")
    t = head + "".join(f"| {k}: | {j[k]} |\n" for k in LANES) + "\n"
    return re.sub(r"^## Rules$", lambda m: t + "## Rules", s, flags=re.M)


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--jobs", default="/var/tmp/bt-narrow-stage/open-now.tsv")
    a.add_argument("--list", default="/var/tmp/xo-handoff/LANE-LISTS-25DEC.md")
    a.add_argument("--dry", action="store_true")
    a = a.parse_args(argv)
    old = open(a.list, "rb").read()
    try:
        new = with_table(old.decode(), jobs(open(a.jobs).read()), time.strftime("%H:%M")).encode()
    except ValueError as e:
        print(f"OPEN-NOW REFUSED: {e}; nothing written"); return 2
    if a.dry:
        print(f"OPEN-NOW DRY: {len(old)} -> {len(new)} bytes; nothing written"); return 0
    tmp = a.list + ".opt-tmp"
    open(tmp, "wb").write(new); shutil.copymode(a.list, tmp)
    if open(a.list, "rb").read() != old:
        os.unlink(tmp); print("OPEN-NOW REFUSED: the list moved meanwhile; nothing written"); return 3
    shutil.copy2(a.list, os.path.join(os.path.dirname(os.path.abspath(a.jobs)), os.path.basename(a.list) + ".bak-opennow-" + time.strftime("%H%M%S")))
    os.replace(tmp, a.list)
    print(f"OPEN-NOW WRITTEN {time.strftime('%H:%M')} list sha {hashlib.sha256(new).hexdigest()[:16]}"); return 0


if __name__ == "__main__":
    sys.exit(main())
