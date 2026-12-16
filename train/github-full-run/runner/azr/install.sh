#!/usr/bin/env bash
# Azurite 3.37.0 and its token stand-in where the gated row's harness looks for them; the certificates are made here, for this runner only
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); O=$HOME/opt; export PATH=$O/node-v24.22.3/bin:$PATH
mkdir -p "$O/azurite-3.37.0" "$O/azurite-tls" "$O/azurite-standin"; cp "$H/azure-gated-row.sh" "$H/token-standin.py" "$O/azurite-standin/"; chmod 700 "$O/azurite-standin/azure-gated-row.sh"
cp "$H/package-lock.json" "$O/azurite-3.37.0/"; echo '{"dependencies":{"azurite":"3.37.0"}}' > "$O/azurite-3.37.0/package.json"; (cd "$O/azurite-3.37.0" && npm ci --no-audit --no-fund)
cd "$O/azurite-tls"; openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=full-run test CA" -addext "basicConstraints=critical,CA:TRUE" -keyout ca.key -out ca.pem
openssl req -newkey rsa:2048 -nodes -subj "/CN=127.0.0.1" -keyout key.pem -out leaf.csr
printf 'basicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1,DNS:localhost\n' > leaf.ext
openssl x509 -req -in leaf.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 2 -extfile leaf.ext -out cert.pem; openssl verify -CAfile ca.pem cert.pem
test -x "$O/azurite-3.37.0/node_modules/.bin/azurite-blob" && echo AZURITE-INSTALLED
