#!/bin/bash
set -euo pipefail
cd /
task_tmp=$(mktemp -d)
trap 'rm -rf "$task_tmp"' EXIT
curl --fail --location --retry 4 --connect-timeout 20 --speed-limit 1024 --speed-time 30 https://mirrors.aliyun.com/nodejs-release/v24.14.0/node-v24.14.0-linux-x64.tar.xz -o "$task_tmp/node.tar.xz"
echo "41cd79bb7877c81605a9e68ec4c91547774f46a40c67a17e34d7179ef11729df  $task_tmp/node.tar.xz" | sha256sum -c -
mkdir -p /opt/node
tar -xJf "$task_tmp/node.tar.xz" -C /opt/node --strip-components=1
ln -sf /opt/node/bin/node /usr/local/bin/node
ln -sf /opt/node/bin/npm /usr/local/bin/npm
ln -sf /opt/node/bin/npx /usr/local/bin/npx
test "$(node --version)" = v24.14.0
test "$(npm --version)" = 11.9.0
mkdir -p /opt/npm-cache
mkdir -p /opt/node/etc
cat > /opt/node/etc/npmrc <<'EOF'
cache=/opt/npm-cache
registry=https://registry.npmmirror.com/
audit=false
fund=false
EOF
node /env-assets/populate-cache.cjs
chmod -R a+rX /opt/npm-cache
