"""Prefetch an exact npm lock graph, then install with npm entirely offline."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def install_locked(manifest, lockfile, destination):
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(manifest, destination / 'package.json')
    shutil.copyfile(lockfile, destination / 'package-lock.json')
    packages = json.loads(lockfile.read_text())['packages']
    records = [record for name, record in packages.items() if name]
    with tempfile.TemporaryDirectory(prefix='npm-prefetch-') as temporary:
        directory = Path(temporary)
        cache = directory / 'cache'

        def fetch(item):
            index, record = item
            archive = directory / f'{index}.tgz'
            for attempt in range(11):
                result = subprocess.run([
                    'curl', '--fail', '--silent', '--show-error', '--location',
                    '--continue-at', '-', '--connect-timeout', '30',
                    '--max-time', '120', '--speed-limit', '1024', '--speed-time', '30',
                    '--output', str(archive), record['resolved']])
                if result.returncode == 0:
                    break
                print(f"Interrupted npm transfer ({result.returncode}): {record['resolved']}", flush=True)
                if attempt == 10:
                    result.check_returncode()
                time.sleep(2)
            algorithm, expected = record['integrity'].split('-', 1)
            with archive.open('rb') as source:
                actual = base64.b64encode(hashlib.file_digest(source, algorithm).digest()).decode()
            if actual != expected:
                raise RuntimeError(f"npm integrity mismatch: {record['resolved']}")
            print(f"Verified npm archive: {record['resolved']}", flush=True)
            return archive

        with ThreadPoolExecutor(max_workers=12) as pool:
            archives = list(pool.map(fetch, enumerate(records)))
        subprocess.run(['npm', 'cache', 'add', '--cache', str(cache),
                        *map(str, archives)], check=True)
        subprocess.run(['npm', 'ci', '--offline', '--ignore-scripts',
                        '--no-audit', '--no-fund', '--prefix', str(destination),
                        '--cache', str(cache)], check=True)
