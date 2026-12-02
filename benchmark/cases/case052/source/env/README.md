# Offline browser runtime

The recipe installs the toolchains with `install.py`, then the browser runtime
with `install_browser.py`. Both steps run without the product checkout.

`browser-package.json` is the repository's browser-test dependency manifest.
`browser-package-lock.json` preserves its npm dependency graph, exact versions,
and integrity records; only registry URLs change to the preferred npm mirror.
`install_npm.py` prefetches each locked archive with bounded, resumable
transfers and verifies its original integrity record. npm populates its content
cache from those verified archives, then `npm ci --offline --ignore-scripts`
installs these third-party dependencies under
`/opt/browser-automation`. The system Node.js module search directory exposes
Puppeteer to callers in `/app` and its subdirectories without environment
assignments or runtime installation.

The browser version in `dependencies.json` is the Chrome revision declared by
Puppeteer Core 23.11.1 in `lib/cjs/puppeteer/revisions.js`. Chrome for Testing is
downloaded from Google's official public storage: the source preference table
has no Alibaba Cloud source for this distribution. The archive is size-pinned
and SHA-256 checked before extraction. `download.py` provides the same verified
transfer logic for toolchains; existing toolchain versions, sources and checksums
are preserved. Parallel byte ranges use that same
versioned official object. Interrupted ranges retain progress only after their
Content-Range matches the requested interval; the complete archive is checked
before use.

`browser-system-packages.json` locks the Ubuntu 24.04 dependency closure for the
browser's NSS, accessibility, sound, graphics, font and rendering libraries.
The exact versions, official package paths and SHA-256 values come from Ubuntu
package metadata originally obtained through the Alibaba Cloud Ubuntu mirror.
All 67 packages now use Ubuntu's official archive at the fixed snapshot
`https://snapshot.ubuntu.com/ubuntu/20261116T000000Z/`, retaining their exact
versions, pool paths and SHA-256 values. Every locked URL was checked at this
snapshot. The live mirror no longer serves the pinned Mesa artifact (HTTP 404);
Launchpad records Mesa 25.2.8-0ubuntu0.24.04.4 as published on October 6, 2026,
superseded on November 17 and removed on November 19. The November 16 snapshot
precedes that removal and serves the whole locked graph. Pinned distribution
packages use this historical official source rather than a rotating live mirror.
Installation fetches those exact packages and checks every checksum before
invoking dpkg; it does not resolve a new graph against a changing apt index,
change versions, or switch sources after a download failure.

The browser lives under `/opt/browser-runtime`. Its executable is also exposed
as `chromium`. The root Puppeteer configuration points to this system executable
and disables automatic downloads. It is read during Puppeteer's documented
configuration search from the product directory. All runtime resources are
readable and executable by non-root users; browser profiles use normal temporary
directories. Launchers should pass `--no-sandbox`, as the original browser tests
do for hosts where unprivileged sandbox namespaces are unavailable.

Only UTF-8 installer code, manifests and integrity metadata are shipped here.
No browser archive, third-party package source or product implementation is
included. Browser operation, DOM computation and WebAssembly workers are checked
with the real runtime, offline, as the judge user through the casebox test entry.

# Shared product build

The manifest and recipe lock contain the same build command. Image warming
uses the locked upstream checkout, while judge builds use the renamed product.
The command reads the current checkout's native npm package metadata to identify
its build script and executable, and selects the binary package using Node's
platform and architecture against the package's declared OS and CPU. It runs
Make, generates the native JavaScript API, links the local native packages, and
generates the WebAssembly Node and browser APIs in both contexts. No product
name is embedded in the command, and no build phase is optional. Missing or
ambiguous metadata, conflicting package links, and subprocess errors fail the
build directly. Installation remains independent of the product checkout.
