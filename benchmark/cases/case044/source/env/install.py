"""Install pinned public dependencies without requiring a project checkout."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ASSETS = Path('/env-assets')


def fetch(item, directory):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / item['filename']
    subprocess.run([
        'curl', '--fail', '--location', '--silent', '--show-error',
        '--retry', '5', '--retry-all-errors', '--connect-timeout', '30',
        '--speed-limit', '1024', '--speed-time', '60',
        item['url'], '--output', str(target),
    ], check=True)
    content = target.read_bytes()
    if hashlib.sha256(content).hexdigest() != item['sha256']:
        raise RuntimeError(f'SHA256 mismatch: {target.name}')
    if 'md5' in item and hashlib.md5(content).hexdigest() != item['md5']:
        raise RuntimeError(f'Upstream MD5 mismatch: {target.name}')
    target.chmod(0o644)
    print(f'Verified {target.name}', flush=True)


def fetch_all(filename, directory):
    items = json.loads((ASSETS / filename).read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        list(executor.map(lambda item: fetch(item, directory), items))


fetch_all('ubuntu-packages.json', Path('/opt/build-packages'))
os.environ['DEBIAN_FRONTEND'] = 'noninteractive'
subprocess.run(['dpkg', '--install', *map(str, sorted(Path('/opt/build-packages').glob('*.deb')))], check=True)
fetch_all('dependencies.json', Path('/opt/build-deps'))
subprocess.run([
    'python3', '-m', 'pip', '--isolated', 'install', '--no-cache-dir',
    '--index-url', 'https://mirrors.aliyun.com/pypi/simple/',
    '--require-hashes', '--no-deps', '-r', str(ASSETS / 'python-requirements.txt'),
], check=True)

# The export target is a runtime dependency, independent of the product build.
# Redis 7.4 supplies the HPEXPIREAT command required by hash field expiration.
with tempfile.TemporaryDirectory(prefix='redis-build-') as temporary:
    directory = Path(temporary)
    fetch_all('runtime-dependencies.json', directory)
    for item in json.loads((ASSETS / 'runtime-dependencies.json').read_text()):
        subprocess.run(['tar', '-xzf', str(directory / item['filename']),
                        '-C', str(directory)], check=True)
        source = directory / f"redis-{item['version']}"
        subprocess.run(['make', '-j4', 'BUILD_TLS=yes', 'MALLOC=libc',
                        'REDIS_CFLAGS=', 'REDIS_LDFLAGS=',
                        'redis-server', 'redis-cli'], cwd=source, check=True)
        for binary in ('redis-server', 'redis-cli'):
            subprocess.run(['install', '-m', '0755', str(source / 'src' / binary),
                            f'/usr/local/bin/{binary}'], check=True)
