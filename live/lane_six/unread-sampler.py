import os, sys, time, errno, datetime
# read-only: every 0.5 s, for each cargo/rustc/nextest/sccache/cc process, try /proc/<pid>/environ and cwd; log each failure
out = sys.argv[1]; dur = float(sys.argv[2]); names = ("cargo", "rustc", "nextest", "sccache", "cc", "cargo-nextest", "clippy-driver", "rustdoc")
end = time.time() + dur; n = 0
with open(out, "a", buffering=1) as f:
    f.write(f"SAMPLER-START {datetime.datetime.utcnow():%H:%M:%S.%f}Z uid={os.getuid()} dur={dur}\n")
    while time.time() < end:
        n += 1
        for p in os.listdir("/proc"):
            if not p.isdigit(): continue
            try: comm = open(f"/proc/{p}/comm").read().strip()
            except OSError: continue
            if not (comm in names or comm.startswith(("cargo", "rustc", "sccache", "clippy", "rustdoc"))): continue
            errs = []
            try: open(f"/proc/{p}/environ", "rb").read(1)
            except OSError as e: errs.append(f"environ={errno.errorcode.get(e.errno, e.errno)}")
            try: os.readlink(f"/proc/{p}/cwd")
            except OSError as e: errs.append(f"cwd={errno.errorcode.get(e.errno, e.errno)}")
            if not errs: continue
            st = {}
            try:
                for l in open(f"/proc/{p}/status"):
                    k, _, v = l.partition(":"); st[k] = v.strip()
            except OSError: pass
            try: cmd = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")[:300]
            except OSError as e: cmd = f"<cmdline {errno.errorcode.get(e.errno, e.errno)}>"
            f.write(f"UNREAD {datetime.datetime.utcnow():%H:%M:%S.%f}Z pid={p} ppid={st.get('PPid')} uid={st.get('Uid','').split()[:2]} comm={comm} state={st.get('State')} {' '.join(errs)} cmd={cmd}\n")
        time.sleep(0.5)
    f.write(f"SAMPLER-END {datetime.datetime.utcnow():%H:%M:%S}Z samples={n}\n")
