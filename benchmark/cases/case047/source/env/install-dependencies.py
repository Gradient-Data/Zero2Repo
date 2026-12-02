"""Install a pinned local Cargo registry, without any workspace implementation."""
import concurrent.futures
import base64
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path('/opt/offline-packages')
ROOT.mkdir(parents=True, exist_ok=True)
PACKAGES = json.loads(Path('/env-assets/dependencies.json').read_text())


def fetch(url, mirror=None):
    for candidate in (mirror, url) if mirror else (url,):
        result = subprocess.run([
            'curl', '--fail', '--location', '--retry', '5', '--connect-timeout', '30',
            '--speed-limit', '1024', '--speed-time', '30', '--silent', '--show-error',
            '--write-out', '\n%{http_code}', candidate,
        ], capture_output=True)
        body, _, status = result.stdout.rpartition(b'\n')
        if result.returncode == 0:
            return body
        if candidate == mirror and status in (b'403', b'404', b'410'):
            continue
        raise RuntimeError(f'Download failed: {candidate}: {result.stderr.decode()} (HTTP {status.decode()})')
    raise RuntimeError(f'Download failed: {url}')


def index_path(name):
    name = name.lower()
    if len(name) == 1:
        return f'1/{name}'
    if len(name) == 2:
        return f'2/{name}'
    if len(name) == 3:
        return f'3/{name[0]}/{name}'
    return f'{name[:2]}/{name[2:4]}/{name}'


def registry_records(package):
    if 'index_blob' in package:
        digest = package['index_blob']
        response = json.loads(fetch(f'https://api.github.com/repos/rust-lang/crates.io-index/git/blobs/{digest}'))
        data = base64.b64decode(response['content'], validate=False)
        actual = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
        if actual != digest:
            raise RuntimeError(f'Index blob checksum mismatch: {actual}')
    else:
        path = index_path(package['name'])
        data = fetch(f'https://index.crates.io/{path}', f'https://mirrors.aliyun.com/crates.io-index/{path}')
    records = [json.loads(line) for line in data.splitlines()]
    matches = [record for record in records if record['vers'] == package['version'] and record['cksum'] == package['checksum']]
    if len(matches) != 1 or ('name' in package and matches[0]['name'] != package['name']):
        raise RuntimeError(f'Pinned registry record missing or ambiguous for {package}')
    return matches[0]


def install(package):
    name, version = package['name'], package['version']
    if not package['archive']:
        return
    destination = ROOT / f'{name}-{version}.crate'
    mirror = f'https://mirrors.aliyun.com/crates/api/v1/crates/{name}/{version}/download'
    official = f'https://static.crates.io/crates/{name}/{name}-{version}.crate'
    for url in (mirror, official):
        result = subprocess.run([
            'curl', '--fail', '--location', '--retry', '5', '--connect-timeout', '30',
            '--speed-limit', '1024', '--speed-time', '30', '--silent', '--show-error',
            '--write-out', '%{http_code}', '--output', str(destination), url,
        ], capture_output=True, text=True)
        if result.returncode == 0:
            break
        if url == mirror and result.stdout in ('403', '404', '410'):
            print(f'Mirror returned HTTP {result.stdout} for {name} {version}; using {official}', flush=True)
            continue
        raise RuntimeError(f'Download failed: {url}: {result.stderr} (HTTP {result.stdout})')
    actual = hashlib.sha256(destination.read_bytes()).hexdigest()
    if actual != package['checksum']:
        raise RuntimeError(f'Checksum mismatch for {name} {version}: {actual}')


with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
    records = list(executor.map(registry_records, PACKAGES))
for package, record in zip(PACKAGES, records):
    package['name'] = record['name']
    path = ROOT / 'index' / index_path(record['name'])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as stream:
        stream.write(json.dumps(record, separators=(',', ':')) + '\n')
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
    list(executor.map(install, PACKAGES))
print(f'Installed {sum(p["archive"] for p in PACKAGES)} checksum-verified third-party archives.', flush=True)
