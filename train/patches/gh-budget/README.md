# A278: fewer GitHub calls, no slower loop

25 Dec 2026: the GraphQL budget was empty until 22:36:08 AEDT; the merge loop and the signer could not look. Measured over four normal minutes from 22:36:35
with `gh_callers.py 240`: about 285 calls, near 4,300 an hour of 5,000. l6-mustcheck 84 (28 PRs, all merged or closed, asked at every new main), lane 9's ten
arm-slow.sh waiters 54, the signer about 50, auto-one's sweep about 49, qprune-merged.sh 27.

The three scripts here read `rr/pr-heads.tsv` (every open PR and its head, written each minute by train-headcache) before they ask GitHub.
`mustcheck.sh` and `qprune-merged.sh` ask as before when the file is over 3 minutes old. Owners: lane 6 (mustcheck, qprune), lane 9 (arm-slow).
Tested with a stand-in gh: qprune only. The other two: syntax only.

Installed 25 Dec 2026 by 22:46 AEDT: qprune-merged.sh (lane 6) and arm-slow.sh (lane 9). Lane 6 stopped l6-mustcheck at 22:42:22 AEDT, so mustcheck.sh here is not live.
