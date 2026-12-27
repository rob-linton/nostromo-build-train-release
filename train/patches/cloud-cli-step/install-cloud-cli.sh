#!/bin/bash
# install-cloud-cli.sh [<parent folder>]  (default /home/builduser/opt). Runs ON the build machine as builder, no root. Puts the real aws 2.31.35
# and az 2.90.0 into one new read-only folder for the two deploy-lane-refusal tests; no other program finds it (it is on nobody's PATH).
# No account, no login, no configuration: the tests give both programs made-up keys and stand-in servers on 127.0.0.1.
# Where the two numbers come from (27 Dec 2026): aws: the .sig beside the archive, good by the AWS CLI Team's key
# FB5DB77FD5C118B80511ADA8A6310ACC4672475C. az: the SHA256 of azure-cli_2.90.0-1~noble in Microsoft's Packages list, whose own sha256 is in the
# InRelease signed by BC528686B50D79E339D3721CEB3E94ADBE1229CF.
# az runs behind a wrapper: telemetry off, and every address but the machine itself goes to a closed port (the observer, 27 Dec 2026 11:13 AEDT):
# az has no switch for its first-run download of Microsoft's newest version number, and a test must not hang on a server outside.
set -euo pipefail; umask 022
N=cloud-cli-aws2.31.35-az2.90.0; R=${1:-/home/builduser/opt}; D=$R/$N
[ ! -e "$D" ] || { echo "REFUSED: $D is there already"; exit 2; }
W=$(mktemp -d "$R/.cloud-cli.XXXXXX"); trap 'rm -rf "${W:?}"' EXIT; cd "$W"
curl --proto "=https" --tlsv1.2 -fsSL -o aws.zip https://awscli.amazonaws.com/awscli-exe-linux-x86_64-2.31.35.zip
curl --proto "=https" --tlsv1.2 -fsSL -o az.deb "https://packages.microsoft.com/repos/azure-cli/pool/main/a/azure-cli/azure-cli_2.90.0-1~noble_amd64.deb"
printf '%s  %s\n' 627ef29288817982534e9dd1c7c654d8d17923cc714e1f6bb819a3cc171bf176 aws.zip ac305806dda839e0857c35f26c05ac7eeecbfdf3ca1c2cc562e1d5124cd044ab az.deb | sha256sum -c -
mkdir x dx out out/bin; python3 -I -c 'import zipfile,os
z=zipfile.ZipFile("aws.zip")
for i in z.infolist():
    p=z.extract(i,"x"); m=(i.external_attr>>16)&0o777
    if m and not i.is_dir(): os.chmod(p,m)'
dpkg-deb -x az.deb dx; mv x/aws/dist out/aws-dist; mv dx/opt/az out/az-dist; ln -s ../aws-dist/aws out/bin/aws
printf '#!/bin/bash\nexport AZURE_CORE_COLLECT_TELEMETRY=no HTTPS_PROXY=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 http_proxy=http://127.0.0.1:9 NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost\nexec "${BASH_SOURCE[0]%%/*}/../az-dist/bin/python3" -Im azure.cli "$@"\n' > out/bin/az; chmod 755 out/bin/az
chmod -R a-w out; chmod u+w out; mv out "$D"; chmod a-w "$D"; chmod -R u+w "$W"
echo "TREE $(cd "$D" && { find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum; find . -type l -printf '%p -> %l\n' | LC_ALL=C sort; } | sha256sum | cut -c1-64) $D"
