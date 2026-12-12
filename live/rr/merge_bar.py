#!/usr/bin/env python3
"""merge_bar.py: the merge bar's PR facts for merge-b1.sh (L6 29 Nov; pilot review MED, XO order).
stdin: `gh pr view <pr> --json headRefOid,isDraft,state,labels,statusCheckRollup,title,body,commits`.
stdout: one line `<head> <isDraft> <state> <n-checks> <bad-checks|-> <hold-labels|-> <closing-keywords|->`.
A closing keyword is searched in the PR title, the body AND every commit message (the squash message is COMMIT_MESSAGES, so a
"fixes #N" in any commit closes N), in every form GitHub links: close/closes/closed, fix/fixes/fixed,
resolve/resolves/resolved (plus our must-fix), any case, an optional colon, then #N, owner/repo#N or a full issue URL.
Print-and-refuse only: merge-b1 stops on any hit; nothing is edited.
--self-test: runs the known cases and exits non-zero on any miss."""
import json, re, sys

KW = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|must-fix)\s*:?\s+"
    r"(?:(?:[\w.-]+/[\w.-]+)?#\d+|https?://github\.com/[\w.-]+/[\w.-]+/issues/\d+)",
    re.I)


def closing_keywords(d):
    texts = [d.get("title") or "", d.get("body") or ""]  # title: squash title is COMMIT_OR_PR_TITLE (pilot review H1)
    for c in d.get("commits") or []:
        texts.append((c.get("messageHeadline") or "") + "\n" + (c.get("messageBody") or ""))
    return [m.group(0).replace(" ", "_") for t in texts for m in KW.finditer(t)]


def live_checks(r):
    """L6 1 Dec: a re-push leaves concurrency-CANCELLED duplicate runs in the rollup beside the real run. A CANCELLED entry
    is dropped when the same check (workflow/name) has any non-cancelled entry; a check that was only ever cancelled stays
    (and is bad). Anything not COMPLETED has no SUCCESS conclusion, so it stays bad."""
    def key(c): return (c.get("workflowName") or "") + "/" + (c.get("name") or c.get("context") or "?")
    def canc(c): return (c.get("conclusion") or "").upper() == "CANCELLED"
    by = {}
    for c in r: by.setdefault(key(c), []).append(c)
    out = [c for cs in by.values() for c in (cs if all(canc(x) for x in cs) else [x for x in cs if not canc(x)])]
    # Captain order 1 Dec 23:50 AEDT (XO): the heavy lanes run 4x/day; the merge lane no longer WAITS for them. A heavy-lane
    # check that has not finished is dropped; a FINISHED one still counts, so a heavy red still stops the merge.
    # L6 12 Dec (optimiser finding, as ci-grade.py since 5 Dec): the context named EXACTLY "sampleci-train" with no workflow is
    # the train's own C-A2 status (an output, never an input); a stale "queued" one made the bar wait on itself.
    out = [c for c in out if not ((c.get("name") or c.get("context")) == "sampleci-train" and not c.get("workflowName"))]
    return [c for c in out if not (HEAVY.match(c.get("name") or c.get("context") or "") and not done(c))]


HEAVY = re.compile(r"^(sample_project-api tests \(shard \d+\)|sample_storage-api tests|Iceberg tests)$")


def done(c):
    st = (c.get("status") or "").upper()
    return (st == "COMPLETED" or (not st and (c.get("state") or "").upper() not in ("PENDING", "EXPECTED", ""))) \
        and bool(c.get("conclusion") or c.get("state"))


def facts(d):
    r = live_checks(d.get("statusCheckRollup") or [])
    bad = [(c.get("name") or c.get("context") or "?").replace(" ", "_") for c in r
           if (c.get("conclusion") or c.get("state") or "").upper() not in ("SUCCESS", "SKIPPED", "NEUTRAL")]
    hl = [l["name"] for l in d.get("labels") or []
          if l["name"] in ("train-hold", "operator-hold", "operator-gate", "do-not-merge", "hold")]
    kw = closing_keywords(d)
    return " ".join([d.get("headRefOid") or "?", str(d.get("isDraft")), d.get("state") or "?", str(len(r)),
                     "|".join(bad) or "-", "|".join(hl) or "-", "|".join(kw) or "-"])


CASES = [  # (body, commit message, hits wanted); TITLE_CASES below cover the PR title
    ("fix #83882", "", 1), ("Closes ExampleOrg/sample_project#12", "", 1),
    ("Fixes https://git.example.invalid/ExampleOrg/sample_project/issues/12", "", 1), ("must-fix #9", "", 1),
    ("fixes the #3 row", "", 0), ("prefix #12", "", 0),
    ("fixed #5", "", 1), ("closed #6", "", 1), ("resolved #7", "", 1), ("close #8", "", 1), ("resolve #9", "", 1),
    ("FIXES: #10", "", 1), ("Resolves ExampleOrg/sample_project#11", "", 1),
    ("closed https://git.example.invalid/ExampleOrg/sample_project/issues/13", "", 1),
    ("a clean body", "fix(chat): x\n\nfixes #14", 1),   # commit-message-only hit
    ("a clean body", "fix(chat): the #2 case", 0),     # conventional-commit prefix is not a keyword
]

TITLE_CASES = [("fix(ux): stop the stall (closes #12)", 1), ("Fixes #12 crash", 1), ("fix(chat): the #2 case", 0)]

CHECK_CASES = [  # (rollup, bad wanted?) for live_checks
    ([{"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "CANCELLED"},
      {"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "SUCCESS"}], 0),
    ([{"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "CANCELLED"}], 1),
    ([{"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "FAILURE"},
      {"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "CANCELLED"}], 1),
    ([{"workflowName": "CI", "name": "t", "status": "IN_PROGRESS"},
      {"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "CANCELLED"}], 1),
    ([{"workflowName": "CI", "name": "t", "status": "COMPLETED", "conclusion": "SKIPPED"}], 0),
]

if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        bad = 0
        for title, want in TITLE_CASES:
            got = len(closing_keywords({"title": title, "body": "clean", "commits": []})); ok = got == want; bad += not ok
            print(("OK " if ok else "BAD"), "title", repr(title), "hits", got, "want", want)
        for body, msg, want in CASES:
            d = {"body": body, "commits": [{"messageHeadline": msg.split("\n")[0], "messageBody": "\n".join(msg.split("\n")[1:])}] if msg else []}
            got = len(closing_keywords(d)); ok = got == want; bad += not ok
            print(("OK " if ok else "BAD"), repr(body), repr(msg), "hits", got, "want", want)
        for rollup, want in CHECK_CASES:
            got = facts({"statusCheckRollup": rollup}).split()[4]; ok = (got == "-") == (want == 0); bad += not ok
            print(("OK " if ok else "BAD"), "checks", [(c.get("name"), c.get("conclusion") or c.get("status")) for c in rollup], "bad", got, "want", want)
        print("SELF-TEST", "PASS" if not bad else f"FAIL {bad}"); sys.exit(1 if bad else 0)
    print(facts(json.load(sys.stdin)))
