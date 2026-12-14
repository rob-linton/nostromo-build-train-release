# sccache-slot: a shared compile cache for the train's slots (fixed-path form: observer YES for a shadow trial; basedirs form BLOCKED)

> **Observer YES, 14 Dec 2026 ~17:44Z, for the fixed-path form**, with this bar set in advance: widen to worker_b's slots only
> on ZERO unexplained verdict or test-count mismatches over the trial AND at least 15% less cargo time for the same row
> kinds. Below that, remove it and put the effort into the test-program fold. Nothing whose output ships is ever built
> through the cache. Route chosen by the optimiser: an worker_b shadow slot after window 2's rows are done, not the node_d
> runner. That runner already builds in one kept worktree (`remote-wt/kept-aa8c0108b7ae`) with a shared warm target, so a
> cache there would see little traffic and its gain would not carry to worker_b's new-path rows; M3 keeps one variable,
> the host. Needs the XO minute (new software on the host, `bt-main.py` fixed worktree path per slot, `rustc-sem.sh`).


> **14 Dec 2026, about 16:5xZ: the per-row `SCCACHE_BASEDIRS` form below FAILS the observer's test 5.** A cache hit returns the
> object of the first worktree that compiled it, with that worktree's absolute paths. Library code that uses
> `env!("CARGO_MANIFEST_DIR")` then points at another row's tree. On buildnode_a, the rlibs written by the tw2 build held only
> X5 or Y5 paths: sampleci-gss (29), sample_project-ann (37), sampleci-adh-control (9), sampleci-install-privilege (6). None held tw2's own path.
> `SCCACHE_BASEDIRS_VERBATIM_ENV_DEPS=CARGO_MANIFEST_DIR` did not prevent the hits. Test binaries are safe (sccache does not
> cache bin or test-harness crates; every api test binary held only its own path), but non-test library code is not. This form
> is not proposed.
>
> **Under test instead:** sccache with no basedirs, and each slot always building at ONE fixed worktree path, removed and
> re-added for each row. The hash includes the path, so a hit can only return an object compiled at that same path.
> Results go in the section below when they land. The observer's conditions for any form (14 Dec): compare pairs by step
> AND by test count; L9 confirms from the signer's side that shadow rows earn no credit; never on rows whose output ships
> (release-kind rows, package builds, the cut's build); test 4 before any embedded-frontend row; rustc-sem.sh unset case
> shown byte-identical with one row's Finished line and the semaphore count; a note on the wedged-server tell (cargo and
> sccache at 0% CPU) whose undo is unsetting `RUSTC_SEM_INNER` and stopping the server; not while the sync's or window 2's
> rows run on the slot.

Specified by the optimiser on 14 Dec 2026, after a trial on node_d buildnode_a (the Captain: "try sccache on node_d first ... then
if it works for node_d, then implement it onto the build train"). Lane 6 owns the files it touches: `rr/slot<id>-q.sh`,
`bt-main.py` and the host's `~/locks/rustc-sem.sh`. **Route (lane 6, 14 Dec ~17:0xZ, agreed):** NOT install-first. It
puts new software on a build host and edits a shared host file and train code, so it needs an XO minute and the observer's YES
first; lane 6 then stages the fixture and a `.bak` of each file.

## Fixed-path form: measured on buildnode_a (14 Dec 2026, `~/sccx/fixed.tsv`)

The form: sccache with no basedirs, and every build at one path (`~/sccx/wt/F`), deleted and re-extracted each time, so cargo
sees every file as new. **Test 5 passes:** after an all-hit build, `libhaos_gss` holds 29 copies of `.../wt/F/backend/crates/sampleci-gss`
and no other path.

| Build (same box, interleaved A/B, 17:22-17:50Z) | Today's train: new path, no cache | Fixed path, sccache |
|---|---|---|
| Y->X | 573 s | 290 s (all hits) |
| X->Y | 445 s | 362 s (all hits) |
| Mean | 509 s | 326 s (**36% less**) |

These are the case where the slot has already built that commit. A NEW commit at the fixed path (F2, X->Y with crypto and api
changed, 70 hit / 24 miss) took 458 s under heavier load: about 10% less than the 509 s mean. On the train, the gain per row
falls between those two cases, depending on how many crates differ from the slot's previous row. A PR that touches only a
leaf crate is near the 36% case; one that changes a crate many others depend on is near the 10% case. The cache is shared only
within a slot.

## Why

Every row builds in a new worktree, `<base>/$sha-$(date +%s)`. Cargo judges freshness by file times, so a row's first cargo
step rebuilds every crate whose files it stamps newer, even when their content is unchanged. On worker_b, the first cargo
step held 42% of 26 h of build time. Lane 6's three measuring rows on 14 Dec (`cargo test -p sample_project-api --no-run`) took
13.6, 32.9 and 32.6 min, with 33 and 26 crates rebuilt for `StaleItem(ChangedFile)` and 72 and 41 dependants.

sccache 0.21.0 caches each crate's compile by a hash of its content and arguments. The worktree path is in those arguments, so
without help every row misses. `SCCACHE_BASEDIRS=<the row's worktree>` strips that path from the hash, and
`SCCACHE_BASEDIRS_VERBATIM_ENV_DEPS=CARGO_MANIFEST_DIR` does the same for the manifest directory.

## Measured on node_d buildnode_a (`cargo test --locked -p sample_project-api --no-run -j 10`, nice 19, a new path for each build)

| Build | Without sccache | With sccache |
|---|---|---|
| Round 2, next commit (crypto + api changed), warm target | 520 s | 343 s (70 hit / 24 miss; the misses are the changed crates) |
| Round 2, same commit again, warm target | (not run) | 218 s (all 94 hits; the floor is linking) |
| Round 2, next commit, EMPTY target (a fresh slot) | 443-488 s | 448 s (no gain: the serial chain of our own crates) |
| Round 3, interleaved A/B, Y->X | 428 s | 328 s (94 hits) |
| Round 3, interleaved A/B, X->Y | 544 s | 303 s (94 hits) |

Round 3 means 486 s against 316 s: 35% less on a same-commit-seen-before build. A first build at a new commit saved about a third
in round 2. Linking is not cached.

## Stale-cache tests (must pass before the trial)

Each one is a fresh copy in a new path, one input changed with a unique marker, then a sccache build. PASS means the marker is
in the newest rlib of the crate that reads that input. Script: `~/sccx/twin.sh` on buildnode_a; results in `~/sccx/twin.tsv`.

1. A migration file only (`sqlx::migrate!("../../migrations")` in sample_project-db; that crate's build.rs has
   `rerun-if-changed=../../migrations`). The proc macro reads files that may not be in rustc's dep-info.
2. A build-script environment value only (`SAMPLECI_BUILD_VERSION`, read by sample_project-api's build.rs into `rustc-env`).
3. Not needed: `.sqlx` offline query data. The tree has no `.sqlx` directory and no `query!` macro in sample_project-api.
4. embedded-frontend (rust-embed, `#[folder = "../../../frontend/build/web"]`): it is read at compile time only with the
   feature. Test it on the gated row's feature set before that row kind joins the trial.

Results (14 Dec 2026, `~/sccx/twin.tsv`):

| Test | Build | Rust hit / miss | Verdict |
|---|---|---|---|
| 1, a SQL comment marker added to the newest migration (`20261213142850_purged_item_labels.sql`) | 339 s | 79 / 15 (sample_project-db and its dependants missed) | **PASS**: the marker is in the new `libsample_project_db` rlib |
| 2, `SAMPLECI_BUILD_VERSION=<marker>` | 336 s | 93 / 1 (sample_project-api missed) | **PASS**: the marker is in the new `libsample_project_api` rlib |

Test 4 (embedded-frontend) is still owed before gated `[embedded-frontend]` rows join the trial.

## The change (three small pieces)

1. **`~/locks/rustc-sem.sh` on the host:** every `exec "$@"` after the version-probe line becomes
   `exec ${RUSTC_SEM_INNER:+"$RUSTC_SEM_INNER"} "$@"`. With `RUSTC_SEM_INNER` unset it is byte-for-byte today's behaviour.
   The semaphore token is held by the sccache client for the whole compile, and the MemAvailable floor check runs before it,
   as now.
2. **`bt-main.py` `remote_run_script`:** next to `export CARGO_TARGET_DIR=...`, add `export SCCACHE_BASEDIRS="$wt"`. Do the
   same in the KEPT-WT script. Only sccache reads this variable, so it is safe on every slot.
3. **The trial slot's `rr/slot<id>-q.sh`** exports `RUSTC_SEM_INNER=/home/builduser/.local/bin/sccache`,
   `SCCACHE_DIR=/home/builduser/sccache-train`, `SCCACHE_CACHE_SIZE=100G` and
   `SCCACHE_BASEDIRS_VERBATIM_ENV_DEPS=CARGO_MANIFEST_DIR`. worker_b has 5.4 TB free. One sccache server per host is shared
   by the slots; basedirs is read per compile from the client's environment.

Install sccache 0.21.0 on worker_b with `cargo install --locked sccache --version 0.21.0 --root ~/.local`, the same build as
on buildnode_a.

## Disk

worker_b has one filesystem, `/dev/root` on `/`: 7.8 TB, with 5.0 TB free on 14 Dec. `SCCACHE_DIR=/home/builduser/sccache-train`
sits on it, and its 100 GB cap is 2% of the free space. sccache evicts the least-recently-used entries at the cap. The slot's disk
guard (45 GB) is unaffected.

## A stale object must fail closed: shadow phase first

No grader can tell that a green came from a stale cached object. The tests above prove the inputs we know about; the trial must
prove the rest. **Phase 1 (shadow, about 24 h):** the trial slot runs a copy of rows that also run on other slots, at the same
head and with the same steps. The copies must feed no signature. **A tag stem does not do that** (L9, 14 Dec ~17:1xZ): the signer
never reads `rr/train-evidence-tags.txt`. Its COLLECT step (autosign-l9.py:49-50) globs `~/review_lane/detached/*-<head8>-*.log`
on every host and grades the newest step for each label, whatever the stem. A shadow green could override a real red; a shadow
red could refuse the PR. `rr/void-rows.txt` is not for this: it is for runs that never ran, and each edit re-grades every PR. So
the shadow rows **write their logs outside `detached/`**, in `~/review_lane/shadow/`, on the trial host. Nothing that globs
`detached/` sees them: not the signer, the arm finder or the rows tools. Proof before the phase counts: dry-read one PR
(`autosign-l9.py <PR> --json`) before and after a shadow row at its head ends. The `why` lines must be identical. Compare each pair's per-step rc. Any
mismatch that is not a known flaky or machine red stops the trial; then rebuild that head on the trial slot with
`SCCACHE_RECACHE=1` (sccache ignores the cache and rewrites it) to see if the cache caused it. **Phase 2 (credited):**
the observer's YES on phase 1's pairs, then the slot's own rows count.

## Trial and measure

- Use one worker_b slot for 24 h. Compare its rows' cargo "Finished in" per step with the other slots', for the same row
  kinds (STATE section 10).
- Record `sccache --show-stats` every hour.
- Verdict parity: no row on the trial slot is green where the same head is red elsewhere, or the reverse, with the reds split
  by kind.
- Undo: unset `RUSTC_SEM_INNER` in the slot file. The other two pieces are inert without it.
- Widen to every slot only with the observer's read and the measured saving.
