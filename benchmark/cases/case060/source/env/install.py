#!/usr/bin/env python3
"""Install a pinned Rust toolchain and verified offline registry sources."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ASSETS = Path('/env-assets')
VENDOR = Path('/opt/rust-vendor')


def download(url, destination, checksum):
    subprocess.run([
        'curl', '--fail', '--location', '--retry', '5', '--retry-all-errors', '--connect-timeout', '30',
        '--speed-limit', '10240', '--speed-time', '60', '--silent', '--show-error',
        '--output', str(destination), url,
    ], check=True)
    actual = hashlib.sha256(destination.read_bytes()).hexdigest()
    if actual != checksum:
        raise RuntimeError(f'Checksum mismatch for {url}: {actual} != {checksum}')


def install_crate(package):
    name, version = package['name'], package['version']
    if package['source'] != 'registry+https://github.com/rust-lang/crates.io-index':
        raise RuntimeError(f'Unsupported registry: {package["source"]}')
    official = f'https://static.crates.io/crates/{name}/{name}-{version}.crate'
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / 'package.crate'
        download(official, archive, package['checksum'])
        with tarfile.open(archive) as bundle:
            bundle.extractall(VENDOR, filter='data')
    root = VENDOR / f'{name}-{version}'
    files = {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob('*') if path.is_file()
    }
    (root / '.cargo-checksum.json').write_text(json.dumps({
        'files': files, 'package': package['checksum'],
    }))
    print(f'Installed {name} {version}', flush=True)


def main():
    VENDOR.mkdir(parents=True, exist_ok=True)
    for artifact in json.loads((ASSETS / 'toolchain.json').read_text()):
        official = artifact['url']
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / 'component.tar.xz'
            download(official, archive, artifact['sha256'])
            with tarfile.open(archive) as bundle:
                bundle.extractall(temp, filter='data')
            roots = [p for p in Path(temp).iterdir() if p.is_dir()]
            if len(roots) != 1:
                raise RuntimeError('Expected one toolchain component directory')
            subprocess.run(['sh', str(roots[0] / 'install.sh'), '--prefix=/opt/rust', '--disable-ldconfig'], check=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(install_crate, json.loads((ASSETS / 'crates.json').read_text())))
    cargo_home = Path('/opt/rust-cargo')
    cargo_home.mkdir(exist_ok=True)
    (cargo_home / 'config.toml').write_text('''[source.crates-io]
replace-with = "offline-vendor"
[source.offline-vendor]
directory = "/opt/rust-vendor"
[net]
offline = true
''')
    Path('/usr/local/bin/cargo').write_text('#!/bin/sh\nexport CARGO_HOME=/opt/rust-cargo\nexec /opt/rust/bin/cargo "$@"\n')
    Path('/usr/local/bin/cargo').chmod(0o755)
    for tool in ('rustc', 'rustdoc'):
        target = Path('/usr/local/bin') / tool
        if target.is_symlink() or target.exists():
            target.unlink()
        target.symlink_to(Path('/opt/rust/bin') / tool)
    subprocess.run(['chmod', '-R', 'a+rX', '/opt/rust', '/opt/rust-cargo', '/opt/rust-vendor'], check=True)


if __name__ == '__main__':
    main()
