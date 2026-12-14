# env-node_d.sh (L6 15 Dec, XO node_d plan M1; Captain 00:58/01:00/01:02 via XO, MASTER_PLAN 2A): source this to remote-run on
# node_d VM 9300 (node_d-buildnode_a; build-train train/bin/node_d-runner.conf). Copy of env-worker_b.sh with the host, key and pins changed.
export BUILD_TRAIN_POOL_FILE=/var/tmp/build-train/ec2/pool.tsv
export BUILD_TRAIN_BUILD_HOST=contact-489077@example.invalid
export BUILD_TRAIN_BUILD_KNOWN_HOSTS=/var/tmp/lane-nine/offload/known_hosts
export BUILD_TRAIN_VM_OWN_ROOT=/home/builduser/review_lane-f5
export BUILD_TRAIN_FLEET=NOSTROMO
export BUILD_TRAIN_LEGACY_LOCKS=""
export BUILD_TRAIN_MIN_FREE_GB=30
export BUILD_TRAIN_VM_DISK_CLEAN_PCT=90
export BUILD_TRAIN_CLONE=/home/reviewer/src/sample_project6
export BUILD_TRAIN_BUILD_KEY_SSM=/nottracked/example-observer/ssh-node_d-buildnode_a-0720c8b.txt
