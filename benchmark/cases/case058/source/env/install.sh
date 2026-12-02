#!/bin/bash
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
sed -i 's|http://archive.ubuntu.com/ubuntu/|https://mirrors.aliyun.com/ubuntu/|g; s|http://security.ubuntu.com/ubuntu/|https://mirrors.aliyun.com/ubuntu/|g' /etc/apt/sources.list.d/ubuntu.sources
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl xz-utils pkg-config libssl-dev cmake
curl -fL --connect-timeout 30 --retry 5 --retry-delay 2 --speed-time 30 --speed-limit 1024 -o /tmp/rust.tar.xz https://static.rust-lang.org/dist/rust-1.97.0-x86_64-unknown-linux-gnu.tar.xz
echo '1cf17e4905b841d4c8e3f76467ac148d55fb3f54bf213c86f0d287a36471d904  /tmp/rust.tar.xz' | sha256sum -c -
tar -xf /tmp/rust.tar.xz -C /tmp
/tmp/rust-1.97.0-x86_64-unknown-linux-gnu/install.sh --prefix=/opt/rust --without=rust-docs
ln -s /opt/rust/bin/rustc /usr/local/bin/rustc
ln -s /opt/rust/bin/rustdoc /usr/local/bin/rustdoc
printf '#!/bin/sh\nexport CARGO_HOME=/opt/cargo\nexec /opt/rust/bin/cargo "$@"\n' > /usr/local/bin/cargo
chmod 755 /usr/local/bin/cargo
python3 /env-assets/vendor.py
mkdir -p /opt/cargo
printf '[net]\noffline = true\n' > /opt/cargo/config.toml
chmod -R a+rX /opt/cargo /opt/rust
rm -rf /tmp/rust.tar.xz /tmp/rust-1.97.0-x86_64-unknown-linux-gnu
