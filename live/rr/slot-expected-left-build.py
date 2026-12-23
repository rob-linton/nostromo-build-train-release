#!/usr/bin/env python3
"""slot-expected-left-build.py (L6 23 Dec 2026; observer ruling via the XO, optimiser's replay design). READ-ONLY on
state.db (opened mode=ro); writes ONE file, rr/slot-expected-left.tsv, atomically (tmp + rename). It never commits anywhere.

What it holds: for each row-tag stem and each holder age (2-min buckets, 0 to 60 min), the expected time LEFT of a job of
that stem that has already run that long. slotpick.sh reads it (through slotpick-tiebreak.py) only to break a tie between
BUSY slots: the row joins the queue whose current job is expected to end first. In plain English: it is a lookup table of
"how much longer does this kind of job usually run, given it has run N minutes already".

Stem = the tag's first field with every run of 4+ digits (the PR number) removed: l6one18888-8b0870a9-n -> l6one,
cover19043one-59822cdf-m -> coverone, l6one19186r-... -> l6oner, l6frc-... -> l6frc. Stem "*" = every row.
Expected left at age a = median of (d - a) over the stem's past durations d > a; when fewer than 5 such rows, the median
of max(d - a, 0) over all of the stem's durations. Stems with fewer than 3 durations are left out (the reader uses "*").
History = rows that ENDED in the last SEL_DAYS days (default 3) and ran (started_at set, state ended), all hosts.

File format (tab-separated):
  # slot-expected-left v1 built=<epoch> days=<n> rows=<n>
  # stem<TAB>age_s<TAB>left_s<TAB>n
  <stem>\t<age_s: 0,120,...,3600>\t<left_s>\t<durations behind the figure>
Env: SEL_DB, SEL_OUT, SEL_DAYS (fixtures). Exit 0 written, 1 error (the old file is left as it was).
"""
import os, re, sqlite3, statistics, sys, time
DB = os.environ.get("SEL_DB", "/home/reviewer/train-v3/state.db")
OUT = os.environ.get("SEL_OUT", "/var/tmp/example-lane/rr/slot-expected-left.tsv")
DAYS = float(os.environ.get("SEL_DAYS", "3")); STEP, MAXAGE, MINN, MINSTEM = 120, 3600, 5, 3


def stem(tag):
    return re.sub(r"[0-9]{4,}", "", tag.split("-")[0])


def left(ds, age):
    hi = [d - age for d in ds if d > age]
    if len(hi) >= MINN:
        return int(statistics.median(hi)), len(hi)
    return int(statistics.median([max(d - age, 0) for d in ds])), len(ds)


def main():
    now = int(time.time())
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    dur, alld = {}, []
    for tag, d in c.execute("select tag, ended_at - started_at from rows where state = 'ended' and started_at is not null "
                            "and ended_at is not null and ended_at > started_at and ended_at <= ? and ended_at >= ?",
                            (now, now - int(DAYS * 86400))):
        dur.setdefault(stem(tag), []).append(d); alld.append(d)
    if not alld:
        print("SEL-EMPTY no ended rows in the window; old file kept", file=sys.stderr); return 1
    lines = [f"# slot-expected-left v1 built={now} days={DAYS:g} rows={len(alld)}", "# stem\tage_s\tleft_s\tn"]
    for s, ds in [("*", alld)] + sorted((k, v) for k, v in dur.items() if len(v) >= MINSTEM and k != "*"):
        for a in range(0, MAXAGE + 1, STEP):
            l, n = left(ds, a); lines.append(f"{s}\t{a}\t{l}\t{n}")
    tmp = f"{OUT}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o644); os.replace(tmp, OUT)
    print(f"SEL-OK {OUT} stems={len(set(l.split(chr(9))[0] for l in lines[2:]))} rows={len(alld)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
