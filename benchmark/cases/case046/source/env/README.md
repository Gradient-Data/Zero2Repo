# Offline native and JavaScript build environment

Installation runs with only this directory mounted at `/env-assets`. It installs
third-party tools and dependencies, never the product or a published substitute.
The build always compiles the supplied source tree.

The existing `crates.tsv` preserves the native dependency export. The additional
`stdlib-crates.tsv` is the registry package name/version/checksum projection of
`lib/rustlib/src/rust/library/Cargo.lock` in the pinned Rust source component.
Both sets are installed into the same offline Cargo directory source.

`nightly.json` pins the nightly dated 2026-04-25 required by the original
`flake.nix` Wasm toolchain. Component SHA-256 values come from that date's official
Rust channel manifest. The Alibaba Rust mirror serves this exact date. Stable
1.90.0 remains the native compiler; `/opt/case-tools/wasm-cargo` selects the
separate nightly only for the original build script's `WASM_CARGO` hook.

The wasm-bindgen CLI release is 0.2.127, matching the exact dependency in
`rust/quorvella-wasm/Cargo.toml` and the CLI derivation in `flake.nix`. Its official
Linux musl release archive is pinned by the release asset's SHA-256. There is no
Alibaba source for this GitHub release, so installation uses its official URL.

`npm-build.json` exports the build-only dependency closure from
`javascript/package.json`: esbuild 0.28.0 (with its Linux x64 binary), TypeScript
6.0.2, Node declarations 26.1.2, Mocha declarations 10.0.1, and the Node
declarations' dependency undici-types 8.3.0. The source has no JavaScript lockfile;
these are the declared lower-bound versions and their required transitive
dependency. Each tarball's registry SHA-512 integrity is preserved. Alibaba's npm
mirror was checked for these exact tarballs. Packages are extracted into
`/opt/case-node/node_modules`; the build links this tree rather than resolving
or installing packages offline. No upstream project test runner is installed or
used as acceptance.

CMake 3.25.2 satisfies the C source's minimum 3.25. `cmake.json` pins the official
PyPI Linux wheel by SHA-256; the exact wheel is served by the Alibaba PyPI mirror.
Installation uses the image's `python3`, and checks that the real executable runs.

`build.sh` reads the CLI and C package names from the supplied Rust workspace
member manifests (one member ending in `-cli` and one in `-c`). This supports
both original recipe replay and neutral judging without embedding either product
identity. Missing or ambiguous members and Cargo failures stop the build.
It retains the native CLI/C build and invokes the unchanged original
JavaScript build script, generating all its Wasm, ESM, CommonJS and declaration
outputs in the supplied source tree. It creates the build script's output
directory first. Dependencies persist in the image, while generated product
outputs exist only in the built contestant tree. Tests can read those outputs
as an unprivileged user with the product tree read-only.
