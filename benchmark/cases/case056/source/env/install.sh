#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
fetch() {
    curl --fail --location --silent --show-error --retry 5 --retry-all-errors --connect-timeout 30 --speed-limit 1024 --speed-time 60 "$1" --output "$2"
}
fetch https://mirrors.aliyun.com/nodejs-release/v24.15.0/node-v24.15.0-linux-x64.tar.xz /tmp/runtime.tar.xz
echo '472655581fb851559730c48763e0c9d3bc25975c59d518003fc0849d3e4ba0f6  /tmp/runtime.tar.xz' | sha256sum --check
mkdir -p /opt/node
tar -xJf /tmp/runtime.tar.xz --strip-components=1 -C /opt/node
for executable in node npm npx; do ln -sf /opt/node/bin/$executable /usr/local/bin/$executable; done
fetch https://registry.npmmirror.com/pnpm/-/pnpm-11.21.0.tgz /tmp/manager.tgz
python3 - <<'CHECK'
import base64, hashlib
expected = 'UhcFvOaJkk6scvWjWHEi82JonvZXHlW6gAdv1jfBETLs/62ib61Op5xIW/3b/T1aKlsFgFp36JPeceyKbMo7sQ=='
assert base64.b64encode(hashlib.sha512(open('/tmp/manager.tgz','rb').read()).digest()).decode() == expected
CHECK
mkdir -p /opt/pnpm /opt/dependency-store /opt/dependency-cache /opt/dependency-input
tar -xzf /tmp/manager.tgz --strip-components=1 -C /opt/pnpm
ln -sf /opt/pnpm/bin/pnpm.mjs /usr/local/bin/pnpm
# fetch consumes the exported third-party graph without project manifests.
cp /env-assets/dependencies.yaml /opt/dependency-input/pnpm-lock.yaml
cd /opt/dependency-input
pnpm fetch --ignore-scripts --store-dir /opt/dependency-store --cache-dir /opt/dependency-cache --registry https://registry.npmmirror.com/ --fetch-retries 5 --fetch-timeout 120000
cd /
rm -rf /opt/dependency-input /tmp/runtime.tar.xz /tmp/manager.tgz
chmod -R a+rX /opt/node /opt/pnpm /opt/dependency-store /opt/dependency-cache
