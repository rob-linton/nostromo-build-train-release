# gh-times.py (L9, S8.9): per merged PR: final head, when it was pushed (last head_ref_force_pushed/committed),
# when CI on that head finished (latest check-run completed_at), ready_for_review, labels, and mergedAt. Read-only.
import json, subprocess, sys
from datetime import datetime
R = "ExampleOrg/sample_project"
def gh(*a): return json.loads(subprocess.run(["gh", "api", *a], capture_output=True, text=True, check=True).stdout)
def t(s): return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
def mins(a, b): return round((b - a).total_seconds() / 60) if a and b else None
rows = []
for n in sys.argv[1:]:
    pr = gh(f"repos/{R}/pulls/{n}"); head = pr["head"]["sha"]; merged = t(pr["merged_at"])
    tl = gh("--paginate", f"repos/{R}/issues/{n}/timeline")
    pushes = [t(e["created_at"]) for e in tl if e.get("event") == "head_ref_force_pushed"]
    commits = [t(e["committer"]["date"]) for e in tl if e.get("event") == "committed" and e.get("committer")]
    head_c = [t(e["committer"]["date"]) for e in tl if e.get("event") == "committed" and e.get("sha") == head]
    ready = [t(e["created_at"]) for e in tl if e.get("event") == "ready_for_review"]
    labels = [(e["event"], e["label"]["name"], e["created_at"]) for e in tl if e.get("event") in ("labeled", "unlabeled")]
    pushed = max([x for x in pushes + head_c if x] or [None]) if (pushes or head_c) else None
    cr = gh("--paginate", f"repos/{R}/commits/{head}/check-runs?per_page=100")
    runs = cr["check_runs"] if isinstance(cr, dict) else [r for p in cr for r in p["check_runs"]]
    done = [t(r["completed_at"]) for r in runs if r.get("completed_at")]
    started = [t(r["started_at"]) for r in runs if r.get("started_at")]
    concl = sorted({r.get("conclusion") or "pending" for r in runs})
    ci_end = max(done) if done else None
    rows.append(dict(pr=n, base=pr["base"]["ref"], head=head[:8], created=pr["created_at"], ready=ready[-1].isoformat() if ready else None,
        head_pushed=pushed.isoformat() if pushed else None, ci_start=min(started).isoformat() if started else None,
        ci_end=ci_end.isoformat() if ci_end else None, merged=pr["merged_at"], ci_conclusions=concl, n_checks=len(runs),
        push_to_ci_end=mins(pushed, ci_end), ci_end_to_merge=mins(ci_end, merged), push_to_merge=mins(pushed, merged), labels=labels))
for r in rows:
    print(f'#{r["pr"]} {r["base"]} head {r["head"]} pushed {(r["head_pushed"] or "")[11:16]} ci {(r["ci_start"] or "")[11:16]}-{(r["ci_end"] or "")[11:16]} '
          f'merged {r["merged"][11:16]} | push->ci_end {r["push_to_ci_end"]} ci_end->merge {r["ci_end_to_merge"]} push->merge {r["push_to_merge"]} | {",".join(r["ci_conclusions"])} n={r["n_checks"]} labels={len(r["labels"])}')
json.dump(rows, open("/var/tmp/lane-nine/gh-times.json", "w"), indent=1)
