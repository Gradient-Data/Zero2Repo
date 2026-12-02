#!/bin/sh
set -eu
curl -fL --connect-timeout 20 --retry 5 --retry-all-errors --speed-time 30 --speed-limit 10240 https://go.dev/dl/go1.27.3.linux-amd64.tar.gz -o /tmp/go.tar.gz
echo '65efbc80fdc1fa2cd2631cad5b481777a68e8725f34e89f50fc6ac714e379b40  /tmp/go.tar.gz' | sha256sum -c -
tar -C /usr/local -xzf /tmp/go.tar.gz
rm /tmp/go.tar.gz
export PATH=/usr/local/go/bin:$PATH
export GOPATH=/opt/go GOTOOLCHAIN=local GOPROXY=https://mirrors.aliyun.com/goproxy/,direct GOSUMDB=off
python3 /env-assets/prefetch.py
chmod -R a+rX /opt/go
printf '\nGOPATH=/opt/go\nGOPROXY=off\nGOTOOLCHAIN=local\n' >> /usr/local/go/go.env
ln -s /usr/local/go/bin/go /usr/local/bin/go
