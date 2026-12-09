"""lock-occupancy.py [seconds]: read-only. How busy is the picker's lock? Reads /proc/locks every 20 ms and notes whether a
FLOCK is held on the ledger's lock file (rr/slotpick-recent.txt.lock, the lock every picker call takes for its locked
part: reading the ledger and the waiter list, deciding, writing its lines). It takes no lock itself. Prints the share of
the time the lock was held, each hold's length, and whether anyone was WAITING for it (a blocked flock shows as '->')."""
import os, sys, time
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 60
P = '/var/tmp/example-lane/rr/slotpick-recent.txt.lock'; st = os.stat(P)
key = '%02x:%02x:%d' % (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)
held = n = waits = 0; holds = []; cur = None; t_end = time.time() + secs
while time.time() < t_end:
    t = time.time(); h = w = False
    for l in open('/proc/locks'):
        if key in l and 'FLOCK' in l:
            if '->' in l: w = True
            else: h = True
    n += 1; held += h; waits += w
    if h and cur is None: cur = t
    if not h and cur is not None: holds.append(t - cur); cur = None
    time.sleep(0.02)
holds.sort()
print('%s: %d looks in %.0f s; the lock was held in %.1f%% of them; someone was waiting for it in %.1f%%' % (time.strftime('%H:%M:%SZ', time.gmtime()), n, secs, 100.0 * held / n, 100.0 * waits / n))
if holds: print('holds seen: %d (%.0f a minute); length: median %.0f ms, 90th pct %.0f ms, longest %.0f ms (20 ms resolution; a hold shorter than that can be missed)' % (len(holds), len(holds) * 60 / secs, 1000 * holds[len(holds) // 2], 1000 * holds[int(len(holds) * .9)], 1000 * holds[-1]))
