#!/bin/sh
set -eu
export DEBIAN_FRONTEND=noninteractive
cat > /etc/apt/sources.list.d/recipe.sources <<'SOURCES'
Types: deb
URIs: https://mirrors.aliyun.com/ubuntu/
Suites: noble noble-updates noble-security
Components: main universe
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
SOURCES
apt-get -o Dir::Etc::sourcelist=sources.list.d/recipe.sources -o Dir::Etc::sourceparts=- -o Acquire::Retries=3 -o Acquire::https::Timeout=60 -o APT::Update::Error-Mode=any update
apt-get -o Dir::Etc::sourcelist=sources.list.d/recipe.sources -o Dir::Etc::sourceparts=- -o Acquire::Retries=3 -o Acquire::https::Timeout=60 install -y --no-install-recommends build-essential=12.10ubuntu1 make=4.3-4.1build2 python3=3.12.3-0ubuntu2.1 python3-pytest=7.4.4-1
make --version
cc --version
python3 -m pytest -p no:cacheprovider --version
