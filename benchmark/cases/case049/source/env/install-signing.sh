#!/bin/sh
set -eu
export DEBIAN_FRONTEND=noninteractive

# A fixed official archive retains these versions after live mirrors update.
# APT verifies the signed repository metadata and each package's checksum.
signing_sources=/tmp/signing-runtime.list
signing_lists=/tmp/signing-runtime-lists
mkdir -p "$signing_lists/partial"
cat > "$signing_sources" <<'EOF'
deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260201T000000Z/ noble main universe
deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260201T000000Z/ noble-updates main universe
deb [check-valid-until=no] https://snapshot.ubuntu.com/ubuntu/20260201T000000Z/ noble-security main universe
EOF

# Use only the snapshot, independent of the base image's live mirror settings.
signing_apt() {
    apt-get -o Dir::Etc::sourcelist="$signing_sources" \
        -o Dir::Etc::sourceparts=- -o Dir::State::lists="$signing_lists" \
        -o Acquire::Retries=5 -o Acquire::http::Timeout=60 \
        -o Acquire::https::Timeout=60 "$@"
}
signing_apt update
signing_apt install -y --no-install-recommends \
    libgpg-error-dev=1.47-3build2.1 \
    libgcrypt20-dev=1.10.3-2build1 \
    libassuan-dev=2.5.6-1build1 \
    libksba-dev=1.6.6-1build1 \
    libnpth0-dev=1.6-3.1build1 \
    openssh-client=1:9.6p1-3ubuntu13.14 \
    pinentry-curses=1.2.1-3ubuntu5
rm -rf "$signing_sources" "$signing_lists"

# Keep the existing GnuPG release and correct its PKCS#12 KDF's
# fixed-width integer serialization (see README.md).
# No Alibaba Cloud source is listed for GnuPG release archives.
curl -fL --retry 5 --connect-timeout 30 --speed-limit 1024 --speed-time 60 \
    https://gnupg.org/ftp/gcrypt/gnupg/gnupg-2.4.4.tar.bz2 -o /tmp/gnupg.tar.bz2
echo '67ebe016ca90fa7688ce67a387ebd82c6261e95897db7b23df24ff335be85bc6  /tmp/gnupg.tar.bz2' | sha256sum -c -
tar -xjf /tmp/gnupg.tar.bz2 -C /tmp
cd /tmp/gnupg-2.4.4
patch --batch --fuzz=0 -p1 < /env-assets/gnupg-pkcs12-padding.patch
./configure --prefix=/opt/gnupg --disable-doc --disable-nls \
    --disable-dirmngr --disable-scdaemon --disable-g13 --disable-wks-tools
make -j4
make install
for program in gpg gpgv gpgsm gpg-agent gpgconf gpg-connect-agent; do
    ln -sf /opt/gnupg/bin/"$program" /usr/local/bin/"$program"
done
chmod -R a+rX /opt/gnupg
cd /
rm -rf /tmp/gnupg.tar.bz2 /tmp/gnupg-2.4.4
