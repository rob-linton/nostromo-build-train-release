"""Exercise scheduling, check evaluation and merge decisions with a virtual clock."""
from collections import deque
from dataclasses import dataclass
import json

from lanes.rr.merge_bar import facts, live_checks
from train.bin.optional_looks import judge
from train.lib.guests import arm_state, classify
from train.sched.pick import HostState, Inputs, Locked, decide


@dataclass
class Change:
    name: str
    head: str
    attempts: int = 0


def schedule(change, now, free, ledger, waiters):
    """Feed idle slot readings and the previous dispatch records to the picker."""
    samples = {}
    for host, slot, load in (("worker-a", "e", 42), ("worker-b", "9", 46)):
        if slot in free:
            samples[host] = (f"{slot} 0 0 -1\nHOSTLOAD {load} 80 0 {load}\nSUITECOUNT 0", now)
    request = Inputs(args=free, now0=now, ordered=True, env={
        "PICK_HOLD_OK": "1", "PICK_WAITER_ID": change.name,
        "PICK_WAITER_PID": "1", "PICK_TAGHINT": "compile",
    })
    state = Locked(now=now, ledger=ledger, place="mode on\n",
                   waiters=waiters, alive=lambda pid: pid == "1")
    return decide(request, HostState(outs=samples), state)


def evaluate(change, built_head, results):
    """Apply a deliberately strict sandbox rule to the current attempt alone."""
    freshness = arm_state({"ok": True, "head": built_head}, 0, change.head)
    if freshness != "here" or built_head != change.head:
        return {"decision": "stale"}
    classified = classify(results)
    if not classified or classified["unread"]:
        return {"decision": "incomplete"}
    checks = [{"workflowName": "build", "name": key, "status": "COMPLETED",
               "conclusion": "SUCCESS" if kind == "passed" else "FAILURE"}
              for key, kind in classified["checks"]]
    pr = {"headRefOid": change.head, "state": "OPEN", "isDraft": False,
          "statusCheckRollup": checks}
    bad = [c["name"] for c in live_checks(checks) if c["conclusion"] != "SUCCESS"]
    comparison, failures = judge([], bad)  # The synthetic baseline passed both checks.
    complete = sorted(c["name"] for c in checks) == ["compile", "integration"]
    decision = "would_merge" if complete and not bad else "blocked"
    return {"decision": decision, "comparison": comparison, "failures": failures,
            "merge_facts": facts(pr)}


def scenario():
    """Queue three changes, simulate worker completions and retry once per change."""
    pending = deque([Change("alpha", "a1"), Change("beta", "b1"), Change("gamma", "c1")])
    running = {}
    ledger = waiters = ""
    start = 20_000
    for elapsed in range(0, 121, 5):
        now = start + elapsed
        for slot, (due, change, built_head) in list(running.items()):
            if due > now:
                continue
            del running[slot]
            failed = change.name == "gamma" or (change.name == "alpha" and change.attempts == 1)
            results = [{"key": "compile", "rc": 0}, {"key": "integration", "rc": int(failed)}]
            report = evaluate(change, built_head, results)
            yield {"second": elapsed, "event": "result", "change": change.name,
                   "built": built_head, "current": change.head, **report}
            if report["decision"] != "would_merge" and change.attempts < 2:
                pending.append(change)
                yield {"second": elapsed, "event": "retry", "change": change.name}

        while pending and len(running) < 2:
            free = [slot for slot in ("e", "9") if slot not in running]
            change = pending[0]
            decision = schedule(change, now, free, ledger, waiters)
            # The virtual run ends long before the picker's ledger expiry.
            for effect in decision.effects:
                if effect[0] == "ledger":
                    ledger += effect[1] + "\n"
                elif effect[0] == "waiters":
                    waiters = "".join(line + "\n" for line in effect[1])
            if decision.rc == 4:
                yield {"second": elapsed, "event": "hold", "change": change.name,
                       "reason": decision.info["reason"]}
                break
            if decision.rc or decision.out not in free:
                raise RuntimeError("No usable slot in the synthetic snapshot")
            pending.popleft()
            change.attempts += 1
            running[decision.out] = (now + 10, change, change.head)
            yield {"second": elapsed, "event": "dispatch", "change": change.name,
                   "head": change.head, "attempt": change.attempts,
                   "host": decision.info["host"], "slot": decision.out}
            if change.name == "beta" and change.attempts == 1:
                change.head = "b2"
                yield {"second": elapsed, "event": "revision", "change": "beta", "head": "b2"}
        if not pending and not running:
            return
    raise RuntimeError("Synthetic queue did not drain within 120 virtual seconds")


if __name__ == "__main__":
    for event in scenario():
        print(json.dumps(event))
