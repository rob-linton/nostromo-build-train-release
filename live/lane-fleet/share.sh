#!/bin/bash
# share.sh (L9): AFTER the XO confirms the target account. Runs in the SOURCE account (000000000000, default profile).
#   share.sh <target-account-id> <cmk-snapshot-id> <image-name>
# Grants the target use of the share CMK, registers an AMI from the CMK snapshot (attributes copied from
# ami-00000000000000000), and shares the AMI and its snapshot with the target. Prints each change + revert.
set -euo pipefail; R=ap-southeast-2; T="$1"; SNAP="$2"; NAME="$3"; SRC=$(aws sts get-caller-identity --query Account --output text)
[ "$SRC" = 000000000000 ] || { echo "STOP: source profile is $SRC"; exit 1; }
[[ "$T" =~ ^[0-9]{12}$ ]] || { echo "STOP: bad account"; exit 1; }
AMI=$(aws ec2 register-image --region $R --name "$NAME" --description "NOSTROMO build fleet image (ec2-buildnode_a root under the share CMK)" \
  --architecture x86_64 --root-device-name /dev/sda1 --virtualization-type hvm --ena-support --sriov-net-support simple \
  --boot-mode uefi-preferred --imds-support v2.0 \
  --block-device-mappings "[{\"DeviceName\":\"/dev/sda1\",\"Ebs\":{\"SnapshotId\":\"$SNAP\",\"VolumeType\":\"gp3\",\"DeleteOnTermination\":true}}]" \
  --tag-specifications 'ResourceType=image,Tags=[{Key=CreatedBy,Value=NOSTROMO-L9}]' --query ImageId --output text)
echo "CHANGE register-image $AMI from $SNAP | revert: aws ec2 deregister-image --region $R --image-id $AMI"
aws ec2 modify-image-attribute --region $R --image-id "$AMI" --launch-permission "Add=[{UserId=$T}]"
aws ec2 modify-snapshot-attribute --region $R --snapshot-id "$SNAP" --attribute createVolumePermission --operation-type add --user-ids "$T"
echo "CHANGE share $AMI + $SNAP with $T | revert: modify-image-attribute --launch-permission Remove=[{UserId=$T}]; modify-snapshot-attribute --operation-type remove --user-ids $T"
