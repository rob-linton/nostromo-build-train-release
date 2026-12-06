set -euo pipefail; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cd "$T"
curl -fsSLo a.zip https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip
curl -fsSLo a.sig https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip.sig
export GNUPGHOME=$T/g; mkdir -m 700 g
gpg --batch -q --keyserver hkps://keyserver.ubuntu.com --recv-keys FB5DB77FD5C118B80511ADA8A6310ACC4672475C 2>&1 | tail -n 2
v=$(gpg --batch --status-fd 1 --verify a.sig a.zip 2>/dev/null || true)
echo "$v" | grep -E '^\[GNUPG:\] (GOODSIG|VALIDSIG|EXPKEYSIG|BADSIG)' | cut -c1-120
echo "$v" | grep -qE '^\[GNUPG:\] VALIDSIG .* FB5DB77FD5C118B80511ADA8A6310ACC4672475C$' || { echo "STOP: signature not valid for the AWS CLI key"; exit 1; }
unzip -q a.zip; sudo ./aws/install -i /usr/local/aws-cli -b /usr/local/bin --update >/dev/null
echo "installed: $(/usr/local/bin/aws --version)"
sudo snap remove aws-cli >/dev/null && echo "snap aws-cli removed"
hash -r; echo "resolves: $(command -v aws) -> $(readlink -f $(command -v aws)) | $(aws --version) | az: $(readlink -f $(command -v az))"
