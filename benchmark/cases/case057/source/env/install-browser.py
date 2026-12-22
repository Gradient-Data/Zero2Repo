#!/usr/bin/env python3
"""Install the checksum-pinned browser and its locked Ubuntu runtime libraries."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

ASSETS = Path('/env-assets')


def fetch(item, destination):
    subprocess.run([
        'curl', '-fLsS', '--retry', '4', '--retry-all-errors', '--retry-delay', '2',
        '--connect-timeout', '30', '--speed-limit', '1024', '--speed-time', '60',
        item['url'], '-o', str(destination),
    ], check=True)
    if destination.stat().st_size != item['size']:
        raise RuntimeError(f'Download size mismatch: {item["url"]}')
    with destination.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != item['sha256']:
        raise RuntimeError(f'Download integrity mismatch: {item["url"]}')
    return destination


def main():
    lock = json.loads((ASSETS / 'browser.json').read_text())
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        packages = json.loads((ASSETS / 'browser-packages.json').read_text())['packages']
        def fetch_package(item):
            return fetch(item, tmp / (item['name'] + '.deb'))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            archives = list(pool.map(fetch_package, packages))
        # Install exactly these verified archives. dpkg performs no downloads and
        # fails if the locked dependency closure plus base image is incomplete.
        subprocess.run([
            'dpkg', '--install', *(str(path) for path in archives),
        ], check=True, env={**os.environ, 'DEBIAN_FRONTEND': 'noninteractive'})
        archive = fetch(lock, tmp / 'browser.zip')
        root = Path('/opt/offline/browser')
        root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as source:
            source.extractall(root)
        browser = root / 'chrome-headless-shell-linux64/chrome-headless-shell'
        browser.chmod(0o755)
        link = Path('/usr/local/bin/chromium')
        link.unlink(missing_ok=True)
        link.symlink_to(browser)
        subprocess.run(['chmod', '-R', 'a+rX', str(root)], check=True)
        subprocess.run([str(browser), '--version'], check=True)


if __name__ == '__main__':
    main()
