#!/bin/bash
# launch.sh (L9): launch one build host in the CONFIRMED target account. Nothing here names an account:
#   launch.sh <aws-profile> <ami-id> <subnet-id> <name>        (name = nostromo-buildnode_b | nostromo-buildnode_c)
# First run in an account also imports the public key and creates the SG (idempotent by name).
set -euo pipefail; set +x; umask 077
P="$1"; AMI="$2"; SUB="$3"; NAME="$4"; R=ap-southeast-2; A=(--profile "$P" --region $R)
KEY_SSM=/nottracked/example-observer/ssh-nostromo-build-node_c-0720c8b.txt
SSM=$/nonexistent/review/credential-helper-disabled; KP=nostromo-build-fleet; SGN=nostromo-build-fleet
TAGS="{Key=CreatedBy,Value=NOSTROMO-L9},{Key=Name,Value=$NAME}"
if ! aws ec2 describe-key-pairs "${A[@]}" --key-names $KP >/dev/null 2>&1; then
  PUB=$(python3 -I $SSM get $KEY_SSM --out - 2>/dev/null | ssh-keygen -y -f /dev/stdin)   # public half only
  [[ "$PUB" == ssh-0720c8b\ * ]] || { echo "STOP: could not derive the public key"; exit 1; }
  aws ec2 import-key-pair "${A[@]}" --key-name $KP --public-key-material "$(printf '%s' "$PUB" | base64 -w0)" \
    --tag-specifications "ResourceType=key-pair,Tags=[{Key=CreatedBy,Value=NOSTROMO-L9}]" --query KeyPairId --output text
fi
VPC=$(aws ec2 describe-subnets "${A[@]}" --subnet-ids "$SUB" --query 'Subnets[0].VpcId' --output text)
SG=$(aws ec2 describe-security-groups "${A[@]}" --filters Name=group-name,Values=$SGN Name=vpc-id,Values="$VPC" --query 'SecurityGroups[0].GroupId' --output text)
if [ "$SG" = None ]; then
  SG=$(aws ec2 create-security-group "${A[@]}" --group-name $SGN --vpc-id "$VPC" --description "NOSTROMO build fleet: ssh from the dev box egress only" \
    --tag-specifications "ResourceType=security-group,Tags=[{Key=CreatedBy,Value=NOSTROMO-L9}]" --query GroupId --output text)
  aws ec2 authorize-security-group-ingress "${A[@]}" --group-id "$SG" \
    --ip-permissions 'IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=198.51.100.34/32,Description="NOSTROMO dev box egress (OD-55)"}]' >/dev/null
  echo "SG $SG created"
fi
[ "$AMI" = --prep-only ] && { echo "PREP key=$KP sg=$SG vpc=$VPC"; exit 0; }
BDM="$(cat <<J
[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":${VOL_GIB:-3000},"VolumeType":"gp3","Iops":${VOL_IOPS:-40000},"Throughput":${VOL_MBS:-2000},"Encrypted":true,"DeleteOnTermination":false,"VolumeInitializationRate":300}},{"DeviceName":"/dev/sdb","NoDevice":""},{"DeviceName":"/dev/sdc","NoDevice":""}]
J
)"
I=$(aws ec2 run-instances "${A[@]}" --image-id "$AMI" --instance-type c7i.24xlarge --subnet-id "$SUB" --security-group-ids "$SG" \
  --key-name $KP --associate-public-ip-address --block-device-mappings "$BDM" \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled --instance-initiated-shutdown-behavior stop \
  --tag-specifications "ResourceType=instance,Tags=[$TAGS]" "ResourceType=volume,Tags=[$TAGS]" \
  --query 'Instances[0].InstanceId' --output text)
echo "LAUNCHED $NAME $I $(date -u +%FT%TZ)"
