#!/usr/bin/env python3
"""Install a pinned Rust toolchain and checksum-verified offline crate sources."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def download(url, destination, byte_range=None):
    print(f"Downloading {url}" + (f" bytes {byte_range}" if byte_range else ""), flush=True)
    result = subprocess.run(
        ["curl", "--location", "--silent", "--show-error", "--retry", "5", "--retry-all-errors",
         "--retry-delay", "2", "--connect-timeout", "30", "--max-time", "900",
         "--speed-limit", "1024", "--speed-time", "60", "--output", str(destination),
         "--write-out", "%{http_code}",
         *(["--range", byte_range] if byte_range else []), url],
        check=True, stdout=subprocess.PIPE, text=True,
    )
    return int(result.stdout)


def download_component(component):
    name, checksum, size = component
    release = f"{name}-1.92.0-x86_64-unknown-linux-gnu"
    work = Path(tempfile.mkdtemp(prefix="rust-"))
    archive = work / "component.tar.xz"
    url = f"https://static.rust-lang.org/dist/{release}.tar.xz"

    def part(start):
        end = min(start + 1024 * 1024, size) - 1
        path = work / f"part-{start:012d}"
        status = download(url, path, f"{start}-{end}")
        if status != 206 or path.stat().st_size != end - start + 1:
            raise RuntimeError(f"Invalid range response for {url}: HTTP {status}")
        return path

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        paths = list(pool.map(part, range(0, size, 1024 * 1024)))
    with archive.open("wb") as output:
        for path in paths:
            with path.open("rb") as source:
                shutil.copyfileobj(source, output)
            path.unlink()
    verify(archive, checksum)
    unpack(archive, work)
    return work, release


def verify(path, checksum):
    actual = hashlib.file_digest(path.open("rb"), "sha256").hexdigest()
    if actual != checksum:
        raise RuntimeError(f"SHA256 mismatch for {path.name}: {actual} != {checksum}")


def unpack(archive, destination):
    with tarfile.open(archive) as contents:
        contents.extractall(destination, filter="data")


def install_crate(package):
    name, version, checksum = (package[k] for k in ("name", "version", "checksum"))
    if package["source"] != "registry+https://github.com/rust-lang/crates.io-index":
        raise RuntimeError(f"Unsupported dependency source: {package['source']}")
    with tempfile.TemporaryDirectory(prefix="crate-") as work:
        archive = Path(work) / "source.crate"
        mirror = f"https://mirrors.aliyun.com/crates/api/v1/crates/{name}/{version}/download"
        status = download(mirror, archive)
        if status in (403, 404, 410):
            print(f"Mirror returned {status} for {name} {version}; using crates.io", flush=True)
            status = download(f"https://static.crates.io/crates/{name}/{name}-{version}.crate", archive)
        if status != 200:
            raise RuntimeError(f"Download failed for {name} {version}: HTTP {status}")
        verify(archive, checksum)
        unpack(archive, Path("/opt/crate-sources"))
    root = Path("/opt/crate-sources") / f"{name}-{version}"
    files = {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file() and p.name != ".cargo-checksum.json"
    }
    (root / ".cargo-checksum.json").write_text(json.dumps({"files": files, "package": checksum}))
    print(f"Verified {name} {version}", flush=True)


def main():
    # The mirror does not serve this pinned release (HTTP 404).
    # Fetch only build components; parallel ranges avoid a slow single connection.
    components = [
        ("rustc", "78b2dd9c6b1fcd2621fa81c611cf5e2d6950690775038b585c64f364422886e0", 77960740),
        ("cargo", "e5e12be2c7126a7036c8adf573078a28b92611f5767cc9bd0a6f7c83081df103", 10788340),
        ("rust-std", "5f106805ed86ebf8df287039e53a45cf974391ef4d088c2760776b05b8e48b5d", 29330388),
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        downloaded = list(pool.map(download_component, components))
    for work, release in downloaded:
        subprocess.run([str(work / release / "install.sh"), "--prefix=/opt/rust",
                        "--disable-ldconfig"], check=True)
        shutil.rmtree(work)
    Path("/opt/cargo").mkdir(exist_ok=True)
    Path("/opt/crate-sources").mkdir(exist_ok=True)
    packages = json.loads(Path("/env-assets/crates.json").read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(install_crate, packages))
    Path("/opt/cargo/config.toml").write_text(
        '[source.crates-io]\nreplace-with = "local-sources"\n'
        '[source.local-sources]\ndirectory = "/opt/crate-sources"\n'
        '[net]\noffline = true\n'
    )
    Path("/usr/local/bin/cargo").write_text(
        '#!/bin/sh\nexport CARGO_HOME=/opt/cargo\nexec /opt/rust/bin/cargo "$@"\n'
    )
    Path("/usr/local/bin/cargo").chmod(0o755)
    for name in ("rustc", "rustdoc"):
        link = Path("/usr/local/bin") / name
        link.unlink(missing_ok=True)
        link.symlink_to(Path("/opt/rust/bin") / name)


if __name__ == "__main__":
    main()
