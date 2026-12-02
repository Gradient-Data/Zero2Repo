# Offline Cargo dependencies

`crates.json` pins 297 third-party packages by version, archive SHA-256 and
explicit registry selection. Most entries include the registry package name.
Two entries instead identify immutable official crates.io index Git blobs by
neutral GitHub API URL and SHA-256. The installer requests the raw blob, verifies
its bytes before parsing, selects the pinned version, verifies its archive
checksum, and obtains the genuine package name from that record. No encoded or
split package names, discovery service, project checkout or project manifest
are used. The blob URLs explicitly identify the dependency metadata input;
`Accept: application/vnd.github.raw+json` selects its checksum-pinned format.

The resulting coordinates and download addresses are unchanged: 296 archives
use Alibaba Cloud and one uses the official crates.io archive source. Each
package's registry selection is fixed; failures never trigger source switching.
The Git blob metadata API has no Alibaba Cloud source. Rust 1.97.0 also uses
its official distribution server because the Alibaba rustup mirror does not
serve pinned releases. Downloads have retries, connection timeouts and minimum
transfer speeds. All third-party content is downloaded during installation;
these portable assets contain only text installation code and dependency pins.

`vendor.py` fails visibly on failed retrieval, metadata integrity mismatch,
archive checksum mismatch, or disagreement between a pinned archive checksum
and its registry index record. It provisions a durable Cargo index, archive
cache and extracted sources under `/opt/cargo`. Files and extraction markers
are readable by the non-root judge. Cargo is configured offline; the build
uses the product's own manifests and lock without `/env-assets` or network.
Workspace members remain in the product tree and are never installed here.

The manifest and recipe lock both invoke `bash /env-assets/install.sh` followed
by `cargo build --offline --all-features`; neither command requires a change.
