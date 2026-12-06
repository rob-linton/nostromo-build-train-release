#!/usr/bin/env bash
# L6 owner: once train-20260924T125354Z's runner (pid 29370) has written its FINAL result, add the XO-ruled
# annotation to its JSON as `owner_note` (the runner rewrites the file on completion, so earlier edits are lost).
set -u
while kill -0 29370 2>/dev/null; do sleep 30; done
R=/var/tmp/build-train/results/train-20260924T125354Z.json
python3 - "$R" <<'PY'
import json, os, sys
p = sys.argv[1]; r = json.load(open(p))
r["owner_note"] = ("clippy red: inherited from base 20793f447, fixed by #8084 (689411774). E0027 at "
                   "backend/crates/sample_project-api/src/routes/batch.rs:1212; no member touches batch.rs. "
                   "Members' clippy evidence comes from the next train (base contains #8084).")
json.dump(r, open(p + ".tmp", "w"), indent=2); os.replace(p + ".tmp", p)
print("annotated", p, "state=", r.get("state"))
PY
