# Headless browser runtime

`install.py` invokes `install-browser.py` before installing the existing language
and dependency toolchains. `browser.json` pins Chrome for Testing headless shell
157.0.8103.50 for Linux x86-64 by URL, archive size and SHA-256. The upstream UI
manifests do not specify a browser version; this is the stable browser release
listed by the official Chrome for Testing metadata on 2026-11-11.

Chrome for Testing has no Alibaba Cloud source in the prescribed mirror table.
The archive comes directly from its official Google Storage release bucket.
`browser-packages.json` records the complete additional Ubuntu 24.04 dependency
closure (including Liberation fonts), with exact versions, sizes and SHA-256
values from Ubuntu package metadata. Those pinned packages were available at
the explicit Alibaba Cloud Ubuntu mirror when this lock was created. The live
mirror subsequently removed the locked Mesa archive (HTTP 404 reproduced on
2026-11-25). All Ubuntu package URLs now use the official Ubuntu snapshot at
`20261111T000000Z`, the lock creation date, preserving the exact package versions,
sizes and SHA-256 values and the dependency closure. A fixed historical archive
keeps superseded packages available; no Alibaba Cloud snapshot source is listed.
Installation fetches those URLs and verifies every archive before calling dpkg. No package
index refresh, floating dependency resolution, alternate source fallback or
product checkout is required. No downloaded third-party content is shipped here.

The installed binary is available as `/usr/local/bin/chromium`. It supports the
Chromium command line and DevTools protocol. Container probes should pass
`--headless --no-sandbox --disable-gpu --disable-dev-shm-usage` and supply a fresh
`--user-data-dir` in a writable temporary directory. The browser and resources
are readable/executable by the unprivileged judge; browser profiles are never
written under the read-only product tree. `--no-sandbox` is required because the
judge container does not grant browser namespace/sandbox privileges.
