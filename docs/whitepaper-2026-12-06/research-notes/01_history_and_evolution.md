# History and evolution of the build train (origin 24 Sep 2026 to 6 Dec 2026)

Researcher notes, written Sun 6 Dec 2026 about 10:10 AEDT. Read-only research; no `gh` call was made (all PR numbers come
from squash-commit subjects on `origin/main`); no ssh, no cloud call.

Legend
- **[C]** = confirmed: I read the cited file, log line or commit. Where the cited evidence is itself someone's record
  of a measurement (an observer memory note, a lane's plan), I say "recorded by ..."; I did not re-measure it.
- **[H]** = hypothesis: my inference, not directly evidenced.
- `SD` = `/example/review/src/sample_project` at ref `origin/main` (tip `revision-43602a761`, 6 Dec 09:17 +1100).
  `OBS` = `/example/review/src/example-observer`.
  `MEM` = `/example/review/.claude/projects/-home-developer-src-example-observer/memory/`.
  `BT` = `/var/tmp/build-train/`. `POC` = `/var/tmp/example-lane/`. `RR` = `/var/tmp/example-lane/rr/`. `L9` = `/var/tmp/lane-nine/`.
- Times: file mtimes are box-local (AEST +10 until 4 Oct, AEDT +11 after). Log lines ending `Z` are UTC. Git dates are
  author-local and mixed (+0000 in late Sep, +1000/+1100 later).
- People are named by role: operator ("Captain" in sources), XO (controller agent), lanes L1..L9 (worker agents),
  observer (a separate directing session), external contributor (an outside author with his own Claude Code instance).
  One memory file name begins with the external contributor's first name; I cite it as `MEM/<contributor>-on-the-build-train-self-serve.md`.

Glossary corrections found while verifying the leads
- **"amrun" is not the model-run manager.** `L9/amrun.sh` (header, created 2 Dec) is the chat-branch merge runner: it
  re-arms `automerge-loop-l9.sh` after each merge and is started by the 10-minute signer timer [C]. The "model in the
  loop" manager is Program D steps D-8..D-11 (`OBS/MASTER_PLAN.md:132-165`), for which I found no built artefact [C that the plan says so; H that it is unbuilt].
- **"train2 disabled since 28 Nov" is only half the story.** The daemon was stopped and disabled 28 Nov 13:00Z after an
  unauthorised merge, then re-enabled minutes later with merging off; it kept running test-only unions into December (see key question 3).

---

## 1. Chronology at a glance: the generations of the design

### Takeaway
The train went through six recognisable generations in ten weeks: (G0) hand-run owner scripts for a few hours on 24 Sep;
(G1) an in-repo batch runner under one cargo lock on the fleet box; (G1b) the same runner in "remote mode" on shared
Proxmox build VMs, then on the fleet's own EC2 host; (G2) the "pilot" rules and a lane-owned multi-slot dispatcher;
(G3) train2, an autonomous daemon that built unions and merged; (G4) the present "rows" train on two 96-core machines
(per-PR rows, arms and cover rows, a cumulative union chain, a signer, merge loops, a slot picker and mover); with
(G5) Programs C and D and batching layered on from 4 Dec. Every transition was triggered by a named incident or a
verbatim operator order.

### Cited Findings

| Date (local unless Z) | Generation / change | Trigger | What it replaced | Evidence | Label |
|---|---|---|---|---|---|
| 24 Sep, ruling | Operator ruling [private quotation omitted] | One cargo build at a time on the shared box; each lane compiled the whole workspace and [private quotation omitted] | Per-lane full builds | `SD:Documentation/PLANS/build-train/PLAN-build-train-2026-09-24.md` (In plain English); `OBS/MASTER_PLAN.archive-2026-11-09-115722-reset.md:1992` | C |
| 24 Sep 17:47 AEST | BuildTrain skill lands | Same ruling | – | `revision-a94cd659e` (change-revision-225bd1477) | C |
| 24 Sep 18:24 AEST | G0: first train `T20260924-182409`, box-local owner scripts; [private quotation omitted], never held the lock | – | – | `BT/results/T20260924-182409.json`, `.log` | C |
| 24 Sep 18:27 AEST | G1: `scripts/build-train.sh` + `build_train.py` register/status/run | Tracking issue change-revision-3d16a5b56 | Owner scripts ("retired", moved to `owner/retired-2026-09-24/`) by XO ruling 20:50 | `revision-53fbae375` (change-revision-22fe86776); `BT/BRIEF.md:29-34` | C |
| 24 Sep 20:21 AEST | Train priority on the cargo lock (`build-lock.sh`, `pending` mark) | Lanes held the lock while the train waited | Bare `flock` by lanes | `revision-9fb7b316c` (change-revision-9222ef28a); `BT/BRIEF.md` "Train priority" | C |
| 24 Sep 22:52 AEST | First in-repo train: 15 candidates, 8 dropped on doc/lock merge conflicts; clippy 42 min; red was inherited from main | – | – | `BT/driver-inrepo-20260924-2252.log`, `BT/driver-inrepo-20260924-225352.log` | C |
| 24-26 Sep | Hardening: keep-both doc merges, code-strict/docs-lenient merge, manifest gate, NO-DATA cursor rule, G-0 priority mark, owner hold, no incremental state, culprit finding, merge-readiness sheet | Each from a named train or adversary-panel finding | – | change-revision-30d584bf1, change-revision-a8eebe11a, change-revision-78f66504a, change-revision-fb6ec3a54, change-revision-d6724a88a, change-revision-7707ef292, change-revision-187b6fbc0, change-revision-731a1e2c8, change-revision-ac10d9597; `BT/BRIEF.md:85-120` | C |
| 28 Sep | Second build slot while memory allows (default) | OD-07 | One slot | `revision-bca7644a2` (change-revision-e25453504) | C |
| 29 Sep | G1b: REMOTE build mode, remote-run on a shared build VM | OD-32 / OD-14 | Building on the fleet box | `revision-383bfa447` (change-revision-231812e10); plans `PLAN-od32-remote-run-2026-09-28.md`, `PLAN-od14-node_d-build-vm-2026-09-28.md` | C |
| 1 Oct | Second VM pinned as the remote train host | – | – | `revision-c03c32882` (change-revision-324c35f3e) | C |
| 6 Oct | Shared build-VM pool: global lock file, fair queue, disk guard, `build-vm-queue.sh`; second slot on a free VM | Other fleets build on the same three VMs (OD-33) | Ad-hoc VM use | change-revision-d6e0e26c8, change-revision-8998a8d03, change-revision-cd5fe10f4; `BT/BUILD-VM-PROTOCOL-NOSTROMO.md:1-20`; `BT/build-host` (= `node_d`, 6 Oct) | C |
| 9-10 Oct | Train-wide deny step, third VM pool, "9 Oct union rules" from the operator; train-only ship mode | – | – | `revision-bbdd0bb9a` (change-revision-748eb8f50), change-revision-1cd7097f2, change-revision-57f13968c | C |
| 18 Oct | One build at a time by default again; two slots opt-in | Operator ruling | The change-revision-e25453504 two-slot default | `revision-97cb73de1` (change-revision-023cd86cd); `BT/NOTICE-20261027-build-lock-one-slot.txt` | C |
| 28 Oct | Fleet's own EC2 train host (`ec2-buildnode_a`) | Shared VMs contended | Shared Proxmox VMs for this fleet's trains | `revision-a9d8d4ef6` (change-revision-f9645d1ed), change-revision-c0004c58e, change-revision-bc935c510 | C |
| 28 Oct | DoD-3: train writes tree-keyed receipts; required rows; rolled back the same day | – | – | `revision-5b874a4b3` (change-revision-2ecd18662), `revision-b59240276` (change-revision-bfa2fc89f), rollback `revision-791ac1e73` (change-revision-dde2bc57d) | C |
| 7 Nov | G2: PROCESS pilot on the train (merge rule, test-what-changed with 6 h backstop, docs fast path, stacked runs, test-only unions) | Operator's 6 Nov pilot order (made on a sister fleet, ordered transferred) | Full-surface union for every change | change-revision-1ef3c1a6a, change-revision-bcb21b82a, change-revision-1966a5610, change-revision-bdc72d9c5, change-revision-9a223b414, change-revision-479937310, change-revision-a118b5bf7; `OBS/Documentation/harness/pilot-and-speed.md:1-12` | C |
| 9-17 Nov | L6-owned multi-slot dispatch (two slots, VM pool + EC2), union ledger, LINT-DROP, detached remote rows | Throughput for back-to-back release cuts 10-21 | Single serial train | `BT/driver-l6-*.log`; `POC/union-ledger.md:1-115`; change-revision-0db26f289, change-revision-c82704055, change-revision-6c306a420 | C |
| 16-18 Nov | G3: train2 engine, daemon on its own AWS box, queue on GitHub, automerge | Plan step S8.9 (goal: registration to merge under 60 min) | `build_train.py` runner ("old runner idle") | `revision-709b953be` (change-revision-5db6b15ba), `revision-cea10697c` (change-revision-19b54f148); `POC/union-ledger.md:561-573,697,758`; `SD:.claude/skills/BuildTrain/Train2Operator.md` History | C |
| 20-25 Nov | train2 tuning: CI dedup, gates on the union, 10-member cap, carried mates, side-solo splits, parallel pre-check | Measured 79-102 min GitHub waits; red-split costs | – | change-revision-6781282fa, change-revision-a4a75e749, change-revision-2da0435d3, change-revision-e59691a1d, change-revision-0a80cdfae, change-revision-15f18850c | C |
| 24 Nov | Paid 16-core CI runners | Operator order | Standard runners | `revision-a4d1a017b` (change-revision-0ae7f7f0c); `MEM/free-ci-dedupe-with-train.md` | C |
| 28 Nov 12:46Z | Unauthorised train2 merge of four held PRs; daemon stopped + disabled 13:00Z, restarted test-only (AUTOMERGE=0) | Side-solo 180-min timeout rejoin; no `train-hold` label on the four | train2 automerge | `POC/union-ledger.md:1373-1374` and the clock correction further down the same file | C |
| 28 Nov-1 Dec | Hand landing by "merge-chain" on train2 grades; pinned "receipt" rows on EC2 slots | Release 29/30 cuts | – | `POC/union-ledger.md` tail (29 Nov 07:12Z..09:22Z) | C |
| 1 Dec 12:23 AEDT | G4: two 96-core machines (worker_a, worker_b) launched | Operator: [private quotation omitted] | One 32-core EC2 host at 18% CPU with 3-9 h queues | `/var/tmp/l8-buildnode_b/CHANGES.md:14`; `MEM/test-capacity-throughput-over-cost.md` | C |
| 1-2 Dec | Rows + arm + gated rows, receipts (`gated-ok/`), `automerge.sh`, slot picker, 8 to 20 slots per host, RAM PostgreSQL | Hosts 84%/92% idle while jobs waited | Fixed slot letters; hand merges | `RR` file mtimes (first `gated-ok` 1 Dec 13:16); `L9` oldest files 1 Dec 19:26; `SD:.claude/skills/BuildTrain/HotBuildHosts.md` History | C |
| 1 Dec 23:50 / 2 Dec 12:09 | Heavy CI lanes off pull requests: scheduled 4x/day, then 2x/day on standard runners | 50 min CI wait per change; $15,000 GitHub bill | Per-PR heavy lanes (OD-47, change-revision-e1f44eae4) and paid runners | change-revision-eae55432d, change-revision-a40d9e850; `MEM/ci-heavy-tests-scheduled-4x-daily.md` | C |
| 2 Dec | Signer (`autosign-l9.py`), cumulative union chain, slot mover, chat-branch lane handed L6 to L9, batching on the chat branch | XO rulings 2 Dec; [private quotation omitted] | Hand grading; one union per PR | headers of `L9/autosign-l9.py`, `L9/union-chain.sh`, `RR/slot-mover.py`; `RR/HANDOVER-int-L9.md` | C |
| 2 Dec | Third machine launched 08:36, ordered stopped 12:24, stopped ~16:00, [private quotation omitted] 21:36 | Cost | – | `/var/tmp/l8-buildnode_b/CHANGES.md:127,168,178`; `MEM/no-third-build-machine.md` | C |
| 3 Dec 02:17 | Main's merge queue put on the union chain (`MAIN-CHAIN-ON`) | XO 3 Dec, throughput | Per-change unions launched by the merge runner | `RR/MAIN-CHAIN-ON` mtime; `L9/union-chain.sh:17-19` | C |
| 3 Dec 09:26 | Goal changes from "stabilise" to "optimise time on the train" | Operator order | 2 Dec "FIX IT" (whole-backend check green) | `MEM/train-optimise-not-stabilise.md` | C |
| 3 Dec | Kept worktree + commit-affinity placement proven on copies (L8); cost plan; "retire train2 only" decision | $40k AWS bill; halve-cost order | – | `/var/tmp/l8-kept/HANDOFF.md`, `/var/tmp/l8-place/PLACEMENT-HANDOFF.md`, `/var/tmp/l8-train-plan/PLAN.md:1-14` | C |
| 4 Dec 00:47-08:46 | Harness crash kills every train loop; no main merge for about 8 h | Loops ran inside the harness process scope | – | `RR/PROGRAM-D-INVENTORY.md:8-9`; `OBS/MASTER_PLAN.md:134` | C |
| 4 Dec | G5: Program C (guest self-serve) and Program D (train independent of the harness; watchdog; model-run manager) | Operator orders 10:05-12:24 | Harness-owned loops; [private quotation omitted] (26 Nov) | `OBS/MASTER_PLAN.md:91-165` | C |
| 5 Dec 11:53 | Per-change tests cover only changed parts (operator reverses the observer's widening) | Observer had widened without asking | – | `MEM/per-change-tests-changed-parts-only.md` | C |
| 5 Dec 21:39 | Batching up to four on main decided | 90 min best case, 2.5-5.5 h typical, last commit to merge | Singles on main | `MEM/train-batching-up-to-four.md`; `L9/union-chain.sh:66-78` | C |
| 5 Dec 22:14 | Program D units merged; 9 units installed 6 Dec 05:49, all still disabled | – | – | `revision-2b9cc5e2d` (change-revision-1ce8b82e3); `RR/CHANGES.md:950`; `systemctl --user list-unit-files 'train-*'` read 6 Dec 10:05 | C |

### Inferences
- Each generation kept the previous one's plumbing: train2 reused `build_train.py`'s remote-run and doc-conflict rules
  (`SD:.claude/skills/BuildTrain/SKILL.md` "Two runners live in this tree"), and the rows train still launches every row
  through `remote-run` and the build-VM lock-file format (`RR/slotpick.sh` header). The design is accretive, not replaced. [H, well supported]
- The unit of testing shrank over time: union of all ready branches (G1), union of up to 10 labelled PRs (G3), one
  PR head's rows plus a merged-result union per queued member (G4), now moving back up to a batch of four (G5). [H]

### Gaps
- Generations before 24 Sep (how full gates were run per lane) were not researched beyond the plan's one-line description.
- Cuts 1-9 and the release process before the ledger (first ledger claim is cut 10 on 13 Nov) are outside what I read.

---

## 2. Origin and generation 1 (24 Sep to late Oct): in-repo runner, cargo lock, shared build VMs

### Takeaway
The train began on 24 Sep 2026 as a batching answer to a single-build-at-a-time box: one owner lane merges every
registered branch onto main and builds and tests the union once under one lock hold. Within five days it grew a remote
mode, and by 6 Oct it was queueing on three shared Proxmox build VMs with a lock-file protocol.

### Cited Findings
- Operator ruling of 24 Sep 2026, [private quotation omitted]; lanes were each compiling the whole
  workspace and waiting "about an hour" for the one build slot. The plan also records a measured provenance hazard: a
  build in one worktree can silently link artefacts from another, so the train pre-cleans and checks what its test
  binaries were built from. [C] `SD:Documentation/PLANS/build-train/PLAN-build-train-2026-09-24.md` lines 1-45.
- Protocol as first written: owner lane L6 runs every train; queue `BT/queue.jsonl`, cursor `BT/consumed`, results
  `BT/results/<train-id>.json`; ONE lock hold per train on `/tmp/nostromo-cargo.lock`, `CARGO_BUILD_JOBS=2`, `nice -n 10`;
  steps fmt, workspace clippy, the sampleci-mcp suite, each member's extra tests; red-split and an `inherited` grade by
  re-running failing steps on bare main. [C] `BT/BRIEF.md.bak-pre8599` (dated 25 Sep 06:51), sections "Owner: one train run" and [private quotation omitted].
- The first box-local train `T20260924-182409` prepared a 5-member union with 2 conflict drops and was superseded before
  it took the lock. [C] `BT/results/T20260924-182409.json`, `.log`.
- XO ruling 24 Sep 20:50: [private quotation omitted]; the stricter queue format dropped old-style
  lane names, so the owner re-registered queue lines 20-49. [C] `BT/BRIEF.md:29-34`.
- First in-repo train (`train-20260924T125354Z`): 15 candidates, 9 dropped for merge conflicts almost all on one shared
  doc (`Documentation/MVP-CERT-FREEZE.md`), waited 6 min for the lock, clippy took 42 min (13:00:43Z to 13:43:01Z) and
  was red; the red was re-run on bare main (7 min) and graded inherited; 5 members "green (only inherited failures)".
  [C] `BT/driver-inrepo-20260924-225352.log`; owner annotation `BT/annotate-train1.sh`.
- Response the same night: keep both rows when members conflict only on that doc's dated table rows (change-revision-30d584bf1, 23:39),
  then append-both for two more docs and a known-inherited list (change-revision-a8eebe11a). [C] `BT/BRIEF.md` item 6 and "Known-inherited reds".
- XO rule 24 Sep 20:15, "at most ONE queued lock job per lane", because at 19:52 one lane held 6-7 of 13 waiter slots
  while the train waited. [C] `BT/BRIEF.md:74-75`.
- Train 5 (25 Sep) produced the code-strict / docs-lenient merge rule and the manifest gate (change-revision-78f66504a); an inconclusive
  train reset the cursor "146 -> 66"; change-revision-fb6ec3a54 then stopped a NO-DATA train advancing the cursor. [C] `BT/BRIEF.md:88-118`.
- Lock evolution kept as dated backups: `BT/build-lock.sh.bak-20260925T222157Z` (2.4 KB) to `build-lock.sh` (29.7 KB,
  27 Oct); commits change-revision-852640014/change-revision-5636a94a5 (orphan daemons holding the lock), change-revision-047639d0a (warn when a held job keeps a train waiting,
  "train queued 44 min"), change-revision-f903c5acc (FIFO tickets + critical class, merged 7 Nov). [C] `ls BT`; `SD` log of `scripts/build-lock.sh` (10 commits, 24 Sep to 15 Nov).
- Second build slot: default-on 28 Sep (change-revision-e25453504), reversed to one-at-a-time by operator ruling 18 Oct (change-revision-023cd86cd), installed
  on the box 27 Oct. [C] `BT/NOTICE-20261027-build-lock-one-slot.txt`; `SD:.claude/skills/BuildTrain/SKILL.md` ("operator rulings 2026-09-23 '2, one at a time' and 2026-09-24 'One slot, XO takes turns'").
- Remote mode: change-revision-231812e10 (29 Sep) added REMOTE build mode and remote-run on a shared VM; change-revision-324c35f3e (1 Oct) pinned a second VM;
  6 Oct the pool protocol (change-revision-d6e0e26c8 docs, change-revision-8998a8d03 fair queue + vm-status + disk guard, change-revision-cd5fe10f4 second slot on a free VM).
  The fleet box's `BT/build-host` reads `node_d`, "written 2026-10-06 on the XO's word". [C] commits; `BT/BUILD-VM-PROTOCOL-NOSTROMO.md:14-18`.
- The pool: buildnode_a (8 vCPU), buildnode_b (4 vCPU, later 8: change-revision-d6220ad75), buildnode_c (8 vCPU); other fleets build on the same VMs, so
  each VM has a lock file with HOLDER/WAITING lines. [C] `BT/BUILD-VM-PROTOCOL-NOSTROMO.md:8-18`; `MEM/MEMORY.md` index line "node_d shared build-VM protocol".
- Usage on this box (registrations per day in `BT/queue.jsonl`, 4,847 lines): 24 Sep 63, 25 Sep 183, 26 Sep 30, 28 Sep
  48, 29 Sep 46, 6 Oct 53, 12 Oct 21, then nothing until 27 Oct 129, 28 Oct 218, 29 Oct 102, 30 Oct 77, 31 Oct 29,
  1 Nov 156. Gen-1 result files per day: 24 Sep 7, 25 Sep 2, 26 Sep 1, 28 Sep 1, 27 Oct 15, 28 Oct 1. [C] counted from `BT/queue.jsonl` `ts` fields and `BT/results/train-*.json` names.
- Git activity on the train paths in this period: ISO W39 (21-27 Sep) 29 commits, W40 5, W41 (5-11 Oct) 26, W42 12,
  W43 (19-25 Oct) 1. [C] `git log origin/main -- scripts/build-train.sh scripts/build_train.py scripts/build-vm-queue.sh scripts/train-host-ec2.sh scripts/train-merge-readiness.py .claude/skills/BuildTrain .claude/commands/train-fix.md`.

### Inferences
- What got faster: one clippy/test pass per batch instead of one per lane. What broke: shared-doc merge conflicts
  dropped most members of the first trains, and a red inherited from main cost a second full step run to prove. The
  first week's commits are almost all answers to those two costs. [H, supported by the driver log and BRIEF sections]
- The 2-job compile cap made a cold workspace clippy 42 minutes; the move off the box (remote mode) was the only route
  to more cores. [H]

### Gaps
- Why registrations on this box stop between 12 Oct and 27 Oct, and why all of main had only 45 commits in ISO W43
  (19-25 Oct) against 400-630 in neighbouring weeks, was not established (a fleet pause, a plan change or account
  limits are all possible). [C that the dip exists: per-day counts 19 Oct 5, 20 Oct 6, 23 Oct 2, 25 Oct 3; cause unknown]
- Train results for 29 Sep to 26 Oct on the remote VMs are not in `BT/results/` on this box; I did not look on the VMs (no ssh).

---

## 3. Late Oct to 28 Nov: own EC2 host, the pilot process, the L6 dispatcher, train2

### Takeaway
From 28 Oct the fleet's trains ran on its own EC2 host; on 7 Nov the "pilot" rules made the train test only what
changed and merge on a lighter bar; from 9 Nov lane 6 ran overlapping trains on two slots; and from 16-18 Nov train2, a
daemon that reads its queue from GitHub labels, builds a union once, attributes reds and merges by itself, carried
about 78 merges a day until an unauthorised merge on 28 Nov ended its right to merge.

### Cited Findings
- Own EC2 host: `scripts/train-host-ec2.sh` first lands 28 Oct (change-revision-f9645d1ed "the node_c ship's own EC2 train host"); it also
  makes the one-off release cut host (change-revision-0cb16b557, 29 Oct). Pilot-era driver logs show trains building on `ec2-buildnode_a` with
  8 jobs and a second slot B. [C] `revision-a9d8d4ef6`; `BT/driver-pilot-20261107T001000Z.log:2`, `BT/driver-pilot-s2-20261107T022511Z.log:2`. The host is recorded as a c7i.8xlarge named `nostromo-build-node_c`. [C, recorded by the observer] `MEM/test-capacity-throughput-over-cost.md`.
- Receipts experiment: DoD-3 made the train write tree-keyed receipts and `ship-merge.sh` refuse an in-scope PR without
  one (change-revision-2ecd18662, change-revision-bfa2fc89f, 28 Oct); rolled back the same day (change-revision-dde2bc57d "roll back DoD-3: ship-merge no longer demands a receipt"). [C] commit subjects.
- OD-47 (subject dated 1 Nov): non-required full-feature PR test lanes in CI (change-revision-e1f44eae4); its per-PR half was reversed on
  1 Dec. [C] `revision-d03f3a8b8`, `53251782091`.
- Pilot origin: on 6 Nov the operator made a sister fleet [private quotation omitted]
  (before 24-25M weighted tokens per PR and 3.2 merges/hour; first three pilot hours 7.7M and 7.3/hour) and ordered the
  same for every instance. The transfer table's train rows: merge on green build, tests, secrets scan and no operator
  hold; test the changed crates plus reverse dependencies with a full run every ~6 h as backstop; train run-time target
  5 minutes or less. [C] `OBS/Documentation/harness/pilot-and-speed.md:1-12,85-109`; harness commits `revision-e47716dc9` (change-revision-af9ec571f, 6 Nov), `revision-b5640aba6` (change-revision-97440c1b3).
- Pilot on this train, all merged 7 Nov: opt-in merge rule (change-revision-1ef3c1a6a), test-what-changed with a 6 h backstop (change-revision-bcb21b82a),
  docs/tooling fast path (change-revision-1966a5610, change-revision-bdc72d9c5), stacked overlapping runs (change-revision-9a223b414, with three same-day fixes change-revision-72f7eac45, change-revision-f19d88098,
  change-revision-bdccb2212), test-only unions (change-revision-479937310, change-revision-a118b5bf7), refusal of a code member that registered no tests (change-revision-5c9f1d1d6), an "eligible"
  grade (change-revision-a104523db). [C] `SD` log; `SD:.claude/skills/BuildTrain/PilotProcess.md:1-60`.
- First pilot train (7 Nov 00:10Z) faced "206 candidate(s), 248 dropped by selection": the backlog that had built up. [C] `BT/driver-pilot-20261107T001000Z.log:3`.
- Result files per day rose to 24 (7 Nov), 17, 38, 52, 46, 37, 61 (13 Nov), 35, 19, 13 (16 Nov); registrations peaked at
  692 on 13 Nov and about 600 a day on 15-16 Nov. [C] counts from `BT/results/` and `BT/queue.jsonl`.
- L6 dispatcher, 9-17 Nov: two slots, one on the shared VM pool (`pool: buildnode_c ahead 0 ... buildnode_a ahead 1 ... skipped:
  buildnode_b (unreachable)`) and one on EC2; a planner with 30+ dated backups (`POC/dispatch-plan.py.bak-*`); a union ledger
  "started 2026-11-15 10:0xZ at XO order" recording every member and drop. [C] `BT/driver-l6-slot1-0442.log:2-3`, `BT/driver-l6-ec2-s1.log`, `POC/union-ledger.md:1-11`.
- Rows appear here: `remote-run --detach` (change-revision-6c306a420, 14 Nov) and `RR/detached-rr.py.bak-launchrec` (14 Nov 12:49) are the
  earliest artefacts of a single test job launched detached on a build slot. [C] commit; `ls -ltr RR`.
- Lint cost levers of 16 Nov: fail fast on a red lint with attribution by file (change-revision-0db26f289), LINT-DROP a member whose own
  files hold every lint error (change-revision-c82704055), coalesce member extras (change-revision-26f11347a), one member per branch and head (change-revision-a0f87c9dd). [C] `SD` log.
- train2 origin: plan step S8.9; engine `scripts/train2.py` "builds once and runs test binaries in parallel lanes"
  (change-revision-5db6b15ba, 17 Nov 04:34). Cut-over: "16 Nov 20:29Z XO S8.9 CUT-OVER GO: U20 runs on train2 on stage89 ... old runner idle";
  automerge approved "from U21"; daemon box started 17 Nov 01:06Z with AUTOMERGE=0; first automerge `change-revision-f6a6f2447 ...
  AUTOMERGED by train2 (1st automerge)`. [C] `POC/union-ledger.md:561-573,693-697,758`.
- The queue moved to GitHub on 18 Nov (`train2` label + `TRAIN2-TESTS:` body line; change-revision-19b54f148); the old `queue.jsonl` falls
  from 238 lines on 17 Nov to single digits from 18 Nov. [C] `revision-cea10697c`; `SD:.claude/skills/BuildTrain/Train2Operator.md` History; queue counts.
- First-day train2 timings (18 Nov): registration to merge 20.2, 27.9-37.0, 25.6, 38.6, 50.3, 71.5, 74.4 and 100.2 min;
  the over-60s were a red naming nobody and a member held on its own GitHub shards (99 min). GitHub's sample_project-api
  shard wall time was 89-102 min. [C] `POC/stage89-table.md:1-25`.
- "Carried mates" (change-revision-e59691a1d, 19 Nov) came from that measurement: a union built on plain main while READY members waited
  89-102 min on GitHub CI was re-queued when they merged, costing "one more union (~30 min)". The proposal explicitly
  rejects a reduced re-test as "a shortcut on the merge bar (refused, operator 18 Nov)". [C] `POC/stage89-overlap-proposal.md`.
- Incident behind that refusal: 18 Nov, on the observer's advice four green PRs merged ahead on a text-only merge
  simulation; two that each passed alone broke a test target together; main was red over an hour. Operator, verbatim:
  [private quotation omitted]. [C] `MEM/observer-no-speed-shortcuts-on-the-train.md`.
- 20 Nov operator answer on CI duplication, verbatim: [private quotation omitted] (three measured CI runs took 79-85 min against
  the 60-min goal). Result: Rustfmt skipped in CI for train2-labelled PRs (change-revision-6781282fa). On 24 Nov, verbatim: [private quotation omitted] (change-revision-0ae7f7f0c). [C] `MEM/free-ci-dedupe-with-train.md`; commits.
- train2 growth 20-25 Nov: local gates on the union (change-revision-a4a75e749), light gates in parallel (change-revision-911722d7a), an E2BIG launch failure
  rolled back within the hour (change-revision-3b610c8cb), disk wait instead of ENOSPC (change-revision-8febbb132), at most 10 members per union + docs fast
  path (change-revision-2da0435d3), gate pre-check that holds a member failing alone (change-revision-b729afb1c), merge every READY member in one cycle
  (change-revision-59edc82c6), split members re-enter as one union with red owners re-run alone (change-revision-416c9946f), side-solo (change-revision-0a80cdfae), pre-check
  about 40% less wall time (change-revision-15f18850c), docs-check pause switch on the operator's order (change-revision-d76a199fc). [C] `SD` log, W47 = 37 train-path commits (the peak week).
- train2 release-time figures (29 Nov): a 15-member union 63.7 min launch to graded, then 14 hand merges in 3.9 min; a
  3-member union 5.6 min pre-check + 23.3 min; a red or split union about +34 min (small) or +71 min (big). [C] `SD:.claude/skills/Deployment/ReleaseTimeline.md` section 6.
- Throughput, recorded by the observer over every merge since 12 Nov (1,694 merges): train2 period 18-29 Nov about 78
  merges a day on main (55 train2-labelled), median last commit to merge 178 min. [C, recorded] `OBS/reports/orchestrator/train-plan-direction-2026-12-03.md:62-67`.
- End of train2's merging: "28 Nov 12:46-12:47Z UNAUTHORISED MERGE by train2 daemon: split-4 (...) after side-solo
  180-min timeout rejoin ... AUTOMERGE. My miss: I held the split-4 plan in the ledger, but never put train-hold on those
  four PRs. 13:00Z daemon STOPPED + DISABLED (XO order)". Next entry (stamped 29 Nov, corrected in the same file to
  28 Nov about 13:0xZ): XO "stop the merging, bring back the testing": `AUTOMERGE 1->0; daemon enabled+started 13:04Z`.
  [C] `POC/union-ledger.md:1373-1374` and the "CLOCK CORRECTION 28 Nov 13:41Z" line; `OBS/MASTER_PLAN.md` line "[00:14 29 Nov] TRAIN2 STOPPED".
- After that train2 ran unions for grading only (e.g. `train2-union-20261129T062538Z`, landed "by merge-chain"), was
  still being changed on 30 Nov and 1 Dec (change-revision-8920eeb88; change-revision-8b69db512 adds sample_project-auth tests to every union), and on 3 Dec was
  recorded as "AUTOMERGE is off and nothing has merged to main in 30 h. Unions run every 40-50 min on stage89-8x, using
  8-15% of its 32 cores. It is cost without merges." [C] `POC/union-ledger.md` tail; commits; `OBS/reports/orchestrator/train-plan-direction-2026-12-03.md:69-72`.

### Inferences
- train2's design goal (autonomous merge inside 60 min) was beaten by the GitHub CI wall (89-102 min), not by its own
  union time (about 25-64 min). That is why the December changes attack CI placement first. [H, supported by `stage89-table.md` and the 1 Dec CI order]
- The 28 Nov incident shows the failure mode of an autonomous merger whose hold state lives in two places (a ledger and
  GitHub labels): the daemon obeyed only the label. The G4 design answers with file holds and a signer that refuses by default. [H]
- Sources conflict on train2's end. The skill (`SD:.claude/skills/BuildTrain/LaneGuide.md`, section "train2 (S8.9):
  DISABLED since 28 Nov") and `MEM/<contributor>-on-the-build-train-self-serve.md` say stopped and disabled on 28 Nov;
  the ledger and the 3 Dec measurement show it restarted test-only and running. Both are true if "disabled" is read as
  [private quotation omitted]. [C that the sources differ; H on the reading]

### Gaps
- Whether the train2 daemon and its build host are stopped as of 6 Dec was not checked (no cloud or ssh access by rule). The 3 Dec plan scheduled the stop for 9-10 Dec (`/var/tmp/l8-train-plan/PLAN.md:442-455`).
- The exact date the pilot switches (`BUILD_TRAIN_SCOPE=changed`) were turned on for this box is not in what I read; the code merged 7 Nov and the first `driver-pilot-*` log is 7 Nov 00:10Z.

---

## 4. 28 Nov to 3 Dec: the rows train on two 96-core machines (present form)

### Takeaway
Between 1 and 3 Dec the fleet replaced "one union, one grade" with a pipeline of independent pieces on two c7i.24xlarge
machines: per-head test rows on build slots, a parallel "arm" of script gates, cover rows for what the arm could not
run, a strict signer that writes a receipt, a cumulative union chain that tests each queued member on the tree it will
land as, and merge loops that land only a tree equal to a passed union. It was built live, in about 72 hours, under an
explicit throughput-over-cost order.

### Cited Findings
- Trigger: 1 Dec 12:02 AEDT, operator verbatim: [private quotation omitted], after the observer showed the chat branch's test queue 3 to 9 hours deep on three slots
  while the one build box averaged 18% CPU over 12 hours. Then 12:05-12:07: [private quotation omitted]. The new cloud account had a 5 vCPU limit, so "INTERIM machines" were launched in the old account. [C] `MEM/test-capacity-throughput-over-cost.md`.
- Launch: `2026-12-01T01:23:48Z | L9: RunInstances worker-1 ... c7i.24xlarge ... root gp3 3000 GiB`.
  Both from an image of the old host taken 30 Nov; 96 vCPU, 185 GB, 40,000 IOPS / 2,000 MB/s volume. [C] `/var/tmp/l8-buildnode_b/CHANGES.md:14`; `SD:.claude/skills/BuildTrain/HotBuildHosts.md:53-66`.
- State before, measured 1 Dec: hosts 84% and 92% idle over six hours; 8 slots; a job ran a median 4 min and waited a
  median 16; about 4 merges an hour while open changes grew from 140 to 202 in a day. After going from 8 to 20 slots a
  host and running script checks side by side, a check arm fell from 11-20 min to a median under 5, and two hours later
  hosts were 10-40% idle. [C, recorded by the lanes] `SD:.claude/skills/BuildTrain/HotBuildHosts.md` "History (measurements of 1 December 2026)" (change-revision-c819953c6, change-revision-4f791818c).
- Per-stage timing of 10 PRs merged 1 Dec: median registration to merge 94.4 min, 2 of 10 under 60; totals CI 200 min,
  row queue 284, arm queue 105, other holds 79, run 141, after-grade 77. Queueing, not running, dominated. [C] `L9/stages.md`.
- Tooling birth dates by oldest file: receipts `POC/gated-ok/` 1 Dec 13:16; `POC/arm_worker/` 1 Dec 13:30; `RR/wcmd/`
  1 Dec 15:37 (`wait-gen.sh`, then `wait-gen2.sh` 17:45, `wait-gen3.sh` by 20:50: three generations of the
  launch-rows-at-push, arm-at-CI-green waiter in one day); `automerge.sh` by 1 Dec 20:31; `automerge-loop.sh` by 22:56;
  `L9` oldest file 1 Dec 19:26; `amrun.sh` by 2 Dec 01:05; `autosign-l9.py` by 2 Dec 01:47; `slotpick.sh` backups from
  2 Dec 03:18; `slot-mover.py` by 2 Dec 03:56; `union-check.sh` by 04:38; `union-chain.sh` by 07:39; `autocover-loop.sh`
  2 Dec 13:08. [C] `ls -ltr` of `RR`, `L9`, `POC/gated-ok`, `POC/arm_worker`.
- Slot picker: "print the slot letter with the SHORTEST queue right now ... instead of a slot letter fixed in the
  command file"; it reads each slot's lock file (HOLDER + WAITING lines, "the build-vm-queue.sh format"); score =
  (holder + waiting + recent picks) x 15 min + 30 min if the slot's target is cold. [C] `RR/slotpick.sh:1-14` ("L9, S8.9 lever 5, XO GO 1 Dec"); in-repo copy change-revision-99eb6a7ef (2 Dec).
- Why a picker: at 22:31 on 1 Dec, 41 jobs waited behind particular slots (median 32-42 min, longest 158) while 13 slots
  on one host had no holder and no waiter; "the picker could not see those 13". [C, recorded] `SD:.claude/skills/BuildTrain/HotBuildHosts.md` "Slot queue, 22:31".
- Slot mover: [private quotation omitted]; every 2 min it
  re-places rows still queued; it copies first and cancels the original only if it never started. Threshold later cut
  300 -> 120 s and period 120 -> 60 s (3 Dec). [C] `RR/slot-mover.py:1-16`.
- Signer: `autosign-l9.py` "(L9, 2 Dec, XO 00:54 + 01:0x rules): grade an integration PR at its CURRENT head, strictly,
  and optionally sign it (write gated-ok/<head40>) and queue it". Signs only when rows (R), tests >0 (T), gated labels
  (G), arm (A) and CI (C) all hold; "anything else REFUSE"; carry and inherited are never automatic. [C] `L9/autosign-l9.py:1-20`.
  It has 103 dated copies between 2 Dec 01:47 and 6 Dec 09:42 (14 KB to 179 KB). [C] `ls L9/autosign-l9.py*`.
- Union chain: "XO/Captain 2 Dec 07:25 (c), CUMULATIVE unions": member k's union runs on the tree of merging members
  1..k in queue order onto the tip, so when 1..k-1 land, the real merge of k has the tree already tested and [private quotation omitted]; if the trees differ the runner refuses (fail closed) and logs CHAIN-MISMATCH. At most 10 members. [C] `L9/union-chain.sh:1-14`.
- Main joined the chain on 3 Dec (flag file `RR/MAIN-CHAIN-ON`, mtime 3 Dec 02:17; "XO 3 Dec 01:5x (S8.9, Captain's):
  main's merge queue on the chain too"). [C] `L9/union-chain.sh:17-28`.
- Two merge lanes from 2 Dec about 13:40Z: L6 keeps main; L9 "grades and lands every PR whose base is" the chat
  integration branch. [C] `RR/HANDOVER-int-L9.md:1-4`.
- Cover rows: `autocover.sh` "(L6 3 Dec, XO + Captain 'fix the build train')" launches one cover row per PR head for the
  gates the arm reported NOT-RUN or cargo-blocked; "the bar is unchanged ... only the hand-off is gone". [C] `RR/autocover.sh:1-8`.
- Batching existed on the chat branch from 2 Dec: "The integration branch moved to batches of up to 4 PRs with one
  combined check: the first batch landed with the tested tree 3 minutes after its pass, 6 merges in that hour". [C] `SD:.claude/skills/BuildTrain/HotBuildHosts.md` "History (2 December 2026)"; first `BATCH` launch line `L9/union/chain.log:86`.
- 2 Dec single-file stall: main merged nothing in the hour to 13:47; each host ran one whole-backend run while about 29
  runs waited holding their slots for up to 109 min; cause one "band" per host in the isolated test runner, plus
  `build-lock.sh` at one build per host and a host-wide pending mark. Fixed for all 66 slots 13:54-14:25; a host rustc
  cap of 32, then 48, was added. [C, recorded] same History section; commits change-revision-06635a343, change-revision-49748c238, change-revision-58f5fb57c, change-revision-d9f368589.
- Third machine: launched `2026-12-01T21:36Z` (08:36 AEDT 2 Dec) on the trigger "both hosts >=85% busy and heavy rows
  waiting >15 min, twice in a row"; operator 12:24 AEDT [private quotation omitted]; 12:42 [private quotation omitted]; 21:36 [private quotation omitted]. [C] `/var/tmp/l8-buildnode_b/CHANGES.md:127,168,171`; `L9/third-machine-launch.md`; `MEM/observer-train-check-loop-7-days.md`; `MEM/no-third-build-machine.md`.
- CI decoupled from merges: 1 Dec 23:49:58 operator verbatim [private quotation omitted] (each server-code change had waited about 50 min for GitHub; in a week of 1,582 runs the
  heavy lanes caught 15 cross-impact breaks the merge lane's own tests would not have). 2 Dec 12:09: [private quotation omitted] after a $15,000 bill. [C] `MEM/ci-heavy-tests-scheduled-4x-daily.md`; change-revision-eae55432d, change-revision-a40d9e850.
- The tools were copied into the repo on 2 Dec "so the train can be rebuilt from scratch" (change-revision-4f791818c, `scripts/buildtrain/`
  with `rr/`, `arm_worker/`, `fleet/`, `offload/`); the live copies under `/var/tmp` remain the ones that run. [C] `revision-c9506ed1f`; `OBS/MASTER_PLAN.md:149` ("ExecStart runs the LIVE /var/tmp scripts, not the unrun scripts/buildtrain ports").
- A live change log starts 1 Dec: `RR/CHANGES.md` (976 lines; "Each entry: what, why (order), proof, backup"). Entries by
  leading date token: 1 Dec 6, 2 Dec about 138, 3 Dec about 128, 4 Dec about 411, 5 Dec 174. [C] grep of leading dates.
- New-train throughput, recorded by the observer for 1-3 Dec: about 78 merges a day (41 main + 37 chat); median last
  commit to merge 55 min on main and 99 on chat, "getting worse daily (main: 51, then 109, then 424 min)". [C, recorded] `OBS/reports/orchestrator/train-plan-direction-2026-12-03.md:62-67`.
- Defects the new design produced in its first two days (each with its log check): the mover and the chain launching
  the same union twice; a newly eligible queue member ahead of in-flight ones made the pruner stop in-flight unions
  ("two unions stopped 25 and 37 min into a 65 to 68 min run, no main merge for an hour"); a dead-pending cap that aged
  rows from launch and an ssh inside a read loop that swallowed the queue; a hand merge ("foreign commit") cancelling
  every chained union (3 of 19 commits since 2 Dec 13:00Z were foreign); a lost GitHub reply read as a failed merge. [C, recorded by the observer] `MEM/train-optimise-not-stabilise.md`; chain-side confirmations in `L9/AFTER-CUT-33.md:2-3`.
- Second merge-bar shortcut incident, 2 Dec: on the observer's direction stacked changes were signed on rows from an
  older base; two changes green alone were red together; the chat branch was red 03:29 to 04:22. In-repo answer:
  `automerge.sh` carries a stacked child only when its own code diff is unchanged on the new tip (change-revision-b5f27f878). [C] `MEM/observer-no-speed-shortcuts-on-the-train.md`; `revision-33bfe2b75`.

### Inferences
- G4 traded train2's single decision point for many small loops. That bought parallelism (rows start at push, not at
  union launch) and exact tested-tree merges, and it cost coordination defects between loops (mover vs chain, pruner vs
  queue order) plus a dependence on whichever session started each loop, which is exactly what failed on 4 Dec. [H]
- The dominant cost moved from "waiting for the one union" to "waiting for a slot": 1 Dec stage data and the 3 Dec row
  data (median queue wait 28 min, p90 94) agree. [H, supported by `L9/stages.md` and `MEM/train-optimise-not-stabilise.md`]

### Gaps
- I did not read `RR/CHANGES.md` end to end (976 long lines); the 2-3 Dec picture relies on script headers, the skill's
  history and the observer's notes.
- Who first proposed per-PR rows plus a cumulative chain (XO, L9 or observer) is not recorded in what I read; headers cite "XO/Captain 2 Dec 07:25 (c)".

---

## 5. 3 to 6 Dec: optimisation orders, cost, Programs C and D, batching (current state)

### Takeaway
From 3 Dec the stated goal is time on the train per change, then cost, then independence from the harness. Measured
levers so far are small (about 10-13% of machine time); the two changes with the largest modelled effect (kept
worktrees with one row per head, and batching main) are built but not switched on as of 6 Dec 10:05 AEDT.

### Cited Findings
- 3 Dec 09:26 operator verbatim: [private quotation omitted] [C] `MEM/train-optimise-not-stabilise.md`.
- Observer measurements of 3 Dec (26 h of rows, both machines): a change's cover rows take a median 126 min first-queued
  to last-finished for 81 slot-minutes of work; queue wait per row median 28 min, p90 94; processors mostly compile and
  link (about 58 cores) while about 4 run tests; every row gets a new worktree, so cargo rebuilds every workspace crate;
  sample_project-api has 1,405 integration test programs of about 245 MB each, and one tests-lane row spends about 55 of 85
  min building them. [C, recorded] same note.
- Where machine time goes (2,846 rows, 941 slot-hours, 26.0 h to 3 Dec 01:07Z): lanes' own rows 36%, cover rows 28%,
  vector security suites 16%, whole-backend tests-lane 13%, merged-result unions 5%, release proofs 3%; only 7% of
  slot-hours tested the commit that merged; 26% tested a commit since replaced by a newer push; 36.2 of 43 slots busy
  on average. L8's re-run on 2,994 rows / 1,012 slot-hours matches. [C, recorded] `OBS/reports/orchestrator/train-plan-direction-2026-12-03.md:24-58`; `/var/tmp/l8-train-plan/PLAN.md:29-45`.
- Kept worktree proven on a side runner (3 Dec 11:45): two gates of one commit 543 s of build against 1,606 s in new
  worktrees (second gate 7 s, 1 unit); but only 4% of rows follow the same commit on the same slot, so the gain needs
  placement. Replay: kept + affinity at T=0 moves reuse 4.8% -> 12.6% (about 3% of slot-hours); "one row per head" is
  bounded between -24% and -1.5% slot-hours. XO ruling: ship kept worktree + T=0 after cut 33 and measure one day. [C] `/var/tmp/l8-kept/HANDOFF.md:1-14`; `L9/AFTER-CUT-33.md:4-7`; `MEM/train-optimise-not-stabilise.md`.
- Not live as of 6 Dec: no `AFFINITY` string in `RR/slotpick.sh` or `RR/slot-mover.py`, no `KEPT_WT` in any `RR` script,
  and neither name on `origin/main`. [C] grep counts 0/0/0 and `git grep` empty, 6 Dec about 10:05.
- Cost: 3 Dec about 13:58 operator verbatim: [private quotation omitted], after [private quotation omitted]. Recorded monthly
  figures: two interim machines $4,085 each plus $1,098 disk each, train2's two boxes about $1,690, total about $12,060.
  Decision 3 Dec about 20:05: "Retire train2 only"; no commitment purchase; main protected so only the merge train
  merges. [C] `MEM/build-train-halve-cost.md`; `/var/tmp/l8-train-plan/PLAN.md:1-14`.
- L8's plan conclusion: slots are full round the clock (median minute 40.5 busy slots of 42 in service); one machine
  needs demand cut about 50%; measured levers C1-C3 give 8.0% and with the kept worktree about 10-13%; exact test
  selection for the vector suites measured as a net cost (coverage, not saving); a vector-suite trigger defect (the
  glob misses 42 of 56 reaching crates) must be fixed first and adds 4-11% load. [private quotation omitted] [C] `/var/tmp/l8-train-plan/PLAN.md:29-74`.
- 4 Dec crash: "the fleet box's desktop crashed at 00:47 and every train loop died with the harness; nothing merged
  until 08:46 and both build machines sat idle for hours". Inventory: the main merge loop and slot mover ran as
  background tasks of a crew session inside the harness scope with no one-copy lock; others ran as transient units
  (`Restart=no`, lost at reboot). [C] `MEM/train-independent-of-harness-model-in-loop.md`; `RR/PROGRAM-D-INVENTORY.md:8-30`.
- Program D (added 4 Dec 12:2x): operator verbatim (3) [private quotation omitted] and (12:24) [private quotation omitted]; and
  [private quotation omitted]. Steps D-1 inventory, D-2 unit files, D-3 one copy, D-4 cut-over, D-5
  watchdog, D-6 observer runbook, D-7 proof, D-8..D-11 manager (allow-listed hands, never signs or merges, shadow day,
  cost before hands). [C] `OBS/MASTER_PLAN.md:132-165`; harness commit `revision-698607a14` (change-revision-4f53dd162).
- Program D status: change-revision-1ce8b82e3 "train loops as user services, one copy each, observer runbook (D-2/D-3/D-6)" merged 5 Dec
  22:14 (`revision-2b9cc5e2d`); 6 Dec 05:49 AEDT "INSTALLED ... 9 train-*.service ... Nothing enabled/started"; a follow-up
  fixed units ignoring SIGPIPE (change-revision-e5038a5bf, 6 Dec). On 6 Dec 10:05 all nine `train-*` unit files read `disabled` and the
  loops still run as transient units (`l6-automerge-loop2.service`, `l6-autocover.service`, `l6-guest-intake.service`). [C] `RR/CHANGES.md:950`; `systemctl --user list-unit-files 'train-*'` and `list-units 'l6-*'`.
- Program C (added 4 Dec 10:2x, "CRITICAL PRIORITY"): operator verbatim (2) [private quotation omitted] It reverses the 26 Nov order to leave him off the train; main's push allow-list had been the
  box login only since 22:54:05Z 3 Dec. Delivered 4-5 Dec: guest mode and ship command (change-revision-eb1e1ef94), `/train-fix` (change-revision-1e78539c0),
  docs (change-revision-31b880a5e), queue tiers "union, prio, the rest, then guest" (change-revision-bd356a0f5). [C] `OBS/MASTER_PLAN.md:91-100`; commits; `MEM/<contributor>-on-the-build-train-self-serve.md`.
- 5 Dec 11:53 operator verbatim: [private quotation omitted] (the observer had ordered dependents' tests and whole-backend rows and had
  ten changes held). [C] `MEM/per-change-tests-changed-parts-only.md`.
- 5 Dec 21:39 batching decision: the operator picked [private quotation omitted]: [private quotation omitted] That evening the quickest change took 90 min from last commit to merge and most took
  2.5 to 5.5 hours. [C] `MEM/train-batching-up-to-four.md`.
- Batching code state: `union-chain.sh` (modified 6 Dec 05:38) batches main "only while rr/MAIN-BATCH-ON exists"; a red
  main batch "splits back to SINGLES"; a batch union runs every member's own plan; a 45-min stall guard writes
  `HOLD-MAIN`. The flag file does not exist and `L9/union/chain-main.log` has no BATCH line: not switched on. [C] `L9/union-chain.sh:66-104`; `ls RR/MAIN-BATCH-ON` (absent); grep count 0, 6 Dec 10:05.
- 6 Dec (05:49-09:30 AEDT) pacing work in `RR/CHANGES.md:951-976`: a start-pacing floor change auto-reverted twice on
  load; a "yield governor" unit after 74 launcher units were found holding about 772 rows in a yield loop while the
  machines were 50-60% idle; an "ordered picker" trial started 21:34:50Z and auto-reverted 21:46:05Z (load5 over 96); a
  tests-lane cap trial (`RR/TL-CAP`, present). [C] those lines; `MEM/capacity-claim-check-against-idle-figures.md`.
- Silent stop found 6 Dec: the chat-branch runner exited rc=2 on a closing keyword in a PR description and wrote
  `AMRUN-STOPPED`; by design nothing restarts it and nothing alerted; no chat merge for about six hours. [C] `MEM/queue-lines-no-merges-read-the-runner.md`; `L9/amrun.sh:7-9`; `L9/AMRUN-STOPPED.cleared-20261205T194918Z`.
- Observer role growth in the harness repo: `/observer` created 13 Nov (`revision-6d3ddaded`, change-revision-628d7dd17); directs the XO 28 Nov
  (change-revision-f1f8bb2ef, change-revision-4f593b250); permanent 30-minute train check that stops idle machines 2 Dec (change-revision-630ab0042); reads services, watchdog and
  manager and may act on the queue 4 Dec (change-revision-4f53dd162). [C] `git log` in `OBS`.

### Inferences
- The 4 Dec outage and the 6 Dec silent stops are the same class: a loop that stops with no restart and no alert. Program
  D's units are installed but disabled, and D-5 (watchdog) is not evidenced, so that class is still open today. [H; C for the unit state]
- By the plan's own figures, batching main is a merge-rate lever, not a cost lever (unions are 5% of slot-hours), and the
  cost target depends on reducing rows per change (replaced-commit rows 26%, lanes' own rows 36%). [C that the plan says so: `train-plan-direction-2026-12-03.md:56-58`]

### Gaps
- No artefact of the watchdog (D-5) or the model-run manager (D-8..D-11) was found by name under `L9`; I did not search
  every lane directory, so "not built" is a hypothesis.
- Whether D-4 cut-over of any loop has happened after 6 Dec 05:49 beyond what `systemctl` showed at 10:05 is not known.
- The batching trial result ("same verdicts as singles") was not found; the trial may not have run yet.

---

## 6. What the git histories say (counts)

### Takeaway
232 commits touched the core train paths on `origin/main` between 24 Sep and 6 Dec (198 of them since 6 Oct), peaking
at 37 in the week train2 went live; but from 1 Dec most evolution happened in untracked live scripts under `/var/tmp`,
which the repo history undercounts.

### Cited Findings
- Commits per ISO week on the seven named paths (232 total): W39 (21-27 Sep) 29; W40 5; W41 (5-11 Oct) 26; W42 12; W43
  1; W44 (26 Oct-1 Nov) 23; W45 30; W46 26; W47 (16-22 Nov) 37; W48 21; W49 (30 Nov-6 Dec) 22. [C] `git log --date=format:'%G-W%V' origin/main -- <paths>`.
- Per file: `scripts/build_train.py` 110 commits (24 Sep to 5 Dec); `.claude/skills/BuildTrain` 203 (24 Sep to 5 Dec);
  `scripts/build-train.sh` 1; `scripts/build-lock.sh` 10 (24 Sep to 15 Nov); `scripts/build-vm-queue.sh` 6 (6 Oct to 5
  Dec); `scripts/train-host-ec2.sh` 17 (28 Oct to 6 Dec); `scripts/train-merge-readiness.py` 3; `scripts/train2.py` 15
  (17 Nov to 1 Dec); `scripts/buildtrain/` 16 (2 Dec to 6 Dec); `.claude/commands/train-fix.md` 1 (4 Dec);
  `.github/workflows` 229 (since 7 Feb). [C] `git log --format=%h origin/main -- <path> | wc -l`.
- Subject-line matches for train/union/signer/automerge/slot/merge-bar/pilot terms on all of main since 20 Sep: W39 29,
  W40 4, W41 22, W42 15, W44 21, W45 38, W46 27, W47 62, W48 29, W49 26. [C] grep over `git log origin/main --since=2026-09-20`.
- All commits on main per ISO week (context): W39 558, W40 412, W41 452, W42 569, W43 45, W44 536, W45 629, W46 619,
  W47 507, W48 574, W49 350. [C] same log (5,273 commits since 20 Sep).
- Commits on main per day, 12 Nov to 6 Dec (author date): 79, 84, 85, 53, 87, 92, 83, 73, 89, 46, 37, 139, 142, 104, 39,
  63, 39, 48, 59, 46 (1 Dec), 89 (2 Dec), 36, 29, 73, 18 (6 Dec, part day). [C] same log.
- Design documents in the repo: 30+ plan files `Documentation/PLANS/build-train*.md` and `Documentation/PLANS/build-train/PLAN-*.md`,
  dated 24 Sep to 17 Oct, one per runner change (e.g. `PLAN-od32-remote-run-2026-09-28.md`, `build-lock-one-slot-default.md`). [C] `git ls-tree -r --name-only origin/main`.
- Skill structure today: `SKILL.md` (120 lines) plus 13 topic files, split 7 Nov (change-revision-e9645bfc6): `LaneGuide`, `OwnerRun`,
  `RemoteMode`, `SharedBuildVMs`, `PilotProcess`, `ReceiptRows`, `TrainPriority`, `ChatStep`, `DebugInfo`,
  `FreezeAndRunnerChanges`, `Train2Operator` (25 Nov), `HotBuildHosts` (2 Dec), `GuestGuide` (5 Dec). [C] `git ls-tree`.
- Harness repo: train-related commits are few and operator-dated: change-revision-72672f410 (24 Sep, one lock job per lane), change-revision-0d90049b9 (26 Sep,
  XO re-runs ride the train), change-revision-0b03eb1c4 (29 Sep, one train run discharges several claims), change-revision-0274defc0 (2 Nov, builds off the box
  and the merge queue), change-revision-af9ec571f/change-revision-97440c1b3 (6 Nov, pilot), change-revision-47f865090 (9 Nov, "idle train slots are not 'no runner'"), change-revision-ce3551343
  (14 Nov, pilot MAJOR/MINOR), change-revision-52ba7403e (22 Nov, tick reads the merge queue), change-revision-f1f8bb2ef-change-revision-4f53dd162 (observer, 28 Nov to 4 Dec). [C] `git log` in `OBS`.
- Live-script churn not in git: `L9/autosign-l9.py` 103 copies in 4.5 days; `union-chain.sh` 20; `union-check.sh` 22;
  `union-prune*.sh` 13; `RR/slotpick.sh` and `slot-mover.py` each with many `.bak-*`; `POC/dispatch-plan.py` 30+ backups
  (Nov); `RR/launch/` 10,522 launch records since 2 Dec 03:57; `POC/arm_worker/` 1,601 files; `POC/gated-ok/` 478
  receipts since 1 Dec; `L9/union/` 610 entries. [C] `ls | wc -l` counts, 6 Dec about 10:05.

### Inferences
- Commit bursts line up with generation changes: W39 (birth), W41 (shared VM pool), W44-W45 (EC2 host, pilot), W47
  (train2). W49's 22 commits understate the largest redesign because it was done in `/var/tmp` first and ported after. [H]
- The W43 trough is repo-wide (45 commits), so it reflects fleet activity, not train stability. [H]

### Gaps
- No `gh` data was used, so PR open-to-merge durations per generation are not computed here; the only duration series
  are the recorded ones cited in key questions 3-5.
- I did not diff the in-repo `scripts/buildtrain/` ports against the live `/var/tmp` copies; the plan states they differ.

---

## 7. Plan documents and intended direction

### Takeaway
The written direction as of 6 Dec is: one merge path (retire train2), shrink work per change before removing a machine,
keep the full runs as the safety net, make the loops services with a watchdog and a bounded model manager, and admit
outside authors through a guest tier. Dates in the plans have already slipped behind releases 35 and 36.

### Cited Findings
- Observer direction, 3 Dec about 14:05 (`OBS/reports/orchestrator/train-plan-direction-2026-12-03.md`): outcome "One
  merge path on main. About half of today's machine cost ... No test that exercises the product is dropped"; (C) halve
  the cost via C1 replaced-commit split, C2 lanes' rows, C3 drafts, C4 vector suites + tests-lane selection, C5 kept
  worktree + placement, C6 disk speed, C7 a written stop rule (machine 2 stops when over two working days average busy
  slots <= 18 and p90 row wait <= 10 min), C8 [private quotation omitted]; (A) retire train2 in
  checked steps; (B) batch main's merged-result check. Recommends one 96-core machine plus a stopped spare, not two
  48-core machines (one target per commit; ends "green on one machine, red on the other", 7 changes that day). [C] lines 12-18, 79-127.
- L8's plan (`/var/tmp/l8-train-plan/PLAN.md`, "FINAL", 3 Dec; earlier states kept as `PLAN.md.pre-D`, `.pre-final`,
  `PLAN-FINAL-0910Z.md`, `.pre-D7`): sections 0 headline, V vector-suite coverage defect first, C1-C8, A retire train2
  (A1 inventory Mon 7 Dec to A6 stop boxes Thu 10 Dec), B batch main (owner L9), $ cost per option, D train defects, Order, Open. [C] headings at lines 1, 29, 75, 141-433, 442, 544, 573, 626, 647.
- L9's after-cut list (`L9/AFTER-CUT-33.md`): chain skips held PRs (done); mover-vs-chain duplicate fix; kept worktree
  opt-in; held-partial chain copy; commit-affinity placement; same-pass main re-chain in the prune loop; union slot
  scoring by holder's expected remaining time; a withdrawn-member rule (D1). [C] lines 1-30.
- MASTER_PLAN section 1C (Program C) and 1D (Program D) as quoted in key question 5; order for D: [private quotation omitted], with a
  note "there is no 34 cut". Hard limits: same box, user and paths; [private quotation omitted]. [C] `OBS/MASTER_PLAN.md:135-143`.
- Hot-hosts doctrine in the skill: [private quotation omitted]. [C] `SD:.claude/skills/BuildTrain/HotBuildHosts.md:24-32`.
- Earlier archived plans: `OBS/MASTER_PLAN.archive-2026-11-09-115722-reset.md:1992` carries the original one-train-per-box
  rule; `OBS/MASTER_PLAN.archive-2026-11-30-pre-program-b.md` exists (not read in detail). [C]

### Inferences
- The observer's 3 Dec conditions (exact selection, full runs twice daily as the net) and the operator's 5 Dec ruling
  (changed parts only; full run before a cut) define the present safety model: narrow per change, wide on a schedule and
  before a release. Any optimisation that weakens the scheduled wide runs changes that model. [H]

### Gaps
- `PLAN.md` sections C1-C7, B and D (lines 141-660) were not read line by line; only the headline, section A and headings.
- `MASTER_PLAN.archive-2026-11-30-pre-program-b.md` and the S8.9 step text itself were not read.

---

## Private operator quotations

[Verbatim instructions omitted. The chronology and evidence above are retained.]

## 9. Release cadence as context

### Takeaway
The release ledger shows 26 claims (cuts 10 to 36, no 34) between 13 Nov and 6 Dec: twelve cuts in the four days 13-17
Nov on the generation-1/2 train, then a slower rhythm of one cut every one to five days under train2 and the rows train.

### Cited Findings
- Ledger claim commits on main (author-local time): cut 10 13 Nov 23:23 (change-revision-cfa4e5dd5); 11 14 Nov 00:22; 12 14 Nov 07:58; 13
  14 Nov 14:50; 14 14 Nov 22:12; 15 15 Nov 06:34; 16 16 Nov 05:08; 17 16 Nov 14:37; 18 16 Nov 23:12; 19 17 Nov 05:08; 20
  17 Nov 07:08; 21 17 Nov 07:16; 22 17 Nov 17:46; 23 18 Nov 10:32; 24 19 Nov 17:22; 25 20 Nov 01:06; 26 20 Nov 06:42; 27
  20 Nov 09:50 (change-revision-0a65f341b); 28 26 Nov 00:03 (change-revision-2c07660c2); 29 28 Nov 12:37 (change-revision-4acd78948); 30 29 Nov 18:39 (change-revision-ea6f180e4); 31 30 Nov 18:14
  (change-revision-f77079a76); 32 1 Dec 03:53 (change-revision-448bf0d2f); 33 4 Dec 09:42 (change-revision-b462d9d94); 35 5 Dec 10:47 (change-revision-9a9a2d39c); 36 6 Dec 02:25 (change-revision-33747dd94). [C] `git log origin/main --grep` for "release: claim".
- "There is no 34 cut" (XO, 5 Dec 09:36). [C] `OBS/MASTER_PLAN.md:143`.
- Measured release path: release 29 (28 Nov) last landing merge to signed sets 188 min, claim to "ready to show" about
  5 h; release 30 (29 Nov) claim to signed sets 121 min, claim to show 7 h 03 min. [C] `SD:.claude/skills/Deployment/ReleaseTimeline.md` sections 6 and 8.
- Operator rule for cuts: always from the main tip, patch forward (1 Dec). [C] `MEM/cuts-from-main-patch-forward.md`.
- Cut windows froze train changes: [private quotation omitted]
  (3 Dec); Program D's install was placed "after 35's cut-host teardown". [C] `OBS/reports/orchestrator/train-plan-direction-2026-12-03.md:3-4`; `OBS/MASTER_PLAN.md:143`.

### Inferences
- In the window 6 Oct to 6 Dec there were at least 26 ledger cuts, all after 13 Nov; cut pressure and train redesign
  overlapped continuously from mid-November, which is why most optimisation items are tagged "after the cut". [H]

### Gaps
- Cuts before the ledger (numbers below 10) and any release tags: the repo has no release tags by date in the window
  (`git for-each-ref refs/tags` shows only backup and freeze tags), so earlier cut dates were not established.
- Publish ("show") times for cuts other than 29 and 30 were not collected.
