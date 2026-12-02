#!/bin/sh
set -eu
url=https://mirrors.aliyun.com/nodejs-release/v26.13.0/node-v26.13.0-linux-x64.tar.xz
curl -fL --retry 5 --retry-delay 2 --speed-limit 1024 --speed-time 60 "$url" -o /tmp/node-runtime.tar.xz
echo 'd28a96af6c38596f6d9d97c0ee531c13d238d757742387d1928de822d959e997  /tmp/node-runtime.tar.xz' | sha256sum -c -
mkdir -p /opt/node26
tar -xJf /tmp/node-runtime.tar.xz -C /opt/node26 --strip-components=1
rm /tmp/node-runtime.tar.xz
ln -sf /opt/node26/bin/node /usr/local/bin/node
ln -sf /opt/node26/bin/npm /usr/local/bin/npm
ln -sf /opt/node26/bin/npx /usr/local/bin/npx
/opt/node26/bin/node /env-assets/cache.cjs && mkdir -p /node_modules/@y && ln -s /app /node_modules/@y/y
