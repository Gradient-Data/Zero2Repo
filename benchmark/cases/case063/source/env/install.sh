#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
sed -i -E 's@https?://(archive|security).ubuntu.com/ubuntu/?@https://mirrors.aliyun.com/ubuntu/@g' /etc/apt/sources.list.d/ubuntu.sources
apt-get -o Acquire::Retries=4 -o Acquire::https::Timeout=60 update
apt-get -o Acquire::Retries=4 -o Acquire::https::Timeout=60 install -y --no-install-recommends cmake=3.28.3-1build7 libclang-18-dev=1:18.1.3-1ubuntu1 graphviz=2.42.2-9ubuntu0.1
python3 /env-assets/install.py
