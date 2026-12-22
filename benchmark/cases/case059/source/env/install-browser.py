"""Install the pinned public browser runtime; no product tree is needed."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

ASSETS = Path('/env-assets')


def fetch(url, path, checksum):
    subprocess.run(['curl', '--http1.1', '-fLsS', '--retry', '10',
                    '--retry-all-errors', '--retry-delay', '3', '--connect-timeout', '30',
                    '--speed-limit', '1024', '--speed-time', '60', '--max-time', '1200',
                    '-o', str(path), url], check=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise RuntimeError(f'Integrity mismatch for {url}')


with tempfile.TemporaryDirectory() as temporary:
    directory = Path(temporary)
    archives = []
    for package in json.loads((ASSETS / 'browser-packages.json').read_text()):
        archive = directory / (package['Package'] + '.deb')
        fetch(package['url'], archive, package['SHA256'])
        archives.append(str(archive))
    if archives:
        subprocess.run(['dpkg', '--install', *archives], check=True,
                       env=dict(os.environ, DEBIAN_FRONTEND='noninteractive'))
    browser = json.loads((ASSETS / 'browser.json').read_text())
    archive = directory / 'chrome.zip'
    fetch(browser['url'], archive, browser['sha256'])
    destination = Path('/opt/chrome-for-testing')
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        zipped.extractall(destination)
        # zipfile extraction does not restore Unix executable permissions.
        for member in zipped.infolist():
            mode = (member.external_attr >> 16) & 0o777
            if mode and not member.is_dir():
                (destination / member.filename).chmod(mode)
    Path('/usr/local/bin/chromium').symlink_to(destination / 'chrome-linux64/chrome')
