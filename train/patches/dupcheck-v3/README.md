# dupcheck v3: "ended-green" means what the signer credits (staged 16 Dec 2026)

The observer found the defect at 00:22 AEDT 16 Dec 2026. #86860 at 9b8fd790 was refused for about 5 h because of it.

## The defect

The DUP check dropped a fresh rustfmt ask as `ended-green:l5gg-9b8fd790-m`, but the signer gives that row no credit:

- the row's step was rc 0, but the row ended rc 143, killed by the 15 Dec 08:39Z resize stop;
- L6 voided the row (`rr/void-rows.txt`).

The signer drops a VOID row as if it never ran (`autosign-l9.py:1750-1754`). It also gives no credit to a green step
inside a row that did not end rc 0 unless a newer green re-run exists (`:2213-2218`).

## The change (`dupcheck-v3.diff`)

- **A cover must be creditable.** An ENDED cover now also needs the row itself to have ended rc 0 (`rows.rc`), and
  needs the row not to be in `rr/void-rows.txt`.
- **A VOID row covers nothing.** This holds whether the row has ended or is still running.
- **`--settled` (the follower's question) has the same rule.** A held-back step counts as run when:
  - it is red in a non-VOID row (the red stands); or
  - it is green in a non-VOID row that ended rc 0.

  Otherwise the follower relaunches it.

## Fixture

- `fixture5.sh`, the new arms: v3 passes 10 of 10. The live v2 fails 8, including N1 (rc 143 row) and N2 (VOID row).
- `fixture3-rc.sh`: the 13 Dec fixture with an rc column, rows defaulting to rc 0. It passes 56 of 56 on v3, so the
  old behaviour is kept.

## Replay

The replay covers every `ended-green` drop in `rr/dupcheck.log`: 38 covers. v3 refuses 8 of them, and all 8 come from
rows that ended rc 143:

- 7 are VOID: `l8tm-6e076df9-u` covered 5 labels, and `l5gg-9b8fd790-m` covered 2.
- 1 is not VOID: `l4s153d16508-7824bd6e-n` (rustfmt, 14 Dec 00:00Z).

The other 30 drops are kept exactly as before.

## Install

Install is the observer's call. Then: `.bak`, `cp`, `py_compile`, re-run both fixtures on the installed file, and a
line in `rr/CHANGES`.

## Installed 16 Dec 2026 13:26Z

- The observer said YES at 00:25:28 AEDT. The installed sha256 is `c4fcbf7716791c21…`, which equals the staged file.
- The undo is `rr/dupcheck.py.bak-opt-v3void-*`.
- Both fixtures, run on the installed file: 10/10 and 56/56.
- The smoke on the live store, for #86860 rustfmt: dropped by `l6fm16860-9b8fd790-2`, L6's hand re-run, which ended
  rc 0 and is not VOID.

## v3.1, staged for the observer's read (`dupcheck-v3.1.diff`, `fixture6.sh`)

The observer's follow-up: `void_tags()` now catches only `FileNotFoundError`.

- A missing `void-rows.txt` still means nothing is voided.
- An unreadable one raises, so the run reaches the module's "any error = keep everything" path: no KEEPIDX or
  SKIPALL is printed, and the caller launches unchanged.

Fixture results:

- `fixture6.sh` (fixture5 plus arms U1 and U2): v3.1 passes 13/13. The installed v3 fails U2.
- `fixture3-rc.sh`: 56/56 on v3.1.

## v3.1 installed 16 Dec 2026

The observer said YES at 00:27:28 AEDT. The installed sha256 is `7ce4708f…`, which equals the staged file. The undo is
`rr/dupcheck.py.bak-opt-v31-*`. #86860 merged at 13:26:18Z, a minute after L6's green rustfmt re-run.
