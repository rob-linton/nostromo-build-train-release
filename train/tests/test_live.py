#!/usr/bin/env python3
"""Tests for the live page (train/bin/live.py): the release number, the walk down a stack of changes, the kind rules, the
description cleaner, the grouping of open changes, the GitHub cache, the page itself, and the guests (who is one, the
"Guest changes" figures, the launcher's log, the chip and the card). Everything is made-up dicts and a temp folder: no
network, no live store, nothing under ~/train-v3. Run: python3 train/tests/test_live.py"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="test-live-")
os.environ["TRAIN_V3_STATE"] = os.path.join(TMP, "state")       # set before the import: live.py reads them once
os.environ["TRAIN_RR"] = os.path.join(TMP, "rr")
os.environ["TRAIN_V3_CACHE"] = os.path.join(TMP, "cache")
os.environ["TRAIN_ARM_RED_ON_MAIN"] = os.path.join(TMP, "arm-red-on-main.tsv")      # the hand-kept list: a temp file, absent until a test writes it
os.environ["TRAIN_DOCS_ERE"] = os.path.join(TMP, "docs-at-once.ere")                  # the shared documentation pattern: a temp file, absent until a test writes it
os.environ["TRAIN_ARM_WORKER"] = os.path.join(TMP, "arm_worker")       # the guest arm's results: a temp folder, never the real one
os.environ.pop("TRAIN_FLEET_AUTHORS", None)                     # the tests below expect the default fleet login
for d_ in ("state", "rr", "cache", "arm_worker"):
    os.makedirs(os.path.join(TMP, d_))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "bin"))
import live as L   # noqa: E402
DEFAULT_SHOWN = L.SHOWN_HOSTS
DEFAULT_CORES = L.CORES
L.SHOWN_HOSTS = ("worker_a", "worker_b")   # the made-up stores below use both hosts; the default (worker_b only) is checked at the end
L.CORES = 96; L.SLOTS = {h: list(v) for h, v in L.ALL_SLOTS.items()}   # and the two 96-core hosts the fixtures were written for

fails = []
ran = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    ran.append(name)
    if not cond:
        fails.append(name)


def cut(text, a, b):
    """The part of `text` from marker a up to marker b; '' when either is missing, so a check on it fails and does not crash."""
    i = text.find(a)
    j = text.find(b, i + 1) if i >= 0 else -1
    return text[i:j] if j >= 0 else ""


def no_network():
    raise AssertionError("a test asked GitHub")


REAL_FETCH = L.fetch_meta                                        # the page's own read, kept to try on made-up answers (it is handed its asker)
L.fetch_meta = no_network
L.ask_github = no_network
MAIN, AGENTS = L.MAIN, L.AGENTS

# ---------------------------------------------------------------------------------------------------------------------
# 1. the release number
st, rr = os.path.join(TMP, "s1"), os.path.join(TMP, "r1")
os.makedirs(st)
os.makedirs(rr)
check("release number: nothing says -> None", L.release_number(st, rr) is None)
check("release name with no number stays 'release'", L.rel_name(None) == "release")
with open(os.path.join(rr, "class-release.txt"), "w") as fh:
    fh.write("# class 1\ntag:l5lk  # lake rows\n16100  # #86100 L3 S1 rides 39 (observer)\n86101  # #86101 rides 39\n85999  # left over, rides 38\n86072  # rides 39\n")
check("release number: the number most often after 'rides ' in the class file", L.release_number(st, rr) == "39")
with open(os.path.join(st, "NEXT-RELEASE"), "w") as fh:
    fh.write("no number here\n")
check("release number: a NEXT-RELEASE file with no number falls back to the class file", L.release_number(st, rr) == "39")
with open(os.path.join(st, "NEXT-RELEASE"), "w") as fh:
    fh.write("release 40 (set by hand, 9 Dec)\n")
check("release number: the first number in NEXT-RELEASE wins", L.release_number(st, rr) == "40")
check("release name: 'release 40'", L.rel_name("40") == "release 40")
os.remove(os.path.join(rr, "class-release.txt"))
os.remove(os.path.join(st, "NEXT-RELEASE"))
with open(os.path.join(rr, "class-release.txt"), "w") as fh:
    fh.write("tag:l5lk  # no number named\n")
check("release number: a class file that names none -> None", L.release_number(st, rr) is None)

# ---------------------------------------------------------------------------------------------------------------------
# 2. the walk down a stack
K = {
    "1": {"base": MAIN, "head": "PR/a", "open": True},
    "2": {"base": "PR/a", "head": "PR/b", "open": True},
    "3": {"base": "PR/b", "head": "PR/c", "open": True},
    "4": {"base": AGENTS, "head": "PR/agents-x", "open": True},
    "5": {"base": "PR/agents-x", "head": "PR/agents-y", "open": True},
    "6": {"base": "PR/loop-b", "head": "PR/loop-a", "open": True},
    "7": {"base": "PR/loop-a", "head": "PR/loop-b", "open": True},
    "8": {"base": "PR/gone", "head": "PR/child", "open": True},
    "9": {"base": "PR/self", "head": "PR/self", "open": True},
    "10": {"base": "PR/forked", "head": "PR/t", "open": True},
    "11": {"base": MAIN, "head": "PR/forked", "open": True, "own": False},       # the same branch name, but in a fork
    "12": {"base": MAIN, "head": MAIN, "open": True, "own": False},                # a fork's own 'main'
    "13": {"base": "PR/closed-parent", "head": "PR/u", "open": True},
    "14": {"base": MAIN, "head": "PR/closed-parent", "open": False},              # merged or closed: no longer a link
}
check("stack: a change on main ends on main", L.stack_bottom("1", K) == (MAIN, [], "ok"))
check("stack: three deep inherits the bottom's target, and lists the changes under it", L.stack_bottom(3, K) == (MAIN, ["2", "1"], "ok"))
check("stack: one on the agents branch", L.stack_bottom("4", K) == (AGENTS, [], "ok"))
check("stack: stacked on an agents change ends on the agents branch", L.stack_bottom("5", K) == (AGENTS, ["4"], "ok"))
check("stack: a loop is caught", L.stack_bottom("6", K)[2] == "loop" and L.stack_bottom("7", K)[0] is None)
check("stack: a change whose base is its own branch is a loop, not a hang", L.stack_bottom("9", K)[2] == "loop")
check("stack: a missing parent says which branch it stopped on", L.stack_bottom("8", K) == ("PR/gone", [], "missing"))
check("stack: a branch in a fork is not a link", L.stack_bottom("10", K) == ("PR/forked", [], "missing"))
check("stack: a fork's 'main' does not capture changes that target main", L.stack_bottom("1", K) == (MAIN, [], "ok") and MAIN not in L.heads_index(K))
check("stack: a parent that is no longer open is not a link", L.stack_bottom("13", K) == ("PR/closed-parent", [], "missing"))
check("stack: a change nobody has told us about is unknown", L.stack_bottom("999", K) == (None, [], "unknown"))

# ---------------------------------------------------------------------------------------------------------------------
# 3. the kind rules, on real titles
T_PLAN = "feat(chat): give an agent less or more by asking: tools and level, Turn on stays hers (S14.15 slice 3)"
T_PLANFIX = "fix(dark bar): [A20, B17] server: pin/archive, the hand raise and the over-context class ride behind the Program B preview"
T_TOOL1 = "fix(build-train): prove both sides of the iceberg dependency-tests filter (follow-up to #85204)"
T_TOOL2 = "fix(tests-lane): the unit pass runs one test at a time too, and the self-test ignores a caller's filter"
T_TOOL3 = "check-tests-lane: --plan --files plans the files given, never the branch diff (stacked on #85927)"
T_DOCS = "docs(admin): bare metal armed as an appliance chooses the ExampleOrg password on the console (release 36 docs bundle)"
T_FIX = "fix(nas): a hidden item stays NOT_FOUND after a rename"

k, w = L.kind_of(T_PLAN, AGENTS, "39")
check("kind: a plan step on the agents branch is master plan, with its step", k == "plan" and w == "Part of the master plan (step S14.15 slice 3)")
k, w = L.kind_of(T_PLANFIX, AGENTS, "39")
check("kind: a fix on the plan's branch is master plan, 'a fix inside master-plan work'", k == "plan" and "steps A20, B17" in w and w.endswith("a fix inside master-plan work"))
for name, t, base in (("fix(build-train) to main", T_TOOL1, MAIN), ("fix(tests-lane) to main", T_TOOL2, MAIN), ("check-tests-lane: stacked", T_TOOL3, None),
                      ("check-tests-lane: on the agents branch (tooling comes before the plan)", T_TOOL3, AGENTS)):
    k, w = L.kind_of(t, base, "39")
    check("kind: %s is tooling" % name, k == "tool" and w == "Build train or test tooling: neither the plan nor a product fix")
k, w = L.kind_of(T_DOCS, MAIN, "39")
check("kind: documentation to main is other, and says documentation", k == "other" and w == "Other: documentation")
k, w = L.kind_of(T_FIX, MAIN, "39")
check("kind: a fix to main is a bug fix for the next release, with its number", k == "fix" and w == "Bug fix for the next release (39)")
check("kind: the same fix with no release number known", L.kind_of(T_FIX, MAIN, None) == ("fix", "Bug fix for the next release"))
check("kind: a plan step in the title wins over 'fix to main'", L.kind_of("fix(api): [S13.23 gap 5b] a late refusal is audited", MAIN, "39")[0] == "plan")
check("kind: a fix on the agents branch with no step is still plan work", L.kind_of("fix(api): a late refusal is audited", AGENTS, "39") ==
      ("plan", "Part of the master plan (it targets the agents and chat branch): a fix inside master-plan work"))
check("kind: a fix whose stack ends nowhere known is other, and says why", L.kind_of(T_FIX, None, "39") == ("other", "Other: a bug fix; the branch its stack ends on is not known"))
check("kind: a feature to main with no plan step is other", L.kind_of("feat(console): replace the appliance HTTPS certificate after setup", MAIN, "39") ==
      ("other", "Other: a new feature with no plan step in its title"))
check("kind: a chore that names no tooling is other (housekeeping)", L.kind_of("chore(doc-claims): drop the stale baseline entry", MAIN, "39") == ("other", "Other: housekeeping"))
check("kind: a dependency update is other, not tooling", L.kind_of("chore(deps): fix 117 Dependabot alerts in bench, test and docs tooling", MAIN, "39") == ("other", "Other: a dependency update"))
check("kind: 'S3 bucket' is not a plan step", L.plan_step("feat(keyservice): signed S3 PUT and DELETE with SSE-KMS") == "" and
      L.kind_of("feat(keyservice): signed S3 PUT and DELETE with SSE-KMS", MAIN, "39")[0] == "other")
check("kind: a title that names the train before its colon is tooling", L.kind_of("train speed step 3: the isolated runner runs its batches longest first", MAIN, "39")[0] == "tool")
check("kind: the word 'train' deep in a product title is not tooling", L.kind_of("feat(chat): train of thought shows while the model works", MAIN, "39")[0] == "other")
check("kind: prefix ci and scope gates are tooling", L.kind_of("ci: one runner per shard", MAIN, None)[0] == "tool" and L.kind_of("fix(gates): the S-1 guard counts a module's own call", MAIN, None)[0] == "tool")
check("kind: no title and no branch -> not known", L.kind_of("", None, "39")[0] == "unknown")
check("kind: no title but the agents branch -> plan", L.kind_of("", AGENTS, "39")[0] == "plan")
check("plan step forms: 'S11.1 slice 4', '[S14.23 c]', 'S13.29d slice 2', '(S14.15 slice 3)', 'S14.19 slice 1'",
      [L.plan_step(x) for x in ("x S11.1 slice 4: y", "feat(chat): [S14.23 c] the chat", "S13.29d slice 2: the parity grader", T_PLAN, "feat: S14.19 slice 1 of it")] ==
      ["S11.1 slice 4", "S14.23", "S13.29d slice 2", "S14.15 slice 3", "S14.19 slice 1"])

# the title in plain words
check("title: feat(chat) -> 'New feature in chat: ...'", L.plain_title(T_PLAN).startswith("New feature in chat: give an agent less or more by asking"))
check("title: fix(nas) -> 'Bug fix in nas: ...'", L.plain_title(T_FIX) == "Bug fix in nas: a hidden item stays NOT_FOUND after a rename")
check("title: docs(admin) -> 'Documentation in admin: ...'", L.plain_title(T_DOCS).startswith("Documentation in admin: bare metal"))
check("title: test, perf, build, chore, ci", [L.plain_title(p + ": x") for p in ("test", "perf", "build", "chore", "ci", "check")] ==
      ["Tests: x", "Speed-up: x", "Build and test tooling: x", "Build and test tooling: x", "Build and test tooling: x", "Build and test tooling: x"])
check("title: 'check-tests-lane: x' -> 'Build and test tooling in check-tests-lane: x'", L.plain_title(T_TOOL3).startswith("Build and test tooling in check-tests-lane: --plan --files"))
check("title: a title with no known prefix is left as written", L.plain_title("S13.15: a write names the version it read") == "S13.15: a write names the version it read" and
      L.plain_title("chat: the list scrolls") == "chat: the list scrolls")
check("title: a scope with a comma keeps its words", L.plain_title("feat(mcp,chat): x") == "New feature in mcp,chat: x")

# the release line
check("release: bottom on main", L.release_words(MAIN, "ok", [], False, "39") == "the next release, 39 (cut from main)")
check("release: bottom on main, stacked, says on what", L.release_words(MAIN, "ok", ["85778"], False, "39") == "the next release, 39 (cut from main) (stacked on #85778)")
check("release: in the release class", L.release_words(MAIN, "ok", [], True, "39") == "release 39: it is in the release being cut and goes to the front of the queue")
check("release: the agents branch", L.release_words(AGENTS, "ok", [], False, "39") == "the agents and chat work (Program B); it reaches a release when that branch is merged to main")
check("release: a missing parent says what the base is", "PR/gone" in L.release_words("PR/gone", "missing", [], False, "39") and L.release_words("PR/gone", "missing", [], False, "39").startswith("not known"))
check("release: a loop and an unknown change say not known", L.release_words(None, "loop", [], False, "39").startswith("not known") and L.release_words(None, "unknown", [], False, "39") == "not known")
check("release: main with no number known says so", "its number is not known" in L.release_words(MAIN, "ok", [], False, None))

# ---------------------------------------------------------------------------------------------------------------------
# 4. the description cleaner
BODY = """<!-- Describe the change. Delete this comment. -->
## Summary

- [ ] I ran the tests
- [x] I read the diff

**Browser tests** and `Chrome` runbooks for what a [folder share link](https://example.com/x) must not hand out. No product code changes.

```sh
rm -rf /
```

| Where | Alerts |
|---|---|
| bench | 73 |
"""
got = L.describe(BODY)
check("describe: headings, comments, checkboxes, emphasis, links, fences and tables come off", got == "Browser tests and Chrome runbooks for what a folder share link must not hand out. No product code changes.")
check("describe: an empty body -> ''", L.describe("") == "" and L.describe(None) == "" and L.describe("<!-- only a template comment -->\n\n## What\n") == "")
LONG = "This sentence goes on and on " + "and on " * 80 + "until it stops. Second."
got = L.describe(LONG)
check("describe: an over-long body is cut at a word, about 240 characters, with ' ...'", len(got) <= 244 and got.endswith(" ...") and not got[:-4].endswith(" "))
check("describe: two short sentences are both kept, a third is not", L.describe("One. Two. Three.") == "One. Two.")
PE = "S14.15 slice 4, stacked on #85778: pause an agent.\n\n*In plain English: you can tell the assistant \"pause my invoice agent\". You confirm on the sheet.*\n\n## What changes\n- more"
check("describe: an 'In plain English' paragraph is the one used, quotes kept", L.describe(PE) == 'you can tell the assistant "pause my invoice agent". You confirm on the sheet.')
HOSTILE = "Fixes it.<script>alert(1)</script> <img src=x onerror=alert(2)>"
got = L.describe(HOSTILE)
check("describe: markup in a body is kept as text (the page escapes it), never dropped silently", "<script>" in got)
check("keep_body: about 600 characters, comments dropped, the plain-English paragraph kept when there is one",
      len(L.keep_body("x" * 5000)) == 600 and "comment" not in L.keep_body("<!-- comment -->Real words.") and L.keep_body("a" * 3000 + "\n\nIn plain English: it works.\n").startswith("In plain English"))

# ---------------------------------------------------------------------------------------------------------------------
# 5. where an open change stands: exactly one group each, and the groups add up
keys = [g[0] for g in L.GROUPS]
check("groups: nine, each named and explained once", len(keys) == 9 == len(set(keys)) and all(n and why for _, n, why in L.GROUPS))
check("status: nothing true -> nothing running and nothing asked for", L.status_of({}) == "idle")
order = ["held", "queued", "running", "waiting", "draft", "red", "conflict", "behind"]
want = ["held", "signed", "testing", "slot", "draft", "red", "conflict", "behind"]
check("status: each flag alone lands in its own group", [L.status_of({f: True}) for f in order] == want)
check("status: with several true, the earlier in the order wins", all(L.status_of({f: True for f in order[i:]}) == want[i] for i in range(len(order))))
check("status: every answer is one of the groups", all(L.status_of({f: True}) in keys for f in order) and L.status_of({}) in keys)

NOW = 1796782000
H = lambda t: "%02d" % ((t // 3600) % 24)       # the hour, in UTC, for a fixed label in the test
opens = [
    {"pr": 101, "base": MAIN, "draft": False, "labels": ["train-hold"], "first_seen": NOW - 9 * 86400},      # held (label)
    {"pr": 102, "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 9 * 86400},                  # held (signer) although queued
    {"pr": 103, "base": MAIN, "draft": False, "labels": ["train2"], "first_seen": NOW - 9 * 86400},          # signed: in a merge queue
    {"pr": 104, "base": AGENTS, "draft": True, "labels": [], "first_seen": NOW - 9 * 86400},                 # being tested (a draft with a run going)
    {"pr": 105, "base": AGENTS, "draft": False, "labels": [], "first_seen": NOW - 9 * 86400},                # waiting for a slot
    {"pr": 106, "base": MAIN, "draft": True, "labels": [], "first_seen": NOW - 9 * 86400},                   # draft (red too: draft wins)
    {"pr": 107, "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 9 * 86400},                  # red
    {"pr": 108, "base": AGENTS, "draft": False, "labels": [], "first_seen": NOW - 9 * 86400},                # signed but conflicting
    {"pr": 109, "base": "PR/b107", "draft": False, "labels": [], "first_seen": NOW - 9 * 86400},             # stacked on 107
    {"pr": 110, "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 1800},                       # idle; opened 30 min ago by the store's clock
    {"pr": 111, "base": MAIN, "draft": False, "labels": ["dependencies"], "first_seen": NOW - 9 * 86400},    # idle; GitHub says created 5 h ago
    {"pr": 112, "base": AGENTS, "draft": False, "labels": [], "first_seen": NOW - 9 * 86400},                # the merge order holds it
]
known = {str(o["pr"]): {"base": o["base"], "head": "PR/b%d" % o["pr"], "open": True, "t": "feat(x): thing %d" % o["pr"], "created": NOW - 20 * 86400} for o in opens}
known["107"]["t"] = T_FIX
known["109"]["t"] = "fix(nas): stacked on the fix"
known["103"]["t"] = T_TOOL1
known["104"]["t"] = T_PLAN
known["111"]["created"] = NOW - 5 * 3600
known["110"].pop("created")                                     # GitHub has not listed it yet: the store's first sight is used
known["101"]["created"] = NOW - 40 * 86400                      # the oldest ready change for main
known["106"]["created"] = NOW - 90 * 86400                      # older, but a draft: not the oldest "ready"
facts = {"held": {102}, "queued": {102, 103}, "running": {104}, "waiting": {105, 104}, "red": {106, 107}, "conflict": {108}, "ordered": {112, 103}}
ended = [("MERGED", NOW - 9 * 86400, NOW - 600), ("MERGED", NOW - 9 * 86400, NOW - 2 * 3600), ("MERGED", NOW - 7200, NOW - 30 * 3600),
         ("CLOSED", NOW - 9 * 86400, NOW - 3 * 3600), ("MERGED", NOW - 3000, NOW - 100), ("CLOSED", NOW - 9 * 86400, None)]
s = L.change_summary(NOW, opens, ended, known, L.heads_index(known), facts, "39", hour=H)
g = s["groups"]
check("summary: the groups add up to the number open", sum(g.values()) == len(opens) == s["open"] and set(g) <= set(keys))
check("summary: each made-up change is in the group meant for it", dict(g) == {"held": 2, "signed": 1, "testing": 1, "slot": 1, "draft": 1, "red": 1, "conflict": 1, "behind": 2, "idle": 2})
check("summary: the kinds add up too", sum(s["kinds"].values()) == len(opens) and s["kinds"]["tool"] == 1 and s["kinds"]["plan"] == 4 and s["kinds"]["fix"] == 2)
check("summary: the targets add up, a stacked change counted where its stack ends", sum(s["targets"].values()) == len(opens) and s["targets"]["main"] == 8 and s["targets"]["agents"] == 4)
check("summary: merged in the last hour and the last 24", (s["merged_1h"], s["merged_24h"], s["merged_12h"]) == (2, 3, 3))
check("summary: opened = GitHub's date, else the store's first sight; the store's own start is not an opening", (s["opened_1h"], s["opened_24h"]) == (2, 4))
check("summary: net over 24 hours = opened - merged - closed", s["closed_24h"] == 1 and s["net_24h"] == 4 - 3 - 1 and s["covers_24h"])
check("summary: twelve clock hours, the last one marked, the counts in the right hour",
      len(s["hours"]) == 12 and s["hours"][-1]["now"] and not s["hours"][0]["now"] and sum(x["merged"] for x in s["hours"]) == 3 and
      s["hours"][-1]["h"] == H(NOW) and [x["h"] for x in s["hours"]] == [H(NOW - i * 3600) for i in range(11, -1, -1)])
check("summary: the oldest ready change for main is not a draft", s["oldest"]["pr"] == 101 and 39.9 < s["oldest"]["days"] < 40.1)
check("summary: a signed change the merge order holds back is counted", s["signed_behind"] == 1)
s0 = L.change_summary(NOW, [], [], {}, {}, {}, None, hour=H)
check("summary: an empty store gives zeros, not an error", s0["open"] == 0 and s0["oldest"] is None and s0["merged_24h"] == 0 and not s0["covers_24h"])

check("red: the newest run of a check decides; a later green clears a red; a stopped run counts for nothing",
      L.red_at_head([(1, "t", '[[101, "T:a"]]', 0, None, 10), (1, "t", '[[0, "T:a"]]', 0, None, 20),
                     (2, "t", '[[0, "T:a"]]', 0, None, 10), (2, "t", '[[1, "T:a"]]', 0, None, 20),
                     (3, "t", None, 143, None, 5), (4, "t", None, 1, "superseded", 5), (5, "t", "not json", 0, None, 5)]) == {2, 3})
check("red: the order the store hands the runs over in does not matter",
      L.red_at_head([(1, "t", '[[0, "T:a"]]', 0, None, 20), (1, "t", '[[101, "T:a"]]', 0, None, 10), (2, "t", '[[1, "T:a"]]', 0, None, 20), (2, "t", '[[0, "T:a"]]', 0, None, 10),
                     (6, "t", '[[0, "T:a"]]', 0, None, 9), (6, "u", '[[2, "T:b"]]', 0, None, 3)]) == {2, 6})
young = [{"pr": 201, "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 5 * 3600},        # there when the store began: not an opening
         {"pr": 202, "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 5 * 3600},
         {"pr": 203, "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 1200}]            # first seen later: opened then
sy = L.change_summary(NOW, young, [], {}, {}, {}, "39", hour=H)
check("summary: on a store under a day old, changes it began with are not counted as opened, and the net says not known",
      (sy["opened_1h"], sy["opened_24h"]) == (1, 1) and not sy["covers_24h"] and "not known" in L.changes_words({"changes": sy, "relno": "39", "meta_age": None})["net"])

# ---------------------------------------------------------------------------------------------------------------------
# 6. the GitHub cache: one read, kept between reads; a failed read never stops the page
calls = []


def fake_fetch():
    calls.append(1)
    return [{"n": 86091, "t": T_FIX, "b": "<!-- t -->\nFixes the rename. " + "x" * 2000, "base": MAIN, "head": "PR/nas-rename", "draft": False,
             "created": "2026-12-08T01:02:03Z", "labels": ["train2"], "user": "someone", "own": True}]


L.fetch_meta = lambda: None
m = L.pr_meta(NOW)
check("cache: no file and GitHub silent -> empty, never an error", m["p"] == {} and m["ok"] == 0 and not os.listdir(L.CACHE))
L.fetch_meta = fake_fetch
m = L.pr_meta(NOW + 1)
check("cache: silent a second ago -> not asked again for two minutes", calls == [] and m["p"] == {})
m = L.pr_meta(NOW + 200)
e1 = m["p"].get("86091") or {}
check("cache: the old titles file is still written, in its old form", json.load(open(os.path.join(L.CACHE, "pr-titles.json"))) == {"at": NOW + 200, "t": {"86091": T_FIX}})
check("cache: a good read is kept in pr-changes.json", calls == [1] and os.path.exists(os.path.join(L.CACHE, "pr-changes.json")) and e1.get("base") == MAIN and e1.get("head") == "PR/nas-rename")
check("cache: the description is kept to about 600 characters, the creation time as an epoch", len(e1["b"]) == 600 and e1["created"] == 1796691723 and e1["own"] is True)
L.fetch_meta = no_network
m = L.pr_meta(NOW + 700)
check("cache: within ten minutes GitHub is not asked again", m["p"]["86091"]["t"] == T_FIX)
L._META.update(key=None, cur=None)
m = L.pr_meta(NOW + 750)
check("cache: a fresh process reads the file, not GitHub", m["p"]["86091"]["t"] == T_FIX and m["ok"] == NOW + 200)
L.fetch_meta = lambda: None
m = L.pr_meta(NOW + 5000)
check("cache: a failed read later keeps what there was", m["p"]["86091"]["t"] == T_FIX and m["ok"] == NOW + 200)
with open(os.path.join(L.CACHE, "pr-changes.json"), "w") as fh:
    fh.write("{ not json")
L._META.update(key=None, cur=None)
check("cache: a broken file reads as empty", L.pr_meta(NOW + 5001)["p"] == {})
check("cache: nothing was written outside the test's cache folder", os.listdir(L.STATE) == [] and sorted(os.listdir(L.CACHE)) == ["pr-changes.json", "pr-titles.json"])
os.remove(os.path.join(L.CACHE, "pr-changes.json"))
os.remove(os.path.join(L.CACHE, "pr-titles.json"))
L._META.update(key=None, cur=None)

# ---------------------------------------------------------------------------------------------------------------------
# 7. the page, from a made-up picture
EVIL = "fix(nas): <script>alert('title')</script> a hidden item stays \"NOT_FOUND\" & more"
kn = {"86091": {"t": EVIL, "b": "It <b>fixes</b> it.<script>alert('body')</script> Really.", "base": MAIN, "head": "PR/evil\"><script>alert('branch')</script>", "open": True},
      "86092": {"t": T_PLAN, "b": "", "base": AGENTS, "head": "PR/agents-a", "open": True},
      "86093": {"t": "feat(chat): stacked", "b": "x", "base": "PR/</div><script>alert('base')</script>", "head": "PR/c", "open": True},
      "86094": {"base": MAIN, "open": True}}
hd = L.heads_index(kn)


def slot(tag, pr, rel, i):
    return {"tag": tag, "pr": pr, "kind": "lane", "mins": 12.0, "what": "Whole-crate tests <for> this change", "given": 4, "done": 1, "title": (kn.get(str(pr)) or {}).get("t", ""),
            "cores": 3.2, "procs": 11, "cpu_age": 20.0, "lane": "lane 4", "typ": 58.0, "p90": 70.0, "release": rel, "long": False, "info": i}


def picture(relno):
    i1 = L.change_info("86091", kn, hd, relno, True)
    i2 = L.change_info("86092", kn, hd, relno, False)
    i3 = L.change_info("86093", kn, hd, relno, False)
    i4 = L.change_info("86094", kn, hd, relno, False)
    i0 = L.change_info(None, kn, hd, relno, True)
    d = {"now": NOW, "hold": 90.0, "engine": "abc", "engine_age": 1.0, "relno": relno, "meta_age": 120.0,
         "headline": "Both servers are healthy. <script>alert('headline')</script>",
         "hosts": {"worker_a": {"reachable": True, "load1": 50.0, "load5": 60.0, "load15": 55.0, "disk_free_gb": 900.0, "age": 5.0, "placed_waiting": 0, "cpu10": 1.0, "cpu60": 2.0, "io10": 3.0,
                                "holding": "Nothing is waiting.", "slots": {"h": slot("l4tl86091-aaaaaaaa-h", "86091", True, i1), "i": slot("l2c86092-bbbbbbbb-i", "86092", False, i2),
                                                                              "j": slot("l3s1tl-cccccccc-j", None, True, i0), "k": slot("l4x86094-dddddddd-k", "86094", False, i4)}}},
         "queue": [{"pr": "86093", "title": kn["86093"]["t"], "n": 2, "wait": 14.0, "cls": 1, "release": False, "what": "Lane check", "info": i3},
                   {"pr": "?", "title": "", "n": 1, "wait": 3.0, "cls": 5, "release": False, "what": "Automatic check", "info": L.change_info(None, kn, hd, relno, False)}],
         "recent": {"green": 5, "red": 1, "stopped": 0, "reds": [{"pr": 86091, "tag": "t", "what": "Tests", "mins_ago": 4.0, "title": EVIL}]},
         "started_1h": 9, "merge": {"main": [{"pr": "86091", "title": EVIL}], "integration": []},
         "changes": L.change_summary(NOW, opens, ended, known, L.heads_index(known), facts, relno, hour=H),
         "guests": L.guest_summary(NOW, [], [])}                       # no guest anywhere: the card is one line (section 9 fills it)
    return d


class Shape(HTMLParser):
    VOID = {"meta", "br", "hr", "img", "input", "link"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.bad, self.tags, self.scripts = [], [], [], 0

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs), list(self.stack)))
        self.scripts += tag == "script"
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.bad.append((tag, self.getpos()))
        if tag in self.stack:
            while self.stack.pop() != tag:
                pass


d = picture("39")
doc = L.page(d, 5)
sh = Shape()
sh.feed(doc)
sh.close()
check("page: every tag that opens closes, in order", sh.stack == [] and sh.bad == [])
check("page: the Changes card is there, above the first server card", 'id="p-changes"' in doc and "<span>Changes</span>" in doc and doc.index('id="p-changes"') < doc.index("<span>worker_a</span>"))
check("page: the release tag carries its number", '<span class="tag">release 39</span>' in doc and '<span class="tag">release</span>' not in doc)
check("page: class 1 reads top, never a release number of its own (the Captain, 10 Dec 13:26: a class-1 change can be for the next release)", "top (1)" in doc and "release 39 (1)" not in doc and "release (1)" not in doc)
tiles = [t for t in sh.tags if t[0] == "div" and "slot" in (t[1].get("class") or "").split() and "free" not in (t[1].get("class") or "")]
tips = [t for t in sh.tags if t[0] == "div" and t[1].get("class") == "tip"]
check("page: every busy slot can take keyboard focus", len(tiles) == 4 and all(t[1].get("tabindex") == "0" for t in tiles))
check("page: a note of the page's own for each slot and each waiting change, and no browser title= on a slot", len(tips) == 6 and all(t[1].get("role") == "tooltip" for t in tips) and
      all("title" not in t[1] for t in tiles))
check("page: the queue rows can take focus and carry the note too", len([t for t in sh.tags if t[0] == "tr" and (t[1].get("class") or "").startswith("chg")]) == 2 and 'tr class="chg k-other" tabindex="0"' in doc)
no_ns = re.sub(r"<noscript>.*?</noscript>", "", doc, flags=re.S)
check("page: no whole-page refresh outside <noscript>, and one kept inside it", "http-equiv" not in no_ns and re.search(r'<noscript><meta http-equiv="refresh" content="5">(<style>[^<]*</style>)?</noscript>', doc) is not None)
check("page: its own script fetches and swaps, and skips while a slot or a row is under the pointer", "fetch(location.href" in doc and "location.reload()" in doc and ".slot[tabindex]:hover,tr.chg:hover" in doc
      and 'id="paused" hidden>updates paused while you read<' in doc and 'id="main"' in doc)
tick = doc[doc.index("function tick(){"):]
check("page: the update's first act is to stop while the reader is on a slot or a row; the swap checks again after the fetch (the text only: a browser run proved the behaviour)",
      tick.index("if(reading()){ skipped=true; note(true); return; }") < tick.index("location.reload()") < tick.index("fetch(location.href") and "if(!m || !here || reading()) return;" in tick)
check("page: exactly one script, the page's own; no script from a title, a body, a branch or the headline", sh.scripts == 1 and doc.count("<script") == 1 and "<script>alert" not in doc and "alert('" not in doc)
check("page: the hostile title is there as text, escaped", "&lt;script&gt;alert(&#x27;title&#x27;)&lt;/script&gt;" in doc and "&lt;script&gt;alert(&#x27;body&#x27;)" in doc and "&lt;script&gt;alert(&#x27;base&#x27;)" in doc)
check("page: no markup from a description reaches the page", "<b>fixes</b>" not in doc and "&lt;b&gt;fixes&lt;/b&gt;" in doc)
tip1 = doc[doc.index('<div class="tip"'):]
tip1 = tip1[:tip1.index("</div>")]
check("page: the note says, in order, the title in words, what it is for, the release, the kind, then the run",
      0 < tip1.index("<b>#86091:</b> Bug fix in nas:") < tip1.index("<b>What it is for:</b> It ") < tip1.index("<b>Release:</b> release 39: it is in the release being cut")
      < tip1.index("<b>Kind:</b> Bug fix for the next release (39)") < tip1.index("This run: l4tl86091-aaaaaaaa-h.") and "11 processes; CPU figure 20 s old" in tip1)
check("page: a change with no description says so; one GitHub has not listed says not known", "No description was written for this change." in doc and "not known: GitHub has not been read for this change yet" in doc)
check("page: a run with no change number keeps a note from what is known", "No change number is on record for this run." in doc and "release 39: this run is in the release being cut" in doc)
check("page: each kind is a word on a colour, and the slot's edge carries the kind", all(x in doc for x in ('class="chip kc-fix">fix<', 'class="chip kc-plan">plan<', 'class="chip kc-unknown">not known<',
                                                                                                   'class="slot hh2 rel k-fix"', 'class="slot hh2 k-plan"')))
check("page: the four kinds and the nine groups are in the legend, with the caution about titles", all(('kc-%s' % x) in doc for x in ("plan", "fix", "tool", "other")) and
      "so a wrongly titled change can be wrongly coloured" in doc and all(("%d. %s:" % (n + 1, name[:1].upper() + name[1:])) in doc for n, (_, name, _) in enumerate(L.GROUPS)))
check("page: the card's group counts add up to the open total it shows", sum(int(x) for x in re.findall(r'<li[^>]*><b>(\d+)</b>', doc)) == 12 and "The 12 open changes" in doc)
check("page: both dark and light have the four kind colours", L.CSS.count("--kp:") == 2 and L.CSS.count("--ko:") == 2 and "prefers-color-scheme:dark" in L.CSS)
check("page: everything the old page had is still named", all(x in doc for x in ("How to read this page", "Waiting for a slot", "Last hour", "Most recent red runs", "Signed and waiting to merge",
                                                                                   "What is holding the next start here", "Slot colour", "RELEASE FULL RUN", "1/4 checks", "I/O pressure")))
howto = cut(doc, 'id="p-howto"', '</details>')
check("page: the legend folds like every panel: a details element, folded by default, with its title as the summary and every entry inside it",
      '<details class="card panel key" id="p-howto"><summary>' in doc and doc.count('id="p-howto"') == 1
      and howto.index('How to read this page') < howto.index('</summary>') < howto.index('<dl>') and 'Slot colour' in howto)
check("page: the reader's choice is kept in the browser and put back before the page is shown and before each update in place is swapped in",
      "localStorage.getItem(LP+id)" in doc and "localStorage.setItem(LP+d.id, open ? 'open' : 'closed')" in doc and "LP='live-panel:'" in doc
      and 'panels(m); here.innerHTML=m.innerHTML;' in doc and "try{ panels(document); }finally{ document.documentElement.classList.remove('lp-wait'); }" in doc)
txt = L.text(d)
check("text view: the summary is at the top, and the release carries its number", txt.split("\n")[3].startswith("CHANGES: 12 open") and "merged  " in txt and "RELEASE 39" in txt
      and "by where each stands: held on purpose 2; signed, waiting to merge 1;" in txt and txt.index("CHANGES:") < txt.index("WORKER_A"))

d = picture(None)
d["meta_age"] = None
doc = L.page(d, 5)
check("page: with no release number the label stays 'release', and nothing breaks", '<span class="tag">release</span>' in doc and "release None" not in doc and "None" not in L.text(d)
      and 'class="chip kc-fix">fix<' in doc and "not known: GitHub has not answered yet" in doc)

# ---------------------------------------------------------------------------------------------------------------------
# 9. guests: who is one, the figures of the "Guest changes" card, the launcher's log, the chip and the card on the page
check("author: the fleet's own login is fleet, whatever its case", L.author_kind("demo-maintainer") == "fleet" and L.author_kind(" demo-maintainer ") == "fleet")
check("author: an outside login is a guest", L.author_kind("guest-contributor-SampleCompany") == "guest")
check("author: both spellings of a robot are a bot, not a guest", L.author_kind("dependabot[bot]") == "bot" and L.author_kind("app/dependabot") == "bot" and L.author_kind("App/Renovate") == "bot")
check("author: an empty or missing login is 'not known', never a guest", L.author_kind("") == "not known" and L.author_kind(None) == "not known" and L.author_kind("   ") == "not known")
two = L.fleet_authors("demo-maintainer, Second-Fleet ,")
check("author: the setting with two logins makes both the fleet's, and only those", two == ("demo-maintainer", "second-fleet") and L.author_kind("second-fleet", two) == "fleet" and
      L.author_kind("SECOND-Fleet", two) == "fleet" and L.author_kind("demo-maintainer", two) == "fleet" and L.author_kind("third", two) == "guest" and L.author_kind("second-fleet") == "guest")
check("author: the setting unset or empty means the default login", L.fleet_authors(None) == ("demo-maintainer",) == L.fleet_authors("") == L.fleet_authors(" , ") and L.FLEET == ("demo-maintainer",))
got = subprocess.run([sys.executable, "-B", "-c", "import live; print(live.FLEET, live.author_kind('beta'), live.author_kind('demo-maintainer'), live.author_kind('app/x'))"],
                     capture_output=True, text=True, cwd=os.path.join(os.path.dirname(HERE), "bin"), env=dict(os.environ, TRAIN_FLEET_AUTHORS="alpha,beta"))
check("author: TRAIN_FLEET_AUTHORS is read from the environment", got.stdout.strip() == "('alpha', 'beta') fleet guest bot")
check("author: GitHub's login is used when it has one, else the store's; two different names disagree",
      L.author_of("gh", "store") == ("gh", False) and L.author_of("", "store") == ("store", True) and L.author_of("gh", None) == ("gh", True) and L.author_of(None, "") == ("", True))
check("author: the two spellings of one robot agree, and so does a change of case; a person named like a robot does not",
      L.author_of("dependabot[bot]", "app/dependabot") == ("dependabot[bot]", True) and L.author_of("demo-maintainer", "demo-maintainer")[1] and not L.author_of("dependabot", "app/dependabot")[1])

S0, R0 = NOW - 3 * 86400, NOW - 5 * 86400            # the made-up store's record of changes began three days ago, of runs five
GREEN, RED = '[[0, "T:a"]]', '[[0, "T:a"], [101, "T:b"]]'
HR = 3600


def ch(pr, author, state="OPEN", **kw):
    c_ = {"pr": pr, "author": author, "state": state, "title": "feat(x): thing %d" % pr, "draft": False, "labels": [], "created": NOW - 5 * HR, "first_seen": NOW - 5 * HR + 60,
          "closed_seen": None, "group": "idle", "held": False}
    c_.update(kw)
    return c_


others = [ch(1, "demo-maintainer"), ch(2, "app/dependabot"), ch(3, "dependabot[bot]"), ch(4, ""), ch(5, None), ch(6, "demo-maintainer", "MERGED", closed_seen=NOW - 60), ch(7, "app/dependabot", "CLOSED", closed_seen=NOW - 60)]
other_runs = [(1, "ended", NOW - 900, NOW - 600, RED, 1, None), (2, "ended", NOW - 900, NOW - 600, GREEN, 0, None), (4, "running", NOW - 900, None, "[]", None, None)]
g0 = L.guest_summary(NOW, others, other_runs, {1: [NOW - 60], 4: [NOW - 900]}, {2: 3}, (36000.0, 10), S0, R0, {"hours": 4.0, "looks": {1: (2, NOW - 60)}})
check("guests: none. The fleet, both robots and a change with no author are not guests, and neither are their runs", g0["total"] == 0 and g0["open"] == 0 and g0["rows"] == [] and g0["by"] == [] and
      g0["runs"] == {"finished": 0, "finished_24h": 0, "red": 0, "red_24h": 0, "stopped": 0, "secs": 0.0} and g0["on_slot"] == 0 and g0["waiting"] == 0 and
      (g0["merged"], g0["closed"], g0["opened_24h"], g0["untested"], g0["more"]) == (0, 0, 0, 0, 0) and g0["share"] == 0.0)
check("guests: an empty store gives zeros and a share that is not known, not an error", L.guest_summary(NOW, [], [])["total"] == 0 and L.guest_summary(NOW, [], [])["share"] is None)

g1 = L.guest_summary(NOW, others + [ch(201, "ann")], other_runs, {}, {}, (36000.0, 10), S0, R0, {"hours": 4.0, "looks": {}})
r1 = g1["rows"][0]
w1 = L.guest_row_words(r1, g1)
check("guests: one guest with no runs is one open change, all zeros, marked not yet tested after five hours", (g1["total"], g1["open"], g1["by"], g1["untested"]) == (1, 1, [("ann", 1)], 1) and
      (r1["pr"], r1["finished"], r1["red"], r1["running"], r1["waiting"], r1["first_run"], r1["to_first"], r1["untested"]) == (201, 0, 0, 0, 0, None, None, True) and g1["runs"]["secs"] == 0)
check("guests: its row in words", w1 == {"open": "5 h 00 min", "stands": "nothing running and nothing asked for", "first": "no test run yet, 5 h 00 min after it was opened", "launcher": "",
                                         "checks": "standard checks: none on record", "runs": "0 finished, 0 red, 0 running, 0 waiting"})
check("guests: one guest, one change: the lead is singular", L.guests_words(g1)["lead"] == "1 guest change is open, by ann. It has been open for more than 2 hours and is not yet tested: no standard checks and no test run on its present commit.")

mixed = others + [
    ch(201, "ann"),                                                                 # no run at all: not yet tested
    ch(202, "ann", created=NOW - 10 * HR, group="red"),                             # a green run and a red one
    ch(203, "bob", created=NOW - 3 * HR, group="testing"),                          # a run on a slot now
    ch(204, "bob", created=NOW - 4 * HR, group="slot"),                             # two launches waiting for a slot, none started
    ch(205, "ann", draft=True, group="draft"),                                      # a draft
    ch(206, "ann", labels=["train-hold"], group="held"),                            # held by its label
    ch(207, "ann", held=True),                                                      # held by the signer
    ch(208, "ann", created=NOW - 1 * HR),                                           # under two hours old
    ch(209, "ann"),                                                                 # its one run was stopped on purpose: a run did start
    ch(210, "ann"),                                                                 # a launch cancelled before it reached a slot: no run started
    ch(211, "cat", created=None, first_seen=S0),                                    # there when the store began: no opening date
    ch(212, "cat", created=R0 - 86400),                                             # opened before the record of runs began
    ch(213, "cat", created=None, first_seen=NOW - 6 * HR),                          # GitHub silent: the store's first sight is used
    ch(214, "ann", created=NOW - 2 * HR + 100), ch(215, "ann", created=NOW - 2 * HR - 100),      # either side of two hours
    ch(401, "ann", "MERGED", created=None, first_seen=S0, closed_seen=NOW - HR),
    ch(402, "ann", "MERGED", created=None, first_seen=S0 + 100, closed_seen=NOW - 2 * 86400),
    ch(403, "bob", "CLOSED", created=NOW - 2 * 86400, closed_seen=NOW - 100),
    ch(404, "bob", "CLOSED", created=None, first_seen=S0, closed_seen=None)]
mixed_runs = other_runs + [
    (202, "ended", NOW - 9 * HR, NOW - 9 * HR + 600, GREEN, 0, None), (202, "ended", NOW - 8 * HR, NOW - 8 * HR + 1200, RED, 0, None),
    (203, "running", NOW - 600, None, "[]", None, None),
    (209, "ended", NOW - 7000, NOW - 6900, "[]", 143, "stopped-superseded reason=superseded"),
    (210, "notrun", None, NOW - 6000, None, None, "cancelled-while-queued reason=stale-pr-head"),
    (211, "ended", NOW - 30 * HR, NOW - 30 * HR + 300, GREEN, 0, None), (212, "ended", NOW - 2 * HR, NOW - 2 * HR + 300, RED, 0, None),
    (401, "ended", NOW - 50 * HR, NOW - 50 * HR + 500, RED, 0, None)]
looks = {"hours": 4.5, "looks": {201: (2, NOW - HR), 204: (1, NOW - 100), 202: (5, NOW - 50), 210: (1, NOW - 2 * HR)}}
gm = L.guest_summary(NOW, mixed, mixed_runs, {203: [NOW - 600], 1: [NOW - 60]}, {204: 2, 2: 3}, (36000.0, 50), S0, R0, looks, cap=99, mismatch=[9, 3])
rm = {r["pr"]: r for r in gm["rows"]}
wm = {n: L.guest_row_words(r, gm) for n, r in rm.items()}
check("guests: counted once each, open ones by author, the busiest author first", (gm["total"], gm["open"]) == (19, 15) and gm["by"] == [("ann", 10), ("cat", 3), ("bob", 2)] and gm["more"] == 0)
check("guests: a finished green run and a red one", (rm[202]["finished"], rm[202]["red"], rm[202]["running"], rm[202]["waiting"], rm[202]["stopped"]) == (2, 1, 0, 0, 0) and
      wm[202]["runs"] == "2 finished, 1 red, 0 running, 0 waiting" and wm[202]["stands"] == "tests failed: waiting for its author")
check("guests: a run on a slot now, and launches waiting for a slot", (rm[203]["finished"], rm[203]["running"], rm[203]["waiting"]) == (0, 1, 0) and (rm[204]["running"], rm[204]["waiting"]) == (0, 2) and
      wm[203]["runs"] == "0 finished, 0 red, 1 running, 0 waiting" and wm[204]["runs"] == "0 finished, 0 red, 0 running, 2 waiting" and (gm["on_slot"], gm["waiting"]) == (1, 2))
check("guests: the time from opening to the first test run starting", rm[202]["first_run"] == NOW - 9 * HR and rm[202]["to_first"] == HR and wm[202]["first"] == "started 1 h 00 min after it was opened" and
      rm[203]["to_first"] == 3 * HR - 600 and wm[203]["first"] == "started 2 h 50 min after it was opened" and rm[213]["to_first"] is None and wm[213]["open"] == "about 6 h 00 min")
check("guests: the runs add up: 5 finished (3 in the last day), 3 red (2 in the last day), 1 stopped on purpose, none of the fleet's",
      gm["runs"] == {"finished": 5, "finished_24h": 3, "red": 3, "red_24h": 2, "stopped": 1, "secs": 600.0 + 1200 + 600 + 100 + 300 + 300 + 500} and abs(gm["share"] - 0.1) < 1e-9)
check("guests: not yet tested = ready, over two hours old and no run started", [n for n in sorted(rm) if rm[n]["untested"]] == [201, 204, 210, 213, 215] and gm["untested"] == 5)
check("guests: a draft is not marked", not rm[205]["untested"] and rm[205]["first_run"] is None)
check("guests: a held change is not marked, by its label or by the signer", not rm[206]["untested"] and rm[206]["held"] and not rm[207]["untested"] and rm[207]["held"] and not rm[201]["held"])
check("guests: a change under two hours old is not marked, and two hours is the line", not rm[208]["untested"] and not rm[214]["untested"] and rm[215]["untested"])
check("guests: a run that started is enough, even one stopped on purpose or one still going; a launch cancelled before a slot is not a run",
      not rm[202]["untested"] and not rm[203]["untested"] and not rm[209]["untested"] and rm[209]["stopped"] == 1 and rm[209]["finished"] == 0 and rm[210]["untested"] and rm[210]["first_run"] is None)
check("guests: a change with launches waiting but none started is still marked, and says where it stands", rm[204]["untested"] and wm[204]["stands"] == "waiting for a build slot")
check("guests: the launcher's looks are told only for a change with no run started and nothing waiting", rm[201]["looks"] == (2, NOW - HR) and rm[210]["looks"] == (1, NOW - 2 * HR) and
      rm[204]["looks"] is None and rm[202]["looks"] is None and rm[208]["looks"] is None and
      wm[201]["launcher"].startswith("The automatic launcher looked at it 2 times in the last 4 h 30 min and started nothing (last at ") and
      wm[210]["launcher"].startswith("The automatic launcher looked at it once in the last 4 h 30 min") and wm[204]["launcher"] == "" and wm[202]["launcher"] == "")
check("guests: a change that was there when the store began has no opening date: 'over', and its time to a first run is not known",
      rm[211]["opened"] is None and rm[211]["to_first"] is None and wm[211]["open"] == "over 3 days" and wm[211]["first"] == "not known: its opening date is not on record")
check("guests: a change opened before the record of runs began does not get a made-up time to its first run",
      rm[212]["late"] and rm[212]["to_first"] is None and wm[212]["first"].startswith("not known: it was opened before the train's record of test runs began on "))
check("guests: oldest first, a change with no opening date by the store's first sight", [r["pr"] for r in gm["rows"]][:3] == [212, 211, 202] and gm["rows"][-1]["pr"] == 208)
check("guests: merged and closed without merging, in the last day and in all", (gm["merged"], gm["merged_24h"], gm["closed"], gm["closed_24h"]) == (2, 1, 2, 1))
check("guests: opened in the last day and the last week, from GitHub's date or a first sight later than the store's start; the rest are said to be undated",
      (gm["opened_24h"], gm["opened_7d"], gm["undated"], gm["part_24h"], gm["part_7d"]) == (13, 16, 3, False, True) and
      "(3 already open when the train's record began on " in L.guests_words(gm)["opened"] and L.guests_words(gm)["opened"].startswith("16 in the last 7 days ("))
old_store = L.guest_summary(NOW, mixed, mixed_runs, {}, {}, (36000.0, 50), NOW - 30 * 86400, NOW - 30 * 86400, looks, cap=99)
check("guests: once the store is over a week old the week's figure needs no caveat", not old_store["part_7d"] and L.guests_words(old_store)["opened"] == "%d in the last 7 days" % old_store["opened_7d"])
wg = L.guests_words(gm)
check("guests: the words: who, the gap, the hours and the share", wg["lead"] == "15 guest changes are open: ann 10, cat 3, bob 2. 5 of them have been open for more than 2 hours and are not yet tested: no standard checks and no test run on their present commit." and
      wg["hours"] == "1.0" and wg["share"].startswith("10.0% of the train's 10.0 slot-hours since ") and wg["now"] == "1 on a slot now, 2 waiting for a slot" and
      wg["runs"] == "3 in the last 24 hours; 3 ended red; 1 more stopped early when a newer commit replaced them" and wg["log"] == "" and "#3, #9" in wg["mismatch"])
calm = L.guest_summary(NOW, [ch(202, "ann", created=NOW - 10 * HR), ch(205, "ann", draft=True)], mixed_runs, {}, {}, None, S0, R0, None)
check("guests: nothing untested says so; a share and a launcher's log that could not be read say not known", calm["untested"] == 0 and "None is waiting untested" in L.guests_words(calm)["lead"] and
      L.guests_words(calm)["share"] == "share of the train's slot-hours not known" and "could not be read" in L.guests_words(calm)["log"] and not calm["launcher"])
check("guests: tiny and zero figures still read", [L.hours_words(x) for x in (0, 100, 2765, 3600 * 2778.4)] == ["0", "under 0.1", "0.8", "2,778"] and
      [L.share_words(x) for x in (None, 0, 0.00001, 0.000288, 0.042)] == ["not known", "0%", "under 0.01%", "0.03%", "4.2%"] and
      [L.span(x) for x in (0, 59, 2400, 7140, 14 * HR, 3 * 86400)] == ["0 min", "0 min", "40 min", "1 h 59 min", "14 h", "3 days"])
many = [ch(500 + i, "ann", created=NOW - (30 - i) * HR) for i in range(15)]
gc = L.guest_summary(NOW, many, [], {}, {}, (36000.0, 50), S0, R0, looks)
check("guests: the table stops at twelve rows, oldest first, and counts the rest", len(gc["rows"]) == 12 == L.GUEST_ROWS and gc["more"] == 3 and gc["open"] == 15 and
      [r["pr"] for r in gc["rows"]] == list(range(500, 512)) and gc["untested"] == 15)
check("guests: thirteen rows is one more than the table shows", L.guest_summary(NOW, many[:13], [])["more"] == 1 and L.guest_summary(NOW, many[:12], [])["more"] == 0)

# the launcher's log: clock times with no date; a late line must not move the others' dates
END = 1796786431                                       # 03:20:31 UTC on 9 Dec 2026, the moment the made-up log was last written
LOG = "\n".join([
    "23:50:00Z NONE #201 aaaaaaaa ()", "23:55:10Z NONE #202 bbbbbbbb (TL-HOLD-INT left no gate)", "23:58:00Z WC-HELD #201 aaaaaaaa (whole-crate gate waits for DUE)",
    "00:04:00Z NONE #201 aaaaaaaa ()", "00:04:00Z NEW-DONE #203 cccccccc every gate has a launch record (no cover launched)",
    "03:17:33Z NONE #204 dddddddd ()", "22:14:32Z LAUNCH #999 eeeeeeee gates: scripts/x.sh -> cover999  (ended 03:19:58Z)", "03:14:00Z LAUNCH #998 ffffffff gates: scripts/y.sh",
    "03:20:31Z NONE #204 dddddddd ()", "03:20:31Z SKIP #205 not open", "not a log line", ""])
lk = L.launcher_looks(LOG, [201, 202, 204, 205, 777], END + 20, END)
day = END // 86400 * 86400
check("launcher log: a NONE line is a look that started nothing, counted for each change asked about", {n: v[0] for n, v in lk["looks"].items()} == {201: 2, 202: 1, 204: 2})
check("launcher log: the last look's moment, across midnight and past lines written late with an earlier time",
      lk["looks"][201][1] == day + 4 * 60 and lk["looks"][202][1] == day - 86400 + 23 * 3600 + 55 * 60 + 10 and lk["looks"][204][1] == END and abs(lk["hours"] - (3.5 + 51 / 3600.0)) < 0.01)
check("launcher log: a change it never looked at, or one not asked about, is not in the answer", 205 not in lk["looks"] and 777 not in lk["looks"] and 203 not in lk["looks"] and 999 not in lk["looks"])
check("launcher log: an empty log is no looks", L.launcher_looks("", [201], END) == {"hours": 0.0, "looks": {}} and L.launcher_looks("junk\n", [201], END)["looks"] == {})
check("launcher log: a missing file reads as None (the card says not known)", L.read_looks([201], NOW, os.path.join(TMP, "no-such.log")) is None)
with open(os.path.join(TMP, "autocover.log"), "w") as fh:
    fh.write("x" * 5000 + "\n" + LOG)
os.utime(os.path.join(TMP, "autocover.log"), (END, END))
lt = L.read_looks([201, 204], END + 20, os.path.join(TMP, "autocover.log"), back=len(LOG) - 40)
check("launcher log: only the tail is read, from the first whole line in it", lt["looks"] == {201: (1, day + 4 * 60), 204: (2, END)})

# the page with guests on it
EVIL_LOGIN = "mallory<script>alert('login')</script>"
EVIL_LABEL = "<img src=x onerror=alert('label')>"
d = picture("39")
sl = d["hosts"]["worker_a"]["slots"]
sl["h"]["info"] = L.change_info("86091", kn, hd, "39", True, author=EVIL_LOGIN)                # a guest's change on a slot
sl["i"]["info"] = L.change_info("86092", kn, hd, "39", False, author="demo-maintainer")             # the fleet's
sl["k"]["info"] = L.change_info("86094", kn, hd, "39", False, author="dependabot[bot]")        # a robot's
d["queue"][0]["info"] = L.change_info("86093", kn, hd, "39", False, author="ann")              # a guest's change waiting for a slot
young = [ch(600 + i, "ann", created=NOW - 4 * HR + i * 60) for i in range(15)]             # fifteen more, all newer than the three named ones
gp = L.guest_summary(NOW, others + [ch(86091, EVIL_LOGIN, title=EVIL, labels=[EVIL_LABEL, "train"], group="testing"), ch(86093, "ann", title="feat(chat): stacked", draft=True, group="draft"),
                                    ch(86096, "ann", title=T_FIX, labels=["train2"])] + young + [ch(403, "bob", "CLOSED", closed_seen=NOW - 100)],
                     [(86091, "ended", NOW - 4 * HR, NOW - 4 * HR + 600, RED, 0, None)], {86091: [NOW - 720]}, {86093: 2}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {86096: (3, NOW - HR)}})
for r_ in gp["rows"]:
    r_["info"] = L.change_info(str(r_["pr"]), kn, hd, "39", False, r_["title"], r_["author"])
d["guests"] = gp
doc = L.page(d, 5)
sh = Shape()
sh.feed(doc)
sh.close()
card = cut(doc, 'id="p-guests"', 'id="p-prs"')


def tile(pr):
    """One slot tile's markup, from its change number to the next slot."""
    return cut(doc, '<span class="pr">#%s</span>' % pr, '<div class="slot')


check("guest page: every tag that opens closes, and the page still has one script", sh.stack == [] and sh.bad == [] and sh.scripts == 1 and doc.count("<script") == 1)
check("guest page: the card is directly under the Changes card and above 'How to read this page'", doc.count('id="p-guests"') == 1 and "<span>Guest changes</span>" in card and
      0 <= doc.find('id="p-changes"') < doc.find('id="p-guests"') < doc.find('id="p-howto"') and
      cut(doc, 'id="p-changes"', 'id="p-guests"').count('class="card') == 1)
check("guest page: the headline figures and the gap are in words, and the badge says the gap with a mark, not by colour alone",
      "18 guest changes are open: ann 17, " in card and "16 of them have been open for more than 2 hours and are not yet tested: no standard checks and no test run on their present commit." in card and
      '<span class="badge warn">18 open &middot; &#9650; 16 not yet tested</span>' in card and all(x in card for x in (
          ">Open now<", ">Opened, last 24 hours<", ">Merged<", ">Closed without merging<", ">Standard checks run<", ">Own test runs finished<", ">Build-slot hours used<",
          "1 on a slot now, 2 waiting for a slot")))
rows_ = [t for t in sh.tags if t[0] == "tr" and (t[1].get("class") or "").startswith("chg")]
check("guest page: one row for each open guest change up to twelve, then 'and N more'; each row takes focus and carries the page's own note",
      card.count('<tr class="chg') == 12 and "and 6 more open guest changes. " in card and len(rows_) == 12 + 2 and all(t[1].get("tabindex") == "0" for t in rows_) and
      card.count('<div class="tip" role="tooltip">') == 12 and doc.count("function place(") == 1)
check("guest page: 'not yet tested' is a word in a chip on each such row shown, and on no other", card.count('<span class="chip kc-warn">&#9650; not yet tested</span>') == 10 and
      sum(1 for r_ in gp["rows"] if r_["untested"]) == 10 and [r_["pr"] for r_ in gp["rows"]][:4] == [86091, 86093, 86096, 600])
row96 = cut(card, "<b>#86096</b>", "</tr>")
check("guest page: a row says the author, how long open, where it stands, its runs, its first run and its labels; the launcher only when it looked",
      all(x in row96 for x in ('<td class="num">ann</td>', '<td class="num">5 h 00 min</td>', ">nothing running and nothing asked for</td>", '<td class="rn"><div>standard checks: none on record</div><div>its own tests: 0 finished, 0 red, 0 running, 0 waiting</div></td>',
                               "no test run yet, 5 h 00 min after it was opened", '<span class="why">The automatic launcher looked at it 3 times in the last 4 h 30 min and started nothing (last at ',
                               '<span class="tag">train2</span>', "Bug fix in nas: a hidden item stays NOT_FOUND after a rename")) and card.count("The automatic launcher looked") == 2)
row91 = cut(card, "<b>#86091</b>", "</tr>")
check("guest page: a change with a red run and one on a slot says so, with the page's own words for where it stands",
      ">being tested now</td>" in row91 and "1 finished, 1 red, 1 running, 0 waiting" in row91 and "started 1 h 00 min after it was opened" in row91 and "not yet tested" not in row91)
check("guest page: the 'guest' chip is on the guest's slot tile, and not on the fleet's, the robot's or the run with no change",
      '<span class="chip kc-guest">guest</span>' in tile("86091") and "kc-guest" not in tile("86092") and "kc-guest" not in tile("86094") and "kc-guest" not in tile("-"))
q93 = cut(doc, "<span>Waiting for a slot</span>", "</table>")
check("guest page: the chip is on the guest's waiting change too, and in the legend; nowhere else",
      q93.count('<span class="chip kc-guest">guest</span>') == 1 and 0 <= q93.find("kc-guest") < q93.find("<b>#86093</b>") and doc.count('class="chip kc-guest"') == 3 and
      '<dt><span class="chip kc-guest">guest</span>:</dt>' in doc and "<dt>Guest changes:</dt>" in doc and "the fleet's own (demo-maintainer) or a robot" in doc)
check("guest page: the author line is in a guest's note only", "<b>Author:</b> ann, a guest (outside) author" in q93 and "<b>Author:</b>" in tile("86091") and
      "<b>Author:</b>" not in tile("86092") and "<b>Author:</b>" not in tile("86094") and "<b>Author:</b>" not in tile("-") and doc.count("<b>Author:</b>") == 1 + 1 + 12 and
      0 <= tile("86091").find("<b>Kind:</b>") < tile("86091").find("<b>Author:</b>") < tile("86091").find("This run:"))
check("guest page: a hostile login comes out as text, in the card, the tile's note and the row's note", "<script>alert('login')" not in doc and "alert('login')" not in doc and
      doc.count("mallory&lt;script&gt;alert(&#x27;login&#x27;)&lt;/script&gt;") >= 4 and '<td class="num">mallory&lt;script&gt;' in row91)
check("guest page: a hostile label comes out as text", "<img" not in doc and "onerror=alert('label')" not in doc and '<span class="tag">&lt;img src=x onerror=alert(&#x27;label&#x27;)&gt;</span>' in row91)
check("guest page: a hostile title in the card is escaped as it is everywhere else", "<script>alert('title')" not in card and "&lt;script&gt;alert(&#x27;title&#x27;)&lt;/script&gt;" in row91)
txt = L.text(d)
gl = [ln for ln in txt.split("\n") if ln.startswith("GUEST CHANGES:") or ln.startswith("  #") or ln.startswith("  test runs for guest") or ln.startswith("  and ")]
check("guest text view: the same facts in a few lines, under the Changes lines", 0 <= txt.find("CHANGES: 12 open") < txt.find("GUEST CHANGES: 18 guest changes are open") < txt.find("WORKER_A") and
      "  test runs for guest changes: 1 finished, 1 in the last 24 hours; 1 ended red; 1 on a slot now, 2 waiting for a slot; 0.2 slot-hours used, 1.7% of the train's 10.0 slot-hours since " in txt and
      "  and 6 more" in txt and sum(1 for ln in gl if ln.startswith("  #")) == 12 and "NOT YET TESTED: no test run yet, 5 h 00 min after it was opened. The automatic launcher looked at it 3 times" in txt
      and "; labels: train2; Bug fix in nas" in txt)

d = picture("39")
doc0 = L.page(d, 5)
card0 = cut(doc0, 'id="p-guests"', 'id="p-prs"')
check("guest page: with no guest anywhere the card is one line and has no table", "No change by a guest (outside) author is open, and the train's record holds none." in card0 and
      "<table" not in card0 and 'class="tiles"' not in card0 and len(card0) < 400 and "GUEST CHANGES: none." in L.text(d) and doc0.count('class="chip kc-guest"') == 1 and "<b>Author:</b>" not in doc0)
d["guests"] = None
doc0 = L.page(d, 5)
check("guest page: figures that could not be read say not known, and the page is still built", '<span>Guest changes</span><span class="badge" style="color:var(--mute)">not known</span>' in doc0 and
      "<span>worker_a</span>" in doc0 and "GUEST CHANGES: not known" in L.text(d))
del d["guests"]
check("guest page: a picture with no guest figures at all is the same", "not known</span></h2>" in L.page(d, 5) and "GUEST CHANGES: not known" in L.text(d))
gone_only = picture("39")
gone_only["guests"] = L.guest_summary(NOW, [ch(403, "bob", "CLOSED", closed_seen=NOW - 100)], [], {}, {}, (36000.0, 50), S0, R0, None)
doc0 = L.page(gone_only, 5)
card0 = cut(doc0, 'id="p-guests"', 'id="p-prs"')
check("guest page: none open but some on record: the figures, no table, no warning", "No guest change is open now." in card0 and "<table" not in card0 and ">Closed without merging<" in card0 and
      "badge warn" not in card0 and "could not be read" not in card0)

# ---------------------------------------------------------------------------------------------------------------------
# 10. the standard checks: the guest arm's own record (a temp folder stands in for it), and the two marks
check("standard checks: the tests read a temp folder, never the real one", L.ARM_WORKER == os.path.join(TMP, "arm_worker") and os.listdir(L.ARM_WORKER) == [])
check("standard checks: a key is shortened to its script's file name, keeping its arguments and a plain name's folder",
      [L.short_key(x) for x in ("scripts/check-as-built-refs.sh", "Documentation/verification/check-anchors.py", "bench/clearance-leak/run.sh selftest", "scripts/train2.py --selftest",
                                "L9:check-migration-order.sh", "run.sh", "", None, "a/b/test.py x y")] ==
      ["check-as-built-refs.sh", "check-anchors.py", "clearance-leak/run.sh selftest", "train2.py --selftest", "check-migration-order.sh", "run.sh", "", "", "b/test.py x y"] and
      len(L.short_key("scripts/" + "x" * 300 + ".sh")) == 60)
TAIL = "TAIL-TEXT <script>alert('tail')</script> " + "y" * 500
item = lambda key, rc=0, **kw: dict({"key": key, "rc": rc, "secs": 1.5, "cargo_blocked": 0, "tail": TAIL}, **kw)
SIX = [item("scripts/check-local-gate-parity.py"), item("scripts/check-lint-gate-parity.py"), item("scripts/check-gate-nonvacuity-floors.sh"), item("scripts/check-rcc-m8-retired-symbols.sh"),
       item("scripts/check-as-built-refs.sh"), item("Documentation/verification/check-anchors.py")]
ONE_BAD = SIX[:4] + [item("bench/clearance-leak/run.sh selftest", 1, log_file="x.log", log_excerpt="boom")] + SIX[4:]
LEFT = SIX + [item("scripts/check-tests-lane.sh", "NOT-RUN", secs=0), item("scripts/check-share-cap-guard.sh", "NOT-RUN", rc_raw=2), item("scripts/x.sh", "N/A"), item("scripts/slow.sh", "TIMEOUT"),
              item("scripts/governance-safety-battery.sh", 1), item("scripts/check-api-only-build.sh", 2), item("scripts/fourth.sh", 3), item("scripts/fifth.sh", -9)]
check("standard checks: six that passed", L.arm_result(SIX, 77) == {"run": 6, "passed": 6, "failed": [], "main_red": [], "blocked": [], "skipped": 0, "when": 77})
check("standard checks: one failed is named by its short key", L.arm_result(ONE_BAD, 5) == {"run": 7, "passed": 6, "failed": ["clearance-leak/run.sh selftest"], "main_red": [], "blocked": [], "skipped": 0, "when": 5})
check("standard checks: a check the arm left alone is neither passed nor failed; a timeout is a failure",
      L.arm_result(LEFT) == {"run": 11, "passed": 6, "failed": ["slow.sh", "governance-safety-battery.sh", "check-api-only-build.sh", "fourth.sh", "fifth.sh"], "main_red": [], "blocked": [], "skipped": 3, "when": None})
check("standard checks: zero checks, things that are not checks, and a file that is not a list",
      L.arm_result([]) == {"run": 0, "passed": 0, "failed": [], "main_red": [], "blocked": [], "skipped": 0, "when": None} and L.arm_result(["x", 3, None, item("scripts/a.sh"), {"rc": True}, {"key": "k"}])["run"] == 1 and
      L.arm_result(["x", 3, None, item("scripts/a.sh"), {"rc": True}, {"key": "k"}])["skipped"] == 2 and L.arm_result({"key": "x", "rc": 0}) is None and L.arm_result(None) is None and
      L.arm_result([{"rc": 1}])["failed"] == ["a check with no name"])
check("standard checks: nothing of a check's output is kept", "tail" not in json.dumps(L.arm_result(ONE_BAD)) and "TAIL-TEXT" not in json.dumps(L.arm_result(LEFT)))

C0 = NOW - 4 * HR                                     # when the made-up change's present commit appeared
res = lambda items, when, head="": dict(L.arm_result(items, when), ok=True, head=head)
check("standard checks: no result file is 'none'; one that cannot be read is 'unknown'", L.arm_at_head(None, C0, "abc")["state"] == "none" and L.arm_at_head({"ok": False, "when": 5}, C0)["state"] == "unknown")
check("standard checks: a result later than the present commit counts for it", L.arm_at_head(res(SIX, C0 + 1), C0, "cd4e888448")["state"] == "here" and L.arm_at_head(res(SIX, C0 + 1), C0)["run"] == 6)
check("standard checks: a result older than the present commit is an earlier commit's", L.arm_at_head(res(SIX, C0 - 1), C0)["state"] == "earlier" and L.arm_at_head(res(SIX, C0), C0)["state"] == "earlier")
check("standard checks: the arm's own log naming another commit wins over the file's time, and naming this one settles it",
      L.arm_at_head(res(SIX, C0 + 500, "deadbeef"), C0, "9b1437b852bd0114")["state"] == "earlier" and L.arm_at_head(res(SIX, C0 - 500, "06358337"), C0, "ABCDEF0123456789")["state"] == "here" and
      L.arm_at_head(res(SIX, C0 + 500, "06358337"), None, "cd4e888448")["state"] == "here")
check("standard checks: when nothing says when the present commit appeared, the result is not claimed for it", L.arm_at_head(res(SIX, C0), None, "abc")["state"] == "undated" and
      L.arm_at_head(res(SIX, C0), 0)["state"] == "undated")
cw = lambda items, when=C0 + 1, since=C0: L.checks_words(L.arm_at_head(res(items, when) if items is not None else None, since))
check("standard checks: the line of words", [cw(None), cw(SIX), cw(ONE_BAD), cw(SIX, C0 - 9), cw([]), cw(SIX, C0, None), L.checks_words(L.arm_at_head({"ok": False}, C0))] == [
    "standard checks: none on record", "standard checks: 6 run, all passed", "standard checks: 7 run, 6 passed, 1 failed (clearance-leak/run.sh selftest)",
    "standard checks ran on an earlier commit", "standard checks: none run", "standard checks ran; for which commit is not known", "standard checks: not known (their record could not be read)"])
check("standard checks: many failures name three and count the rest; checks left alone are counted",
      cw(LEFT) == "standard checks: 11 run, 6 passed, 5 failed (slow.sh, governance-safety-battery.sh, check-api-only-build.sh and 2 more); 3 not run" and
      cw(SIX + [item("scripts/a.sh", "NOT-RUN")]) == "standard checks: 6 run, all passed; 1 not run" and cw([item("scripts/a.sh", "NOT-RUN")]) == "standard checks: none run; 1 not run")


def arm_file(pr, host, items, when, raw=None, name=None):
    path = os.path.join(L.ARM_WORKER, name or "l6-%d-res-%s-par.json" % (pr, host))
    with open(path, "w") as fh:
        fh.write(raw if raw is not None else json.dumps(items))
    os.utime(path, (when, when))
    return path


def arm_log(pr, text, when):
    path = os.path.join(L.ARM_WORKER, "run-%d-par.log" % pr)
    with open(path, "w") as fh:
        fh.write(text)
    os.utime(path, (when, when))


check("arm files: a change with no result file has none on record", L.read_arm(701) is None)
arm_file(701, "worker_a", ONE_BAD, C0 + 100)
arm_file(701, "worker_b", SIX, C0 + 900)
arm_file(701, "worker_a", LEFT, C0 + 5000, name="l6-701-res-worker_a-par.json.old-1")           # a set-aside copy is not a result file
arm_file(7010, "worker_a", LEFT, C0 + 6000)                                                       # another change whose number begins the same
a701 = L.read_arm(701)
check("arm files: with a file for each of two hosts the newest wins; set-aside copies and other changes' files are not read",
      a701 == {"run": 6, "passed": 6, "failed": [], "main_red": [], "blocked": [], "skipped": 0, "when": C0 + 900, "ok": True, "head": ""} and L.read_arm(7010)["run"] == 11)
arm_file(701, "worker_a", ONE_BAD, C0 + 1000)
check("arm files: the other host's file, once it is the newer, is the one used", L.read_arm(701)["failed"] == ["clearance-leak/run.sh selftest"] and L.read_arm(701)["when"] == C0 + 1000)
arm_file(702, "worker_a", None, C0 + 100, raw="[{ not json")
arm_file(703, "worker_a", None, C0 + 100, raw=json.dumps({"key": "x", "rc": 0}))
arm_file(704, "worker_a", None, C0 + 100, raw=json.dumps(SIX + [item("pad", 0, tail="z" * (L.ARM_MAX + 10))]))
arm_file(705, "worker_a", [], C0 + 100)
check("arm files: a file that is not JSON, one that is not a list and one over the size limit are 'not known', not an error",
      L.read_arm(702) == {"ok": False, "when": C0 + 100} and L.read_arm(703)["ok"] is False and L.read_arm(704)["ok"] is False and
      L.checks_words(L.arm_at_head(L.read_arm(702), C0)) == "standard checks: not known (their record could not be read)")
check("arm files: a result with zero checks is read as zero checks", L.read_arm(705)["ok"] and L.read_arm(705)["run"] == 0)
arm_file(706, "worker_a", SIX, C0 + 100)
arm_log(706, "706 ARM 706 head=06358337 base=af0e9a79 host=worker-1 23:10:32Z\n706 SELECTED 6 of 6\n706 SUMMARY ran=6 rc0=6 nonzero=0 wall=56s\n", C0 + 100)
arm_file(707, "worker_a", SIX, C0 + 100)
arm_log(707, "707 ARM-REFUSED guest head 93015052: a guest arm runs only through arm-guest.sh (guest host lock)\n", C0 + 100)
arm_file(708, "worker_a", SIX, C0 + 100)
arm_log(708, "708 ARM 708 head=deadbeef base=af0e9a79 host=h 23:10:32Z\n", C0 + 4000)            # the log of a LATER attempt: it says nothing of this result
check("arm files: the commit comes from the arm's log only when the log starts with an ARM line and was written with the result",
      L.read_arm(706)["head"] == "06358337" and L.read_arm(707)["head"] == "" and L.read_arm(708)["head"] == "" and L.read_arm(701)["head"] == "")
check("arm files: a folder that is not there is 'not known'", L.read_arm(701, os.path.join(TMP, "no-such-folder")) == {"ok": False, "when": None})
check("arm files: nothing of a check's output is read into the answer", "TAIL-TEXT" not in json.dumps([L.read_arm(n) for n in (701, 706, 7010)]))

# the two marks, from made-up changes, runs and arm results
HEAD = "a80b5a76c32aa44499a56c8c2931bc7305fd7b25"
armed = others + [
    ch(801, "ann", head=HEAD, head_since=C0),                                       # checks passed on this commit, no test of its own: own tests not yet run
    ch(802, "ann", head=HEAD, head_since=C0),                                       # checks with one failure, no test of its own
    ch(803, "ann", head=HEAD, head_since=C0),                                       # checks only on an earlier commit: not yet tested
    ch(804, "ann", head=HEAD, head_since=C0),                                       # no checks, no run: not yet tested
    ch(805, "ann", head=HEAD, head_since=C0),                                       # checks, and a run of its own after the commit: no mark
    ch(806, "ann", created=NOW - 9 * HR, head=HEAD, head_since=C0),                 # checks on this commit; its only own run was on an earlier commit
    ch(807, "ann", created=NOW - 9 * HR, head=HEAD, head_since=C0),                 # no checks; its only own run was on an earlier commit: not yet tested
    ch(808, "ann", head=HEAD, head_since=C0),                                       # a run of its own carrying this commit, started before the store saw the commit
    ch(809, "ann", head=HEAD, head_since=C0),                                       # the record of its checks cannot be read: no mark either way
    ch(810, "ann", head=HEAD, head_since=C0),                                       # a result with zero checks proves nothing: not yet tested
    ch(811, "ann", head=HEAD, head_since=C0, draft=True),                           # checks, a draft: no mark
    ch(812, "ann", head=HEAD, head_since=C0, labels=["train-hold"]),                # checks, held: no mark
    ch(813, "ann", created=NOW - HR, head=HEAD, head_since=NOW - HR),               # checks, under two hours old: no mark
    ch(814, "ann", head=HEAD, head_since=C0),                                       # every check failed
    ch(815, "ann", head=HEAD, head_since=C0),                                       # checks on this commit, launches waiting, none started
    ch(816, "ann", head=HEAD, head_since=C0),                                       # the arm's log names another commit, though the file is newer
    ch(901, "demo-maintainer", head=HEAD, head_since=C0)]                                # the fleet's: its arm result is nobody's business here
arms = {801: res(SIX, C0 + 60), 802: res(ONE_BAD, C0 + 60), 803: res(SIX, C0 - 60), 805: res(SIX, C0 + 60), 806: res(SIX, C0 + 60), 808: res(SIX, C0 + 60), 809: {"ok": False, "when": C0 + 60},
        810: res([], C0 + 60), 811: res(SIX, C0 + 60), 812: res(SIX, C0 + 60), 813: res(SIX, NOW - 600), 814: res([item("scripts/a.sh", 1), item("scripts/b.sh", 2)], C0 + 60),
        815: res(LEFT, C0 + 60), 816: res(SIX, C0 + 60, "deadbeef"), 901: res(ONE_BAD, C0 + 60)}
armed_runs = [(805, "ended", C0 + 600, C0 + 900, GREEN, 0, None, "06358337"), (806, "ended", C0 - 3 * HR, C0 - 3 * HR + 300, GREEN, 0, None, "11111111"),
              (807, "ended", C0 - 3 * HR, C0 - 3 * HR + 300, RED, 0, None, "11111111"), (808, "ended", C0 - 90, C0 + 200, GREEN, 0, None, "ABCDEF01"),
              (901, "ended", C0 + 600, C0 + 900, RED, 0, None, "06358337")]
ga = L.guest_summary(NOW, armed, armed_runs, {}, {815: 2}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {801: (1, NOW - HR), 806: (2, NOW - HR), 805: (9, NOW - HR), 815: (1, NOW - HR)}}, cap=99, arms=arms)
ra = {r["pr"]: r for r in ga["rows"]}
wa = {n: L.guest_row_words(r, ga) for n, r in ra.items()}
check("marks: 'not yet tested' is neither standard checks nor a test run on the present commit", sorted(n for n in ra if ra[n]["untested"]) == [803, 804, 807, 810, 816] and ga["untested"] == 5)
check("marks: 'own tests not yet run' is standard checks on the present commit and no test run of its own on it", sorted(n for n in ra if ra[n]["own_pending"]) == [801, 802, 806, 814, 815] and
      ga["own_pending"] == 5 and not any(r["untested"] and r["own_pending"] for r in ga["rows"]))
check("marks: a run of its own on the present commit clears both, by its start time or by the commit it carries", ra[805]["own"] and ra[808]["own"] and not ra[806]["own"] and not ra[807]["own"] and
      not any(ra[n]["untested"] or ra[n]["own_pending"] for n in (805, 808)))
check("marks: a draft, a held change and one under two hours old get neither mark; checks that cannot be read get neither",
      not any(ra[n]["untested"] or ra[n]["own_pending"] for n in (811, 812, 813, 809)) and ra[811]["checked"] and ra[809]["checks"]["state"] == "unknown")
check("marks: the words when the standard checks passed, passed except some, or all failed",
      wa[801]["first"] == "standard checks passed; its own tests not yet run, 5 h 00 min after it was opened" and
      wa[802]["first"] == "standard checks passed except 1, being read; its own tests not yet run, 5 h 00 min after it was opened" and
      wa[814]["first"] == "standard checks failed (all 2), being read; its own tests not yet run, 5 h 00 min after it was opened" and
      wa[815]["first"] == "standard checks passed except 5, being read; its own tests not yet run, 5 h 00 min after it was opened")
check("marks: the words when nothing or only an earlier commit was checked, and when the record cannot be read",
      wa[804]["first"] == "no test run yet, 5 h 00 min after it was opened" and wa[803]["first"] == "standard checks ran on an earlier commit; no test run yet, 5 h 00 min after it was opened" and
      wa[816]["first"] == wa[803]["first"] and wa[810]["first"] == wa[804]["first"] and wa[809]["first"] == "standard checks not known; no test run yet, 5 h 00 min after it was opened")
check("marks: a change whose own runs were all on an earlier commit says so", wa[806]["first"] == "standard checks passed; its own tests not yet run on its present commit" and
      wa[807]["first"] == "no test run yet on its present commit" and wa[806]["runs"] == "1 finished, 0 red, 0 running, 0 waiting" and wa[805]["first"] == "started 1 h 10 min after it was opened")
check("marks: each row's line for the standard checks", [wa[n]["checks"] for n in (801, 802, 803, 804, 809, 810)] == [
    "standard checks: 6 run, all passed", "standard checks: 7 run, 6 passed, 1 failed (clearance-leak/run.sh selftest)", "standard checks ran on an earlier commit", "standard checks: none on record",
    "standard checks: not known (their record could not be read)", "standard checks: none run"])
check("marks: the launcher's looks are told for a change with no own run on its present commit and nothing waiting", ra[801]["looks"] == (1, NOW - HR) and ra[806]["looks"] == (2, NOW - HR) and
      ra[805]["looks"] is None and ra[815]["looks"] is None)
check("marks: the card's totals for the standard checks count open guest changes checked on their present commit, never the fleet's",
      ga["checks"] == {"changes": 10, "run": 7 * 6 + 7 + 2 + 11, "failed": 1 + 2 + 5, "main_red": 0, "blocked": 0, "skipped": 3, "earlier": 2, "unknown": 1})
wga = L.guests_words(ga)
check("marks: the headline counts the two cases apart, in their own words",
      wga["lead"] == "16 guest changes are open, all by ann. 5 of them have been open for more than 2 hours and are not yet tested: no standard checks and no test run on their present commit. "
                     "5 of them have had their standard checks, with their own tests not yet run." and wga["marks"] == ["5 not yet tested", "5 with their own tests not yet run"] and
      wga["checked"] == "10 of 16" and wga["checks"] == "open changes have had them at their present commit; 62 checks run in all, 8 failed, 0 need a build host; 3 not run; 2 only on an earlier commit; 1 not known")
gone_ = L.guest_summary(NOW, [ch(801, "ann", head=HEAD, head_since=C0)], [], arms=arms)
check("marks: one change with its own tests not yet run: singular, and no 'not yet tested'", L.guests_words(gone_)["lead"] == "1 guest change is open, by ann. It has had its standard checks, with its own tests not yet run." and
      L.guests_words(gone_)["marks"] == ["1 with its own tests not yet run"] and gone_["untested"] == 0 and L.guests_words(gone_)["checked"] == "1 of 1")
check("marks: with no arm results handed over, every change has none on record (the figures of before)", L.guest_summary(NOW, armed, armed_runs)["checks"]["changes"] == 0 and
      L.guest_summary(NOW, armed, armed_runs)["own_pending"] == 0)

# the page with standard checks on it
EVIL_KEY = "scripts/<img src=x onerror=alert('key')>.sh <b>arg</b>"
d = picture("39")
pa = dict(arms)
pa[802] = res(SIX + [item(EVIL_KEY, 1)], C0 + 60)
gq = L.guest_summary(NOW, armed, armed_runs, {}, {815: 2}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {}}, arms=pa)
d["guests"] = gq
doc = L.page(d, 5)
sh = Shape()
sh.feed(doc)
sh.close()
card = cut(doc, 'id="p-guests"', 'id="p-prs"')
rowp = lambda n: cut(card, "<b>#%d</b>" % n, "</tr>")
check("checks page: every tag closes, one script", sh.stack == [] and sh.bad == [] and sh.scripts == 1)
check("checks page: the badge and the headline say the two cases apart; the mark sign is on 'not yet tested' only",
      '<span class="badge warn">16 open &middot; &#9650; 5 not yet tested &middot; 5 with their own tests not yet run</span>' in card and
      "5 of them have had their standard checks, with their own tests not yet run." in card and "not yet tested: no standard checks and no test run on their present commit." in card)
check("checks page: the headline figure for the standard checks stands beside the own test runs", 0 < card.find(">Standard checks run<") < card.find(">Own test runs finished<") and
      '<div class="v">10 of 16</div><div class="u">open changes have had them at their present commit; 62 checks run in all, 8 failed' in card)
check("checks page: the cell's first line is the standard checks, its second the change's own tests",
      '<td class="rn"><div>standard checks: 6 run, all passed</div><div>its own tests: 0 finished, 0 red, 0 running, 0 waiting</div></td>' in rowp(801) and
      "<div>standard checks: none on record</div><div>its own tests: " in rowp(804) and "<div>standard checks ran on an earlier commit</div>" in rowp(803) and
      "<div>its own tests: 1 finished, 0 red, 0 running, 0 waiting</div>" in rowp(805))
check("checks page: the two chips, each a word, each on its own rows only",
      '<span class="chip kc-note">own tests not yet run</span> standard checks passed; its own tests not yet run, 5 h 00 min after it was opened' in rowp(801) and
      '<span class="chip kc-warn">&#9650; not yet tested</span> no test run yet, 5 h 00 min after it was opened' in rowp(804) and "kc-warn" not in rowp(801) and "kc-note" not in rowp(804) and
      "chip kc-" not in rowp(805).split('<td class="rn">')[1] and card.count('<span class="chip kc-note">own tests not yet run</span>') == sum(1 for r_ in gq["rows"] if r_["own_pending"]) and
      card.count('<span class="chip kc-warn">&#9650; not yet tested</span>') == sum(1 for r_ in gq["rows"] if r_["untested"]))
check("checks page: a hostile check name comes out as text, in the cell and in the note", "<img" not in doc and "alert('key')" not in doc and "<b>arg</b>" not in doc and
      rowp(802).count("&lt;img src=x onerror=alert(&#x27;key&#x27;)&gt;.sh &lt;b&gt;arg&lt;/b&gt;") == 2 and "standard checks passed except 1, being read; its own tests not yet run" in rowp(802))
check("checks page: nothing of a check's output is on the page", "TAIL-TEXT" not in doc and "alert('tail')" not in doc and "yyyyyyyy" not in doc)
check("checks page: the legend and the card's foot say what the standard checks are and what the two marks mean",
      "<dt>Standard checks:</dt>" in doc and doc.count("a set of quick checks the train runs for an outside author's change before any of the change's own tests") == 2 and
      'own tests not yet run</span>:</dt>' in doc and "neither the standard checks nor a test run of its own on its present commit" in doc and "the standard checks ran, and no test run of its own has started" in doc)
txt = L.text(d)
check("checks text view: the standard checks have a line of their own and each row says both",
      "  standard checks: 10 of 16 open changes have had them at their present commit; " in txt and "; standard checks: 6 run, all passed; its own tests: 0 finished, 0 red, 0 running, 0 waiting; "
      "OWN TESTS NOT YET RUN: standard checks passed; its own tests not yet run, 5 h 00 min after it was opened" in txt and "NOT YET TESTED: no test run yet, 5 h 00 min after it was opened" in txt)

# ---------------------------------------------------------------------------------------------------------------------
# 11. standard checks that need a build host: cargo is blocked where the guest arm runs, and that is not a failure
MARK = "L6-CARGO-BLOCKED"
TAIL2 = "api-only build gate\n" + MARK + ": check --manifest-path /x <script>alert('cargo')</script> <b>tailbold</b> CARGO-TAIL-TEXT"
cb = lambda key, rc, n=None, tail="plain output", **kw: dict({"key": "scripts/" + key, "rc": rc, "secs": 0.1, "tail": tail}, **({} if n is None else {"cargo_blocked": n}), **kw)
grp = lambda x: {k: v for k, v in L.arm_result([x]).items() if k in ("run", "passed", "failed", "blocked", "skipped")}
RAN_OK, FAILED, BLOCKED, NOT_RUN = ({"run": 1, "passed": 1, "failed": [], "blocked": [], "skipped": 0}, {"run": 1, "passed": 0, "failed": ["k.sh"], "blocked": [], "skipped": 0},
                                    {"run": 1, "passed": 0, "failed": [], "blocked": ["k.sh"], "skipped": 0}, {"run": 0, "passed": 0, "failed": [], "blocked": [], "skipped": 1})
check("build host: the marker is the literal one the arm writes", L.CARGO_MARK == MARK)
check("build host: a non-zero rc with no blocked cargo and no marker is a real failure", grp(cb("k.sh", 1, 0)) == FAILED and grp(cb("k.sh", 2, 0, "FAILED: an assertion")) == FAILED)
check("build host: a non-zero rc with cargo blocked once or more needs a build host, marker or not", grp(cb("k.sh", 1, 1)) == BLOCKED and grp(cb("k.sh", 1, 2)) == BLOCKED and grp(cb("k.sh", 101, 18, TAIL2)) == BLOCKED)
check("build host: a non-zero rc with the marker in its output needs a build host, whatever the count says", grp(cb("k.sh", 1, 0, TAIL2)) == BLOCKED and grp(cb("k.sh", 1, None, TAIL2)) == BLOCKED)
check("build host: with no cargo_blocked field and no marker it is a failure", grp(cb("k.sh", 1)) == FAILED and "cargo_blocked" not in cb("k.sh", 1))
check("build host: a check that ended 0 passed, even if cargo was blocked on the way", grp(cb("k.sh", 0, 3, TAIL2)) == RAN_OK)
check("build host: NOT-RUN stays not run, and any other word for rc too, whatever the count and the marker say",
      grp(cb("k.sh", "NOT-RUN", 1, TAIL2, rc_raw=2)) == NOT_RUN and grp(cb("k.sh", "N/A", 2)) == NOT_RUN and grp(cb("k.sh", "1", 2, TAIL2)) == NOT_RUN and grp(cb("k.sh", None, 2, TAIL2)) == NOT_RUN and
      grp(cb("k.sh", True, 2, TAIL2)) == NOT_RUN)
check("build host: TIMEOUT stays a failure, with cargo blocked or not", grp(cb("k.sh", "TIMEOUT", 2, TAIL2)) == FAILED and grp(cb("k.sh", "timeout", 0)) == FAILED)
check("build host: a count that is not a number of 1 or more does not make it so",
      [grp(cb("k.sh", 1, n)) == FAILED for n in (0, 0.0, -1, 0.5, "x", "", True, False, [], {"n": 2})] == [True] * 10 and grp(cb("k.sh", 1, "2")) == BLOCKED and grp(cb("k.sh", 1, 1.0)) == BLOCKED)
check("build host: only the literal marker counts, and an output that is not text is no error",
      grp(cb("k.sh", 1, 0, "l6-cargo-blocked: lower case")) == FAILED and grp(cb("k.sh", 1, 0, "CARGO BLOCKED")) == FAILED and grp(cb("k.sh", 1, 0, None)) == FAILED and
      grp(cb("k.sh", 1, 0, ["a", MARK])) == BLOCKED and grp(cb("k.sh", 1, 0, 7)) == FAILED and grp({"rc": 1, "cargo_blocked": 1}) == dict(BLOCKED, blocked=["a check with no name"]))
B99 = SIX + [cb("governance-safety-battery.sh", 1, 2, TAIL2), cb("check-api-only-build.sh", 1, 1, TAIL2), cb("check-tests-lane.sh", "NOT-RUN", 0), cb("check-share-cap-guard.sh", "NOT-RUN", 1, TAIL2, rc_raw=2)]
check("build host: a made-up result like #86099's: the two cargo checks are apart from passed, failed and not run",
      L.arm_result(B99) == {"run": 8, "passed": 6, "failed": [], "main_red": [], "blocked": ["governance-safety-battery.sh", "check-api-only-build.sh"], "skipped": 2, "when": None})
check("build host: nothing of a check's output is kept, only whether the marker was there", "tailbold" not in json.dumps(L.arm_result(B99)) and "CARGO" not in json.dumps(L.arm_result(B99)) and
      "alert" not in json.dumps(L.arm_result(B99)))
BOTH = ONE_BAD + [cb("a.sh", 1, 1), cb("b.sh", 2, 0, TAIL2)]
check("build host: the line of words, with and without real failures",
      [cw(B99), cw(SIX + [cb("check-api-only-build.sh", 1, 1)]), cw(BOTH), cw([cb("a.sh", 1, 1), cb("b.sh", 1, 3)]), cw(SIX + [cb("%s.sh" % c_, 1, 1) for c_ in "abcd"])] == [
          "standard checks: 8 run, 6 passed, 2 need a build host (governance-safety-battery.sh, check-api-only-build.sh); 2 not run",
          "standard checks: 7 run, 6 passed, 1 needs a build host (check-api-only-build.sh)",
          "standard checks: 9 run, 6 passed, 1 failed (clearance-leak/run.sh selftest), 2 need a build host (a.sh, b.sh)",
          "standard checks: none could run here, 2 need a build host (a.sh, b.sh)",
          "standard checks: 10 run, 6 passed, 4 need a build host (a.sh, b.sh, c.sh and 1 more)"])
check("build host: 'failed' is a word for real failures only", "failed" not in cw(B99) and "failed" not in cw([cb("a.sh", 1, 1)]) and "1 failed (" in cw(BOTH))
hosts = others + [ch(851, "ann", head=HEAD, head_since=C0),                         # checks passed, two need a build host, no real failure
                  ch(852, "ann", head=HEAD, head_since=C0),                         # one real failure and two that need a build host
                  ch(853, "ann", head=HEAD, head_since=C0),                         # one needs a build host
                  ch(854, "ann", head=HEAD, head_since=C0),                         # every check tried needs a build host: nothing was checked here
                  ch(855, "ann", head=HEAD, head_since=C0)]                         # checks passed and a run of its own: no mark
harms = {851: res(B99, C0 + 60), 852: res(BOTH, C0 + 60), 853: res(SIX + [cb("check-api-only-build.sh", 1, 1, TAIL2)], C0 + 60), 854: res([cb("a.sh", 1, 1, TAIL2), cb("b.sh", 1, 3)], C0 + 60),
         855: res(B99, C0 + 60)}
gh = L.guest_summary(NOW, hosts, [(855, "ended", C0 + 600, C0 + 900, GREEN, 0, None, "06358337")], {}, {}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {}}, arms=harms)
rh = {r["pr"]: r for r in gh["rows"]}
wh = {n: L.guest_row_words(r, gh) for n, r in rh.items()}
check("build host: the mark's sentence says 'passed' when nothing really failed, and 'passed except N, being read' only for real failures",
      wh[851]["first"] == "standard checks passed (2 need a build host); its own tests not yet run, 5 h 00 min after it was opened" and
      wh[853]["first"] == "standard checks passed (1 needs a build host); its own tests not yet run, 5 h 00 min after it was opened" and
      wh[852]["first"] == "standard checks passed except 1, being read (2 need a build host); its own tests not yet run, 5 h 00 min after it was opened" and
      "being read" not in wh[851]["first"] and "except" not in wh[853]["first"])
check("build host: a change whose checks all need a build host has not been checked here: it is 'not yet tested', and its line says why",
      not rh[854]["checked"] and rh[854]["untested"] and not rh[854]["own_pending"] and wh[854]["first"] == "no test run yet, 5 h 00 min after it was opened" and
      wh[854]["checks"] == "standard checks: none could run here, 2 need a build host (a.sh, b.sh)" and rh[851]["own_pending"] and rh[852]["own_pending"] and not rh[855]["own_pending"])
check("build host: the card's totals count the three groups apart", gh["checks"] == {"changes": 4, "run": 8 + 9 + 7 + 8, "failed": 1, "main_red": 0, "blocked": 2 + 2 + 1 + 2, "skipped": 4, "earlier": 0, "unknown": 0} and
      L.guests_words(gh)["checks"] == "open changes have had them at their present commit; 32 checks run in all, 1 failed, 7 need a build host; 4 not run" and L.guests_words(gh)["checked"] == "4 of 5")
one_host = L.guest_summary(NOW, [ch(853, "ann", head=HEAD, head_since=C0)], [], arms=harms)
check("build host: one check that needs a build host, in the headline figure", L.guests_words(one_host)["checks"] == "open change has had them at its present commit; 7 checks run in all, 0 failed, 1 needs a build host")
EVIL_CB = "scripts/<img src=x onerror=alert('cbkey')>.sh"
d = picture("39")
ph = dict(harms)
ph[853] = res(SIX + [dict(cb("x.sh", 1, 1, TAIL2), key=EVIL_CB)], C0 + 60)
d["guests"] = L.guest_summary(NOW, hosts, [], {}, {}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {}}, arms=ph)
doc = L.page(d, 5)
sh = Shape()
sh.feed(doc)
sh.close()
card = cut(doc, 'id="p-guests"', 'id="p-prs"')
check("build host page: the cell says 'need a build host' and not 'failed'; the real failure still says failed", sh.stack == [] and sh.bad == [] and sh.scripts == 1 and
      "<div>standard checks: 8 run, 6 passed, 2 need a build host (governance-safety-battery.sh, check-api-only-build.sh); 2 not run</div>" in rowp(851) and len(rowp(851).split('<td class="rn">')) == 2 and "failed" not in rowp(851).split('<td class="rn">')[-1] and "failed" not in cut(rowp(851), '<p class="run">', "</p>") and
      "1 failed (clearance-leak/run.sh selftest), 2 need a build host (a.sh, b.sh)</div>" in rowp(852) and
      '<span class="chip kc-note">own tests not yet run</span> standard checks passed (2 need a build host); its own tests not yet run' in rowp(851))
check("build host page: the headline figure counts the three groups apart", "checks run in all, 1 failed, 7 need a build host; 4 not run" in card)
check("build host page: no text of a check's output reaches the page, and a hostile name of such a check is escaped",
      "CARGO-TAIL-TEXT" not in doc and "tailbold" not in doc and "alert('cargo')" not in doc and MARK not in doc and "api-only build gate" not in doc and "<img" not in doc and
      "alert('cbkey')" not in doc and rowp(853).count("1 needs a build host (&lt;img src=x onerror=alert(&#x27;cbkey&#x27;)&gt;.sh)") == 2)
check("build host page: the legend says what 'needs a build host' means", "A standard check that needs cargo cannot run where the guest arm runs" in doc and
      "settled by one of the change's own rows on a build host" in doc)
arm_file(720, "worker_a", B99, C0 + 100)
check("build host: read from a result file like any other", L.read_arm(720)["blocked"] == ["governance-safety-battery.sh", "check-api-only-build.sh"] and L.read_arm(720)["failed"] == [] and
      "CARGO" not in json.dumps(L.read_arm(720)))

# ---------------------------------------------------------------------------------------------------------------------
# 12. standard checks that fail on main too: a short list kept by hand, read from a file (here a temp one)
CLK = "bench/clearance-leak/run.sh selftest"
WHO = "lane 3, 9 Dec 2026: main da143157 and the change both give 2 failed, 681 passed"
check("main list: the tests read a temp file, and none is there yet", L.RED_ON_MAIN == os.path.join(TMP, "arm-red-on-main.tsv") and not os.path.exists(L.RED_ON_MAIN) and L.read_known() == {})
check("main list: a complete line is an entry: key, note, who judged it", L.known_red("%s\tbeing fixed on main\t%s\n" % (CLK, WHO)) == {CLK: "being fixed on main"})
check("main list: comments and blank lines are skipped; Windows line ends and spaces round a field do no harm; fields after the third are ignored",
      L.known_red("# key<TAB>note<TAB>who\n\n   \n  # another comment\n#scripts/commented.sh\tnote\twho\n  # scripts/c2.sh\tn\tw\n %s \t fails on main too \t %s \t extra\r\nscripts/b.sh\tnote b\twho b\r\n" % (CLK, WHO)) ==
      {CLK: "fails on main too", "scripts/b.sh": "note b"})
check("main list: a line without all three fields is ignored, and so is one with no key or nobody named",
      L.known_red("scripts/a.sh\tnote only\nscripts/b.sh\n\tnote\twho\nscripts/c.sh\tnote\t\nscripts/d.sh\tnote\t   \nscripts/e.sh note who (spaces, not tabs)\nscripts/ok.sh\tn\tw\n") == {"scripts/ok.sh": "n"})
check("main list: an entry with an empty note is kept (the page then says 'being fixed on main')", L.known_red("scripts/a.sh\t\twho\n") == {"scripts/a.sh": ""} and L.MAIN_NOTE == "being fixed on main")
check("main list: nothing at all is no entries", L.known_red("") == {} and L.known_red(None) == {} and L.known_red("# only a comment\n") == {})
EVIL_NOTE = "see <script>alert('note')</script> <b>bold</b>"
LONG_NOTE = "it fails on main in just the same way and the fix is on its way " * 4
check("main list: a note is kept as written (the page escapes it and cuts it)", L.known_red("k\t%s\tw\n" % EVIL_NOTE) == {"k": EVIL_NOTE} and len(L.known_red("k\t%s\tw\n" % LONG_NOTE)["k"]) > 200)
with open(L.RED_ON_MAIN, "w") as fh:
    fh.write("# checks shown to fail on main itself\n%s\tbeing fixed on main\t%s\n" % (CLK, WHO))
check("main list: read from the file", L.read_known() == {CLK: "being fixed on main"})
with open(L.RED_ON_MAIN, "w") as fh:
    fh.write("scripts/first.sh\tnote one\twho\n" + "# padding\n" * 7000 + "scripts/too-far.sh\tnote\twho\n")
check("main list: at most 64 KB of the file is read", os.path.getsize(L.RED_ON_MAIN) > L.RED_MAX == 65536 and L.read_known() == {"scripts/first.sh": "note one"})
pad = "scripts/first.sh\tnote one\twho\n" + "# padding\n" * 6548
with open(L.RED_ON_MAIN, "w") as fh:
    fh.write(pad + "scripts/cut.sh\tnote\t" + "w" * 400 + "\n")
check("main list: a line cut short by the 64 KB limit is dropped, not taken as an entry", len(pad) < L.RED_MAX < len(pad) + 300 and L.read_known() == {"scripts/first.sh": "note one"})
with open(L.RED_ON_MAIN, "w") as fh:
    fh.write("%s\t\t%s\n" % (CLK, WHO))
check("main list: a changed file is read again; an unchanged one is not parsed again", L.read_known() == {CLK: ""} and L.read_known() is L.read_known())
os.remove(L.RED_ON_MAIN)
check("main list: a file that has gone is no entries, and one that cannot be read is no error", L.read_known() == {} and L.read_known(os.path.join(TMP, "no", "such.tsv")) == {} and L.read_known(TMP) == {})

KN = {CLK: "being fixed on main", "scripts/on-list-passes.sh": "n", "scripts/on-list-cargo.sh": "n", "scripts/on-list-notrun.sh": "n", "scripts/on-list-slow.sh": ""}
ELEVEN = SIX + [item("scripts/p%d.sh" % i_) for i_ in range(4)] + [item(CLK, 1, log_file="x.log")]
check("fails on main too: a result of #86078's shape: its one failure is on the list",
      L.arm_result(ELEVEN, 9, KN) == {"run": 11, "passed": 10, "failed": [], "main_red": [("clearance-leak/run.sh selftest", "being fixed on main")], "blocked": [], "skipped": 0, "when": 9} and
      L.arm_result(ELEVEN, 9)["failed"] == ["clearance-leak/run.sh selftest"] and L.arm_result(ELEVEN, 9)["main_red"] == [] and L.arm_result(ELEVEN, 9, {})["main_red"] == [])
FOUR = SIX + [item("scripts/real.sh", 1), item(CLK, 2), cb("a.sh", 1, 1), cb("b.sh", 1, 0, TAIL2), item("scripts/left.sh", "NOT-RUN"),
              item("scripts/on-list-passes.sh", 0), cb("on-list-cargo.sh", 1, 2), item("scripts/on-list-notrun.sh", "NOT-RUN"), item("scripts/on-list-slow.sh", "TIMEOUT")]
r4g = L.arm_result(FOUR, None, KN)
check("fails on main too: the four groups together, and those not run", (r4g["run"], r4g["passed"], r4g["failed"], r4g["skipped"]) == (13, 7, ["real.sh"], 2) and
      r4g["main_red"] == [("clearance-leak/run.sh selftest", "being fixed on main"), ("on-list-slow.sh", "being fixed on main")] and r4g["blocked"] == ["a.sh", "b.sh", "on-list-cargo.sh"] and
      r4g["run"] == r4g["passed"] + len(r4g["failed"]) + len(r4g["main_red"]) + len(r4g["blocked"]))
check("fails on main too: a check on the list that PASSED stays passed", L.arm_result([item("scripts/on-list-passes.sh", 0)], None, KN)["passed"] == 1 and L.arm_result([item(CLK, 0)], None, KN)["main_red"] == [])
check("fails on main too: a check on the list that is cargo-blocked stays 'needs a build host'; one not run stays not run",
      grp(cb("on-list-cargo.sh", 1, 2)) == dict(BLOCKED, blocked=["on-list-cargo.sh"]) and L.arm_result([cb("on-list-cargo.sh", 1, 2), cb("on-list-cargo.sh", 1, 0, TAIL2)], None, KN)["blocked"] ==
      ["on-list-cargo.sh"] * 2 and L.arm_result([cb("on-list-cargo.sh", 1, 2)], None, KN)["main_red"] == [] and L.arm_result([item("scripts/on-list-notrun.sh", "NOT-RUN")], None, KN)["skipped"] == 1)
check("fails on main too: the key must be the arm's own, exactly: another argument, another folder or another case is a real failure",
      [L.arm_result([item(k_, 1)], None, KN)["failed"] for k_ in ("bench/clearance-leak/run.sh", "bench/clearance-leak/run.sh selftest2", "other/clearance-leak/run.sh selftest",
                                                               "Bench/clearance-leak/run.sh selftest", "clearance-leak/run.sh selftest")] ==
      [["clearance-leak/run.sh"], ["clearance-leak/run.sh selftest2"], ["clearance-leak/run.sh selftest"], ["clearance-leak/run.sh selftest"], ["clearance-leak/run.sh selftest"]] and
      L.arm_result([item("  " + CLK + " ", 1)], None, KN)["failed"] == [])
kw = lambda items, known=KN: L.checks_words(L.arm_at_head(dict(L.arm_result(items, C0 + 1, known), ok=True, head=""), C0))
check("fails on main too: the line of words for #86078's shape", kw(ELEVEN) == "standard checks: 11 run, 10 passed, 1 fails on main too (clearance-leak/run.sh selftest: being fixed on main)" and
      kw(ELEVEN, {}) == "standard checks: 11 run, 10 passed, 1 failed (clearance-leak/run.sh selftest)")
check("fails on main too: the line of words with every group in it, in the order failed, fails on main too, needs a build host, not run",
      kw(FOUR) == "standard checks: 13 run, 7 passed, 1 failed (real.sh), 2 fail on main too (clearance-leak/run.sh selftest: being fixed on main; on-list-slow.sh: being fixed on main), "
                  "3 need a build host (a.sh, b.sh, on-list-cargo.sh); 2 not run")
check("fails on main too: an empty note reads 'being fixed on main'; a long one is cut at 80 characters",
      kw(ELEVEN, {CLK: ""}) == kw(ELEVEN) and kw(ELEVEN, {CLK: LONG_NOTE}) == "standard checks: 11 run, 10 passed, 1 fails on main too (clearance-leak/run.sh selftest: %s)" % LONG_NOTE[:80] and
      len(LONG_NOTE[:80]) == 80 == L.NOTE_MAX)
check("fails on main too: a change whose only standard check fails on main too is not said to have passed any", kw([item(CLK, 1)]) == "standard checks: 1 run, 0 passed, 1 fails on main too (clearance-leak/run.sh selftest: being fixed on main)")
mres = lambda items, known=KN: dict(L.arm_result(items, C0 + 60, known), ok=True, head="")
mains = others + [ch(861, "ann", head=HEAD, head_since=C0),                         # #86078's shape: the only failure fails on main too
                  ch(862, "ann", head=HEAD, head_since=C0),                         # every group at once, a real failure among them
                  ch(863, "ann", head=HEAD, head_since=C0),                         # fails on main too, and two need a build host
                  ch(864, "ann", head=HEAD, head_since=C0)]                         # the same result with nothing on the list: a real failure
marms = {861: mres(ELEVEN), 862: mres(FOUR), 863: mres(ELEVEN + [cb("a.sh", 1, 1), cb("b.sh", 1, 1)]), 864: mres(ELEVEN, {})}
gmn = L.guest_summary(NOW, mains, [], {}, {}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {}}, arms=marms)
rmn = {r["pr"]: r for r in gmn["rows"]}
wmn = {n: L.guest_row_words(r, gmn) for n, r in rmn.items()}
check("fails on main too: the mark's sentence does not charge it to the change: 'passed (1 fails on main too)', not 'passed except 1, being read'",
      wmn[861]["first"] == "standard checks passed (1 fails on main too); its own tests not yet run, 5 h 00 min after it was opened" and "except" not in wmn[861]["first"] and
      wmn[864]["first"] == "standard checks passed except 1, being read; its own tests not yet run, 5 h 00 min after it was opened")
check("fails on main too: with a real failure as well, only the real one is 'being read'; the others are said in brackets",
      wmn[862]["first"] == "standard checks passed except 1, being read (2 fail on main too, 3 need a build host); its own tests not yet run, 5 h 00 min after it was opened" and
      wmn[863]["first"] == "standard checks passed (1 fails on main too, 2 need a build host); its own tests not yet run, 5 h 00 min after it was opened")
check("fails on main too: the card's totals count the group apart, and the headline names it only when there is one",
      gmn["checks"] == {"changes": 4, "run": 11 + 13 + 13 + 11, "failed": 1 + 1, "main_red": 1 + 2 + 1, "blocked": 3 + 2, "skipped": 2, "earlier": 0, "unknown": 0} and
      L.guests_words(gmn)["checks"] == "open changes have had them at their present commit; 48 checks run in all, 2 failed, 4 fail on main too, 5 need a build host; 2 not run" and
      "on main too" not in L.guests_words(gh)["checks"] and L.guests_words(gh)["checks"].endswith("32 checks run in all, 1 failed, 7 need a build host; 4 not run"))
one_main = L.guest_summary(NOW, [ch(861, "ann", head=HEAD, head_since=C0)], [], arms=marms)
check("fails on main too: today's shape in the headline figure: nothing failed, one fails on main too",
      L.guests_words(one_main)["checks"] == "open change has had them at its present commit; 11 checks run in all, 0 failed, 1 fails on main too, 0 need a build host" and
      one_main["own_pending"] == 1 and one_main["rows"][0]["checked"])
arm_file(730, "worker_a", ELEVEN, C0 + 100)
os.utime(L.ARM_WORKER, (C0, C0))                         # an arm folder nothing has touched for a while: results are kept between rounds
first730 = L.read_arm(730)
check("fails on main too: read from a result file with the list handed in, and read again when the list changes",
      first730["failed"] == ["clearance-leak/run.sh selftest"] and L.read_arm(730, known=KN)["failed"] == [] and
      L.read_arm(730, known=KN)["main_red"] == [("clearance-leak/run.sh selftest", "being fixed on main")] and L.read_arm(730, known={CLK: "another note"})["main_red"][0][1] == "another note" and
      L.read_arm(730)["failed"] == ["clearance-leak/run.sh selftest"] and L.read_arm(730, known=KN) is L.read_arm(730, known=KN))
d = picture("39")
pm = dict(marms)
pm[861] = mres(ELEVEN, {CLK: EVIL_NOTE})
pm[863] = mres(ELEVEN, {CLK: LONG_NOTE})
d["guests"] = L.guest_summary(NOW, mains, [], {}, {}, (36000.0, 50), S0, R0, {"hours": 4.5, "looks": {}}, arms=pm)
doc = L.page(d, 5)
sh = Shape()
sh.feed(doc)
sh.close()
card = cut(doc, 'id="p-guests"', 'id="p-prs"')
check("main list page: the cell says 'fails on main too' with the note, and the mark's sentence does not say 'except'", sh.stack == [] and sh.bad == [] and sh.scripts == 1 and
      "2 fail on main too (clearance-leak/run.sh selftest: being fixed on main; on-list-slow.sh: being fixed on main), 3 need a build host" in rowp(862) and
      '<span class="chip kc-note">own tests not yet run</span> standard checks passed (1 fails on main too); its own tests not yet run' in rowp(861) and
      "1 failed (clearance-leak/run.sh selftest)</div>" in rowp(864))
check("main list page: a hostile note comes out as text, in the cell and in the row's note", "<script>alert('note')" not in doc and "alert('note')" not in doc and "<b>bold</b>" not in doc and
      rowp(861).count("1 fails on main too (clearance-leak/run.sh selftest: see &lt;script&gt;alert(&#x27;note&#x27;)&lt;/script&gt; &lt;b&gt;bold&lt;/b&gt;)") == 2)
check("main list page: an over-long note is cut at 80 characters", rowp(863).count("(clearance-leak/run.sh selftest: %s)" % LONG_NOTE[:80]) == 2 and LONG_NOTE[:81] not in doc)
check("main list page: the headline figure and the legend", "46 checks run in all, 2 failed, 4 fail on main too, 3 need a build host; 2 not run" in card and
      'shown as "fails on main too" and is not charged to the change' in doc and "ARM-RED-ON-MAIN.tsv" in doc and "a line comes off when main is fixed" in doc)

# ---------------------------------------------------------------------------------------------------------------------
# 13. what a change touches: GitHub's batched listing, documentation only, the backend, and the honest time on a tile
EVIL_PATH = "docs/<img src=x onerror=alert('path')>.md"


def gql_node(n, title="t", files=("docs/a.md",), nfiles=None, typ="User", login="demo-maintainer", fork=False, **kw):
    return dict({"number": n, "title": title, "body": "In plain English: words. " + "z" * 7000, "isDraft": False, "mergeable": "MERGEABLE", "baseRefName": MAIN, "headRefName": "PR/h%d" % n,
                 "createdAt": "2026-12-08T01:02:03Z", "isCrossRepository": fork, "changedFiles": len(files) if nfiles is None else nfiles, "author": {"login": login, "__typename": typ},
                 "labels": {"nodes": [{"name": "train"}, {"name": "x"}]}, "files": {"nodes": [{"path": f} for f in files]}}, **kw)


def gql_page(nodes, cursor=None):
    return json.dumps({"data": {"repository": {"pullRequests": {"pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor}, "nodes": nodes}}}})


PAGE1 = gql_page([gql_node(1, EVIL, ("docs/a.md", "Documentation/b.html")), gql_node(2, files=("backend/crates/api/src/lib.rs", "docs/a.md"), isDraft=True, mergeable="CONFLICTING"),
                  gql_node(3, typ="Bot", login="dependabot", fork=True), {"title": "no number"}, None], "CUR1")
PAGE2 = gql_page([gql_node(4, files=["docs/%03d.md" % i for i in range(100)], nfiles=150), gql_node(5, files=(), nfiles=0, author=None, labels=None, files_=None), gql_node(6, files=(EVIL_PATH,))])
rows1, cur1 = L.parse_listing(PAGE1)
rows2, cur2 = L.parse_listing(PAGE2)
check("listing: one page of GitHub's answer gives a dict for each change and the cursor of the next page", [r["n"] for r in rows1] == [1, 2, 3] and cur1 == "CUR1" and [r["n"] for r in rows2] == [4, 5, 6] and cur2 is None)
check("listing: everything the page read before is still there: title, description (cut to 6000), branches, draft, created, labels, author, fork or not",
      rows1[0]["t"] == EVIL and len(rows1[0]["b"]) == 6000 and rows1[0]["b"].startswith("In plain English") and (rows1[0]["base"], rows1[0]["head"]) == (MAIN, "PR/h1") and
      (rows1[0]["draft"], rows1[1]["draft"]) == (False, True) and rows1[0]["created"] == "2026-12-08T01:02:03Z" and rows1[0]["labels"] == ["train", "x"] and rows1[0]["user"] == "demo-maintainer" and
      (rows1[0]["own"], rows1[2]["own"]) == (True, False))
check("listing: a robot's login is written as before, so it is still a robot and not a guest", rows1[2]["user"] == "dependabot[bot]" and L.author_kind(rows1[2]["user"]) == "bot" and
      L.parse_listing(gql_page([gql_node(9, typ="Bot", login="x[bot]")]))[0][0]["user"] == "x[bot]" and L.parse_listing(gql_page([gql_node(9, typ="User", login="dependabot")]))[0][0]["user"] == "dependabot")
check("listing: the new facts: the paths, how many files GitHub says there are, and its word on merging",
      rows1[0]["files"] == ["docs/a.md", "Documentation/b.html"] and rows1[0]["nfiles"] == 2 and rows1[1]["mergeable"] == "CONFLICTING" and len(rows2[0]["files"]) == 100 and rows2[0]["nfiles"] == 150 and
      rows2[1]["files"] == [] and rows2[1]["nfiles"] == 0 and rows2[1]["user"] == "" and rows2[1]["labels"] == [])


def raises(text):
    try:
        L.parse_listing(text)
    except ValueError:
        return True
    return False


check("listing: an answer with an error, one that is not a listing and one that is not JSON are refused, not half-read",
      raises(json.dumps({"errors": [{"message": "rate limited"}], "data": json.loads(PAGE1)["data"]})) and raises(json.dumps({"data": {"repository": None}})) and raises("{ not json") and
      raises("[]") and raises(json.dumps({"data": {}})))
asked = []


def ask_two(cursor=None):
    asked.append(cursor)
    return PAGE1 if cursor is None else PAGE2


got = REAL_FETCH(ask_two)
check("listing: the pages are read one after another and joined", asked == [None, "CUR1"] and [r["n"] for r in got] == [1, 2, 3, 4, 5, 6])
check("listing: a page that does not answer, or answers with an error, fails the whole read: a part is never used as the whole",
      REAL_FETCH(lambda c=None: PAGE1 if c is None else None) is None and REAL_FETCH(lambda c=None: PAGE1 if c is None else "{ not json") is None and REAL_FETCH(lambda c=None: None) is None and
      REAL_FETCH(lambda c=None: gql_page([])) is None)
loops = []
check("listing: an answer that always promises another page is given up on", REAL_FETCH(lambda c=None: loops.append(1) or gql_page([gql_node(1)], "AGAIN")) is None and len(loops) == 100)
check("listing: the query asks for the file list and the rest in one request of 40 changes", all(x in L.GQL for x in (
    "first: 40", "files(first: 100) { nodes { path } }", "changedFiles", "labels(first: 20)", "mergeable", "isDraft", "baseRefName", "headRefName", "createdAt", "body", "title", "number",
    "author { login __typename }", "isCrossRepository", "states: OPEN", "$cursor")))

# the cache with file lists in it
L._META.update(key=None, cur=None)
L.fetch_meta = lambda: got
m = L.pr_meta(NOW + 9000)
e4 = m["p"]["4"]
check("cache: the file lists are kept in the cache of the new name", os.path.exists(os.path.join(L.CACHE, "pr-changes.json")) and L.META_FILE == "pr-changes.json" and m["p"]["1"]["files"] == ["docs/a.md", "Documentation/b.html"] and
      m["p"]["1"]["nfiles"] == 2 and m["p"]["2"]["m"] == "CONFLICTING" and len(e4["files"]) == 100 and e4["nfiles"] == 150 and m["p"]["3"]["user"] == "dependabot[bot]" and len(m["p"]["1"]["b"]) == 600)
L.fetch_meta = lambda: None
L._META.update(key=None, cur=None)
m = L.pr_meta(NOW + 20000)
check("cache: a failed read keeps the old cache, file lists and all, and asks again in two minutes", m["p"]["1"]["files"] == ["docs/a.md", "Documentation/b.html"] and m["ok"] == NOW + 9000 and
      m["at"] == NOW + 20000 - 600 + 120)
L.fetch_meta = lambda: [{"n": 1, "t": "old shape", "b": "", "base": MAIN, "head": "h", "draft": False, "created": "", "labels": [], "user": "u", "own": True}]
m = L.pr_meta(NOW + 30000)
check("cache: a change with no file list read is 'never read', not 'no files'", m["p"]["1"]["files"] is None and m["p"]["1"]["nfiles"] is None)
os.remove(os.path.join(L.CACHE, "pr-changes.json"))
os.remove(os.path.join(L.CACHE, "pr-titles.json"))
with open(os.path.join(L.CACHE, "pr-meta.json"), "w") as fh:
    json.dump({"at": NOW, "ok": NOW - 50, "p": {"77": {"t": "kept from the page's earlier cache", "base": MAIN, "head": "h", "draft": False, "user": "demo-maintainer", "seen": NOW}}}, fh)
L._META.update(key=None, cur=None)
L.fetch_meta = lambda: None
m = L.pr_meta(NOW + 100)
check("cache: with no cache of the new name, the earlier one gives its titles while the first read is made; it is never written, and its changes have no files",
      m["p"]["77"]["t"] == "kept from the page's earlier cache" and m["ok"] == NOW - 50 and "files" not in m["p"]["77"] and sorted(os.listdir(L.CACHE)) == ["pr-meta.json"] and
      json.load(open(os.path.join(L.CACHE, "pr-meta.json")))["at"] == NOW)
os.remove(os.path.join(L.CACHE, "pr-meta.json"))

# the running page reads GitHub beside the page, not in front of it
import threading   # noqa: E402
L._META.update(key=None, cur=None)
gate, started = threading.Event(), []


def slow_fetch():
    started.append(1)
    gate.wait(10)
    return got


L.fetch_meta = slow_fetch
L._ASK.update(beside=True, thread=None, got=None)
m1 = L.pr_meta(NOW + 40000)
m2 = L.pr_meta(NOW + 40005)
check("beside: the page is not kept waiting: it gets what there is at once, and one read is going, not two", m1["p"] == {} and m2["p"] == {} and L._ASK["thread"] is not None and L._ASK["thread"].is_alive())
gate.set()
L._ASK["thread"].join(10)
m3 = L.pr_meta(NOW + 40010)
check("beside: when the answer is in, the next build has it and the cache is written", started == [1] and sorted(m3["p"]) == ["1", "2", "3", "4", "5", "6"] and m3["ok"] == NOW + 40010 and
      L._ASK["thread"] is None and os.path.exists(os.path.join(L.CACHE, "pr-changes.json")))
L.fetch_meta = lambda: None
m4 = L.pr_meta(NOW + 41000)
L._ASK["thread"].join(10)
m5 = L.pr_meta(NOW + 41005)
m6 = L.pr_meta(NOW + 41010)
check("beside: a read that fails keeps the cache and is tried again in two minutes, not every round", sorted(m5["p"]) == ["1", "2", "3", "4", "5", "6"] and m5["ok"] == NOW + 40010 and
      m5["at"] == NOW + 41005 - 600 + 120 and L._ASK["thread"] is None and m6 is m5)


def boom():
    raise RuntimeError("gh fell over")


L.fetch_meta = boom
L.pr_meta(NOW + 42000)
L._ASK["thread"].join(10)
check("beside: a read that falls over is a read that did not answer", L.pr_meta(NOW + 42005)["ok"] == NOW + 40010 and L._ASK["thread"] is None)
L._ASK.update(beside=False, thread=None, got=None)
L.fetch_meta = no_network
os.remove(os.path.join(L.CACHE, "pr-changes.json"))
os.remove(os.path.join(L.CACHE, "pr-titles.json"))
L._META.update(key=None, cur=None)

# the shared documentation pattern: one file, never copied into the program
PAT_TEXT = r"^(docs/.+\.(md|png)|Documentation/.+\.(md|html|css))$"
check("docs pattern: the tests read a temp file, and none is there yet: not known", L.DOCS_ERE == os.path.join(TMP, "docs-at-once.ere") and L.read_docs_pattern() == (None, None))
check("docs pattern: no copy of the pattern is in the program", "Documentation/.+" not in open(L.__file__).read() and "docs/.+" not in open(L.__file__).read())
PAT = L.docs_pattern(PAT_TEXT + "\n")
check("docs pattern: the first line that is not blank is the pattern", PAT is not None and PAT.pattern == PAT_TEXT and L.docs_pattern("\n\n  " + PAT_TEXT + "  \nsecond line\n").pattern == PAT_TEXT)
check("docs pattern: an empty file, a pattern that does not compile and one with a POSIX class are all 'not known'",
      L.docs_pattern("") is None and L.docs_pattern("\n  \n") is None and L.docs_pattern(None) is None and L.docs_pattern("^(docs/.+\\.md") is None and L.docs_pattern("^docs/[[:alpha:]]+\\.md$") is None)
with open(L.DOCS_ERE, "w") as fh:
    fh.write(PAT_TEXT + "\n")
pat1, key1 = L.read_docs_pattern()
check("docs pattern: read from the file, and not compiled again while the file is unchanged", pat1.pattern == PAT_TEXT and key1 is not None and L.read_docs_pattern()[0] is pat1)
with open(L.DOCS_ERE, "w") as fh:
    fh.write("^(docs/.+\\.md\n")
check("docs pattern: a changed file is read again; one that no longer compiles is 'not known'", L.read_docs_pattern()[0] is None and L.read_docs_pattern()[1] != key1)
with open(L.DOCS_ERE, "w") as fh:
    fh.write("")
check("docs pattern: an empty file is 'not known'", L.read_docs_pattern()[0] is None)
with open(L.DOCS_ERE, "w") as fh:
    fh.write(PAT_TEXT + "\n")

D2 = ["docs/a.md", "Documentation/x/b.html"]
check("files known: all of them only when GitHub's count is no more than the list", L.files_known(D2, 2) and not L.files_known(D2, 3) and not L.files_known(D2, None) and not L.files_known([], 0) and
      not L.files_known(None, 2) and not L.files_known(D2, True) and L.files_known(D2, 1))
check("docs only: every path matches the shared pattern", L.docs_only(D2, 2, PAT) is True and L.docs_only(["docs/a.md"], 1, PAT) is True)
check("docs only: one path that does not match is enough to say no", L.docs_only(D2 + ["backend/crates/api/src/lib.rs"], 3, PAT) is False and L.docs_only(["README.md"], 1, PAT) is False and
      L.docs_only(["docs/a.txt"], 1, PAT) is False and L.docs_only([".claude/skills/x/SKILL.md"], 1, PAT) is False and L.docs_only(["xdocs/a.md"], 1, PAT) is False)
check("docs only: with no pattern to read it is not known, whatever the files", L.docs_only(D2, 2, None) is None and L.docs_only(["backend/x.rs"], 1, None) is None)
check("docs only: files not fully known: never 'yes' from a part of the list; 'no' only when a listed path is not documentation",
      L.docs_only(["docs/%d.md" % i for i in range(100)], 150, PAT) is None and L.docs_only(D2, None, PAT) is None and L.docs_only([], 0, PAT) is None and L.docs_only(None, None, PAT) is None and
      L.docs_only(["docs/%d.md" % i for i in range(99)] + ["src/x.rs"], 150, PAT) is False)
check("backend: a crate, a migration, an .sql file and the backend's two Cargo files",
      [L.touches_backend([x], 1) for x in ("backend/crates/api/src/lib.rs", "backend/crates/x/Cargo.toml", "backend/migrations/20261208_x.up.sql", "backend/migrations/README", "tools/seed.sql",
                                          "backend/Cargo.toml", "backend/Cargo.lock")] == [True] * 7)
check("backend: other paths are not the backend", [L.touches_backend([x], 1) for x in (
    "docs/a.md", "frontend/lib/x.dart", "backend/README.md", "backend/Cargo.toml.bak", "backend/crates", "backend/crates/README.md", "backend/scripts/x.sh", "scripts/check-tests-lane.sh",
    "xbackend/crates/a/b.rs", "notes/x.sql.md", "Cargo.toml", "e2e/tests/a.spec.ts")] == [False] * 12)
check("backend: files not fully known: 'yes' when a listed path is in the backend, otherwise not known; never 'no' from a part of the list",
      L.touches_backend(["docs/%d.md" % i for i in range(100)], 150) is None and L.touches_backend(["docs/a.md", "backend/crates/a/b.rs"], 150) is True and L.touches_backend([], 0) is None and
      L.touches_backend(None, None) is None and L.touches_backend(["docs/a.md"], None) is None and L.touches_backend(["docs/a.md", "frontend/x.dart"], 2) is False)
tm = {"ok": 5, "p": {"1": {"files": D2, "nfiles": 2}, "2": {"files": ["backend/crates/a/b.rs", "docs/a.md"], "nfiles": 2}, "3": {"files": ["docs/%d.md" % i for i in range(100)], "nfiles": 150},
                     "4": {"t": "never listed"}, "5": {"files": ["frontend/x.dart"], "nfiles": 1}}}
t1 = L.touches(tm, PAT, "k1")
check("touches: each change's two answers", t1 == {"1": (True, False), "2": (False, True), "3": (None, None), "4": (None, None), "5": (False, False)})
check("touches: worked out again only when the listing or the pattern changes", L.touches(tm, PAT, "k1") is t1 and L.touches(tm, None, "k2") is not t1 and L.touches(tm, None, "k2")["1"] == (None, False) and
      L.touches(dict(tm, ok=6), PAT, "k1")["1"] == (True, False))

# the two usual times of a whole-suite run, and the honest words
SECS = [600, 641, 700, 818, 1799, 1800, 5400, 6300, 6323, 6957, 7200]
tt2 = L.two_typicals(SECS)
check("two typicals: runs under 30 minutes and the rest, each with its middle and the time nine in ten finish by", tt2 == {"short": (700, 1799), "long": (6323, 7200)} and L.SUITE_SPLIT == 1800)
check("two typicals: a group with fewer than three runs has no usual time", L.two_typicals([600, 700, 6000, 6100, 6200]) == {"short": None, "long": (6100, 6200)} and
      L.two_typicals([]) == {"short": None, "long": None} and L.two_typicals([600, 650, 700]) == {"short": (650, 700), "long": None})
LIKE = {"short": (641, 818), "long": (6323, 6957)}
s_no, s_yes, s_unk = L.suite_time(False, LIKE), L.suite_time(True, LIKE), L.suite_time(None, LIKE)
check("suite time: nothing in the backend changed: the short group's usual time, and the reason in words",
      abs(s_no["typ"] - 641 / 60.0) < 1e-9 and abs(s_no["p90"] - 818 / 60.0) < 1e-9 and s_no["both"] is None and
      s_no["est"] == "nothing in the backend changed, so this run finds little or nothing to test" and
      s_no["note"] == "Usual time for a run like it: about 11 min. Nothing in the backend changed, so this run finds little or nothing to test.")
check("suite time: the change touches the backend: the long group's usual time, as before", abs(s_yes["typ"] - 6323 / 60.0) < 1e-9 and abs(s_yes["p90"] - 6957 / 60.0) < 1e-9 and s_yes["est"] == "" and
      s_yes["note"] == "Usual time for a run like it: about 1 h 45 min (this change touches the backend).")
check("suite time: not known: both figures, and it says what is not known", s_unk["typ"] is None and s_unk["both"] == (641 / 60.0, 6323 / 60.0) and
      s_unk["est"] == "of ~11 min or ~1 h 45 min: what this change touches is not known" and
      s_unk["note"] == "Usual time for a run like it: about 11 min or about 1 h 45 min. What this change touches is not known.")
check("suite time: a group with no usual time is not made up", L.suite_time(False, {"short": None, "long": (6323, 6957)})["typ"] is None and
      "not known" in L.suite_time(False, {"short": None, "long": (6323, 6957)})["note"] and L.suite_time(None, {"short": None, "long": (6323, 6957)})["est"] == "what this change touches is not known" and
      L.suite_time(None, None)["both"] is None and L.suite_time(True, None)["typ"] is None)

# the page: three whole-suite tiles (nothing in the backend, the backend, not known), a docs-only change on a slot, in the queue and in the guest table
kt = {"86201": {"t": "docs(admin): bullet points in the release notes", "b": "x", "base": MAIN, "head": "PR/d1", "open": True, "docs": True, "backend": False},
      "86202": {"t": T_FIX, "b": "x", "base": MAIN, "head": "PR/d2", "open": True, "docs": False, "backend": True},
      "86203": {"t": "feat(x): a very large change", "b": "x", "base": MAIN, "head": "PR/d3", "open": True, "docs": None, "backend": None},
      "86204": {"t": "feat(frontend): a button", "b": "x", "base": MAIN, "head": "PR/d4", "open": True, "docs": False, "backend": False},
      "86205": {"t": "docs(guide): " + EVIL, "b": "x", "base": MAIN, "head": "PR/d5", "open": True, "docs": True, "backend": False}}
ht = L.heads_index(kt)


def wslot(tag, pr, what=None, mins=12.0):
    r_ = slot(tag, pr, False, L.change_info(pr, kt, ht, "39", False, author="ann" if pr == "86205" else "demo-maintainer"))
    r_.update(what=what or L.WHOLE, mins=mins, typ=103.0, p90=110.0, title=kt[pr]["t"])
    return L.honest_time(r_, LIKE)


d = picture("39")
d["docs_rule"] = True
d["hosts"]["worker_a"]["slots"] = {"h": wslot("cover86201gf384-aaaaaaaa-h", "86201"), "i": wslot("l3tl86202-bbbbbbbb-i", "86202"), "j": wslot("l3tl86203-cccccccc-j", "86203"),
                                   "k": wslot("cover86204gf384-dddddddd-k", "86204"), "p": wslot("l8g91x86205-eeeeeeee-p", "86205", "Script gates"),
                                   "q": wslot("l3tl86202-ffffffff-q", "86202", mins=200.0), "r": wslot("cover86204gf384-99999999-r", "86204", mins=30.0)}
d["queue"] = [{"pr": "86205", "title": kt["86205"]["t"], "n": 1, "wait": 3.0, "cls": 5, "release": False, "what": "Lane check", "info": L.change_info("86205", kt, ht, "39", False, author="ann")},
              {"pr": "86202", "title": T_FIX, "n": 1, "wait": 2.0, "cls": 5, "release": False, "what": "Lane check", "info": L.change_info("86202", kt, ht, "39", False)}]
gd = L.guest_summary(NOW, [ch(86205, "ann", title=kt["86205"]["t"])], [])
gd["rows"][0]["info"] = L.change_info("86205", kt, ht, "39", False, author="ann")
d["guests"] = gd
d["changes"] = L.change_summary(NOW, [{"pr": int(n_), "base": MAIN, "draft": n_ == "86205", "labels": [], "first_seen": NOW - 9 * 86400} for n_ in kt], [], kt, ht, {}, "39", hour=H)
doc = L.page(d, 5)
sh = Shape()
sh.feed(doc)
sh.close()
check("touch page: every tag closes, one script", sh.stack == [] and sh.bad == [] and sh.scripts == 1)
check("tile: nothing in the backend changed: the short usual time, and why, on the tile", "<span>12 min of ~11 min</span></div>" in tile("86201") and
      '<div class="est">nothing in the backend changed, so this run finds little or nothing to test' in tile("86201") and "1 h 4" not in tile("86201").split('class="tip"')[0])
check("tile: the change touches the backend: the long usual time, as before, and no extra line", "<span>12 min of ~1 h 45 min</span></div>" in tile("86202") and 'class="est"' not in tile("86202"))
check("tile: not known: both figures, and it says what is not known", "<span>12 min</span></div>" in tile("86203") and
      '<div class="est">of ~11 min or ~1 h 45 min: what this change touches is not known</div>' in tile("86203"))
check("tile: a change that is not documentation and not the backend (a front-end change) gets the short time too", "<span>12 min of ~11 min</span>" in tile("86204") and "docs only" not in tile("86204"))
check("tile: the thin bar fills towards the usual time of runs like it", 'style="width:88%"' in tile("86201") and 'style="width:10%"' in tile("86202") and 'style="width:10%"' in tile("86203"))
check("tile: the hover note's run line is as honest as the tile",
      "Usual time for a run like it: about 11 min. Nothing in the backend changed, so this run finds little or nothing to test." in tile("86201") and
      "Usual time for a run like it: about 1 h 45 min (this change touches the backend)." in tile("86202") and
      "Usual time for a run like it: about 11 min or about 1 h 45 min. What this change touches is not known." in tile("86203"))
check("tile: 'long' is still measured against a full run, so a run with nothing to test is not flagged at 30 minutes",
      d["hosts"]["worker_a"]["slots"]["q"]["long"] and not d["hosts"]["worker_a"]["slots"]["r"]["long"] and not d["hosts"]["worker_a"]["slots"]["h"]["long"])
check("docs only: a text chip on the tile, and the tile says why a run is there at all", '<span class="chip kc-docs">docs only</span>' in tile("86201") and
      "so this run finds little or nothing to test · started before the documentation rule, or by hand</div>" in tile("86201") and
      '<div class="est">started before the documentation rule, or by hand</div>' in tile("86205") and "It started before the documentation rule, or by hand." in tile("86205"))
DOCS_LINE = "<p><b>Tests:</b> documentation checks only. This change needs no run on a build machine; it is checked in seconds and merged when signed (the owner&#x27;s rule of 9 Dec).</p>"
check("docs only: the hover note says how such a change is tested", DOCS_LINE in tile("86201") and DOCS_LINE in tile("86205") and "<b>Tests:</b>" not in tile("86202") and "<b>Tests:</b>" not in tile("86203") and
      "<b>Tests:</b>" not in tile("86204"))
q5 = cut(doc, "<span>Waiting for a slot</span>", "</table>")
g5 = cut(doc, 'id="p-guests"', 'id="p-prs"')
check("docs only: the chip is on its queue row and its row of the guest table, and on no other change's",
      cut(q5, "<b>#86205</b>", "</tr>") != "" and q5.count('<span class="chip kc-docs">docs only</span>') == 1 and 0 <= q5.find("kc-docs") < q5.find("<b>#86205</b>") < q5.find("<b>#86202</b>") and
      g5.count('<span class="chip kc-docs">docs only</span>') == 1 and DOCS_LINE in g5 and doc.count('class="chip kc-docs"') == 2 + 1 + 1 + 1 and "kc-docs" not in tile("86202") and
      "kc-docs" not in tile("86203"))
cc = cut(doc, 'id="p-changes"', 'id="p-guests"')
check("changes card: documentation only, with its drafts", '<b>Documentation only:</b> <span class="n">2 open (1 draft)</span>' in cc and "the files of 1 more change are not fully known, so it is not counted" in cc and
      d["changes"]["touch"] == {"docs": 2, "docs_draft": 1, "backend": 1, "unknown": 1})
check("touch page: the legend says where the time, the chip and the figure come from", "<dt>Whole-crate tests: the usual time:</dt>" in doc and
      "for the time estimate only: the tests-lane script decides for real what a run tests" in doc and '<dt><span class="chip kc-docs">docs only</span>:</dt>' in doc and
      "<dt>Documentation only (Changes card):</dt>" in doc)
check("touch page: a hostile title on a docs-only change is escaped as everywhere", "<script>alert('title')" not in doc and "&lt;script&gt;alert(&#x27;title&#x27;)&lt;/script&gt;" in tile("86205"))
txt = L.text(d)
check("touch text view: the slot lines and the Changes lines say the same", "  documentation only: 2 open (1 draft) (the files of 1 more change are not fully known, so it is not counted). Touching the backend: 1; not known: 1." in txt and
      " 12 min of ~11  " in txt and "[nothing in the backend changed, so this run finds little or nothing to test · started before the documentation rule, or by hand]" in txt and
      " 12 min of ~11 or ~105  " in txt and " 12 min of ~105  " in txt)
d["docs_rule"] = False
for n_ in kt:
    kt[n_]["docs"] = None
d["hosts"]["worker_a"]["slots"] = {"h": wslot("cover86201gf384-aaaaaaaa-h", "86201"), "p": wslot("l8g91x86205-eeeeeeee-p", "86205", "Script gates")}
d["queue"][0]["info"] = L.change_info("86205", kt, ht, "39", False, author="ann")
gd["rows"][0]["info"] = L.change_info("86205", kt, ht, "39", False, author="ann")
d["changes"] = L.change_summary(NOW, [{"pr": int(n_), "base": MAIN, "draft": False, "labels": [], "first_seen": NOW - 9 * 86400} for n_ in kt], [], kt, ht, {}, "39", hour=H)
doc = L.page(d, 5)
check("no pattern: with the shared pattern not readable nothing on the page claims documentation, and the time estimate still stands",
      doc.count('class="chip kc-docs"') == 1 and "<b>Tests:</b>" not in doc and "started before the documentation rule" not in cut(doc, "<span>worker_a</span>", "<span>Waiting for a slot</span>") and
      '<b>Documentation only:</b> <span class="n">not known</span>' in doc and "the shared pattern for a documentation file could not be read" in doc and "<span>12 min of ~11 min</span>" in tile("86201"))
d = picture("39")
check("touch page: a picture with none of this in it still builds, and says 'not known' for the figure", "<b>Documentation only:</b>" in L.page(d, 5) and "documentation only: not known" in L.text(d))

# ---------------------------------------------------------------------------------------------------------------------
# 8. the whole path on a made-up store: gather() reads it, a missing table or a silent GitHub never stops the page
db = sqlite3.connect(os.path.join(L.STATE, "state.db"))
db.executescript("""
CREATE TABLE hosts (host TEXT PRIMARY KEY, reachable INTEGER, load1 REAL, load5 REAL, load15 REAL, running INTEGER, queued INTEGER, disk_free_gb REAL, updated_at INTEGER);
CREATE TABLE rows (tag TEXT PRIMARY KEY, host TEXT, slot TEXT, sha8 TEXT, sha TEXT, stem TEXT, kind TEXT, pr INTEGER, launched_at INTEGER, queued_at INTEGER, started_at INTEGER,
  ended_at INTEGER, state TEXT, rc INTEGER, notrun TEXT, steps TEXT, secs INTEGER, load_start REAL, load_end REAL, script TEXT, log_mtime INTEGER, updated_at INTEGER);
CREATE TABLE row_cpu (tag TEXT, t INTEGER, cpu_s REAL, procs INTEGER);
CREATE TABLE changes (pr INTEGER PRIMARY KEY, head TEXT, base TEXT, draft INTEGER, state TEXT, labels TEXT, author TEXT, head_since INTEGER, first_seen INTEGER, closed_seen INTEGER,
  merge_commit TEXT, updated_at INTEGER);
""")
import time   # noqa: E402
now = int(time.time())
db.execute("insert into hosts values ('worker_a', 1, 40, 50, 45, 2, 0, 800, ?)", (now,))
sha = lambda c_: c_ * 40
db.executemany("insert into changes values (?, ?, ?, ?, ?, ?, 'a', ?, ?, ?, null, ?)", [
    (86091, sha("a"), MAIN, 0, "OPEN", "[]", now - 500000, now - 500000, None, now),
    (86092, sha("b"), AGENTS, 0, "OPEN", '["train-hold"]', now - 500000, now - 500000, None, now),
    (86093, sha("c"), "PR/agents-a", 1, "OPEN", "[]", now - 500000, now - 500000, None, now),
    (86095, sha("d"), MAIN, 0, "OPEN", "[]", now - 500000, now - 500000, None, now),
    (16050, sha("e"), MAIN, 0, "MERGED", "[]", now - 500000, now - 500000, now - 1200, now)])
db.executemany("insert into rows (tag, host, slot, sha8, sha, stem, kind, pr, started_at, ended_at, state, rc, notrun, steps, secs) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
    ("l4tl86091-aaaaaaaa-h", "worker_a", "h", "aaaaaaaa", sha("a"), "l4tl86091", "lane", 86091, now - 600, None, "running", None, None, "[]", None),
    ("l3s1tl-dddddddd-i", "worker_a", "i", "dddddddd", sha("d"), "l3s1tl", "lane", None, now - 300, None, "running", None, None, "[]", None),      # no number: found by its commit
    ("l2t86093-cccccccc-x", "worker_a", "x", "cccccccc", sha("c"), "l2t86093", "lane", 86093, now - 900, now - 800, "ended", 1, None, '[[101, "T:unit"]]', 100)])
db.commit()
db.close()
with open(os.path.join(L.RR, "class-release.txt"), "w") as fh:
    fh.write("86091  # rides 39\n")
with open(os.path.join(L.RR, "slotpick-waiters.tsv"), "w") as fh:
    fh.write("l2ch86092 #86092|1\t5\t%d\t%d\t1\t%d\tl2ch86092 #86092\n" % (now - 120, now, now))
L.fetch_meta = lambda: None                          # GitHub silent and no cache at all
d = L.gather()
doc = L.page(d, 5)
c1 = d["changes"]
check("gather: a silent GitHub and a store with no signer, queue or refusal tables still give a page", c1["open"] == 4 and "<span>Changes</span>" in doc and d["meta_age"] is None)
check("gather: the groups add up on the made-up store", sum(c1["groups"].values()) == 4 and dict(c1["groups"]) == {"testing": 2, "held": 1, "draft": 1})
check("gather: with no titles read, kind and description say not known; the branch still gives the release", "not known: GitHub has not been read for this change yet" in doc and
      "release 39: it is in the release being cut" in doc and c1["kinds"]["plan"] == 1 and c1["kinds"]["unknown"] == 3)
check("gather: a run with no change number is matched to the open change whose newest commit it runs on", d["hosts"]["worker_a"]["slots"]["i"]["pr"] == 86095)
check("gather: merged in the last hour comes from the store", c1["merged_1h"] == 1 and d["relno"] == "39")
L.fetch_meta = lambda: [{"n": 86091, "t": T_FIX, "b": "In plain English: a renamed hidden item stays hidden.", "base": MAIN, "head": "PR/nas", "draft": False, "created": "2026-12-01T00:00:00Z", "labels": [], "user": "u", "own": True},
                        {"n": 86092, "t": "feat(chat): the base (S14.15 slice 2)", "b": "", "base": AGENTS, "head": "PR/agents-a", "draft": False, "created": "2026-12-01T00:00:00Z", "labels": [], "user": "u", "own": True},
                        {"n": 86093, "t": "feat(chat): stacked on it", "b": "", "base": "PR/agents-a", "head": "PR/agents-b", "draft": True, "created": "2026-12-01T00:00:00Z", "labels": [], "user": "u", "own": True}]
L._META.update(key=None, cur=None)
d = L.gather(now + 1000)
doc = L.page(d, 5)
c2 = d["changes"]
check("gather: once GitHub answers, the note has the title in words, the description, the release and the kind",
      "<b>#86091:</b> Bug fix in nas: a hidden item stays NOT_FOUND after a rename" in doc and "<b>What it is for:</b> a renamed hidden item stays hidden." in doc and
      "<b>Kind:</b> Bug fix for the next release (39)" in doc and c2["kinds"]["fix"] == 1 and c2["kinds"]["plan"] == 2 and c2["targets"]["agents"] == 2)
check("gather: the cache went to the cache folder, and the state folder holds only the made-up store", sorted(os.listdir(L.CACHE)) == ["pr-changes.json", "pr-titles.json"] and os.listdir(L.STATE) == ["state.db"])

# the guests on the made-up store. Above, the store names 'a' as every change's author and GitHub named 'u' for three.
g2 = d["guests"]
check("gather: GitHub's author is used for a change it lists, the store's for the rest, and a difference between them is said",
      g2["by"] == [("u", 3), ("a", 1)] and g2["mismatch"] == [86091, 86092, 86093] and (g2["open"], g2["merged"], g2["total"]) == (4, 1, 5) and
      "GitHub and the train&#x27;s record name different authors for 3 open changes (#86091, #86092, #86093): GitHub&#x27;s is used." in doc)
db = sqlite3.connect(os.path.join(L.STATE, "state.db"))
db.execute("update changes set author = 'demo-maintainer' where pr = 86091")
db.execute("update changes set author = 'app/dependabot' where pr = 86092")
db.executemany("insert into changes values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, null, ?)", [
    (86097, sha("f"), MAIN, 0, "OPEN", '["train"]', "guest-g", now - 9000, now - 9000, None, now),            # a guest's change, ready, 3 hours old, never tested
    (16040, sha("9"), MAIN, 0, "CLOSED", "[]", "a", now - 500000, now - 500000, now - 300, now),
    (16041, sha("8"), MAIN, 0, "CLOSED", "[]", "demo-maintainer", now - 500000, now - 500000, now - 300, now)])
db.execute("insert into rows (tag, host, slot, sha8, sha, stem, kind, pr, started_at, ended_at, state, rc, notrun, steps, secs) values "
           "('l1t86091-99999999-a', 'worker_a', 'a', '99999999', ?, 'l1t86091', 'lane', 86091, ?, ?, 'ended', 0, null, '[[0, \"T:unit\"]]', 50)", (sha("9"), now - 400000, now - 399950))
db.commit()                                              # an old run of the fleet's: the record of runs reaches back before the guests' changes
db.close()
t3 = now + 2000
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
with open(os.path.join(L.RR, "autocover.log"), "w") as fh:
    fh.write("%s NONE #86097 ffffffff ()\n%s NONE #86091 aaaaaaaa ()\n" % (time.strftime("%H:%M:%SZ", time.gmtime(t3 - 1200)), time.strftime("%H:%M:%SZ", time.gmtime(t3 - 600))))
os.utime(os.path.join(L.RR, "autocover.log"), (t3 - 600, t3 - 600))
row = lambda n, t, base, user, born, draft=False: {"n": n, "t": t, "b": "", "base": base, "head": "PR/h%d" % n, "draft": draft, "created": iso(born), "labels": [], "user": user, "own": True}
L.fetch_meta = lambda: [row(86091, T_FIX, MAIN, "demo-maintainer", now - 86400), row(86092, "feat(chat): the base (S14.15 slice 2)", AGENTS, "dependabot[bot]", now - 86400),
                        row(86093, "feat(chat): stacked on it", "PR/h86092", "a", now - 86400, True), row(86097, "docs(admin): a guest's note", MAIN, "guest-g", t3 - 3 * 3600)]
L._META.update(key=None, cur=None)
os.remove(os.path.join(L.CACHE, "pr-changes.json"))
d = L.gather(t3)
doc = L.page(d, 5)
g3 = d["guests"]
r3 = {r_["pr"]: r_ for r_ in g3["rows"]}
check("gather: the guests are the changes by neither the fleet nor a robot, open or not, by the store's author where GitHub lists none",
      (g3["total"], g3["open"], g3["merged"], g3["closed"]) == (5, 3, 1, 1) and g3["by"] == [("a", 2), ("guest-g", 1)] and sorted(r3) == [86093, 86095, 86097] and g3["mismatch"] == [])
check("gather: the guests' runs come from the store by change number: one finished red, one on a slot (found by its commit), none of the fleet's",
      (g3["runs"]["finished"], g3["runs"]["red"], g3["on_slot"]) == (1, 1, 1) and (r3[86093]["finished"], r3[86093]["red"]) == (1, 1) and r3[86095]["running"] == 1 and
      r3[86095]["first_run"] == now - 300 and g3["runs"]["secs"] == 100 and abs(g3["share"] - 100.0 / (100 + 2600 + 2300 + 50)) < 1e-9 and g3["runs_start"] == now - 400000)
check("gather: the ready guest change with no run is marked, its row is in the store's words, and the launcher's look comes from the log's tail",
      r3[86097]["untested"] and not r3[86093]["untested"] and not r3[86095]["untested"] and g3["untested"] == 1 and r3[86097]["looks"] == (1, t3 - 1200) and r3[86097]["labels"] == ["train"] and
      "no test run yet, 3 h 00 min after it was opened" in doc and "The automatic launcher looked at it once in the last 20 min and started nothing (last at " in doc and
      '<span class="badge warn">3 open &middot; &#9650; 1 not yet tested</span>' in doc)
check("gather: on the page, the guest's slot carries the chip and the author line, the fleet's does not",
      doc.count('class="chip kc-guest"') == 2 and "kc-guest" in cut(doc, '<span class="pr">#86095</span>', "</div><p class=\"foot\">I/O pressure") and
      "<b>Author:</b> a, a guest" in cut(doc, '<span class="pr">#86095</span>', "</div><p class=\"foot\">I/O pressure") and
      "This run:" in cut(doc, '<span class="pr">#86091</span>', '<span class="pr">#86095</span>') and "kc-guest" not in cut(doc, '<span class="pr">#86091</span>', '<span class="pr">#86095</span>') and
      "<b>Author:</b>" not in cut(doc, '<span class="pr">#86091</span>', '<span class="pr">#86095</span>') and "<b>Author:</b> a, a guest (outside) author" in doc and
      d["hosts"]["worker_a"]["slots"]["h"]["info"]["who"] == "fleet" and d["hosts"]["worker_a"]["slots"]["i"]["info"]["who"] == "guest")
os.remove(os.path.join(L.RR, "autocover.log"))
L._LOOKS.update(key=None, v=None)
d = L.gather(t3 + 1)
check("gather: a missing launcher log is said in the card, and nothing else changes", not d["guests"]["launcher"] and d["guests"]["untested"] == 1 and
      "The automatic launcher&#x27;s log could not be read" in L.page(d, 5) and "The automatic launcher looked" not in L.page(d, 5))
# the standard checks on the made-up store: #86097's present commit appeared at now - 9000; #86093's at now - 500000
check("gather: with no arm result on record the ready, untested guest change is 'not yet tested', and says so", d["guests"]["rows"][-1]["pr"] == 86097 and d["guests"]["rows"][-1]["untested"] and
      d["guests"]["rows"][-1]["checks"]["state"] == "none" and "<div>standard checks: none on record</div>" in L.page(d, 5))
arm_file(86097, "worker_a", ONE_BAD, now - 8000)
arm_file(86093, "worker_a", SIX, now - 600000)
d = L.gather(t3 + 1)
doc = L.page(d, 5)
r4 = {r_["pr"]: r_ for r_ in d["guests"]["rows"]}
check("gather: the arm's result after the present commit turns 'not yet tested' into 'own tests not yet run'; one from before the commit does not count",
      r4[86097]["own_pending"] and not r4[86097]["untested"] and r4[86097]["checks"]["failed"] == ["clearance-leak/run.sh selftest"] and r4[86093]["checks"]["state"] == "earlier" and
      d["guests"]["untested"] == 0 and d["guests"]["own_pending"] == 1 and d["guests"]["checks"]["changes"] == 1 and
      '<span class="badge" style="color:var(--mute)">3 open &middot; 1 with its own tests not yet run</span>' in doc and
      "<div>standard checks: 7 run, 6 passed, 1 failed (clearance-leak/run.sh selftest)</div><div>its own tests: 0 finished, 0 red, 0 running, 0 waiting</div>" in doc and
      '<span class="chip kc-note">own tests not yet run</span> standard checks passed except 1, being read; its own tests not yet run, 3 h 00 min after it was opened' in doc and
      "<div>standard checks ran on an earlier commit</div>" in doc and "TAIL-TEXT" not in doc)
real_arm = L.ARM_WORKER
L.ARM_WORKER = os.path.join(TMP, "no-such-arm_worker")
d = L.gather(t3 + 1)
L.ARM_WORKER = real_arm
check("gather: an arm folder that cannot be read says not known for the checks, marks nothing on a guess, and the page is built",
      d["guests"]["rows"][-1]["checks"]["state"] == "unknown" and d["guests"]["untested"] == 0 and d["guests"]["own_pending"] == 0 and
      "<div>standard checks: not known (their record could not be read)</div>" in L.page(d, 5) and "standard checks not known; no test run yet, 3 h 00 min after it was opened" in L.page(d, 5))
# the hand-kept list on the made-up store: #86097's one failed standard check is said to fail on main too
with open(L.RED_ON_MAIN, "w") as fh:
    fh.write("# kept by hand\n%s\tbeing fixed on main\t%s\n" % (CLK, WHO))
d = L.gather(t3 + 1)
doc = L.page(d, 5)
r5 = {r_["pr"]: r_ for r_ in d["guests"]["rows"]}
check("gather: a failed standard check named in the list file is 'fails on main too', and is not charged to the change",
      r5[86097]["checks"]["failed"] == [] and r5[86097]["checks"]["main_red"] == [("clearance-leak/run.sh selftest", "being fixed on main")] and r5[86097]["own_pending"] and
      "<div>standard checks: 7 run, 6 passed, 1 fails on main too (clearance-leak/run.sh selftest: being fixed on main)</div>" in doc and
      "standard checks passed (1 fails on main too); its own tests not yet run, 3 h 00 min after it was opened" in doc and "being read" not in doc and
      "7 checks run in all, 0 failed, 1 fails on main too, 0 need a build host" in doc and WHO not in doc)
os.remove(L.RED_ON_MAIN)
d = L.gather(t3 + 1)
check("gather: with the line taken out of the list (the file gone) it is a failure again", d["guests"]["rows"][-1]["checks"]["failed"] == ["clearance-leak/run.sh selftest"] and
      d["guests"]["rows"][-1]["checks"]["main_red"] == [] and "passed except 1, being read" in L.page(d, 5) and "on main too" not in cut(L.page(d, 5), 'id="p-guests"', 'id="p-prs"'))
# what a change touches, on the made-up store: #86091 has a whole-suite run on slot h; six such runs have ended, three short and three long
db = sqlite3.connect(os.path.join(L.STATE, "state.db"))
db.executemany("insert into rows (tag, host, slot, sha8, sha, stem, kind, pr, started_at, ended_at, state, rc, notrun, steps, secs) values (?, 'worker_a', 'z', 'x', 'x', ?, 'lane', ?, ?, ?, 'ended', 0, null, ?, ?)",
               [("l4tl150%02d-0000000%d-z" % (i_, i_), "l4tl150%02d" % i_, 15000 + i_, t3 - 20000, t3 - 9000, '[[0, "T:check-tests-lane"]]', secs_) for i_, secs_ in enumerate((600, 650, 700, 6000, 6300, 6600))] +
               [("l4tl85099-00000009-z", "l4tl85099", 85099, t3 - 20000, t3 - 9000, '[[1, "T:check-tests-lane"]]', 60),            # two red ones: they are in neither usual time
                ("l4tl85098-00000008-z", "l4tl85098", 85098, t3 - 20000, t3 - 9000, '[[101, "T:check-tests-lane"]]', 61)])
db.commit()
db.close()
frow = lambda n, t, files, nfiles=None, **kw: dict(row(n, t, MAIN, "demo-maintainer", now - 86400), files=list(files), nfiles=len(files) if nfiles is None else nfiles, mergeable="MERGEABLE", **kw)


def reread(rows_, when):
    L.fetch_meta = lambda: rows_
    L._META.update(key=None, cur=None)
    os.remove(os.path.join(L.CACHE, "pr-changes.json"))
    return L.gather(when)


d = reread([frow(86091, "docs(admin): bullet points", ["docs/admin/notes.md"]), frow(86092, "feat(chat): x", ["backend/crates/chat/src/lib.rs", "docs/a.md"]),
            frow(86093, "feat: big", ["docs/%d.md" % i_ for i_ in range(100)], 140, draft=True), frow(86097, "docs: " + EVIL, [EVIL_PATH], user="guest-g")], t3 + 10)
doc = L.page(d, 5)
sl_h = d["hosts"]["worker_a"]["slots"]["h"]
check("gather: the two usual times of a whole-suite run come from the store's ended green runs", d["suite"] == {"short": (650, 700), "long": (6300, 6600)})
check("gather: what each open change touches comes from GitHub's file lists and the shared pattern file",
      d["changes"]["touch"] == {"docs": 2, "docs_draft": 0, "backend": 1, "unknown": 2} and d["docs_rule"] and sl_h["info"]["docs"] is True and sl_h["info"]["backend"] is False and
      '<b>Documentation only:</b> <span class="n">2 open (0 drafts)</span>' in doc and "the files of 2 more changes are not fully known, so they are not counted" in doc)
check("gather: the whole-suite run of a documentation-only change shows the short usual time, why, and that it need not be there",
      sl_h["what"] == L.WHOLE and abs(sl_h["typ"] - 650 / 60.0) < 1e-9 and "of ~11 min</span>" in cut(doc, '<span class="pr">#86091</span>', '<span class="pr">#86095</span>') and
      "nothing in the backend changed, so this run finds little or nothing to test · started before the documentation rule, or by hand</div>" in doc and
      '<span class="chip kc-docs">docs only</span>' in cut(doc, '<span class="pr">#86091</span>', '<span class="pr">#86095</span>') and "of ~1 h 45 min" not in doc)
check("gather: a hostile path never reaches the page (paths are read, not shown), and the guest's docs-only change carries the chip in the guest table",
      "alert('path')" not in doc and "<img" not in doc and d["guests"]["rows"][-1]["info"]["docs"] is True and
      '<span class="chip kc-docs">docs only</span>' in cut(doc, "<b>#86097</b>", "</tr>"))
d = reread([frow(86091, "fix(api): x", ["backend/crates/api/src/lib.rs"])], t3 + 20)
check("gather: the same run for a change that touches the backend shows the long usual time", abs(d["hosts"]["worker_a"]["slots"]["h"]["typ"] - 105.0) < 1e-9 and d["hosts"]["worker_a"]["slots"]["h"]["est"] == "" and
      "of ~1 h 45 min</span>" in L.page(d, 5))
d = reread([frow(86091, "feat: big", ["docs/%d.md" % i_ for i_ in range(100)], 140)], t3 + 30)
check("gather: and for a change whose files are not fully known, both", d["hosts"]["worker_a"]["slots"]["h"]["both"] == (650 / 60.0, 105.0) and
      '<div class="est">of ~11 min or ~1 h 45 min: what this change touches is not known</div>' in L.page(d, 5))
L.fetch_meta = lambda: None
d = L.gather(t3 + 5000)
check("gather: GitHub silent later: the file lists are kept and the page says the same", d["hosts"]["worker_a"]["slots"]["h"]["both"] == (650 / 60.0, 105.0) and d["meta_age"] == 5000 - 30)
d = reread([frow(86091, "docs(admin): bullet points", ["docs/admin/notes.md"])], t3 + 6000)
os.remove(L.DOCS_ERE)
d2 = L.gather(t3 + 6001)
check("gather: with the shared pattern file gone nothing claims documentation, and the time estimate (from the file list alone) still stands",
      d["hosts"]["worker_a"]["slots"]["h"]["info"]["docs"] is True and d2["hosts"]["worker_a"]["slots"]["h"]["info"]["docs"] is None and not d2["docs_rule"] and
      d2["hosts"]["worker_a"]["slots"]["h"]["info"]["backend"] is False and L.page(d2, 5).count('class="chip kc-docs"') == 1 and "of ~11 min</span>" in L.page(d2, 5) and
      '<b>Documentation only:</b> <span class="n">not known</span>' in L.page(d2, 5))
with open(L.DOCS_ERE, "w") as fh:
    fh.write(PAT_TEXT + "\n")
keep = L.read_guests


def broken(*a, **k):
    raise sqlite3.OperationalError("no such column: author")


L.read_guests = broken
d = L.gather(t3 + 2)
doc = L.page(d, 5)
L.read_guests = keep
check("gather: when the guests' side of the store cannot be read the card says not known and the rest of the page is built",
      d["guests"] is None and "<span>Guest changes</span><span class=\"badge\" style=\"color:var(--mute)\">not known</span>" in doc and d["changes"]["open"] == 5 and "<span>worker_a</span>" in doc and
      "kc-guest" not in cut(doc, "<span>worker_a</span>", "<span>Waiting for a slot</span>") and "This run:" in cut(doc, "<span>worker_a</span>", "<span>Waiting for a slot</span>"))
check("gather: still nothing written outside the cache folder", os.listdir(L.STATE) == ["state.db"] and sorted(os.listdir(L.CACHE)) == ["pr-changes.json", "pr-titles.json"])

shutil.rmtree(TMP, ignore_errors=True)
# the "Every open PR" card (the Captain, 9 Dec: every PR's status and why, without chasing)
import tempfile as _tf, json as _js
_pd = _tf.mkdtemp(prefix='prt-')
_pf = os.path.join(_pd, 'latest.jsonl')
_recs = [{'pr': 16145, 'stage': 'REFUSED-IDLE', 'mins': 54, 'flag': 'LOST', 'owner': 'L7', 'why': 'T: unit frontend: no green step <b>', 'title': 'x', 'rows_at_head': 1},
         {'pr': 16150, 'stage': 'SIGNED', 'mins': 25, 'flag': 'FORGOTTEN', 'owner': 'L8', 'why': '', 'title': 'docs: thing', 'rows_at_head': 0},
         {'pr': 85999, 'stage': 'DRAFT', 'mins': 9000, 'flag': 'STUCK', 'owner': 'L2', 'why': '', 'title': 'draft', 'rows_at_head': 0},
         {'pr': 16001, 'stage': 'TESTING', 'mins': 12, 'flag': '', 'owner': 'L4', 'why': '', 'title': 'fine', 'rows_at_head': 3}]
open(_pf, 'w').write(_js.dumps({'t': 1796820000}) + '\n' + ''.join(_js.dumps(r) + '\n' for r in _recs))
_t = L.read_prtrack(1796820600, _pf)
check("every-PR card: the tracker file is read with its age", _t['age'] == 600 and len(_t['recs']) == 4)
_c = L.prtrack_card({'prtrack': _t})
check("every-PR card: the badge counts open and flagged (drafts left out of the flagged count)", '4 open &middot; 2 flagged (1 lost, 0 stuck, 1 forgotten)' in _c)
_need = _c.split('Needs someone')[1].split('</table>')[0]
check("every-PR card: a flagged change is listed by owner with its step, time there and the signer's reason, escaped",
      '<td>L7</td><td><a href="https://git.example.invalid/ExampleOrg/sample_project/pull/86145"' in _need and '<td class="num">54m</td>' in _need
      and 'no green step &lt;b&gt;' in _need and 'pull/85999' not in _need and 'pull/86001' not in _need)
check("every-PR card: every open PR is in the folded table, and the stage counts are shown", _c.count('pull/86001') == 1 and '<b>1</b>Draft' in _c and '<b>1</b>Signed' in _c)
check("every-PR card: a file older than 30 minutes is marked stale", 'class="stale"' in L.prtrack_card({'prtrack': L.read_prtrack(1796820000 + 3600, _pf)}))
check("every-PR card: no file: the card says not read, and the page is still built", 'not read' in L.prtrack_card({'prtrack': L.read_prtrack(0, os.path.join(_pd, 'none'))}))
check("every-PR card: on the page, after the guest card", 0 < doc0.find('id="p-guests"') < L.page(dict(picture("39"), prtrack=_t), 5).find('Every open PR'))


# ---------------------------------------------------------------------------------------------------------------------
# 12. panels (the Captain, 10 Dec): every section folds to a small dashboard tile with a one-line summary worked out from
# the panel's own figures; a panel with a warning badge is open by default; the reader's choice is kept in the browser
PANEL_IDS = ["p-changes", "p-guests", "p-prs", "p-howto", "p-host-worker_a", "p-waiting", "p-lasthour", "p-groups"]


class Panels(HTMLParser):
    """Each details.panel: its id, attributes, whether its first child is a summary, and its summary line's text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.found, self.cur, self.in_st = [], [], None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in Shape.VOID:
            return
        if tag == "details" and "panel" in (a.get("class") or "").split():
            self.cur = {"id": a.get("id"), "attrs": a, "first": None, "st": "", "depth": len(self.stack)}
            self.found.append(self.cur)
        elif self.cur is not None and self.cur["first"] is None and len(self.stack) == self.cur["depth"] + 1:
            self.cur["first"] = tag
        if self.cur is not None and tag == "span" and a.get("class") == "st":
            self.in_st = len(self.stack) + 1
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in Shape.VOID:
            return
        if self.in_st and len(self.stack) == self.in_st:
            self.in_st = 0
        if self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if self.in_st and self.cur is not None:
            self.cur["st"] += data


def panels_of(doc):
    pp = Panels()
    pp.feed(doc)
    pp.close()
    return {x["id"]: x for x in pp.found}, [x["id"] for x in pp.found]


def panel_html(doc, pid):
    """One panel's markup: from its id to the next panel (an inner details, as in the every-PR panel, stays inside)."""
    i = doc.find('id="%s"' % pid)
    if i < 0:
        return ""
    j = doc.find('<details class="card panel', i)
    return doc[i:j if j >= 0 else doc.find('<div id="paused"', i)]


def summary_of(doc, pid):
    m = re.search(r'<span class="st">(.*?)</span>', panel_html(doc, pid))
    return html_unescape(m.group(1)) if m else ""


from html import unescape as html_unescape   # noqa: E402

pd = dict(picture("39"), prtrack=_t)
pdoc = L.page(pd, 5)
got, order = panels_of(pdoc)
check("panels: every section is a details panel with a stable id, in the page's order, each id once", order == PANEL_IDS)
check("panels: no section card is left outside a panel (every card is a panel, every title is in a summary)",
      pdoc.count('class="card') == pdoc.count('class="card panel') == len(PANEL_IDS) and pdoc.count("<h2>") == len(PANEL_IDS)
      and all(cut(pdoc, 'id="%s"' % x, "</summary>").count("<h2>") == 1 for x in PANEL_IDS))
check("panels: each panel's first child is a real <summary>, so the keyboard opens and closes it", all(got[x]["first"] == "summary" for x in PANEL_IDS))
check("panels: each panel has a one-line summary that is not empty", all(got[x]["st"].strip() and "\n" not in got[x]["st"] for x in PANEL_IDS))
pd2 = dict(picture(None), prtrack={"unread": "FileNotFoundError"})
pd2["hosts"]["worker_a"]["load1"] = 120.0
check("panels: the ids do not move with the figures", panels_of(L.page(pd2, 5))[1] == PANEL_IDS)
sh2 = Shape()
sh2.feed(pdoc)
sh2.close()
check("panels: every tag that opens closes, in order, and the page has one script", sh2.stack == [] and sh2.bad == [] and sh2.scripts == 1)
check("panels: the panels sit in one grid, with Open all and Close all above it", 0 < pdoc.find('data-all="open">Open all</button>') < pdoc.find('data-all="closed">Close all</button>')
      < pdoc.find('<div class="panels">') < pdoc.find('id="p-changes"'))

hp = panel_html(pdoc, "p-host-worker_a")
tile_v = lambda part, k: (re.search(r'<div class="k">%s</div><div class="v">([^<]*)</div>' % re.escape(k), part) or [None, None])[1]
hs = summary_of(pdoc, "p-host-worker_a")
disk = re.search(r"disk free (\d+) GB", hp).group(1)
check("panels, host: the summary's slots, 5-minute load and disk equal the panel's own tiles and foot",
      tile_v(hp, "Slots in use") == "4 of 22" and ("%s slots running" % tile_v(hp, "Slots in use")) in hs and tile_v(hp, "Load, last 5 minutes") == "60"
      and ("load %s over 5 min, of 96 cores" % tile_v(hp, "Load, last 5 minutes")) in hs and disk == "900" and ("%s GB disk free" % disk) in hs and "STALE" not in hs)
check("panels, host: the badge is the server's state, kept on the tile", 'id="p-host-worker_a"><summary><h2><span>worker_a</span><span class="badge ok">&#80003; healthy</span></h2>' in pdoc)
stale = dict(picture("39"))
stale["hosts"] = {"worker_a": dict(stale["hosts"]["worker_a"], age=75.0)}
check("panels, host: stale server figures say so on the tile, as in the panel's foot", "figures STALE, 75 s old" in summary_of(L.page(stale, 5), "p-host-worker_a"))

wp = panel_html(pdoc, "p-waiting")
nl, nc = re.search(r"(\d+) launches, (\d+) changes</span>", wp).groups()
waits = re.findall(r'<td class="num">([^<]*)</td></tr>', wp)
ws = summary_of(pdoc, "p-waiting")
check("panels, waiting: launches, changes and the longest wait equal the panel's badge and its Waited column",
      (nl, nc) == ("3", "2") and ws.startswith("%s launches for %s changes waiting" % (nl, nc)) and waits == ["14 min", "3 min"] and "longest 14 min (#86093)" in ws)
check("panels, waiting: nothing waiting says so", L.waiting_summary([]) == "Nothing is waiting for a slot." and
      "Nothing is waiting for a slot." in summary_of(L.page(dict(picture("39"), queue=[]), 5), "p-waiting"))

lp = panel_html(pdoc, "p-lasthour")
ls = summary_of(pdoc, "p-lasthour")
signed = sum(int(x) for x in re.findall(r'<tr><td>[^<]*</td><td class="num">(\d+)</td>', lp))
merged = tile_v(panel_html(pdoc, "p-changes"), "Merged, last hour")
check("panels, last hour: started, green, red and stopped equal the panel's tiles; signed equals its merge queues; merged equals the Changes panel's tile",
      ls == "%s started · %s green · %s red · %s stopped · %s merged · %d signed, waiting to merge" % (
          tile_v(lp, "Test runs started"), tile_v(lp, "Finished green"), tile_v(lp, "Finished red"), tile_v(lp, "Stopped"), merged, signed)
      and (tile_v(lp, "Test runs started"), tile_v(lp, "Finished red"), signed) == ("9", "1", 1))

pp_ = panel_html(pdoc, "p-prs")
po, pf, l_, s_, f_ = re.search(r"(\d+) open &middot; (\d+) flagged \((\d+) lost, (\d+) stuck, (\d+) forgotten\)", pp_).groups()
ps = summary_of(pdoc, "p-prs")
check("panels, every PR: open and the LOST, STUCK and FORGOTTEN counts equal the panel's badge; the owner with the most flagged is named",
      ps.startswith("%s open · %s LOST, %s STUCK, %s FORGOTTEN" % (po, l_, s_, f_)) and (po, l_, s_, f_) == ("4", "1", "0", "1") and "most flagged: L7 (1)" in ps)
cs = summary_of(pdoc, "p-changes")
check("panels, changes: the open count is the badge's, and the largest groups are named with their counts from the panel's list",
      cs.startswith("%s open" % re.search(r'id="p-changes".*?<span class="badge"[^>]*>(\d+) open', pdoc, re.S).group(1)) and
      all(("%s %d" % (L.GROUP_NAME[k], n)) in cs for n, k in sorted(((n, k) for k, n in pd["changes"]["groups"].items() if n), key=lambda x: -x[0])[:1]))
check("panels, the two keys: a short line of their own", summary_of(pdoc, "p-howto") and summary_of(pdoc, "p-groups").startswith("The %d groups" % len(L.GROUPS)))

bare = {"now": NOW, "hold": 90.0, "hosts": {}}
try:
    bdoc, err = L.page(bare, 5), None
except Exception as ex:                      # noqa: BLE001
    bdoc, err = "", ex
bgot, border = panels_of(bdoc)
check("panels, missing data: a picture with none of the cards' figures still builds, each panel saying not read rather than a made-up figure",
      err is None and border == ["p-changes", "p-guests", "p-prs", "p-howto", "p-waiting", "p-lasthour", "p-groups"]
      and all(bgot[x]["st"].startswith("not read") for x in ("p-changes", "p-guests", "p-prs", "p-waiting", "p-lasthour")))
check("panels, missing data: a server with no load, disk or age figure says not read for each, and does not fail",
      L.host_summary({}, 22) == "0 of 22 slots running · load not read · disk free not read · age of the figures not read" and L.host_summary(None, 0).startswith("0 of 0"))
check("panels, missing data: last hour with runs but no merge figures says not read for those", L.lasthour_summary({"recent": {"green": 1, "red": 0, "stopped": 0}, "started_1h": 2}) ==
      "2 started · 1 green · 0 red · 0 stopped · merged not read · merge queues not read")

is_open = lambda doc, pid: re.search(r'<details [^>]*id="%s"[^>]*>' % pid, doc).group(0).endswith(" open>")
check("panels, default: with no warning badge every panel is folded (the server healthy, no PR flagged, no guest untested)",
      not any(is_open(L.page(dict(picture("39"), prtrack={"t": 1, "age": 60, "recs": [_recs[3]]}), 5), x) for x in PANEL_IDS))
check("panels, default: the every-PR panel opens while it has a flagged PR (a crit badge), and its tile is marked", is_open(pdoc, "p-prs") and 'data-alert="crit" open>' in pdoc)
over = dict(picture("39"))
over["hosts"] = {"worker_a": dict(over["hosts"]["worker_a"], load1=120.0)}
held = dict(picture("39"))
held["hosts"] = {"worker_a": dict(held["hosts"]["worker_a"], load5=95.0)}
check("panels, default: a server over its cores (crit) or at the load hold (warn) opens; a healthy one does not",
      is_open(L.page(over, 5), "p-host-worker_a") and 'id="p-host-worker_a" data-alert="crit" open>' in L.page(over, 5) and
      is_open(L.page(held, 5), "p-host-worker_a") and 'data-alert="warn"' in L.page(held, 5) and not is_open(pdoc, "p-host-worker_a"))
check("panels, default: the panels with grey badges or none never open by themselves", not any(is_open(pdoc, x) for x in ("p-changes", "p-guests", "p-howto", "p-waiting", "p-lasthour", "p-groups")))
check("panels, default: an unread tracker file is a crit badge, so that panel opens", is_open(L.page(pd2, 5), "p-prs"))
check("panels, the reader's choice wins: a kept 'open' or 'closed' is put on every panel whatever the default, and only a click on a title or Open all / Close all keeps one",
      "if(c==='open') ps[i].open=true; else if(c==='closed') ps[i].open=false;" in pdoc and "addEventListener('toggle'" not in pdoc
      and "if(d && d.matches && d.matches('details.panel[id],details.key[id]')){ keep(d,!d.open); return; }" in pdoc and "for(var i=0;i<ps.length;i++){ ps[i].open=open; keep(ps[i],open); }" in pdoc)
check("folds inside a panel (the Captain, 22 Dec 14:5x AEDT: the open-PR list showed blank): the All open PRs fold has an id, and the update in place puts back the reader's choice for it as for a panel, so a click on show is not undone by the next 5 s update; Open all / Close all still act on panels only",
      '<details class="key" id="f-prs-all">' in L.page(pd, 5) and "root.querySelectorAll('details.panel[id],details.key[id]')" in pdoc
      and "ps=document.querySelectorAll('details.panel[id]');" in pdoc)
check("panels, no flicker: the page starts hidden until the choices are put back, shows at once with no script, and shows anyway after 1.5 s",
      '<html lang="en" class="lp-wait">' in pdoc and "html.lp-wait #main{visibility:hidden;animation:lpshow 0s 1.5s forwards}" in L.CSS and
      re.search(r"<noscript>[^/]*<style>html\.lp-wait #main\{visibility:visible!important\}</style></noscript>", pdoc) is not None)
check("panels, layout (the Captain, 10 Dec 13:5x): each panel, folded or open, is full width in the page's own order; a folded one is its summary where the full panel was, and nothing is reordered", ".panels{display:flex;flex-direction:column;gap:12px}" in L.CSS and "width:100%" in L.CSS and not re.search(r"(?<![a-z-])order:", L.CSS) and "grid-column:1/-1" not in L.CSS and "auto-fill,minmax(280px" not in L.CSS)


def lum(hx):
    c = [int(hx[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


light, dark = L.CSS.split("prefers-color-scheme:dark")
tok = lambda part, k: (lambda h: h if len(h) == 7 else "#" + "".join(c * 2 for c in h[1:]))(re.search(r"--%s:(#[0-9a-f]{6}|#[0-9a-f]{3})\b" % k, part).group(1))
check("panels, contrast: the tile's summary (--mute) and title (--ink) on the card meet 4.5:1 in light and dark, and the fold sign is not faded",
      all(ratio(tok(x, "mute"), tok(x, "card")) >= 4.5 and ratio(tok(x, "ink"), tok(x, "card")) >= 4.5 for x in (light, dark)) and ".panel .sum .fold{flex:none;opacity:1}" in L.CSS)

# The Captain, 10 Dec 13:26 AEDT: #86182 is NOT in 39 though its class line is class 1. The page takes a class-1 label from
# the line's own comment and never names a release the line does not.
check("class note: the line's own words, and no release it does not name",
      L.class_note(" outside author, next release first item (Captain 10 Dec ~13:26); out when merged") == 'next release'
      and L.class_note(" 39 pre-cut crall (XO pre-cut word)") == '39 pre-cut'
      and L.class_note(" main-red fix for the gate") == 'main-red fix'
      and L.class_note(" rides 39 (L6 front)") == 'release 39'
      and L.class_note(" outside author, first item") == '' and L.class_note('') == '')
_cr = os.path.join(tempfile.mkdtemp(), 'class-release.txt')
open(_cr, 'w').write("86182  # outside author, next release first item (Captain 10 Dec ~13:26); out when merged\ntag:crall  # 39 pre-cut crall\n16200  # a fix the lane asked for\n")
_rn = L.release_notes(_cr)
check("class note: read per change and per tag from the class file; a line that names no release gets no label",
      _rn.get('86182') == 'next release' and _rn.get('tag:crall') == '39 pre-cut' and _rn.get('16200') == '' and L.release_notes(_cr + '.absent') == {})
check("class note: a class-1 line whose comment does not say 39 never renders 39",
      all('39' not in L.class_note(c) for c in (" outside author, next release first item", " a fix the lane asked for", " L1 front", " first item of the next release")))


# 15 Dec 2026 (the Captain): worker_a is stopped and no longer shown; worker_b shows the slots rr/SLOTS-RETIRED leaves it
check("hosts: by default only worker_b is shown", DEFAULT_SHOWN == ("worker_b",))
check("slots: the retired file's names (comments ignored) leave 16 of worker_b's 32",
      len(L.kept_slots("# L6 half size\n1 2h 2i 2l 2m 2n 2o 5 6 7 8 9 2b 2d 2e 2f  # 15 Dec\n", ("worker_b",))["worker_b"]) == 16)
check("slots: no retired file keeps all 32", len(L.kept_slots("", ("worker_b",))["worker_b"]) == 32)
check("cores: the fallback, when no host has reported, is 48", DEFAULT_CORES == 48)
# 21 Dec 2026 (the Captain: the page did not follow the machine's size): the host's own count, kept by evlog from rowscan
kvdb = sqlite3.connect(":memory:")
check("cores: no kv table -> the fallback", L.host_cores(kvdb, "worker_b", 48) == 48)
kvdb.execute("create table kv (key text primary key, value text, updated_at integer)")
check("cores: no reading for the host -> the fallback", L.host_cores(kvdb, "worker_b", 48) == 48)
kvdb.execute("insert into kv values ('host.cores.worker_b', '96', 0)")
check("cores: a 96-core host reads 96", L.host_cores(kvdb, "worker_b", 48) == 96)
kvdb.execute("update kv set value='48' where key='host.cores.worker_b'")
check("cores: back at 48 cores it reads 48, without a code change", L.host_cores(kvdb, "worker_b", 96) == 48)
kvdb.execute("update kv set value='junk' where key='host.cores.worker_b'")
check("cores: an unreadable value -> the fallback", L.host_cores(kvdb, "worker_b", 48) == 48)
kvdb.close()
# 23 Dec 2026 (the Captain: "Put the memory use on the live servers html"): the newest reading of the memory sampler
_mt = """2026-12-22T23:40:00Z worker_b HOST mem_total_kb=402653184 mem_avail_kb=300000000 avail_eff_g=250 oom_kill=0 rows=3
2026-12-22T23:40:01Z worker_b ROW tag=l6aa-11111111-n procs=9 cg_cur_kb=8388608 cg_peak_kb=9000000 cg_cpu_usec=5
2026-12-22T23:40:01Z worker_a HOST mem_total_kb=1 mem_avail_kb=1 avail_eff_g=1 oom_kill=9
2026-12-22T23:41:00Z worker_b HOST mem_total_kb=402653184 mem_avail_kb=290000000 avail_eff_g=241 oom_kill=2 rows=4
2026-12-22T23:41:02Z worker_b ROW tag=l6bb-22222222-m procs=5 cg_cur_kb=4194304 cg_peak_kb=4194304 cg_cpu_usec=9
2026-12-22T23:44:00Z worker_b ROW tag=l6cc-33333333-2 procs=5 cg_cur_kb=1048576 cg_peak_kb=1048576 cg_cpu_usec=9
"""
_mh, _mr = L.parse_mem(_mt)
check("memory: the newest HOST line of worker_b (not worker_a's), total from mem_total_kb, free is avail_eff_g, kills",
      _mh is not None and round(_mh['total_g']) == 384 and _mh['free_g'] == 241 and _mh['oom'] == 2)
check("memory: rows are those of the newest sample only, within 90 s of it, in GB",
      _mr == {'l6bb-22222222-m': 4.0})
check("memory: no HOST line -> nothing", L.parse_mem("2026-12-22T23:40:01Z worker_b ROW tag=x cg_cur_kb=1\n") == (None, {}))
check("memory: an unreadable log -> nothing", L.read_mem("/nonexistent/mem-samples.log") == (None, {}))
check("memory: the colour step by share in use", [L.mem_heat(fr, 100) for fr in (60, 40, 20, 10, 2, -5)] == [1, 2, 3, 4, 5, 5] and L.mem_heat(None, 100) == 1)
# 23 Dec 2026 (the Captain: "make sure you mark slots doing drafts clearly in the live view")
_hs = L.host_summary({'slots': {'a': {'draft': True}, 'b': {'draft': False}, 'c': {}}, 'load5': 1.0, 'disk_free_gb': 1.0, 'age': 1}, 21)
check("drafts: the server line counts the slots running a draft's tests", _hs.startswith("3 of 21 slots running (1 of them a draft's tests)"))
_hs = L.host_summary({'slots': {'a': {}}, 'load5': 1.0, 'disk_free_gb': 1.0, 'age': 1}, 21)
check("drafts: no draft running, no draft words", _hs.startswith("1 of 21 slots running") and 'draft' not in _hs)
print("\n%d checks, %d failed" % (len(ran), len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
    sys.exit(1)
print("all passed")
