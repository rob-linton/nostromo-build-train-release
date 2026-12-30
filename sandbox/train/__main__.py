"""Print a deterministic walk through independent stages of build review."""
import json

from lanes.rr.merge_bar import facts
from train.bin.optional_looks import judge
from train.lib.guests import arm_state
from train.lib.schedstate import stalled
from train.sched.demo import NOW, examples


def report():
    # Five queued requests, a quiet scheduler, and a fresh reading with room.
    scheduler = {"mode": "active", "on_since": NOW - 1200, "last_pick": NOW - 600, "load_hold": 80}
    samples = [{"host": "worker-a", "updated_at": NOW - 10, "load5": 50, "reachable": True}]
    head = "ab1200"
    prior = {"ok": True, "head": "cc3400", "when": NOW}
    checks = [
        {"workflowName": "build", "name": "unit", "conclusion": "CANCELLED"},
        {"workflowName": "build", "name": "unit", "conclusion": "SUCCESS"},
        {"workflowName": "build", "name": "integration", "conclusion": "FAILURE"},
    ]
    pr = {"headRefOid": head, "isDraft": False, "state": "OPEN", "statusCheckRollup": checks}
    return {
        "queue_warning": stalled(scheduler, samples, waiting=5, now=NOW),
        "placement_alternatives": list(examples()),
        "previous_result": arm_state(prior, NOW - 10, head),
        "failure_comparison": judge(["lint"], ["lint", "integration"]),
        "merge_facts": facts(pr),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
