# The two halves of full-surface for the final cut

One command starts one half on the build machine, from any lane's terminal on the fleet box. It runs from
`/var/tmp/bt-narrow-stage/final/`; this folder is its copy under version control.

    bash start-half.sh release|debug <40 digits> [--go] [--again]

- Without `--go` it checks and shows only.
- `release` runs on processors 0-35 and 48-83, `debug` on 36-47 and 84-95 (thread n is the twin of n+48). `HALF_CPUS` overrides it.
- `--again` allows one second start on the same commit, and only after the first row has ended without a verdict.
- The last line is the verdict: `RELEASE-HALF-ONLY:` or `DEBUG-HALF-ONLY:`, then `PASSED`, `FAILED` or `NO RESULT`.
- `debug` is the fallback for the day GitHub does not start. It has never run as a whole here: the XO refused a measuring run on
  30 December 2026, because GitHub can run it. The operator's word of 19 December 2026, 22:24 AEDT: "Run it on the build train if you
  have to. I guess rehearsals for the Final Cut are technically final cuts." So a rehearsal counts as a final cut, but only where it has to
  run here: the release half's two trials of 31 December (08:30 and 20:00) stand, the debug half's does not (the XO, 30 December, 14:11). Reckoned from 173 files in
  1,277 runs: 1 h 15 min to 2 h 30 min.
- `oprow.sh` starts the row through lane 6's `/tmp/lane_six/mkf.sh`. Launch numbers 30260 to 30279 are for these rows.
