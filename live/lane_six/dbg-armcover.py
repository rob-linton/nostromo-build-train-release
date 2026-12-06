import importlib.util, sys, os
spec = importlib.util.spec_from_file_location("signer", "/tmp/lane_six/autosign-live-150554.py")
m = importlib.util.module_from_spec(spec); sys.modules["signer"] = m; spec.loader.exec_module(m)
orig = m.arm_notrun_covered
def dbg(key, newest, logs, backend_touched=None):
    r = orig(key, newest, logs, backend_touched=backend_touched)
    if 'update-iso' in key:
        lab = 'T:' + m.gate_row_label(key); n = newest.get(lab) if isinstance(newest, dict) else None
        sys.stderr.write(f"DBG key={key} label={lab} newest={n} covered={r}\n")
        if n:
            ge = (logs.get(n[1], {}).get('gateev', {}) or {})
            for s_, ev in ge.items():
                if os.path.basename(s_) == os.path.basename(key.split()[0]):
                    sys.stderr.write(f"DBG ev={ {k: ev.get(k) for k in ('script','rc','src','bad','sbad','checks','final','gi','gw','gcmd')} }\nDBG grade={m.gate_evidence(dict(ev, backend_touched=backend_touched))}\n")
            if not ge: sys.stderr.write(f"DBG log {n[1]} has no gateev; keys={list(logs.get(n[1],{}).keys())[:10]}\n")
    return r
m.arm_notrun_covered = dbg
sys.argv = ["x", "15916", "--json"]
m.main()
