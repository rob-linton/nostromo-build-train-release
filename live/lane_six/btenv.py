# btenv.py (new in the repo): load the build-train env file (BT_ENV, default ~/.config/buildtrain.env) for the python tools.
# The shell scripts `. "$BT_ENV"` themselves; this runs that file in bash and copies its BT_* variables into os.environ.
import os, subprocess, sys

def load():
    p = os.environ.get("BT_ENV") or os.path.expanduser("~/.config/buildtrain.env")
    if not os.access(p, os.R_OK):
        sys.exit(f"buildtrain: env file {p} not found; copy scripts/buildtrain/buildtrain.env.example there and edit it (or set BT_ENV)")
    out = subprocess.run(["bash", "-c", 'set -a; . "$1" >/dev/null; env -0', "_", p], capture_output=True, check=True).stdout
    for kv in out.split(b"\0"):
        k, _, v = kv.decode().partition("=")
        if k.startswith("BT_"):
            os.environ[k] = v
