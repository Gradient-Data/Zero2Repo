import base64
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
STORE = Path('/opt/offline')
STORE.mkdir(parents=True, exist_ok=True)
SOURCES = json.loads((ASSETS / 'download-sources.json').read_text())


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def download(official, target, integrity, parallel=False):
    url = SOURCES[official]
    if parallel:
        head = subprocess.run(['curl', '--http1.1', '-fLsSI', '--retry', '10', '--retry-all-errors', '--retry-delay', '3',
                               '--connect-timeout', '30', '--max-time', '180', url],
                              capture_output=True, text=True)
        if head.returncode:
            raise RuntimeError(f'Cannot inspect pinned toolchain: {url}: {head.stderr}')
        headers = {}
        for line in head.stdout.splitlines():
            if line.startswith('HTTP/'):
                headers = {}
            elif ':' in line:
                key, value = line.split(':', 1)
                headers[key.lower()] = value.strip()
        length = int(headers.get('content-length', '0'))
        if length >= 8 * 1024 * 1024 and headers.get('accept-ranges') == 'bytes':
            def fetch_part(part):
                start, end = part * length // 8, (part + 1) * length // 8 - 1
                piece = target.with_suffix(f'.part{part}')
                result = subprocess.run(['curl', '--http1.1', '-fLsS', '--retry', '10', '--retry-all-errors', '--retry-delay', '3',
                                         '--connect-timeout', '30', '--speed-limit', '1024', '--speed-time', '60',
                                         '--max-time', '1200', '--range', f'{start}-{end}',
                                         '-w', '%{http_code}', '-o', str(piece), url], capture_output=True, text=True)
                if result.returncode or result.stdout != '206' or piece.stat().st_size != end - start + 1:
                    raise RuntimeError(f'Range download failed: {url}: {start}-{end}: {result.returncode}: {result.stdout}: {result.stderr}')
                return piece
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                pieces = list(pool.map(fetch_part, range(8)))
            with target.open('wb') as output:
                for piece in pieces:
                    with piece.open('rb') as source:
                        shutil.copyfileobj(source, output)
                    piece.unlink()
            algorithm, expected = integrity.split('-', 1)
            actual = base64.b64encode(hashlib.new(algorithm, target.read_bytes()).digest()).decode()
            if actual != expected:
                raise RuntimeError(f'Integrity mismatch for {url}: {actual} != {expected}')
            return url
    result = subprocess.run(['curl', '--http1.1', '-fLsS', '--retry', '10', '--retry-all-errors', '--retry-delay', '3', '--connect-timeout', '30',
                             '--speed-limit', '1024', '--speed-time', '60', '--max-time', '1200',
                             '-w', '%{http_code}', '-o', str(target), url], capture_output=True, text=True)
    if result.returncode == 0:
        algorithm, expected = integrity.split('-', 1)
        actual = base64.b64encode(hashlib.new(algorithm, target.read_bytes()).digest()).decode()
        if actual != expected:
            raise RuntimeError(f'Integrity mismatch for {url}: {actual} != {expected}')
        return url
    raise RuntimeError(f'Download failed: {url}: {result.returncode}: {result.stdout}: {result.stderr}')


def compatible(package):
    for field, value in [('os', 'linux'), ('cpu', 'x64'), ('libc', 'glibc')]:
        choices = package.get(field, [])
        if f'!{value}' in choices or (choices and not all(x.startswith('!') for x in choices) and value not in choices):
            return False
    return True


def npm_key(package):
    return hashlib.sha256(package['integrity'].encode()).hexdigest()


def npm_fetch(item):
    key, package = item
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / 'package.tgz'
        official = package['resolved']
        source = download(official, archive, package['integrity'])
        destination = STORE / 'npm' / key
        destination.mkdir(parents=True)
        with tarfile.open(archive) as tar:
            tar.extractall(destination, filter='data')
        children = list(destination.iterdir())
        if len(children) != 1 or not children[0].is_dir():
            raise RuntimeError(f'Unexpected package archive layout: {official}')
        children[0].rename(destination / 'content')
        return {'url': official, 'download_url': source, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'key': key}


def crate_fetch(package):
    name, version = package['name'], package['version']
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / 'crate.tar.gz'
        checksum = 'sha256-' + base64.b64encode(bytes.fromhex(package['checksum'])).decode()
        download(f'https://static.crates.io/crates/{name}/{name}-{version}.crate', archive, checksum)
        with tarfile.open(archive) as tar:
            tar.extractall(STORE / 'vendor', filter='data')
        directory = STORE / 'vendor' / f'{name}-{version}'
        files = {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in directory.rglob('*') if p.is_file()}
        (directory / '.cargo-checksum.json').write_text(json.dumps({'package': package['checksum'], 'files': files}))


def tool_fetch(tool):
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        archive = directory / 'tool.tar'
        checksum = 'sha256-' + base64.b64encode(bytes.fromhex(tool['sha256'])).decode()
        official = tool['url'].replace('https://mirrors.aliyun.com/nodejs-release/', 'https://nodejs.org/dist/')
        download(official, archive, checksum, parallel=True)
        with tarfile.open(archive) as tar:
            tar.extractall(directory / 'unpacked', filter='data')
        root, = (directory / 'unpacked').iterdir()
        if tool['kind'] == 'rust':
            run('sh', str(root / 'install.sh'), '--prefix=/opt/rust', '--disable-ldconfig')
        elif tool['kind'] == 'node':
            shutil.copytree(root, '/opt/node', dirs_exist_ok=True, symlinks=True)
        elif tool['kind'] == 'bindgen':
            shutil.copy2(root / 'wasm-bindgen', '/usr/local/bin/wasm-bindgen')
        elif tool['kind'] == 'binaryen':
            shutil.copytree(root, '/opt/binaryen', dirs_exist_ok=True, symlinks=True)


print('Installing pinned CMake and system libraries', flush=True)
os.environ['DEBIAN_FRONTEND'] = 'noninteractive'
with tempfile.TemporaryDirectory() as temporary:
    archives = []
    for package in json.loads((ASSETS / 'ubuntu-packages.json').read_text()):
        archive = Path(temporary) / (package['Package'] + '.deb')
        url = package['url']
        SOURCES[url] = url
        checksum = 'sha256-' + base64.b64encode(bytes.fromhex(package['SHA256'])).decode()
        download(url, archive, checksum)
        archives.append(str(archive))
    run('dpkg', '--install', *archives)

run('python3', str(ASSETS / 'install-browser.py'))

packages = json.loads((ASSETS / 'npm-packages.json').read_text())
unique = {npm_key(p): p for p in packages.values() if compatible(p)}
print(f'Fetching {len(unique)} pinned npm archives', flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
    futures = [pool.submit(npm_fetch, item) for item in unique.items()]
    records = []
    for future in concurrent.futures.as_completed(futures):
        try:
            records.append(future.result())
        except Exception as error:
            print(f'Package installation failed: {error!r}', flush=True)
            raise
        if len(records) % 100 == 0:
            print(f'Installed {len(records)}/{len(unique)} npm archives', flush=True)
(STORE / 'npm-artifacts.json').write_text(json.dumps(records, indent=2))
print('npm archives installed; fetching pinned Rust crates', flush=True)
(STORE / 'vendor').mkdir()
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
    list(pool.map(crate_fetch, json.loads((ASSETS / 'crates.json').read_text())))
for tool in json.loads((ASSETS / 'toolchains.json').read_text()):
    print(f'Installing toolchain: {tool["name"]}', flush=True)
    tool_fetch(tool)
for directory in ['/opt/node/bin', '/opt/rust/bin', '/opt/binaryen/bin']:
    for binary in Path(directory).iterdir():
        target = Path('/usr/local/bin') / binary.name
        if target.is_symlink() or target.exists():
            target.unlink()
        target.symlink_to(binary)
for name in ['npm-packages.json', 'crates.json', 'build.py', 'bootstrap.mjs', 'external-interfaces.json']:
    shutil.copy2(ASSETS / name, STORE / name)
Path('/opt/cargo').mkdir()
Path('/opt/cargo/config.toml').write_text('''[source.crates-io]
replace-with = "vendored-sources"
[source.vendored-sources]
directory = "/opt/offline/vendor"
[net]
offline = true
''')
