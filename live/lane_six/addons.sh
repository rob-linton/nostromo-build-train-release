mk () 
{ 
    S=$1 V=$2;
    s=${S:0:8};
    cat > s-l6gwo-$s.txt <<E
T:gateway-deb-2604|( export PATH=\$HOME/.cargo/bin:\$PATH CARGO_PROFILE_RELEASE_LTO=off; cd .. || exit 2; A=\$HOME/review_lane/artifacts/addons-$s; mkdir -p \$A; rm -f \$A/ExampleOrg*; D=\$HOME/review_lane/raw/named; mkdir -p \$D; R=\$D/l6gwo-$s.out; [ "\$(git rev-parse HEAD)" = $S ] || { echo WRONG-HEAD; exit 5; }; cp deploy/ExampleOrg-support-gateway/debian/control /tmp/l6gwo.ctl.\$\$; sed -i "s/^Version:.*/Version: $V/" deploy/ExampleOrg-support-gateway/debian/control; ./scripts/build-ExampleOrg-gateway-package.sh --arch amd64 --build-broker --require-real-broker --out \$A > \$R 2>&1; r=\$?; cp /tmp/l6gwo.ctl.\$\$ deploy/ExampleOrg-support-gateway/debian/control; rm -f /tmp/l6gwo.ctl.\$\$; tail -n 12 \$R | cut -c1-250; [ \$r = 0 ] || exit \$r; f=\$A/ExampleOrg-support-gateway_${V}_amd64.deb; dpkg-deb -f \$f Package Version Architecture X-ExampleOrg-Ubuntu && bash scripts/gateway-deb-content-gate.sh \$f | tail -n 2 )
T:ocr-deb-and-offline-bundle|( cd .. || exit 2; A=\$HOME/review_lane/artifacts/addons-$s; mkdir -p \$A; ./scripts/build-sampleci-ocr-package.sh --version $V --out-dir \$A || exit 7; O=\$A/sampleci-ocr_${V}_all.deb; ./scripts/build-sampleci-ocr-offline-bundle.sh --addon \$O --arch amd64 --suite resolute --out-dir \$A --with-source 2>&1 | tail -n 12 | cut -c1-250; r=\${PIPESTATUS[0]}; ls -la \$A | cut -c1-140; exit \$r )
E

}
