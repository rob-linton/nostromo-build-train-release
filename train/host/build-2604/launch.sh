#!/usr/bin/env bash
# launch.sh [--go]: start the ONE Ubuntu 26.04 build machine. Without --go it checks everything and prints the launch, and starts nothing.
#
# The Captain, 16 Dec 2026 02:34:30Z: "start the 26.04 build of the new build train now in parallel. Swap over as soon as possible".
# The XO's conditions: this size, this image, encrypted disk, worker_b's closed access and nothing wider, no secret in user data.
# --go is run only after the Captain's own yes to this machine. Another size or a second machine needs his word again.
set -euo pipefail
NAME=nostromo-build-2604; TYPE=c7i.12xlarge; AMI=ami-00000000000000000; OWNER=000000000000; LIKE=worker-2
DISK_GB=${DISK_GB:-4096}   # worker_b uses 2.6 TB of 8 TB (16 Dec 2026); a gp3 disk can grow later but never shrink
IOPS=40000; MBPS=2000      # as worker_b, so the two can be compared
export AWS_DEFAULT_REGION=ap-southeast-2 AWS_PAGER=
die() { echo "STOP: $*" >&2; exit 1; }
q() { aws ec2 describe-instances --filters "Name=tag:Name,Values=$1" "Name=instance-state-name,Values=pending,running,stopping,stopped" --query "$2" --output text; }

[ -z "$(q $NAME 'Reservations[].Instances[].InstanceId')" ] || die "an instance named $NAME already exists: $(q $NAME 'Reservations[].Instances[].[InstanceId,State.Name]')"
read -r owner state root < <(aws ec2 describe-images --image-ids $AMI --query 'Images[0].[OwnerId,State,RootDeviceName]' --output text)
[ "$owner" = $OWNER ] && [ "$state" = available ] || die "image $AMI: owner $owner, state $state"
read -r subnet key nsg < <(q $LIKE 'Reservations[0].Instances[0].[SubnetId,KeyName,length(SecurityGroups)]')
[ "$nsg" = 1 ] || die "$LIKE has $nsg security groups, expected 1"
sg=$(q $LIKE 'Reservations[0].Instances[0].SecurityGroups[0].GroupId')
# no IAM role and no user data: the machine gets no AWS rights and no secret
# shellcheck disable=SC2054,SC2206
cmd=(aws ec2 run-instances --image-id $AMI --instance-type $TYPE --count 1 --key-name "$key" --subnet-id "$subnet" --security-group-ids "$sg"
  --associate-public-ip-address --metadata-options HttpTokens=required,HttpEndpoint=enabled --instance-initiated-shutdown-behavior stop
  --block-device-mappings "[{\"DeviceName\":\"$root\",\"Ebs\":{\"VolumeSize\":$DISK_GB,\"VolumeType\":\"gp3\",\"Iops\":$IOPS,\"Throughput\":$MBPS,\"Encrypted\":true,\"DeleteOnTermination\":false}}]"
  --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME},{Key=Fleet,Value=NOSTROMO},{Key=CreatedBy,Value=NOSTROMO-OPTIMISER}]"
                       "ResourceType=volume,Tags=[{Key=Name,Value=$NAME},{Key=Fleet,Value=NOSTROMO}]"
  --client-token "$NAME-20261216" --query 'Instances[0].InstanceId' --output text)
# list price, Sydney, 16 Dec 2026
python3 -I - "$DISK_GB" $IOPS $MBPS <<'P'
import sys
g, i, t = map(int, sys.argv[1:])
m, d = 2.7972 * 24, (g * .096 + (i - 3000) * .006 + (t - 125) * .048) / 30.4
print(f"COST machine ${m:.0f} a day + disk ${d:.0f} a day = ${m + d:.0f} a day, ${(m + d) * 30.4:.0f} a month (list price, no tax)")
P
printf 'LAUNCH'; printf ' %q' "${cmd[@]}"; echo
if [ "${1:-}" != --go ]; then
  if out=$("${cmd[@]}" --dry-run 2>&1); then :; fi
  grep -q DryRunOperation <<< "$out" && echo "DRY: AWS would accept this launch; nothing was started" || die "AWS refused the dry run: $out"
  exit 0
fi
id=$("${cmd[@]}"); echo "LAUNCHED $id $NAME"
aws ec2 wait instance-running --instance-ids "$id"; echo "RUNNING $id. Next: bash bring.sh $id"
