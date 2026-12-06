#!/bin/bash
# interim.sh (L9): launch one INTERIM build host in 000000000000 beside ec2-buildnode_a (Captain 12:22 "Interim in old account").
#   interim.sh <ami-id> <name>       name = worker-1 | worker-2
# Same subnet / SG / key as ec2-buildnode_a; ec2-buildnode_a itself is never touched.
set -euo pipefail; R=ap-southeast-2; AMI="$1"; NAME="$2"
[ "$(aws sts get-caller-identity --query Account --output text)" = 000000000000 ] || { echo "STOP: wrong account"; exit 1; }
TAGS="{Key=CreatedBy,Value=NOSTROMO-L9},{Key=Name,Value=$NAME},{Key=Fleet,Value=NOSTROMO}"
mk() { cat <<J
[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":${VOL_GIB:-3000},"VolumeType":"gp3","Iops":$1,"Throughput":$2,"DeleteOnTermination":false,"VolumeInitializationRate":300}},{"DeviceName":"/dev/sdb","NoDevice":""},{"DeviceName":"/dev/sdc","NoDevice":""}]
J
}
run() { aws ec2 run-instances --region $R --image-id "$AMI" --instance-type c7i.24xlarge --subnet-id subnet-00000000 \
  --security-group-ids sg-00000000000000000 --key-name nostromo-build-node_c --associate-public-ip-address --block-device-mappings "$(mk $1 $2)" \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled --instance-initiated-shutdown-behavior stop \
  --tag-specifications "ResourceType=instance,Tags=[$TAGS]" "ResourceType=volume,Tags=[$TAGS]" --query 'Instances[0].InstanceId' --output text; }
I=$(run 40000 2000 2>/var/tmp/lane-fleet/interim-err) || { echo "fast gp3 refused: $(tail -1 /var/tmp/lane-fleet/interim-err); retry 16000/1000"; I=$(run 16000 1000); }
echo "LAUNCHED $NAME $I $(date -u +%FT%TZ)"
