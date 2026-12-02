#!/usr/bin/env python3
"""Install checksum-pinned Ubuntu build dependencies without a project tree."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

lock = json.loads(Path('/env-assets/packages.lock.json').read_text())
with tempfile.TemporaryDirectory(prefix='build-dependencies-', dir='/tmp') as directory:
    def fetch(package):
        target = Path(directory) / (package['name'] + '.deb')
        subprocess.run(['curl', '--fail', '--location', '--show-error', '--silent',
                        '--retry', '5', '--retry-all-errors', '--connect-timeout', '30',
                        '--speed-limit', '1024', '--speed-time', '60',
                        '--output', str(target), package['url']], check=True)
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != package['sha256']:
            raise RuntimeError('SHA256 mismatch: ' + package['name'])
        return str(target)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        archives = list(pool.map(fetch, lock['packages']))
    subprocess.run(['dpkg', '--install', *archives], check=True,
                   env={**__import__('os').environ, 'DEBIAN_FRONTEND': 'noninteractive'})

# The source-free runtime image must retain the reusable server launcher.
import shutil
runtime_tools = Path('/usr/local/libexec')
runtime_tools.mkdir(parents=True, exist_ok=True)
shutil.copyfile('/env-assets/serve-git-http.py', runtime_tools / 'serve-git-http')
(runtime_tools / 'serve-git-http').chmod(0o755)
