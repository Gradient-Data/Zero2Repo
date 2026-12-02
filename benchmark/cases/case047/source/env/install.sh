#!/bin/bash
set -euo pipefail
# The pinned release components are absent from the Alibaba Cloud mirror.
python3 /env-assets/download-toolchain.py
for component in rustc cargo rust-std; do
    distribution="$component-1.90.0-x86_64-unknown-linux-gnu"
    tar -xJf "/tmp/$distribution.tar.xz" -C /tmp
    "/tmp/$distribution/install.sh" --prefix=/opt/rust --disable-ldconfig
    rm -rf "/tmp/$distribution.tar.xz" "/tmp/$distribution"
done
ln -s /opt/rust/bin/rustc /usr/local/bin/rustc
ln -s /opt/rust/bin/rustdoc /usr/local/bin/rustdoc
python3 /env-assets/install-dependencies.py
install -m 755 /env-assets/install-python-extension.py /usr/local/bin/install-python-extension
mkdir -p /opt/cargo
cat > /opt/cargo/config.toml <<'TOML'
[source.crates-io]
replace-with = "offline-packages"
[source.offline-packages]
local-registry = "/opt/offline-packages"
[net]
offline = true
TOML
cat > /usr/local/bin/cargo <<'WRAPPER'
#!/bin/sh
export CARGO_HOME=/opt/cargo
umask 000
exec /opt/rust/bin/cargo "$@"
WRAPPER
chmod 755 /usr/local/bin/cargo
# External callers can compile their own consumers as the unprivileged judge.
chmod -R a+rwX /opt/cargo
