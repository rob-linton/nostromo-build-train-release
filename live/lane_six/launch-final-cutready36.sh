#!/bin/bash
# launch-final-cutready.sh <sha40> (observer 08:41 via XO): the WHOLE cut-ready set on L9's predicted final tree (t21 twelve +
# #85567' + #85576' + notes): the 8 non-backend groups (cutready-nonbackend.sh, its own free worker_b pins) and crall --all on an
# worker_a heavy slot via crall-when-settled2.sh (slotpick's own pick, load5 < 80). Both in detached units. Never touches the
# running f5192826 or 160c4a52 rows.
set -u; S=${1:?sha40}; [ ${#S} = 40 ] || { echo NEED-FULL-SHA; exit 2; }; S8=${S:0:8}
git -C /home/reviewer/src/sample_project6 cat-file -e "$S^{commit}" 2>/dev/null || git -C /home/reviewer/src/sample_project6 fetch -q origin "$S" 2>/dev/null
echo "FINAL $S tree=$(git -C /home/reviewer/src/sample_project6 rev-parse "$S^{tree}" 2>/dev/null)"
systemd-run --user --unit=l6-cr-$S8 -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /var/tmp/example-lane/rr/cutready-nonbackend.sh $S > /tmp/lane_six/cr-$S8.out 2>&1" 2>&1 | tail -n 1
systemd-run --user --unit=l6-crall-$S8 -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/crall-when-settled2.sh $S worker_a 'g a c b d h i p x' > /tmp/lane_six/crall-$S8.out 2>&1" 2>&1 | tail -n 1
echo "$(date -u +%FT%TZ) L6 launched FINAL cut-ready set on $S (release 36, L1 cut owner, observer 01:53 via XO): units l6-cr-$S8 (8 groups, i2 pins) + l6-crall-$S8 (crall, i1 heavy)" >> /var/tmp/example-lane/rr/CHANGES.md
