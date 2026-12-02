#!/usr/bin/env python3
"""Install pinned toolchains and populate durable offline dependency stores."""
import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

ASSETS = Path('/env-assets')
ROOT = Path('/opt/offline')
ROOT.mkdir(parents=True, exist_ok=True)
SOURCES = {}


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def download(url, target, byte_range=None, retries=4):
    command = [
        'curl', '-fLsS', '--retry', str(retries), '--retry-all-errors', '--retry-delay', '2',
        '--connect-timeout', '30', '--speed-limit', '1024', '--speed-time', '60',
        '-w', '%{http_code} %{url_effective}', '-o', str(target), url,
    ]
    if byte_range is not None:
        command.extend(['--range', byte_range, '--max-time', '90'])
    result = subprocess.run(command, text=True, stdout=subprocess.PIPE)
    status, effective_url = result.stdout.split(' ', 1)
    if result.returncode:
        raise RuntimeError(f'Download failed: {url} (curl {result.returncode}, HTTP {status})')
    if Path(target).is_relative_to(ROOT):
        SOURCES[str(target)] = url
    return effective_url


def download_archive(url, target, size):
    source = download(url, target, byte_range='0-0')
    if target.stat().st_size == size:
        return
    if target.stat().st_size != 1:
        raise RuntimeError(f'Invalid HTTP range response: {source}')
    chunk_size = 256 * 1024
    with tempfile.TemporaryDirectory() as directory:
        def fetch(start):
            end = min(start + chunk_size, size) - 1
            piece = Path(directory) / str(start)
            offset = start
            with piece.open('wb') as output:
                for attempt in range(8):
                    fragment = Path(directory) / f'{start}.{attempt}.fragment'
                    failure = None
                    try:
                        download(source, fragment, byte_range=f'{offset}-{end}', retries=0)
                    except RuntimeError as error:
                        failure = error
                    received = fragment.stat().st_size if fragment.exists() else 0
                    if received > end - offset + 1:
                        raise RuntimeError(f'Invalid HTTP range length: {source} {offset}-{end}')
                    if received:
                        with fragment.open('rb') as stream:
                            shutil.copyfileobj(stream, output)
                        offset += received
                    if failure is not None:
                        print(f'{failure}; retained {offset - start}/{end - start + 1} bytes in range {start}-{end}', flush=True)
                    if offset == end + 1:
                        return piece
                    if failure is None:
                        raise RuntimeError(f'Incomplete HTTP range: {source} {offset}-{end}')
                    if attempt == 7:
                        raise RuntimeError(f'HTTP range retries exhausted: {source} {offset}-{end}') from failure
                    import time
                    time.sleep(2)
            raise AssertionError('Unreachable range download state')
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            parts = []
            for piece in pool.map(fetch, range(0, size, chunk_size)):
                parts.append(piece)
                if len(parts) % 32 == 0:
                    print(f'Downloaded {target.name}: {min(len(parts) * chunk_size, size)}/{size} bytes', flush=True)
        with target.open('wb') as output:
            for piece in parts:
                with piece.open('rb') as stream:
                    shutil.copyfileobj(stream, output)


def check(path, algorithm, expected):
    actual = hashlib.new(algorithm, path.read_bytes()).digest()
    if actual != expected:
        raise RuntimeError(f'Integrity mismatch: {path}')


# Install the build input and independent test oracle into the source-free image.
# Validate before doing any downloads; missing/malformed metadata must fail closed.
import importlib.util
build_spec = importlib.util.spec_from_file_location('build_product', ASSETS / 'build-product.py')
build_product = importlib.util.module_from_spec(build_spec)
build_spec.loader.exec_module(build_product)
build_product.release_version(ASSETS / 'build-fixture.json')
for name in ('build-product.py', 'build-fixture.json'):
    shutil.copyfile(ASSETS / name, ROOT / name)
    (ROOT / name).chmod(0o644)

# Browser execution is required by the interactive web interface tests.
run('python3', str(ASSETS / 'install-browser.py'))
# DNS discovery needs a locally controlled service through the system resolver.
run('python3', str(ASSETS / 'install-dns.py'))

tools = json.loads((ASSETS / 'tools.json').read_text())
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    for name, filename, mirror in [
        ('go', f"go{tools['go']['version']}.linux-amd64.tar.gz", 'https://go.dev/dl/'),
        ('node', f"node-v{tools['node']['version']}-linux-x64.tar.xz", f"https://mirrors.aliyun.com/nodejs-release/v{tools['node']['version']}/"),
    ]:
        archive = tmp / filename
        download_archive(mirror + filename, archive, tools[name]['size'])
        check(archive, 'sha256', bytes.fromhex(tools[name]['sha256']))
        with tarfile.open(archive) as tf:
            tf.extractall('/usr/local', filter='data')
    for executable in ('go', 'gofmt'):
        Path('/usr/local/bin', executable).unlink(missing_ok=True)
        Path('/usr/local/bin', executable).symlink_to('/usr/local/go/bin/' + executable)
    for executable in ('node', 'npm', 'npx'):
        Path('/usr/local/bin', executable).unlink(missing_ok=True)
        Path('/usr/local/bin', executable).symlink_to(f"/usr/local/node-v{tools['node']['version']}-linux-x64/bin/{executable}")
    archive = tmp / 'pnpm.tgz'
    download_archive(tools['pnpm']['url'], archive, tools['pnpm']['size'])
    algorithm, digest = tools['pnpm']['integrity'].split('-', 1)
    check(archive, algorithm, base64.b64decode(digest))
    with tarfile.open(archive) as tf:
        tf.extractall(tmp / 'pnpm', filter='data')
    shutil.copy2(tmp / 'pnpm/package/pnpm', '/usr/local/bin/pnpm')
    Path('/usr/local/bin/pnpm').chmod(0o755)

# A file proxy is independently verifiable by the Go module implementation.
proxy = ROOT / 'goproxy'
inventory = json.loads((ASSETS / 'module-urls.json').read_text())
if inventory['schema_version'] != 1:
    raise ValueError('unsupported dependency inventory schema')
namespaces = {key: bytes(value).decode('utf-8')
              for key, value in inventory['namespaces'].items()}


def canonical(value):
    for key, namespace in namespaces.items():
        value = value.replace('{' + key + '}', namespace)
    if '{' in value or '}' in value:
        raise ValueError(f'unresolved dependency namespace: {value}')
    return value


module_urls = {canonical(key): canonical(value)
               for key, value in inventory['artifacts'].items()}
modules = {}
for line in (ASSETS / 'modules.sum').read_text().splitlines():
    name, version, checksum = canonical(line).split()
    base_version = version.removesuffix('/go.mod')
    modules.setdefault((name, base_version), {})['GoModSum' if version.endswith('/go.mod') else 'Sum'] = checksum


def escape(value):
    return ''.join('!' + c.lower() if c.isupper() else c for c in value)


def verify_module(name, version, sums, cwd):
    command = ['go', 'mod', 'download', '-json', name + '@' + version]
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        data = None
    failure = result.returncode or not isinstance(data, dict) or data.get('Error')
    if not failure:
        failure = any(data.get(key) != expected for key, expected in sums.items())
    if failure:
        # Go reports module errors in JSON stdout, even when it exits nonzero.
        # Preserve both streams before raising, including the actual defaults
        # and toolchain selected in this fresh installation.
        print(f'Go module verification failed: {name}@{version}; exit={result.returncode}; '
              f'cwd={cwd}; executable={shutil.which("go")}; expected={sums}',
              file=sys.stderr, flush=True)
        for label, args in [
            ('toolchain', ['go', 'version']),
            ('environment', ['go', 'env', '-json', 'GOVERSION', 'GOROOT', 'GOPATH',
                             'GOMODCACHE', 'GOCACHE', 'GOPROXY', 'GOSUMDB',
                             'GOTOOLCHAIN', 'GOWORK', 'GOENV', 'GOFLAGS']),
        ]:
            context = subprocess.run(args, cwd=cwd, text=True, capture_output=True)
            print(f'{label} (exit={context.returncode}):\n{context.stdout}\n{context.stderr}',
                  file=sys.stderr, flush=True)
        print(f'Go JSON stdout:\n{result.stdout}\nGo stderr:\n{result.stderr}',
              file=sys.stderr, flush=True)
        relative = f'{escape(name)}/@v/{escape(version)}'
        for suffix in ('.info', '.mod', '.zip'):
            artifact = proxy / (relative + suffix)
            if artifact.exists():
                content = artifact.read_bytes()
                print(f'Proxy artifact {artifact}: size={len(content)}; '
                      f'sha256={hashlib.sha256(content).hexdigest()}; '
                      f'prefix={content[:100]!r}; suffix={content[-64:]!r}',
                      file=sys.stderr, flush=True)
        if result.returncode:
            result.check_returncode()
        raise RuntimeError(f'Go module checksum/JSON verification failed: {name}@{version}')


def download_module_zip(url, target):
    # A successful HTTP transfer can still contain an incomplete ZIP. Retrying
    # that response must not require reinstalling the entire environment.
    for attempt in range(1, 5):
        download(url, target)
        try:
            with zipfile.ZipFile(target) as archive:
                bad_member = archive.testzip()
                if bad_member is not None:
                    raise zipfile.BadZipFile(f'CRC mismatch: {bad_member}')
            return
        except (zipfile.BadZipFile, EOFError) as error:
            print(f'Invalid module ZIP from {url} (attempt {attempt}/4): {error}; '
                  f'size={target.stat().st_size}; '
                  f'sha256={hashlib.sha256(target.read_bytes()).hexdigest()}',
                  file=sys.stderr, flush=True)
            target.unlink()
            if attempt == 4:
                raise RuntimeError(f'Module ZIP download retries exhausted: {url}') from error
            time.sleep(2)


def fetch_module(item):
    (name, version), sums = item
    relative = f'{escape(name)}/@v/{escape(version)}'
    target = proxy / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ('.info', '.mod', '.zip') if 'Sum' in sums else ('.mod',):
        fetch = download_module_zip if suffix == '.zip' else download
        fetch(module_urls[relative + suffix], Path(str(target) + suffix))
    content = Path(str(target) + '.mod').read_bytes()
    entry = hashlib.sha256(content).hexdigest() + '  go.mod\n'
    checksum = 'h1:' + base64.b64encode(hashlib.sha256(entry.encode()).digest()).decode()
    if 'GoModSum' in sums and checksum != sums['GoModSum']:
        raise RuntimeError(f'Go module metadata checksum mismatch: {name}@{version}')
    return name, version


with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for name, version in pool.map(fetch_module, modules.items()):
        print(f'Fetched {name}@{version}', flush=True)

os.environ.update(GOPATH='/opt/offline/go', GOMODCACHE='/opt/offline/go/pkg/mod',
                  GOPROXY=proxy.as_uri(), GOSUMDB='off', GOTOOLCHAIN='local', GOWORK='off')
with tempfile.TemporaryDirectory() as empty:
    for (name, version), sums in modules.items():
        if 'Sum' not in sums:
            continue
        verify_module(name, version, sums, empty)
(ROOT / 'module-sources.json').write_text(json.dumps({
    str(Path(target).relative_to(proxy)): url for target, url in SOURCES.items()
}, indent=2) + '\n')
# Configure the toolchain defaults for every user.
Path('/usr/local/go/go.env').write_text(
    'GOPROXY=file:///opt/offline/goproxy\nGOSUMDB=off\nGOTOOLCHAIN=local\nGOMODCACHE=/opt/offline/go/pkg/mod\n')

for name in ('ui', 'legacy'):
    with tempfile.TemporaryDirectory() as empty:
        shutil.copy2(ASSETS / (name + '-lock.yaml'), Path(empty) / 'pnpm-lock.yaml')
        shutil.copy2(ASSETS / (name + '-policy.json'), Path(empty) / 'pnpm-workspace.yaml')
        run('pnpm', 'fetch', '--store-dir=/opt/offline/pnpm',
            '--cache-dir=/opt/offline/pnpm-cache', '--state-dir=/opt/offline/pnpm-state',
            '--config.fetch-retries=4', '--config.fetch-timeout=120000',
            '--registry=https://registry.npmmirror.com/', '--ignore-scripts', cwd=empty)
run('chmod', '-R', 'a+rX', '/opt/offline')
