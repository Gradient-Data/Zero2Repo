#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
# A dated official archive pins the complete system dependency graph. These
# packages implement the CMake requirements and the optional CI features.
cat > /etc/apt/sources.list.d/build-snapshot.sources <<'SOURCES'
Types: deb
URIs: https://snapshot.ubuntu.com/ubuntu/20261130T000000Z/
Suites: noble noble-updates noble-security
Components: main universe
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
Check-Valid-Until: no
SOURCES
APT_OPTIONS=(-o Dir::Etc::sourcelist=/dev/null -o Dir::Etc::sourceparts=/etc/apt/build-sources -o Acquire::Retries=5 -o Acquire::http::Timeout=60 -o Acquire::https::Timeout=60)
mkdir -p /etc/apt/build-sources
mv /etc/apt/sources.list.d/build-snapshot.sources /etc/apt/build-sources/
apt-get "${APT_OPTIONS[@]}" update
apt-get "${APT_OPTIONS[@]}" install -y --no-install-recommends cmake ninja-build libboost-date-time-dev libboost-filesystem-dev libboost-iostreams-dev libboost-regex-dev libboost-test-dev libboost-python-dev libgmp-dev libmpfr-dev libicu-dev libedit-dev libgpgmepp-dev libgpgme-dev libgpg-error-dev gnupg python3-dev python3-pytest tzdata zlib1g-dev libbz2-dev
# Use the distro interpreter for both the Boost.Python ABI and the judge.
ln -sf /usr/bin/python3 /usr/local/bin/python3
if [ -d /opt/conda/bin ]; then ln -sf /usr/bin/python3 /opt/conda/bin/python3; fi
