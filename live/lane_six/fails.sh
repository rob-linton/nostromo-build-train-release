#!/bin/bash
# fails.sh <row stem-sha8>… : the failing tests of a row, from its raw files (L6 28 Dec)
cd /tmp/lane_six; for s in "$@"; do echo "### $s"; bash rlog.sh "for r in \$(grep -ahoE '^RAW=[^ ]+' $s*.log | cut -d= -f2 | sort -u); do grep -aE '^ *(FAIL|SIGABRT|TIMEOUT) \[' \$r | sed -E 's/\[[^]]*\]//' | sort -u | cut -c1-200; grep -aE -A3 'panicked at' \$r | grep -avE 'note: run|^--' | cut -c1-240 | head -24; done"; done
