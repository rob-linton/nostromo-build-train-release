"""Extract merge facts from a caller-supplied pull request snapshot."""

import re

# Synthetic issue host. The expression only scans text.
KW = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|must-fix)\s*:?\s+"
    r"(?:(?:[\w.-]+/[\w.-]+)?#\d+|https?://issues\.invalid/[\w.-]+/[\w.-]+/issues/\d+)",
    re.I)


def closing_keywords(d):
    """Check every commit as well as the title and body for squash merges."""
    texts = [d.get("title") or "", d.get("body") or ""]
    for c in d.get("commits") or []:
        texts.append((c.get("messageHeadline") or "") + "\n" + (c.get("messageBody") or ""))
    return [m.group(0).replace(" ", "_") for t in texts for m in KW.finditer(t)]


def live_checks(r, *, output_context=None, deferred=None):
    """Keep cancellations when they are the only runs for a workflow and check.

    A bare status emitted by this decision itself can otherwise block its next
    evaluation. Deferred checks count as soon as they finish, even on failure.
    """
    def key(c):
        return (c.get("workflowName") or "", c.get("name") or c.get("context") or "?")

    def canc(c):
        return (c.get("conclusion") or "").upper() == "CANCELLED"

    by = {}
    for c in r:
        by.setdefault(key(c), []).append(c)
    out = [c for cs in by.values() for c in (cs if all(canc(x) for x in cs) else [x for x in cs if not canc(x)])]
    if output_context:
        out = [c for c in out if not ((c.get("name") or c.get("context")) == output_context
                                      and not c.get("workflowName"))]
    if deferred is None:
        return out
    return [c for c in out if not (deferred.match(c.get("name") or c.get("context") or "") and not done(c))]


def done(c):
    st = (c.get("status") or "").upper()
    return (st == "COMPLETED" or (not st and (c.get("state") or "").upper() not in ("PENDING", "EXPECTED", ""))) \
        and bool(c.get("conclusion") or c.get("state"))


def facts(d, *, hold_labels=(), output_context=None, deferred=None):
    """Report head, draft flag, state, check count, bad checks, holds and closing phrases."""
    r = live_checks(d.get("statusCheckRollup") or [], output_context=output_context, deferred=deferred)
    bad = [(c.get("name") or c.get("context") or "?").replace(" ", "_") for c in r
           if (c.get("conclusion") or c.get("state") or "").upper() not in ("SUCCESS", "SKIPPED", "NEUTRAL")]
    hl = [label["name"] for label in d.get("labels") or [] if label["name"] in hold_labels]
    kw = closing_keywords(d)
    return " ".join([d.get("headRefOid") or "?", str(d.get("isDraft")), d.get("state") or "?", str(len(r)),
                     "|".join(bad) or "-", "|".join(hl) or "-", "|".join(kw) or "-"])
