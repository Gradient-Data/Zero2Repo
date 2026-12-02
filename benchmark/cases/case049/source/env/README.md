Local signing runtime
=====================

`install-signing.sh` builds GnuPG 2.4.4 for the real OpenPGP and S/MIME
programs and their shared agent. It also installs terminal pinentry and
OpenSSH key, signing and agent tools. These work offline for an unprivileged
user with a writable temporary key store. No product code or signing
identities are installed.

GnuPG's PKCS#12 SHA-1 key derivation in `sm/minip12.c:string_to_key` writes
an unsigned MPI into each 64-byte intermediate block. `gcry_mpi_print` omits
leading zero bytes. When a block begins with zero, the next digest round
therefore consumes a shifted block with stale trailing bytes, deriving the
wrong 3DES key. This explains intermittent rejection of valid credentials;
the preserved failing bundle exercises that path. The same code is still
present in upstream 2.4.9 and 2.5.24; an unmodified 2.4.9 build also failed
the preserved credential replay.

`gnupg-pkcs12-padding.patch` restores fixed-width big-endian serialization
by moving the printed bytes to the right and zeroing the omitted prefix.
It applies to all such KDF blocks, without inspecting certificates, salts,
credentials or product behavior. The installer downloads the official 2.4.4
archive, verifies its pinned SHA256, and applies this inspectable patch with
zero fuzz before building into `/opt/gnupg`. Programs are exposed in
`/usr/local/bin`; compiled agent paths remain within `/opt/gnupg`. Optional
network, smartcard and WKS components are disabled; local key creation,
signing and verification remain available.

There is no Alibaba Cloud source listed for GnuPG release archives, so the
recipe uses the official gnupg.org source. Explicit build dependency and
runtime package versions and their transitive dependencies come from the
official Ubuntu snapshot at 20260201T000000Z. Pinned distribution packages
use this archive rather than Alibaba Cloud's live mirror, which does not
retain superseded versions. APT checks Ubuntu's signed metadata and package
checksums; only metadata expiry is disabled for this historical snapshot.

The existing pinned Rust toolchain uses static.rust-lang.org because the
Alibaba Cloud rustup mirror serves only current stable releases.
