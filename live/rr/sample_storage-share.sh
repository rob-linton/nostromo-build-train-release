# sample_storage-share.sh: SOURCED by queue-X-l1-rows-run.sh (optimiser, 25 Dec 2026, for lane 6).
# In plain English: a row that tests sample_project-api and sample_storage-api builds datafusion, the AWS crates and sample_project-api twice, because
# sample_storage-api alone asks for fewer features (bytes without serde, tokio without test-util). Naming both packages in the sample_storage
# step gives cargo the features the step beside it used, so 5 pieces are built, not 158. The same tests run: --test picks them.
#   l6_sample_storage_share <sha40> <step> <every step of the row>...   -> sets L6_SDS_STEP: the step, or its shared form. Never refuses.
# Shared ONLY when all of this holds, else the step is byte-identical:
#   1. the row has a step with `-p sample_project-api` and no --features;
#   2. this step is exactly the plain named form of sample_storage-api, no --features;
#   3. every --test name is a file in sample_storage-api/tests at the sha, and none is a file or a [[test]] program of sample_project-api.
# Any list that cannot be read = byte-identical. rr/SAMPLE_STORAGE-SHARE-OFF = off.
l6_sample_storage_share() {
  local h=$1 s=$2 x a=0 g=${L6_FOLD_GIT:-/home/reviewer/src/sample_project6} sd ap ct n; shift 2
  L6_SDS_STEP=$s
  [ ! -e "${L6_SDS_OFF:-/var/tmp/example-lane/rr/SAMPLE_STORAGE-SHARE-OFF}" ] || return 0
  [[ "$s" =~ ^T:[^\|]+\|\(\ @TL@\ (--aof-redis\ )?cargo\ test\ --locked\ --no-fail-fast\ -p\ sample_storage-api((\ --test\ [A-Za-z0-9_]+)+)\ --\ --test-threads=1\ \)$ ]] || return 0
  n=${BASH_REMATCH[2]//--test/}
  for x in "$@"; do [[ "$x" == *"-p sample_project-api "* && "$x" != *--features* ]] && a=1; done
  [ $a = 1 ] || return 0
  sd=$(git -C "$g" ls-tree --name-only "$h" backend/crates/sample_storage-api/tests/ 2>/dev/null) && [ -n "$sd" ] || return 0
  ap=$(git -C "$g" ls-tree --name-only "$h" backend/crates/sample_project-api/tests/ 2>/dev/null) && [ -n "$ap" ] || return 0
  ct=$(git -C "$g" show "$h:backend/crates/sample_project-api/Cargo.toml" 2>/dev/null) && [ -n "$ct" ] || return 0
  for x in $n; do
    grep -qxF "backend/crates/sample_storage-api/tests/$x.rs" <<< "$sd" || return 0
    ! grep -qxE "backend/crates/sample_project-api/tests/$x(\.rs)?" <<< "$ap" || return 0
    ! grep -qE "^[[:space:]]*name[[:space:]]*=[[:space:]]*\"$x\"" <<< "$ct" || return 0
  done
  L6_SDS_STEP=${s/ -p sample_storage-api / -p sample_project-api -p sample_storage-api }
  echo "SAMPLE_STORAGE-SHARE ${s%%|*}: built with sample_project-api's features (the row's own sample_project-api build)" >&2
}
