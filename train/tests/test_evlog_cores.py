#!/usr/bin/env python3
"""evlog keeps the core count each build host reports on rowscan's HOST line (kv host.cores.<host>), so the live page and
the scorecard follow a resize without a code change (the Captain, 21 Dec 2026). Runs against a temp store; no ssh."""
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="evlog-cores-")
os.environ["TRAIN_V3_STATE"] = TMP
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "bin"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
sys.dont_write_bytecode = True
import trainlib as T   # noqa: E402
import evlog as E      # noqa: E402

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def round_with(host_line):
    T.HOSTS = {"worker_b": "2"}
    T.host_stopped = lambda h: False
    T.ssh_host = lambda h, script, timeout=90: (0, json.dumps(host_line) + "\n", "")
    c = T.db(os.path.join(TMP, "state.db"))
    E.collect_rows(c, {})
    c.commit()
    return c


base = {"HOST": "worker_b", "t": 1, "load1": 50.0, "load5": 40.0, "load15": 30.0, "disk_free_gb": 1400.0, "rows_out": 0, "tracked": 0}
c = round_with(dict(base, cores=96))
check("a 96-core host is kept as 96", T.kv_get(c, "host.cores.worker_b") == "96")
check("the hosts row is still written", c.execute("select load1 from hosts where host='worker_b'").fetchone()[0] == 50.0)
c = round_with(dict(base, cores=48))
check("after a resize to 48 the next round keeps 48", T.kv_get(c, "host.cores.worker_b") == "48")
c = round_with(dict(base))
check("an older rowscan with no cores field leaves the last reading", T.kv_get(c, "host.cores.worker_b") == "48")
c = round_with(dict(base, cores=0))
check("a zero is never kept", T.kv_get(c, "host.cores.worker_b") == "48")
print("\n%d failed" % len(fails))
sys.exit(1 if fails else 0)
