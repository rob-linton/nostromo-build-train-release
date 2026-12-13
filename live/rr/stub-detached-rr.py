import json, os, sys
d = {"argv": sys.argv[1:], "kept": os.environ.get("BUILD_TRAIN_KEPT_WT")}
if "--stdin-input" in sys.argv:
    data = sys.stdin.buffer.read(); open("stdin.bin", "wb").write(data); d["stdin_len"] = len(data)
json.dump(d, open("argv.json", "w"))
if os.environ.get("STUB_DIE"): sys.exit(9)
print(f"DETACHED-LAUNCH rc=0 tag={sys.argv[1]} log=~/review_lane/detached/{sys.argv[1]}.log")
