# Offline environment inputs

`npm-packages.json` contains the third-party package entries from the original npm lock, including their installation paths, versions, official archive URLs and integrity fields. The installer fetches the entries compatible with Linux x64 and glibc, deduplicates identical archives, verifies their original integrity fields, and stores their extracted contents under `/opt/offline/npm`.

`crates.json` contains the registry packages from the Rust lock. Workspace members are compiled from the supplied source tree. The installer verifies each registry archive against its lock checksum and creates a Cargo directory source with per-file checksums. `/opt/cargo/config.toml` selects this source and disables network access.

`toolchains.json` pins Node.js to the CI version, Rust and its formatting, source and WebAssembly components to the repository toolchain date, the binding generator to the Rust lock version, and the WebAssembly optimizer to the version used by the locked build tooling. Large tool archives use byte ranges when the server advertises support; the assembled archive is checked against the pinned whole-file checksum.

`build.py` reads the supplied tree's own manifests and locks, validates them against the dependency export, materializes the locked third-party npm layout, applies the repository's dependency patches, regenerates AST conversion files, and compiles the native and WebAssembly bindings. `bootstrap.mjs` uses the locked third-party compiler to compile the current product source, then runs the repository's original build configuration with that source-built implementation. The final outputs include the CLI, CommonJS and ES module libraries, declarations, and browser bundles.

`external-interfaces.json` records third-party artifacts that import the product by its original package name. Build-time package aliases resolve those imports to the implementation compiled from the supplied source. Installation fetches only third-party dependencies and toolchains.

The lock's published product package and its platform-specific native packages are deliberately excluded from the dependency export. The build bootstraps from the current source using esbuild, then uses that implementation to execute the repository's build configuration. No prebuilt product is installed. The build copies dependencies and native outputs into the supplied tree so the CLI and library remain usable when only that tree is transferred to the non-root, read-only judge container.

`download-sources.json` pins one source for each npm, crate and build-toolchain archive. All 1,260 selected URLs were checked before pinning: Alibaba serves the selected npm, crate and Node archives; dated Rust and the GitHub release tools use official sources. Installation retries that single pinned source and never switches sources after a failed download. Archive integrity remains pinned by the original lock fields or toolchain SHA-256.

`ubuntu-packages.json` pins CMake 3.28.3-1build7 and all seven additional libraries/data packages installed on the pipeline base, with versions and SHA-256 from Ubuntu noble/main metadata. All eight archives are downloaded during installation from the official Ubuntu snapshot at `http://snapshot.ubuntu.com/ubuntu/20261113T000000Z/`, using their original `pool/` paths. No apt resolver selects unpinned dependencies.

Downloads retry transient transport errors, including TLS failures, against the same pinned URL (`curl --retry-all-errors`); retries never select a different source or version.

## Headless browser runtime

`install.py` invokes `install-browser.py` during the source-independent installation. `browser.json` pins the full Linux x64 Chrome for Testing distribution to 155.0.8059.79, the version declared by the locked puppeteer-core 25.14.0 package's `lib/puppeteer/revisions.js`. Its official Google Storage archive is verified with SHA-256 before extraction to `/opt/chrome-for-testing`; `/usr/local/bin/chromium` exposes the executable. Google Chrome for Testing has no Alibaba source in the prescribed mirror table, so this download uses Google's official versioned URL.

`browser-packages.json` records the 66 additional Ubuntu noble runtime packages needed after the existing CMake/system-library installation (including NSS, GLib, accessibility, X11, GBM/Mesa, audio and fonts), with exact versions, official package metadata SHA-256 and URLs in the same fixed Ubuntu snapshot. These are downloaded and verified before `dpkg --install`; no runtime apt resolution is used. The browser and its dependencies reside in the image, independent of the source build and `/app` transfer. No product package or source is installed by this step.

For the isolated offline judge, launch with `--headless --no-sandbox --disable-dev-shm-usage`, a writable temporary `--user-data-dir`, and writable temporary HOME/XDG directories. This allows the non-root judge to run without privileged namespace creation or a display server. The executable remains a normal browser and passes through caller options; installation does not disable errors or replace browser execution with Node.

## Ubuntu archive retention

All 74 Ubuntu package archives use the fixed official snapshot `20261113T000000Z`, taken after these versions were published and while they were available. Pinned distribution packages require a historical archive rather than a live mirror: the Alibaba URLs for Mesa `25.2.8-0ubuntu0.24.04.4` now return HTTP 404. The snapshot preserves the exact versions and SHA-256 values, including Mesa and GBM; installation never changes versions or switches download sources. All archives are fetched during installation, and no third-party archives are shipped in these assets.
