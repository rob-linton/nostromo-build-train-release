#!/bin/bash
echo "ERROR ec2-buildnode_a DRAINED (XO 1 Dec): repoint this build at an interim slot (dpkg-deb, fakeroot, cargo present per L9)"; exit 64
# usage: nasdeb-ec2.sh <40hex sha>  -- NAS .deb on ec2-buildnode_a (detached remote-run)
set -u; S=${1:?sha}; [ ${#S} = 40 ] || { echo "need 40-hex"; exit 2; }; s8=${S:0:8}; T=nasdeb-ec2-$s8
cd /var/tmp/example-lane/rr; . /var/tmp/build-train/ec2/env.sh
nohup python3 detached-rr.py $T remote-run --lane l6 --sha $S -- "set -eo pipefail; if [ -n \"\${CARGO_TARGET_DIR:-}\" ] && [ ! -e backend/target ]; then ln -s \"\$CARGO_TARGET_DIR\" backend/target; fi; bash scripts/build-sampleci-nas-deb.sh --no-lto --no-bundle 2>&1 | tail -n 15; O=\$HOME/review_lane/nasdeb/$s8; mkdir -p \$O; cp dist/sampleci-nas_*_amd64.deb \$O/; (cd \$O && sha256sum *.deb); ldd --version 2>&1 | sed -n 1p; echo NASDEB-DONE" > $T.launch.out 2>&1 < /dev/null; tail -n 1 $T.launch.out
