#!/bin/sh
set -eu
export DEBIAN_FRONTEND=noninteractive
sh /env-assets/install-signing.sh
mkdir -p /opt/rust /opt/cargo /opt/vendor
curl -fL --retry 5 --connect-timeout 30 --speed-limit 1024 --speed-time 60 https://static.rust-lang.org/dist/rust-1.93.1-x86_64-unknown-linux-gnu.tar.xz -o /tmp/rust.tar.xz
echo '518872275a3648f735471d7add854d39171c5a6b17f423c4d7f931f52120c2af  /tmp/rust.tar.xz' | sha256sum -c -
tar -xJf /tmp/rust.tar.xz -C /tmp
/tmp/rust-1.93.1-x86_64-unknown-linux-gnu/install.sh --prefix=/opt/rust --components=rustc,cargo,rust-std-x86_64-unknown-linux-gnu --disable-ldconfig
ln -sf /opt/rust/bin/rustc /usr/local/bin/rustc
ln -sf /opt/rust/bin/rustdoc /usr/local/bin/rustdoc
cat > /usr/local/bin/cargo <<'EOF'
#!/bin/sh
export CARGO_HOME=/opt/cargo
exec /opt/rust/bin/cargo "$@"
EOF
chmod 755 /usr/local/bin/cargo
python3 /env-assets/vendor.py
cat > /opt/cargo/config.toml <<'EOF'
[source.crates-io]
replace-with = "vendored-sources"
[source.vendored-sources]
directory = "/opt/vendor"
[net]
offline = true
EOF
chmod -R a+rX /opt/rust /opt/cargo /opt/vendor
rm -rf /tmp/rust.tar.xz /tmp/rust-1.93.1-x86_64-unknown-linux-gnu
