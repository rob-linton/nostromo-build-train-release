"""Read-only scheduler checks. Each returns a reason string or None."""


def stalled(s, hosts, waiting, now, stall_s=600, room=20.0, min_waiting=5, fresh_s=180):
    """Report idle dispatch only if work is waiting and a fresh sample shows room."""
    if s.get("mode") != "active" or not s.get("on_since"):
        return None
    if now - s["on_since"] < stall_s:
        return None
    since = max(s["on_since"], s.get("last_pick") or 0)
    if now - since < stall_s:
        return None
    if waiting is None or waiting < min_waiting:
        return None
    free = [
        h for h in hosts
        if h.get("reachable") and h.get("load5") is not None
        and h.get("updated_at") is not None and now - h["updated_at"] <= fresh_s
        and h["load5"] <= s["load_hold"] - room
    ]
    if not free:
        return None
    h = min(free, key=lambda x: x["load5"])
    return (
        f"No dispatch for {int((now - since) // 60)} min with {waiting} jobs waiting. "
        f"{h['host']} has a 5-minute load of {h['load5']} (hold at {s['load_hold']})."
    )


OWN_S, OWN_MIN = 600, 3


def overloaded(s, hosts, now, cores=96.0, fresh_s=180, starts=None, own_min=OWN_MIN, own_s=OWN_S):
    """Report excess load. If recent start counts are known, require enough on that host."""
    if s.get("mode") != "active" or not s.get("on_since"):
        return None
    over = [
        h for h in hosts
        if h.get("reachable") and h.get("load5") is not None
        and h.get("updated_at") is not None and now - h["updated_at"] <= fresh_s
        and h["load5"] > cores
    ]
    if starts is not None:
        over = [h for h in over if starts.get(h["host"], 0) >= own_min]
    if not over:
        return None
    h = max(over, key=lambda x: x["load5"])
    own = "" if starts is None else (
        f" The scheduler started {starts.get(h['host'], 0)} jobs there in {own_s} seconds."
    )
    return f"{h['host']} has a 5-minute load of {h['load5']} above {cores} cores.{own}"


def over_not_own(s, hosts, now, starts, cores=96.0, fresh_s=180, own_min=OWN_MIN, own_s=OWN_S):
    """Report excess load with known start counts below the scheduler threshold."""
    if s.get("mode") != "active" or not s.get("on_since") or starts is None:
        return None
    over = [
        h for h in hosts
        if h.get("reachable") and h.get("load5") is not None
        and h.get("updated_at") is not None and now - h["updated_at"] <= fresh_s
        and h["load5"] > cores and starts.get(h["host"], 0) < own_min
    ]
    if not over:
        return None
    h = max(over, key=lambda x: x["load5"])
    return (
        f"{h['host']} has a 5-minute load of {h['load5']} above {cores} cores. "
        f"The scheduler recorded {starts.get(h['host'], 0)} starts there in {own_s} seconds "
        f"(below {own_min})."
    )
