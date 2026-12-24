#!/bin/bash
# L6 25 Dec: rmd.sh <sha>...: changed lines of git show --remerge-diff (the observer's ask), beside own-lines-differ where the base landed as a squash
cd /home/reviewer/src/sample_project6; for c in "$@"; do echo "$c remerge-diff changed lines: $(git show --remerge-diff --format= $c | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)' | wc -l) in $(git show --remerge-diff --format= --name-only $c | grep -c .) files"; done
