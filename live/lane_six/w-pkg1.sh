#!/bin/bash
T=l6pkd-7fe4d8e5-5; S8=7fe4d8e5
q() { python3 -c "
import sqlite3,sys; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
r=c.execute(\"select state,rc from rows where tag=?\",(sys.argv[1],)).fetchone(); print(*(r or ('none','')))" "$1"; }
for i in $(seq 1 400); do set -- $(q $T); [ "$1" = ended ] && break; sleep 20; done
echo "row $T state=$1 rc=${2:-} $(date -u +%H:%M:%SZ)"
timeout 90 bash /var/tmp/lane-fleet/bh.sh worker_b run "grep -aE '^== rc=' ~/review_lane/detached/$T.log; cd ~/review_lane/artifacts/main-walk-$S8 && ls -la && sha256sum *.deb *.tar.gz 2>/dev/null"
[ "$1" = ended ] && [ "${2:-}" = 0 ] || { echo NOT-GREEN; exit 2; }
D=/var/tmp/l6-share/l6-pkg-$S8; mkdir -p $D; cd $D
timeout 90 bash /var/tmp/lane-fleet/bh.sh worker_b run "cd ~/review_lane/artifacts/main-walk-$S8 && sha256sum *.deb *.tar.gz 2>/dev/null" > SHA256SUMS.remote-all
for f in $(awk '{print $2}' SHA256SUMS.remote-all); do timeout 280 bash /var/tmp/lane-fleet/bh.sh worker_b run "cat ~/review_lane/artifacts/main-walk-$S8/$f" > $f; done
sha256sum -c SHA256SUMS.remote-all && echo COPY-OK
grep -E '_amd64\.deb$' SHA256SUMS.remote-all > SHA256SUMS; deb=$(awk '{print $2}' SHA256SUMS | grep -v latest | head -n 1); dpkg-deb -c $deb > contents.txt; wc -l contents.txt; dpkg-deb -f $deb Package Version Architecture
E=~/evidence/pkg1-7fe4d8e5; mkdir -p $E; cp -p SHA256SUMS SHA256SUMS.remote-all contents.txt $E/; echo "$PWD/$deb" > $E/deb-path.txt; cd $E && sha256sum * > ../pkg1-7fe4d8e5.SHA256SUMS && mv ../pkg1-7fe4d8e5.SHA256SUMS SHA256SUMS.evidence && sha256sum -c SHA256SUMS.evidence | grep -vc ': OK$'
cat $D/SHA256SUMS
