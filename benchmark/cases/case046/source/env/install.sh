#!/bin/sh
set -eu
while read -r component checksum; do
    archive="${component}-1.90.0-x86_64-unknown-linux-gnu"
    python3 /env-assets/download.py "https://static.rust-lang.org/dist/${archive}.tar.xz" "/tmp/${archive}.tar.xz" "$checksum"
    tar -xf "/tmp/${archive}.tar.xz" -C /tmp
    "/tmp/${archive}/install.sh" --prefix=/usr/local --disable-ldconfig
    rm -rf "/tmp/${archive}" "/tmp/${archive}.tar.xz"
done <<'EOF'
rustc 48c2a42de9e92fcae8c24568f5fe40d5734696a6f80e83cc6d46eef1a78f13c9
cargo 9853db03d68578a30972e2755c89c66aec035fec641cf8f3a7117c81eec2578d
rust-std 663f4ab7945b392d5e5294dec1b050a66820a20e86f084ec37eeb0f2f7ff5569
EOF
python3 /env-assets/install.py
python3 /env-assets/install-js.py
