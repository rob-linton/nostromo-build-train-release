#!/usr/bin/env python3
"""fill_check.py: are the lanes and the slots full, will they stay full, and if not, why? It answers FILLED or MISS, with the cause.

  fill_check.py                 one reading and the last hour, the verdict, and what to do for each cause
  fill_check.py --watch FILE    reads every 2 minutes and ends as soon as there is a MISS the optimiser has not been woken for (FILE keeps
                                that): the last lines are the work order. Start it again only after the work is done
  fill_check.py --sample        the timer's mode (train-fill-check.timer, every 10 minutes): one line in ~/train-v3/fill.tsv; tells the
                                Captain on his -ask channel when the lanes stood idle for 2 hours, at most once in 6 hours
  fill_check.py --day           per hour of the last 24: lanes idle, slots busy

Why (the Captain, 26 Dec 2026, 01:17 AEDT): "I always seem to ask you to fill the lanes and the slots. I go away for a few hours and I find lanes
idle and slots idle ... What can you do to work out how to prompt you to fill the lanes and slots every hour, without me having to ask."
The hourly job counted idle lanes and sent their names on. That was a report: nothing said that it had to end with full lanes. What had really
happened that night: the lists file the lanes are sent to was four hours old and worked off. So this looks at the STOCK of jobs too, which runs
out before the lanes do.

A MISS is any of:
  DEAD    a lane whose session is gone, or 3 or more lanes on a machine that does not answer. 26 Dec 2026 06:11 AEDT: an automatic upgrade ended
          four lanes on 192.0.2.43, and this said FILLED, 0 idle, until 06:21
  LANES   3 or more lanes idle for 5 minutes now, or over 2 idle on average in the last hour (10% of 21)
  LIST    the lists file is over 90 minutes old
  HELD    the next-job timer has given up on 2 or more lanes: their rows are empty
  SLOTS   under 32 of 64 slots busy on average in the last hour (half: the optimiser's figure, not a measured one)
"Without work" (the XO, 28 Dec 2026 13:38 AEDT) is the figure for reports: idle, and WAITING too. Seven lanes said "nothing open" that day and stood as
waiting, because a timer or a command of theirs still ran, and this said 1.5 idle. The causes and the word to the Captain still count idle alone.
Read-only, but for its own files. The rule for filling is .claude/commands/fill.md."""
import calendar
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import host_busy  # noqa: E402
import idle_lanes  # noqa: E402

HOME = os.path.expanduser("~")
OUT, SLOTS = HOME + "/train-v3/fill.tsv", HOME + "/train-v3/slot-fill.tsv"
LISTS = os.environ.get("FILL_LISTS") or "/var/tmp/xo-handoff/LANE-LISTS-25DEC.md"      # the default of nostromo-next-job.py; both change together
HELD = HOME + "/src/example-observer/reports/orchestrator/next-job-held.txt"
PAGE = HOME + "/src/example-observer/bin/nostromo-guard-page.py"
LANES_NOW, LANES_AVG, LIST_MIN, HELD_MAX, SLOTS_MIN, MUTE_MAX = 3, 2.0, 90, 2, 32, 3
AGAIN = {"DEAD": 10 * 60, "LANES": 15 * 60, "LIST": 30 * 60, "HELD": 15 * 60, "SLOTS": 60 * 60}      # how long a cause stays quiet after it woke somebody
DO = {
    "DEAD": "tell the XO at once, who starts them again; find what ended them (journalctl on that machine), and which machine it can happen to next",
    "LANES": "read what each of them finished; put its next jobs in its row of the lists file (3 or more, longest first)",
    "LIST": "refill the lists file before it is worked off: match each job against main and the open changes first",
    "HELD": "their rows are empty: fill them; a changed lists file lets the timer write to them again",
    "SLOTS": "find what keeps work from the machine: bundles marked CURRENT and not opened, ready changes without a row, drafts without a row",
}


def tail(path, n):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - n * 160))
            return f.read().decode("utf-8", "replace").splitlines()[-n:]
    except OSError:
        return []


def when(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))


def rows(path, now, secs, n):
    """the lines of a tsv whose first field is a time in the last `secs`"""
    out = []
    for line in tail(path, n):
        f = line.split("\t")
        try:
            if now - secs <= when(f[0]) <= now + 60:
                out.append(f)
        except ValueError:
            pass
    return out


def mean(v):
    v = list(v)
    return sum(v) / len(v) if v else None


def stock(now):
    """(age of the lists file in minutes or None, lanes the timer holds)"""
    try:
        age = round((now - os.path.getmtime(LISTS)) / 60)
    except OSError:
        age = None
    held = [l.split("\t")[0] for l in tail(HELD, 40) if "\t" in l and not l.startswith("#")]
    return age, held


def judge(lanes, slots_hour, idle_hour, age, held, cpu_hour=None):
    """{cause: what is wrong}; `lanes` are idle_lanes rows. Few slots busy on full processors is no cause: more rows would add nothing"""
    out = {}
    gone, mute = ([r[0] for r in lanes if r[3] == s] for s in ("GONE", "NOT READ"))
    if gone or len(mute) >= MUTE_MAX:
        out["DEAD"] = "; ".join([f"no session: {', '.join(gone)}"] * bool(gone) + [f"machine silent: {', '.join(mute)}"] * bool(mute))
    idle = [r for r in lanes if r[3] == "IDLE" and r[4] >= idle_lanes.IDLE_MIN]
    if len(idle) >= LANES_NOW or (idle_hour is not None and idle_hour > LANES_AVG):
        out["LANES"] = (f"{len(idle)} idle for 5 minutes or more" + (": " + ", ".join(f"{r[0]} {r[4]}" for r in idle) if idle else "")
                        + (f"; {idle_hour:.1f} idle on average in the last hour" if idle_hour is not None else ""))
    if age is None or age > LIST_MIN:
        out["LIST"] = "the lists file is missing" if age is None else f"the lists file is {age} minutes old"
    if len(held) >= HELD_MAX:
        out["HELD"] = f"the next-job timer has given up on {len(held)}: {', '.join(held)}"
    if slots_hour is not None and slots_hour < SLOTS_MIN and (cpu_hour is None or cpu_hour < host_busy.FULL):
        out["SLOTS"] = f"{slots_hour:.0f} of 64 slots busy on average in the last hour"
    return out


def reading(now):
    lanes = idle_lanes.read()
    s = rows(SLOTS, now, 3600, 70)
    past = rows(OUT, now, 3600, 8)
    age, held = stock(now)
    idle_hour = mean(int(f[1]) for f in past) if len(past) >= 4 else None      # under 40 minutes of record says nothing about an hour
    b = host_busy.busy(now)
    return lanes, s, idle_hour, age, held, judge(lanes, mean(int(f[1]) for f in s), idle_hour, age, held, b and b[1])


def free_hour(past):
    """lanes without work (idle and waiting) on average in the readings of the last hour, or None: older lines have no waiting count"""
    v = [int(f[1]) + int(f[8]) for f in past if len(f) > 8 and f[8].isdigit()]
    return mean(v) if len(v) >= 4 else None


def say(now, r, b=None):
    lanes, s, idle_hour, age, held, miss = r
    n, w = sum(x[3] in ("IDLE", "GONE") for x in lanes), sum(x[3] == "WAITING" for x in lanes)
    free = free_hour(rows(OUT, now, 3600, 8))
    head = (f"FILL {time.strftime('%H:%M', time.localtime(now))} {'MISS: ' + ', '.join(miss) if miss else 'FILLED'} | without work {n + w} of {len(lanes)}"
            + (f", {free:.1f} on average in the last hour" if free is not None else "") + f" (waiting {w}) | idle {n} of {len(lanes)}"
            + (f", {idle_hour:.1f} on average in the last hour" if idle_hour is not None else "")
            + (f" | slots {s[-1][1]} of 64 now, {mean(int(f[1]) for f in s):.0f} in the last hour, {s[-1][4]} waiting" if s else " | slots not read")
            + f" | {host_busy.say(b)}"
            + f" | list {'missing' if age is None else str(age) + ' min old'}, held {len(held)}")
    return [head] + [f"  {k}: {v}. DO: {DO[k]}" for k, v in miss.items()]


def due(miss, told, now):
    """the causes nobody was woken for lately; `told` is {cause: when} and is updated. A cause that ended is forgotten"""
    for k in [k for k in told if k not in miss]:
        del told[k]
    new = [k for k in miss if k not in told or now - told[k] >= AGAIN[k]]
    told.update({k: now for k in new})
    return new


def page_due(past, now, last):
    """over 4 lanes idle at every reading of the last 2 hours, and not said for 6 hours"""
    two = [f for f in past if when(f[0]) >= now - 7200]
    return len(two) >= 11 and all(int(f[1]) > 4 for f in two) and now - last >= 6 * 3600


def sample(now):
    lanes, s, idle_hour, age, held, miss = reading(now)
    seen = [r for r in lanes if r[3] in ("IDLE", "GONE", "BUSY", "WAITING", "LIMIT")]
    if not seen:
        return
    line = [time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), sum(r[3] in ("IDLE", "GONE") for r in seen), len(seen),
            s[-1][1] if s else "-", s[-1][4] if s else "-", "-" if age is None else age, len(held), ",".join(miss) or "FILLED",
            sum(r[3] == "WAITING" for r in seen)]
    with open(OUT, "a") as f:
        f.write("\t".join(map(str, line)) + "\n")
    mark = HOME + "/train-v3/fill-paged"
    if page_due(rows(OUT, now, 7300, 14), now, os.path.getmtime(mark) if os.path.exists(mark) else 0):
        with open(mark, "w") as f:
            f.write(line[0] + "\n")
        subprocess.run([sys.executable, PAGE, f"The lanes have stood idle for two hours ({line[1]} of {line[2]} now) and the optimiser has not cured it. "
                        "Type /fill in the optimiser session."], timeout=60)


def main(argv):
    now = time.time()
    if argv[:1] == ["--sample"]:
        return sample(now)
    if argv[:1] == ["--day"]:
        hours = {}
        for f in rows(OUT, now, 86400, 150):
            hours.setdefault(time.strftime("%d %b %H:00", time.localtime(when(f[0]))), []).append(f)
        for h, v in hours.items():
            sl = mean(int(f[3]) for f in v if f[3].isdigit())
            free = free_hour(v)
            print(f"{h}  idle {mean(int(f[1]) for f in v):4.1f} of {v[-1][2]}   {'' if free is None else f'without work {free:4.1f}   '}slots {'-' if sl is None else round(sl)}   {len(v)} readings")
        return None
    if argv[:1] == ["--watch"]:
        try:
            with open(argv[1]) as f:
                told = json.load(f)
        except (OSError, ValueError):
            told = {}
        while True:
            now = time.time()
            r = reading(now)
            new = due(r[5], told, now)
            with open(argv[1], "w") as f:
                json.dump(told, f)
            if new:
                print("\n".join(say(now, r, host_busy.busy(now))))
                print("WORK ORDER: follow .claude/commands/fill.md now. Names sent to the XO do not close it; a reading that says FILLED does.", flush=True)
                return None
            time.sleep(120)
    print("\n".join(say(now, reading(now), host_busy.busy(now))))
    return None


if __name__ == "__main__":
    main(sys.argv[1:])
