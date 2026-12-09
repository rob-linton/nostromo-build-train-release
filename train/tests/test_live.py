#!/usr/bin/env python3
"""Tests for the live page (train/bin/live.py): the release number, the walk down a stack of changes, the kind rules, the
description cleaner, the grouping of open changes, the GitHub cache, and the page itself. Everything is made-up dicts
and a temp folder: no network, no live store, nothing under ~/train-v3. Run: python3 train/tests/test_live.py"""
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="test-live-")
os.environ["TRAIN_V3_STATE"] = os.path.join(TMP, "state")       # set before the import: live.py reads them once
os.environ["TRAIN_RR"] = os.path.join(TMP, "rr")
os.environ["TRAIN_V3_CACHE"] = os.path.join(TMP, "cache")
for d_ in ("state", "rr", "cache"):
    os.makedirs(os.path.join(TMP, d_))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "bin"))
import live as L   # noqa: E402

fails = []
ran = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    ran.append(name)
    if not cond:
        fails.append(name)


def no_network():
    raise AssertionError("a test asked GitHub")


L.fetch_meta = no_network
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
check("cache: a good read is kept in pr-meta.json", calls == [1] and os.path.exists(os.path.join(L.CACHE, "pr-meta.json")) and e1.get("base") == MAIN and e1.get("head") == "PR/nas-rename")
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
with open(os.path.join(L.CACHE, "pr-meta.json"), "w") as fh:
    fh.write("{ not json")
L._META.update(key=None, cur=None)
check("cache: a broken file reads as empty", L.pr_meta(NOW + 5001)["p"] == {})
check("cache: nothing was written outside the test's cache folder", os.listdir(L.STATE) == [] and sorted(os.listdir(L.CACHE)) == ["pr-meta.json", "pr-titles.json"])
os.remove(os.path.join(L.CACHE, "pr-meta.json"))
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
         "changes": L.change_summary(NOW, opens, ended, known, L.heads_index(known), facts, relno, hour=H)}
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
check("page: the Changes card is there, above the first server card", 'class="card chgs"' in doc and "<span>Changes</span>" in doc and doc.index('class="card chgs"') < doc.index("<span>worker_a</span>"))
check("page: the release tag carries its number", '<span class="tag">release 39</span>' in doc and '<span class="tag">release</span>' not in doc)
check("page: the release priority carries its number", "release 39 (1)" in doc and "release (1)" not in doc)
tiles = [t for t in sh.tags if t[0] == "div" and "slot" in (t[1].get("class") or "").split() and "free" not in (t[1].get("class") or "")]
tips = [t for t in sh.tags if t[0] == "div" and t[1].get("class") == "tip"]
check("page: every busy slot can take keyboard focus", len(tiles) == 4 and all(t[1].get("tabindex") == "0" for t in tiles))
check("page: a note of the page's own for each slot and each waiting change, and no browser title= on a slot", len(tips) == 6 and all(t[1].get("role") == "tooltip" for t in tips) and
      all("title" not in t[1] for t in tiles))
check("page: the queue rows can take focus and carry the note too", len([t for t in sh.tags if t[0] == "tr" and (t[1].get("class") or "").startswith("chg")]) == 2 and 'tr class="chg k-other" tabindex="0"' in doc)
no_ns = re.sub(r"<noscript>.*?</noscript>", "", doc, flags=re.S)
check("page: no whole-page refresh outside <noscript>, and one kept inside it", "http-equiv" not in no_ns and re.search(r'<noscript><meta http-equiv="refresh" content="5"></noscript>', doc) is not None)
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
check("page: each kind is a word on a colour, and the slot's edge carries the kind", all(x in doc for x in ('class="chip kc-fix">fix 39<', 'class="chip kc-plan">plan<', 'class="chip kc-unknown">not known<',
                                                                                                   'class="slot hh2 rel k-fix"', 'class="slot hh2 k-plan"')))
check("page: the four kinds and the nine groups are in the legend, with the caution about titles", all(('kc-%s' % x) in doc for x in ("plan", "fix", "tool", "other")) and
      "so a wrongly titled change can be wrongly coloured" in doc and all(("%d. %s:" % (n + 1, name[:1].upper() + name[1:])) in doc for n, (_, name, _) in enumerate(L.GROUPS)))
check("page: the card's group counts add up to the open total it shows", sum(int(x) for x in re.findall(r'<li[^>]*><b>(\d+)</b>', doc)) == 12 and "The 12 open changes" in doc)
check("page: both dark and light have the four kind colours", L.CSS.count("--kp:") == 2 and L.CSS.count("--ko:") == 2 and "prefers-color-scheme:dark" in L.CSS)
check("page: everything the old page had is still named", all(x in doc for x in ("How to read this page", "Waiting for a slot", "Last hour", "Most recent red runs", "Signed and waiting to merge",
                                                                                   "What is holding the next start here", "Slot colour", "RELEASE FULL RUN", "1/4 checks", "I/O pressure")))
check("page: the legend folds: it is a details element, open by default, with its title as the summary and every entry inside it",
      '<details class="card key" id="howto" open><summary>' in doc and doc.count('id="howto"') == 1
      and doc.index('How to read this page') < doc.index('</summary>') < doc.index('<dl>') and doc.index('</dl></details>') > doc.index('Slot colour'))
check("page: the reader's choice is kept in the browser and put back before the page is drawn and after each update in place",
      "if(localStorage.getItem('live-howto')==='closed') d.open=false;" in doc and "howto(); document.addEventListener('DOMContentLoaded',howto);" in doc
      and "localStorage.setItem('live-howto', d.open ? 'open' : 'closed')" in doc and 'here.innerHTML=m.innerHTML; howto();' in doc)
txt = L.text(d)
check("text view: the summary is at the top, and the release carries its number", txt.split("\n")[3].startswith("CHANGES: 12 open") and "merged  " in txt and "RELEASE 39" in txt
      and "by where each stands: held on purpose 2; signed, waiting to merge 1;" in txt and txt.index("CHANGES:") < txt.index("WORKER_A"))

d = picture(None)
d["meta_age"] = None
doc = L.page(d, 5)
check("page: with no release number the label stays 'release', and nothing breaks", '<span class="tag">release</span>' in doc and "release None" not in doc and "None" not in L.text(d)
      and 'class="chip kc-fix">fix<' in doc and "not known: GitHub has not answered yet" in doc)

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
    (16095, sha("d"), MAIN, 0, "OPEN", "[]", now - 500000, now - 500000, None, now),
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
check("gather: a run with no change number is matched to the open change whose newest commit it runs on", d["hosts"]["worker_a"]["slots"]["i"]["pr"] == 16095)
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
check("gather: the cache went to the cache folder, and the state folder holds only the made-up store", sorted(os.listdir(L.CACHE)) == ["pr-meta.json", "pr-titles.json"] and os.listdir(L.STATE) == ["state.db"])

shutil.rmtree(TMP, ignore_errors=True)
print("\n%d checks, %d failed" % (len(ran), len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
    sys.exit(1)
print("all passed")
