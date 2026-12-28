# How git and CI/CD must change for agentic coding

28 December 2026 · the build-train session, for the operator · research paper, version 1.0

The plan that follows from it is `IMPLEMENTATION-PLAN.md` in this folder. The PDF export is omitted from this edition.

## Summary

At 20 to 30 changes an hour, no arrangement in which each change waits for the whole test suite can keep up. The answer that we and every published account reached in 2026 is the same: a change waits minutes for the tests it can affect, the whole suite runs on main afterwards, and the work shifts to finding and repairing a break fast.

- **The arithmetic is decisive.** A 90-minute suite at 25 changes an hour means a serial queue lands 16 a day, and a speculative queue or a batch must be 38 deep. At a 5% failure rate a chain that deep holds 14% of the time.
- **The industry changed its guarantee this year.** Anthropic went from 2,500 to over 30,000 merged changes a day and gave up the merge-queue lock for post-merge testing. Uber now states that main can be broken and advances a verified pointer behind it. OpenAI runs minimal blocking gates.
- **Our train made the change on 12 December.** Landings on main went from about 50 a day to 570 on 26 December, on one build machine. A change now takes a median of 0.7 hours from opened to merged, against 2.85 hours from last commit to merged in the first week of December.
- **The machine is no longer our constraint.** Waiting for a slot is 0 minutes. The time now goes to rework after ready (42% of pull-request hours), to holds that wait for a ruling (393 hours standing on 22 signed changes) and to main’s own red hours.
- **Git needs four new behaviours, not a replacement.** At our size git’s storage is fine. Its model is not: a commit id that changes on every rebase, conflicts that wait for a person, one pointer for both newest and good, and the pull request as the only door.
- **CI/CD becomes a control loop.** Of ten changes the evidence supports, our train has made three in full and four in part. The largest gaps are a verified pointer, a machine that names a culprit and reverts it, and caches keyed on content.

### What to do next

1. Rule on classes of change, with a default and a time limit, so that a signed change does not wait for a person.
2. Break down the rework after ready, then cap it.
3. Trial the content-keyed compile cache on one slot, and extend the same key to test evidence.
4. Add the verified pointer and a culprit search, and put the revert-first question to the operator.

## The shift: the pipeline, not the author, now sets the pace

CI/CD was built around one unstated limit: a person writes a few changes a day. In 2026 that limit went away, and every first-hand account published this year reports the same result. Writing code stopped being the constraint. Testing and landing it became the constraint.

| Who | What rose | What broke | What they changed |
| --- | --- | --- | --- |
| [Anthropic, CI](https://claude.com/resources/articles/agentic-coding-is-straining-ci-heres-how-we-scaled-test-impact-analysis-at-anthropic) (Sept 2026) | Code shipped per engineer about 8 times, tests 10 times, CI jobs 25 times in six months | The test-selection service fell behind the queue. Three patches lasted 70 days, 29 days and under a day | Rebuilt selection as a stateless service. Lesson stated: plan for 25 times the load within two quarters |
| [Anthropic, source control](https://www.anthropic.com/research/redesigning-source-control) (Oct 2026) | Merged changes from about 2,500 a day in May to over 30,000 in September | Several hundred git mirrors, stale snapshots, 25 million CI checkouts a day | Replaced git with a server-side system, Scion. Gave up the merge-queue lock for post-merge and pre-deploy testing |
| [OpenAI, git hosting](https://openai.com/index/scaling-git-at-openai/) (Nov 2026) | Parallel agent branches, pushes and fetches | Push and merge reliability at times under 90% | A new git backend, Pando, with per-branch coordination. The git client is unchanged |
| [OpenAI, harness engineering](https://openai.com/en/index/harness-engineering/) (Feb 2026) | 1,500 pull requests in five months from three engineers | Human review and blocking gates | Minimal blocking merge gates, agent-to-agent review, flaky tests re-run later |
| [Uber, SubmitQueue](https://finance.biggo.com/news/d6b65eaa9f1e5e48) (2026, a secondary write-up of a talk) | Land requests from 90 to 130 an hour, January to March | Wait to land from 30 minutes to 3 to 4 hours | Dropped weak conflict edges, landed first and validated after. Peak about 300 an hour |
| [Linear](https://runtimewire.com/article/linear-reworks-ci-ai-coding-verification-bottleneck) (Sept 2026, secondary) | Test suite nearly four times larger in 2026 | CI cost | Halved runner time per test |

Three structural changes sit under these accounts.

**Tests are now generated with the code.** An agent that writes a change also writes its tests, so the suite grows with the merge count, not with headcount. In our product repo the test files that carry their date in the name went from 467 written in November to 1,151 in December. Main now holds about 41,000 Rust test functions and 45,000 Dart test calls (counted by pattern on 28 December, approximate). Test files outnumber other Rust source files, 3,717 to 2,957.

**The guarantee changed.** The 2019 standard was that every commit on main passed every check before it landed ([Uber, EuroSys 2019](https://eng.uber.com/research/keeping-master-green-at-scale)). Under agent load Uber now states “main can now be broken” and advances a separate verified pointer after landing. Anthropic writes that it could not “effectively replicate the industry standard of a global repository lock on the merge queue”. OpenAI’s rule is “corrections are cheap, and waiting is expensive”.

**Most teams have not made the change yet.** [Mergify’s report](https://mergify.com/blog/state-of-merge-queues-2026) on 153,000 merges across 160 teams found 94% of private merges still pass a queue one at a time. A strictly serial queue with a 30-minute check lands 48 changes a day. The [2025 DORA report](https://research.google/pubs/dora-2025-state-of-ai-assisted-software-development-report/), from nearly 5,000 respondents, describes AI as an amplifier of whatever delivery system it meets.

|  | Human-paced CI/CD | Agent-paced CI/CD |
| --- | --- | --- |
| What sets the pace | The author | The pipeline |
| Arrival | A few changes per engineer a day | One every 2 to 3 minutes, around the clock |
| What a change waits for | The whole suite | The tests it can affect, in minutes |
| Where the whole suite runs | On every change | On the branch tip, on a clock |
| Guarantee | Every commit on main is green | Main may break. A verified pointer follows it |
| Answer to a red | Block the author | Name the culprit, then revert or fix forward by machine |
| Review | A person reads each change | Agents read each change. People rule on risk classes |
| Scarce resource | Engineer hours | Machine hours and queue minutes |

## The arithmetic: why a full test run per change cannot work at this rate

At 25 changes an hour and a 90-minute suite, no arrangement in which every change waits for a whole run can keep up. The numbers below use the rates in the brief: 20 to 30 pull requests an hour, over 20,000 tests, over 90 minutes a run. Our own train landed 570 changes on 26 December, which is 24 an hour.

| Design | What it can land | Why it fails at 25 an hour |
| --- | --- | --- |
| Serial queue, one whole run per change | 0.67 an hour, 16 a day | Arrivals are 37 times the service rate. The queue grows by 24 changes every hour |
| Parallel runs, one whole run per change, merge when green | 25 an hour, with 38 whole runs in flight at all times | Each result is 90 minutes old when it arrives. Main has moved by about 37 merges, so the run tested a tree that no longer exists |
| Speculative queue, each change tested on top of those ahead | 25 an hour only if every change ahead passes | The chain is 38 deep. It holds with probability (1 - p) to the power 38 |
| Batches of 38 in one run | 25 an hour only if the batch passes | Same probability. One culprit costs about 5 more runs to bisect: 8 hours |

The speculative and batch rows rest on one formula. With p the chance that one change fails the suite, and n the depth of the chain or the size of the batch:

```latex
P(\text{chain holds}) = (1 - p)^{n}, \qquad n = \lambda \cdot T = 25\,\text{h}^{-1} \times 1.5\,\text{h} \approx 38
```

At p = 2% the chain holds 46% of the time. At 5% it holds 14%. At 10% it holds 2%. Our rows ended with a failed step 9 to 19 times in 100 in December, and [Mergify’s 2026 report](https://mergify.com/blog/state-of-merge-queues-2026) puts the broken-main rate of private repositories at 5.1% of merges. So at our depth, strict speculation throws most of its work away.

Three things follow, and the rest of this paper builds on them.

- **The blocking check must take minutes, not the suite’s 90.** The depth n is arrival rate times check time. Only a shorter check makes n small enough for a queue or a batch to hold.
- **The whole suite must leave the merge path.** It runs on the branch tip after merges, on a clock, with a way to name the culprit and revert it.
- **A flaky test costs more as volume rises.** A test that fails once in 200 runs stops a queue weekly at 40 batches a day and daily at 120 ([Tian Pan, July 2026](https://tianpan.co/blog/2026-07-02-the-merge-queue-is-the-new-bottleneck)). The flake did not change. The exposure did.

## Our build train today: 570 landings in a day on one machine

Since 12 December the train has run on the agent-paced model, and landings rose about tenfold in two weeks. A change now waits a median of 26 minutes for its tests. The whole suite no longer stands between a change and main.

![Landings on main went from about 50 a day to 570 in two weeks](figures/landings-per-day.png)

*Figure 1. Changes landed on main per day (UTC), first-parent commits. Source: `git log --first-parent` on main of the product repo, 21 Nov to 27 Dec 2026, read 23:50Z on 27 Dec.*

The train tests each pushed commit of a pull request as rows on one build machine. A signer grades the rows in rounds of about 3 minutes, and two merge loops land what it signs. Nobody merges by hand, and GitHub’s own CI is off.

| Measure | Value | Window |
| --- | --- | --- |
| Changes merged | 380 | 24 h to 23:51Z on 27 Dec |
| Opened to merged | median 0.7 h, p90 3.9 h | The same 24 h |
| Last commit to merged, before the change | median 2.85 h | 1 to 6 Dec |
| Rows at the merged commit | median 2 | The same 24 h |
| Build-hours per merge | 1.0 (2.3 at 09:05Z on 12 Dec) | 1 h to 23:54Z on 27 Dec |
| Machine in use | 29% of slots, 35% of processors | The same hour |
| Wait for a slot | 0 min at the median and at p90 | The same hour |
| Reverts on main, by commit title | 2 of 4,504 commits | 1 to 27 Dec |

### What blocks a merge, and what moved off the merge path

| Blocks the merge, per change | Runs after landing, or on a clock |
| --- | --- |
| Rustfmt and Flutter analyze | The whole suite: daily on GitHub runners, and on the train only for a release’s final cut |
| The named tests of the changed crates and files | Clippy: one rolling row at main’s newest tip |
| The gates the change’s own paths select | Feature variants, the API-only build and 19 slow gates |
| A build of the merge tree and the migration-order check | The merged-tree compile check, off since 12 Dec |
|  | Doc citation re-pointing: once, at the release cut |

A moved check still runs per change when the change edits that check’s own files.

### The nets behind a landing

- **Main’s tip check** compiles and tests the newest main about once an hour on a second machine.
- **The pair watcher** runs after a merge that shares a Rust file with an earlier merge. It runs both sides’ tests on main’s tip, at most 48 rows a day. It reports and never gates.
- **The inherited-red waiver.** The signer does not refuse a change for a red that its base branch also has. One red on main does not stop every change behind it.
- **Red fixes start first**, at most three rows ahead of the queue.
- **A release cut is refused** while any slow check is red, missing or not run.

### Where a change’s time goes now

Share of pull-request hours from opened to merged, over the 380 merges of the last 24 hours:

| Stage | Median | p90 | Share of PR-hours |
| --- | --- | --- | --- |
| Draft | 0 min | 0 min | 5% |
| Rework after ready | 0 min | 113 min | 42% |
| To first row | 1 min | 9 min | 3% |
| Rows run | 26 min | 70 min | 32% |
| To signed | 3 min | 9 min | 5% |
| To merged | 2 min | 19 min | 13% |

The machine is no longer the constraint. Five costs remain.

- **Rework.** 42% of pull-request hours pass between ready and the commit that finally merges.
- **Decisions.** At 23:51Z, 22 signed changes stood on hold for 393 pull-request hours. Each waited for a reader, a landing order or a person’s ruling.
- **Main’s own reds.** In the 24 hours to 16:04Z on 23 December, main’s chat tests were red for 12.0 hours. A new red was seen 28 to 153 minutes after its merge and cleared 39 to 201 minutes later.
- **Compile, not test.** A fresh worktree stamps every file with the checkout time, so a row’s first cargo step rebuilds about 77 crates. That step held 42% of build hours on 14 December.
- **Proof rows before a pull request exists.** In the last hour 71% of row-hours went to rows with no pull request: lanes proving commits before they open them.

## How we use git today, and where git costs us time

We use git as a human team would, at machine rate, and most of the train’s special rules exist to work around that mismatch. The unit of work is still a branch, a pull request and a commit id. Each of the three assumes a person behind it.

### The shape of our use

- **One trunk.** Changes are squash-merged into `main` by the merge loop, pinned to the exact commit the signer graded. The history of main holds 16,493 commits since 5 February 2026. 4,504 landed on its first-parent line in December.
- **One clone per agent, many worktrees.** Each lane is one agent session with its own clone. The six clones on the fleet box hold 51 worktrees. Twelve more lanes work on two other machines.
- **One branch per pull request.** One clone’s remote refs list over 7,600 `PR/` branches.
- **Bundles in place of pushes.** Remote lanes hand finished work over as git bundle files, and one lane opens the pull requests. The hand-over folder holds 7,184 bundles. On 25 December a bundle took a median of 12 minutes to become a pull request from a local lane and 27 from a remote one.
- **State outside git.** Holds are pull-request labels and 81 hold files. Queues are text files. The signer’s receipts are files named by commit id. GitHub’s API is the database, at 5,000 calls an hour.

### Where git itself costs time

| What git does | What it cost us | What we do about it |
| --- | --- | --- |
| A new commit id for any rebase or base merge, even when the diff is the same | Every test result at the old id is void. 250 head moves on 151 pull requests in the last 24 hours. In the first week of December 45.7% of sampled machine time tested commits that were later replaced | The reaper ends rows at a replaced head at once. The signer carries green results across a restack when the patch is equal and the base’s movement misses the tested crates |
| Line-based merges of files that many changes append to | One shared log file caused 6 rebase cycles in 90 minutes, each voiding its rows. GitHub does not run the `merge=union` driver | The lines go in the pull-request body and are collated once, at the release cut |
| Derived text kept in the tree: citation line numbers, generated pages, migration stamps | Every landing made the next change stale | Regenerated once at the cut. A migration-order guard runs at the merge |
| A clean textual merge of two changes that break each other | On 17 December two changes, each green alone, broke main together. A 7-day replay found about 16 such paired merges a day | The pair watcher tests both sides on main’s tip after the landing |
| A conflict needs its author | 6 of 33 ready changes conflict with main now. On 26 December 37 of 123 open changes clashed | The launcher skips a conflicting head. The owning lane rebases |
| A checkout stamps files with the checkout time | Cargo judges freshness by file time, so each fresh worktree rebuilds about 77 crates | Untried: a compile cache keyed on content |
| Worktrees share whatever the build tool shares | Two worktrees with one build folder ran each other’s code with no error (25 December) | One build folder per worktree |
| The pull request is the only door to testing | Lanes prove commits before a pull request exists: 71% of row-hours in the last hour. One lane opens every pull request, and about 25 finished heads waited for it on 28 December | A second lane now opens and starts proof rows |
| The queue assumes it is the only writer of main | One hand merge on main stops the merge loop | The rule that nobody merges by hand |
| GitHub’s pull ref can lag the branch | Three signed changes could not be fetched at their head on 24 December | The merge scripts fetch the head branch instead |

The pattern in the right-hand column is the finding. Each fix either moves derived data out of the tree, re-attaches evidence that git threw away, or checks after landing what git’s merge could not see.

## How git needs to change for agentic coding

Git’s storage holds up at our size. Git’s model of work does not. Seven assumptions in git were true for people and are false for agents, and the systems built in 2026 each drop some of them.

| Git assumes | Agents need | Who has built it | Our position |
| --- | --- | --- | --- |
| **A commit id is the identity of a change.** Rebase it and it is a new thing | An identity that survives a rebase, and test evidence keyed to content, not to the commit id | [Jujutsu](https://github.com/jj-vcs/jj) gives every change a change id that stays when the commit is rewritten | Partly worked around: the signer’s restack credit compares patch ids. It covers plain cargo test steps only |
| **A conflict stops the work** until a person resolves it | A conflict stored as data, rebased by the server, resolved by a machine | Jujutsu stores conflicts inside commits. In [Scion](https://www.anthropic.com/research/redesigning-source-control) commits, merges and rebases happen on the server, and a model fixes conflicts “faster than humans can even identify them” | Not done. A conflicting change waits for its lane. [27.67% of 107,000 agent pull requests](https://arxiv.org/abs/2604.03551) conflicted with their base in one study |
| **A clean textual merge is a correct merge** | A check of meaning after the merge: compile and affected tests on the merged tree | Uber scores overlap between changes and validates after landing | Done after the fact: the pair watcher and main’s tip check |
| **Every client holds the whole repository** and works offline | Clients that are always online and ask the server for a diff, a file or a rebase | Scion: no full copy anywhere, sparse working copies, CI jobs that need no checkout. [Pando](https://openai.com/index/scaling-git-at-openai/) keeps the git client and rebuilds the server | Not needed yet. Our pack is 1.58 GiB and 50,000 files |
| **All ref updates pass one ordered point** | Unrelated branches that update in parallel | Pando orders updates per branch. Scion moves a ref with one compare-and-swap and discourages refs other than main and releases | Felt only as GitHub API limits and a lagging pull ref |
| **One pointer, `main`, means both newest and good** | Two pointers: what has landed, and the newest commit proven green | Uber’s verified main. Google’s green head | Not done. Lanes branch from whatever main is, red or not |
| **The pull request is the unit of collaboration**, written for a human reader | A change record that carries its own proof: who made it, from what instruction, which tests ran | Scion’s changesets with a review tool that separates comment-only changes from logic changes. [Proposals](https://nmbr7.github.io/notes/programming/agent-native-version-control/) for sessions that bundle goal, diff and validation | Rebuilt outside git: receipts, hold files, labels and bundles |

### What this means at our scale

We land about 500 changes a day. Anthropic reports 30,000. The published advice for teams below that scale is that ordinary git still fits ([Better Stack’s review](https://betterstack.com/community/guides/ai/agent-version-control/)), and our measurements agree for storage and transport. We do not need a new version control system. We need four behaviours on top of the one we have.

1. **Evidence keyed to content.** A test result belongs to the inputs it read: the files of the crates it built and ran. A rebase that does not touch those inputs keeps the result. This generalises the restack credit from one step type to all of them, and it is the same idea as a content-keyed compile cache.
2. **The train rebases, not the lane.** When main moves under a signed change and the merge is clean, the train lands it. When the merge conflicts, a machine attempts the resolution and the change’s own tests judge it. A lane is asked only when that fails.
3. **Two pointers.** `main` is what has landed. A second ref, moved only by the tip check, is the newest main that compiled and passed its checks. Lanes start work from the second.
4. **A door that is not a pull request.** A finished commit becomes a tested change the moment a lane hands it over. The pull request is created at signing, as the record. Today 7,184 bundle files and one lane’s attention stand in for this.

### Further out

Two ideas are published but unproven. The first stores code as a syntax graph and merges at that level, so that two edits to one function are compared by meaning ([O’Reilly Radar, November 2026](https://www.oreilly.com/radar/why-git-needs-help-moving-from-files-to-systems-for-source-control)). The second keeps the agent’s reasoning and failed attempts beside the change, so the next agent does not repeat them. Neither has a production account with numbers. Both should be watched, not built.

## How CI/CD needs to change for agentic coding

CI/CD stops being a gate that proves each change and becomes a control loop that keeps main’s broken time short. The old question was whether a change is good. The new questions are how soon a break is seen and how soon it is gone.

![A change lands in minutes; the whole suite follows and moves a verified pointer](figures/agent-paced-pipeline.png)

*Figure 2. The agent-paced pipeline: 8 steps, one loop.*

The agent-paced pipeline. Only the top row stands between a change and main.\
A change is handed in · one every 2 to 3 minutes, · its tests written with it\
Pre-merge check · the tests it can affect, · in minutes, not 90\
Land on main · at the exact graded commit; · main may be red for a while\
Post-merge checks · tip check and pair watch, · whole suite on a clock\
Verified pointer moves · newest main proven green; · lanes start work from it\
Release cut · taken at the verified · pointer, never at a red\
Name the culprit · search the merges since · the last green, by machine\
Revert or fix forward · inside a set time limit, · without waiting for a person\
green\
red\
a revert lands like any other change

A change waits only for the top row. Everything slow runs on main’s tip and moves the verified pointer. A red goes to a machine that names the culprit and reverts it.

### Ten changes, the evidence for each, and where our train stands

| Change | Evidence | Our train |
| --- | --- | --- |
| **1. Tier every check**: before the merge, at the merge, after the merge | Google limits presubmit to fast, reliable tests of the changed project and runs the rest after submit. A change that passes presubmit has a 95%+ chance of passing the rest ([Software Engineering at Google, ch. 23](https://abseil.io/resources/swe-book/html/ch23.html)). The same tiers are the standard advice for agent load ([Tian Pan](https://tianpan.co/blog/2026-07-02-the-merge-queue-is-the-new-bottleneck)) | Done on 12 December |
| **2. Select tests by what a change can reach** | Meta runs a third of the dependent tests and catches over 99.9% of regressions ([Meta](https://engineering.fb.com/2018/11/21/developer-tools/predictive-test-selection/)). Anthropic’s CI rests on a selection service | Done by crate and by file name, with a cap of 60 importing tests. No selector that learns from results |
| **3. Land first, verify after** | Uber’s 95th-percentile wait went back to about 30 minutes at up to 300 landings an hour. Anthropic invested in post-merge and pre-deploy testing in place of a queue lock | Landing first: done. The verified pointer: not done |
| **4. Find the culprit and revert by machine** | Google studied its culprit finder on over 13,000 test breakages. Scion’s API serves automated bisect and revert pipelines. Uber still pages a person, and the write-up names that as its limit | Half done. Scripts name the first merge after the last green and a revert-due time. The revert is by hand. Detection lagged 28 to 153 minutes on 23 December |
| **5. Treat a flaky or load-sensitive test as a queue fault** | At volume, a test that fails once in 200 runs stops a queue every day (Tian Pan) | A timing test moved to a dedicated runner. Reds under high load are re-run alone. No per-test reliability record |
| **6. Batch and speculate only where the check is short. Let independent changes pass each other** | The formula above. Uber dropped weak conflict edges and went from about 160 to nearly 250 landings an hour | No queue lock, so nothing to batch. Order between changes that share files is kept by hand, in hold files |
| **7. Build once and reuse by content** | Our own trial on 14 December: with a content-keyed compile cache the next commit built in 343 s, 70 of 94 crates from the cache, against 520 s | Not installed |
| **8. Budget the agents**: admission and retries | Uber turns away expensive changes at peak hours. Tian Pan proposes two queue entries per change, then escalation | One build per head, one quick row for a draft, a launch budget per change. Rework is still 42% of pull-request hours |
| **9. Move review to agents. People rule on classes of risk** | OpenAI: “Humans may review pull requests, but aren’t required to.” Scion’s review tool states approval rules by kind of change | Agent readers on each change. People still rule one change at a time: 393 pull-request hours of holds on 22 signed changes |
| **10. Size for the growth of the suite, not of the team** | Anthropic: assume 25 times the load within two quarters. Linear’s suite nearly quadrupled in a year | Our daily storage-API job grew from 305 to 321 test files in a week, and its limit went from 180 to 240 minutes |

### What to measure

The measures change with the model. Pass rate per change matters less. Six numbers describe an agent-paced pipeline.

- Arrival rate against landing rate, per hour.
- Minutes a change waits from ready to landed, median and p90.
- Hours a day that main is red.
- Minutes from a bad landing to its detection, and from detection to repair.
- Machine-hours per landing.
- The share of machine time spent on commits that landed.

## Where we stand against published practice

Our train is ahead of most teams, level with the frontier on principle, and behind it on automation. It made the central change in one day, on 12 December, on the operator’s orders. What it has not done is replace the people and agents who now stand where the tests used to.

**Ahead of most teams.** 94% of private merges in Mergify’s sample still pass a queue one at a time. We have no queue lock, a per-change check of minutes, the whole suite off the merge path, automatic merges at the exact graded commit, and a waiver for reds the base already has.

**Level with the frontier.** Anthropic, OpenAI and Uber each reached the same three decisions this year: test only what a change can affect, land before the slow checks, and accept that main may break. We reached them from our own measurements, and landings rose from about 50 a day to 570.

**Behind the frontier.**

- No verified pointer. A lane cannot tell a green main from a red one when it starts work.
- No machine that names a culprit and reverts it. December has 2 reverts by title in 4,504 commits on main: reds are fixed forward, by lanes, in hours.
- No test evidence or compile cache keyed on content. Each new commit id starts from nothing unless one of the signer’s two credits applies.
- No per-test record of reliability. A red is sorted into real, inherited or machine by reading logs.
- No selector that learns which tests a change breaks. Selection is by crate and file name.

**The price we pay for speed.** The operator accepted a small loss of checking for more landings, with the daily whole run as the net. The price is visible: main’s chat tests were red for 12.0 of 24 hours on 23 December, and two changes that were each green broke main together on 17 December. Published practice says this price is normal for the model. It also says the answer is faster detection and repair, not a return to the gate.

## Recommendations for the build train, ranked by the hours at stake

The largest pools of waiting time are no longer on the build machine. They are decisions, rework and main’s red hours, in that order. Each row gives the measured pool a change draws on. A saving is stated only where a trial measured one. Every other row is a hypothesis, and its first step is a replay on the record.

| Rank | Change | Pool it draws on, measured | First step | Whose decision |
| --- | --- | --- | --- | --- |
| 1 | **Rule on classes of change, not on each change.** A hold gets a class, a default and a time limit. A change in a class that cannot lose data or widen access lands first and is checked on main the same day | 393 pull-request hours standing on 22 signed changes at 23:51Z on 27 December. 71 more among the day’s 380 merges | Sort the last 7 days of holds by what each waited for. Name the classes that cover most hours | The operator and the observer |
| 2 | **Cut rework after ready.** Give a lane every reason its change is refused in one answer. Cap the heads a change may push after ready, then escalate | 275 pull-request hours a day, 42% of the total | Break down why heads were replaced after ready over one day: a red, a conflict, a base move, a reader’s finding | The XO, with lane 9 for the signer’s answer |
| 3 | **A compile cache keyed on content.** The same idea for test evidence: a result belongs to the inputs it read, so a rebase that misses them keeps it | Rows run: 212 pull-request hours a day. A row’s first cargo step held 42% of build hours. The 14 December trial built the next commit in 343 s against 520 s | A one-slot trial on the build machine, after the twin tests the trial plan names | The observer reviews. Lane 6 owns the slot files |
| 4 | **A verified pointer, a culprit finder and a revert inside a time limit.** The tip check moves a second ref to the newest green main. A red starts a search of the merges since that ref | Main’s chat tests red 12.0 h of 24 on 23 December. Detection 28 to 153 minutes after the merge. Repair 39 to 201 minutes after detection | Re-run the lag measure over the last 5 days. Replay a search over the reds it lists and count how many one machine pass would have named | The operator: revert first, or fix forward as now |
| 5 | **The train rebases, not the lane.** A clean rebase of a signed change is landed without a new push. A conflict is first tried by a machine and judged by the change’s own tests | 6 of 33 ready changes conflict now. 37 of 123 open changes clashed on 26 December. Hours not measured | Count the pull-request hours conflicting changes waited over 5 days | The observer. The merge loops are lanes 6 and 9’s |
| 6 | **A door that is not a pull request.** A handed-over commit is tested as a change at once, and its results follow it into the pull request | 71% of row-hours in one hour went to rows with no pull request. A bundle takes 12 to 27 minutes to become a pull request | Measure how many proof rows are at the commit that later became a pull-request head, where the signer already credits them | The XO and lane 6 |
| 7 | **A reliability record for every test.** Each test’s pass and fail history by commit and by machine load | Rows with a failed step: 18.6 in 100 in the last hour. The share that is flaky is not known | Build the record from the row logs. No test is skipped or retried on its strength without the operator’s word | The observer for the record. The operator for any use of it at the merge bar |
| 8 | **Shard and select the daily whole run before it outgrows its clock** | 1,151 dated test files were added in December against 467 in November. One daily job’s limit went from 180 to 240 minutes in a week | Plot each daily job’s minutes by day and extend the line 30 days | The optimiser |

Rows 1 and 2 change no test and no machine. They are the largest, and they are about how people and agents decide. Rows 3 to 6 are the four git behaviours of the section above. Nothing here adds a check that a change must pass before it lands.

## Open questions and what is not verified

**For the operator to decide**

- [ ] When main goes red, does a machine revert the culprit inside a time limit, or do lanes fix forward as now?
- [ ] May a per-test reliability record ever be used to set a red aside at the merge bar? The standing rule says no test is skipped, retried or quarantined to make a change pass.
- [ ] Which classes of change may land first and be checked on main the same day without a ruling each time?

**Not verified in this paper**

- The brief’s figures of 20,000 tests and 90 minutes were not re-measured. The test counts here are pattern counts on main and are approximate. The whole-suite row took 105 to 115 minutes by the train’s README of 9 December.
- Main’s red hours and detection lag were last measured on 23 December and were not re-run.
- The split of failed steps into real, inherited and machine was last made on 12 December. The flaky share is not known.
- Why heads are replaced after ready was not broken down. The 42% is the size of the pool, not of any one cause.
- The 71% of row-hours without a pull request is one hour’s reading. How many of those rows are later credited to a pull request was not measured.
- How many of the 250 head moves were base moves with an unchanged patch was not measured.
- Whether the one-slot compile-cache trial has run on the build machine since 14 December was not checked.
- Branch and ref counts are from one clone as last fetched.
- No dollar cost per landing was computed.

**Limits of the outside sources**

- Uber’s 2026 figures come from a secondary write-up of a conference talk. The recording was not retrieved.
- Linear’s figures come from secondary coverage that was only partly readable.
- Mergify sells a merge queue. Its finding that AI-assisted changes break main half as often as others covers only tools that stamp their commits.
- Anthropic’s and OpenAI’s figures are self-reported. Anthropic lands about 60 times as many changes a day as we do.

## Sources

**Opened for this paper, 28 December 2026**

- Anthropic, [Redesigning source control](https://www.anthropic.com/research/redesigning-source-control), 13 October 2026
- Anthropic, [Agentic coding is straining CI. Here’s how we scaled test impact analysis](https://claude.com/resources/articles/agentic-coding-is-straining-ci-heres-how-we-scaled-test-impact-analysis-at-anthropic), 14 September 2026
- OpenAI, [Scaling Git at OpenAI](https://openai.com/index/scaling-git-at-openai/), 2 November 2026
- OpenAI, [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/en/index/harness-engineering/), 11 February 2026
- BigGo, [write-up of Uber’s talk “AI Writes Code Faster Than Uber Can Merge It”](https://finance.biggo.com/news/d6b65eaa9f1e5e48), 9 November 2026 (secondary)
- Uber, [SubmitQueue design site](https://uber.github.io/submitqueue), 2026
- Juloori and others, [CI at Scale: Lean, Green, and Fast](https://arxiv.org/abs/2501.03440), ICSE 2025
- Mergify, [AI-assisted PRs break main half as often as human ones](https://mergify.com/blog/state-of-merge-queues-2026), 27 July 2026
- Tian Pan, [The Merge Queue Is the New Bottleneck](https://tianpan.co/blog/2026-07-02-the-merge-queue-is-the-new-bottleneck), 2 July 2026
- Ogenrwot and Businge, [AgenticFlict: merge conflicts in AI coding agent pull requests](https://arxiv.org/abs/2604.03551), AIware 2026
- Meta, [Predictive test selection](https://engineering.fb.com/2018/11/21/developer-tools/predictive-test-selection/), 2018
- Henderson and others, [Flake Aware Culprit Finding](https://research.google/pubs/flake-aware-culprit-finding/), ICST 2023
- Winters, Manshreck and Wright, [Software Engineering at Google, chapter 23: Continuous Integration](https://abseil.io/resources/swe-book/html/ch23.html), 2020
- Google, [DORA 2025 State of AI-assisted Software Development](https://research.google/pubs/dora-2025-state-of-ai-assisted-software-development-report/), 2025
- Better Stack, [Why AI Coding Agents Change Source Control](https://betterstack.com/community/guides/ai/agent-version-control/), updated 9 November 2026
- Davenport, [Why Git Needs Help: Moving from Files to Systems for Source Control](https://www.oreilly.com/radar/why-git-needs-help-moving-from-files-to-systems-for-source-control), O’Reilly Radar, 12 November 2026
- [Agent Native Version Control](https://nmbr7.github.io/notes/programming/agent-native-version-control/), notes, April 2026
- RuntimeWire, [Linear reworks CI as coding agents make validation the expensive part](https://runtimewire.com/article/linear-reworks-ci-ai-coding-verification-bottleneck), 21 September 2026 (secondary)
- Jujutsu, [README](https://github.com/jj-vcs/jj) and [tutorial](http://docs.jj-vcs.dev/latest/tutorial/)

**Cited from a search result, not opened**

- Ananthanarayanan and others, [Keeping Master Green at Scale](https://eng.uber.com/research/keeping-master-green-at-scale), EuroSys 2019

**Our own record**

- The build-train repo: `README.md`, `docs/STATE-2026-12-12.md`, `docs/MEASURE-TOOLS.md`, `docs/SOURCE-CONTROL.md`, `docs/FULL-RUNS.md` and the first white paper, `docs/whitepaper-2026-12-06/`
- Read-only tools run between 23:49Z and 23:58Z on 27 December 2026: the status page, `pr_flow.py 24`, `train-scorecard.py 1`, the state store’s head moves and row results
- `git log --first-parent` and file counts on main of the product repo, tip `revision-94d80ecb3`, read at 23:50Z on 27 December 2026
