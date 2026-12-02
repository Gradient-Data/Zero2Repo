#!/usr/bin/env python3
"""Install a pinned compiler and checksum-verified registry dependencies."""
import concurrent.futures
import base64
import hashlib
import json
import shutil
from pathlib import Path
import subprocess
import tarfile
import tempfile
import time
ASSETS = Path('/env-assets')
VENDOR = Path('/opt/cargo-vendor')
def transfer(url, destination, byte_range=None):
    if byte_range:
        return transfer_range(url, destination, byte_range)
    result = subprocess.run([
        'curl', '--location', '--silent', '--show-error',
        '--retry', '20', '--retry-all-errors', '--retry-delay', '2', '--connect-timeout', '30',
        '--speed-limit', '1024', '--speed-time', '60', '--max-time', '900',
        '--output', str(destination), '--write-out', '%{http_code}', url,
    ], text=True, stdout=subprocess.PIPE)
    # Without --fail, an HTTP refusal does not get retried as a transport error.
    if result.stdout in ('403', '404', '410'):
        return False
    if result.returncode:
        raise RuntimeError(f'Download failed ({result.returncode}): {url}')
    if not result.stdout.startswith('2'):
        raise RuntimeError(f'HTTP {result.stdout} downloading {url}')
    return True
def transfer_range(url, destination, byte_range):
    start, end = map(int, byte_range.split('-'))
    position = start
    destination.write_bytes(b'')
    with tempfile.TemporaryDirectory() as temporary:
        fragment = Path(temporary) / 'fragment'
        headers = Path(temporary) / 'headers'
        for attempt in range(21):
            fragment.write_bytes(b'')
            result = subprocess.run([
                'curl', '--location', '--silent', '--show-error',
                '--connect-timeout', '30', '--speed-limit', '1024',
                '--speed-time', '60', '--max-time', '900',
                '--range', f'{position}-{end}', '--dump-header', str(headers),
                '--output', str(fragment), '--write-out', '%{http_code}', url,
            ], text=True, stdout=subprocess.PIPE)
            if result.stdout in ('403', '404', '410'):
                return False
            if result.stdout == '206':
                response_headers = {
                    key.strip().lower(): value.strip()
                    for line in headers.read_text().splitlines()
                    for key, separator, value in [line.partition(':')] if separator
                }
                content_range = response_headers.get('content-range', '')
                interval = content_range.removeprefix('bytes ').split('/')[0]
                if interval != f'{position}-{end}':
                    raise RuntimeError(f'Unexpected Content-Range {content_range!r}: {url}')
                received = fragment.stat().st_size
                if received > end - position + 1:
                    raise RuntimeError(f'Oversized response for range {position}-{end}: {url}')
                with destination.open('ab') as output, fragment.open('rb') as source:
                    shutil.copyfileobj(source, output)
                position += received
                if position == end + 1:
                    return True
            elif not result.returncode and result.stdout not in ('408', '429', '500', '502', '503', '504'):
                raise RuntimeError(f'HTTP {result.stdout} downloading range {position}-{end}: {url}')
            print(f'Retrying range {position}-{end} from {url} '
                  f'(curl {result.returncode}, HTTP {result.stdout}, attempt {attempt + 1})',
                  flush=True)
            if attempt < 20:
                time.sleep(2)
        raise RuntimeError(f'Download failed after retries for range {position}-{end}: {url}; '
                           f'curl {result.returncode}, HTTP {result.stdout}')
def remote_size(url):
    result = subprocess.run([
        'curl', '--location', '--silent', '--show-error', '--head',
        '--retry', '20', '--retry-all-errors', '--retry-delay', '2',
        '--connect-timeout', '30', '--max-time', '90',
        '--write-out', '\n%{http_code}', url,
    ], text=True, stdout=subprocess.PIPE)
    headers, _, status = result.stdout.rpartition('\n')
    if status in ('403', '404', '410'):
        return None
    if result.returncode:
        raise RuntimeError(f'Header request failed ({result.returncode}): {url}')
    if status != '200':
        raise RuntimeError(f'HTTP {status} requesting headers: {url}')
    response = headers.replace('\r\n', '\n').strip().split('\n\n')[-1]
    lengths = [value.strip() for line in response.splitlines()
               for key, separator, value in [line.partition(':')]
               if separator and key.lower() == 'content-length']
    if len(lengths) != 1 or not lengths[0].isdigit() or int(lengths[0]) <= 0:
        raise RuntimeError(f'Missing or invalid Content-Length: {url}')
    return int(lengths[0])
def download(url, destination, checksum, size=None, probe_size=False):
    print(f'Downloading {url}', flush=True)
    if probe_size:
        size = remote_size(url)
        if size is None:
            return False
    if size and size > 8 * 1024 * 1024:
        with tempfile.TemporaryDirectory() as temporary:
            ranges = [(offset, min(offset + 128 * 1024, size) - 1)
                      for offset in range(0, size, 128 * 1024)]
            def part(bounds):
                start, end = bounds
                path = Path(temporary) / str(start)
                if not transfer(url, path, f'{start}-{end}'):
                    return False
                if path.stat().st_size != end - start + 1:
                    raise RuntimeError(f'Incomplete range from {url}: {start}-{end}')
                return True
            with concurrent.futures.ThreadPoolExecutor(max_workers=8 if probe_size else 32) as executor:
                pending = [executor.submit(part, bounds) for bounds in ranges]
                results = []
                interval = max(1, len(ranges) // 4)
                for index, future in enumerate(concurrent.futures.as_completed(pending), 1):
                    results.append(future.result())
                    if index % interval == 0 or index == len(ranges):
                        print(f'Downloaded {index}/{len(ranges)} ranges from {url}', flush=True)
            if not all(results):
                return False
            with destination.open('wb') as output:
                for start, _ in ranges:
                    with (Path(temporary) / str(start)).open('rb') as fragment:
                        shutil.copyfileobj(fragment, output)
    elif not transfer(url, destination):
        return False
    if '-' in checksum:
        algorithm, expected = checksum.split('-', 1)
        actual = algorithm + '-' + base64.b64encode(
            hashlib.new(algorithm, destination.read_bytes()).digest()).decode()
    else:
        actual = hashlib.sha256(destination.read_bytes()).hexdigest()
    if actual != checksum:
        raise RuntimeError(f'Checksum mismatch for {url}: {actual} != {checksum}')
    return True
def install_crate(package):
    name, version = package['name'], package['version']
    if package['source'] != 'registry+https://github.com/rust-lang/crates.io-index':
        raise ValueError(f'Unsupported registry: {package["source"]}')
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / 'package.crate'
        mirror = f'https://mirrors.aliyun.com/crates/api/v1/crates/{name}/{version}/download'
        if not download(mirror, archive, package['checksum']):
            official = f'https://static.crates.io/crates/{name}/{name}-{version}.crate'
            print(f'Mirror refused {name} {version}; using {official}', flush=True)
            if not download(official, archive, package['checksum']):
                raise RuntimeError(f'Pinned package unavailable: {name} {version}')
        with tarfile.open(archive) as contents:
            contents.extractall(VENDOR, filter='data')
    directory = VENDOR / f'{name}-{version}'
    files = {
        file.relative_to(directory).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
        for file in sorted(directory.rglob('*')) if file.is_file()
    }
    (directory / '.cargo-checksum.json').write_text(json.dumps({
        'package': package['checksum'], 'files': files,
    }))
    print(f'Installed {name} {version}', flush=True)
def install_web_tools():
    with tempfile.TemporaryDirectory() as temporary:
        node = json.loads((ASSETS / 'node.json').read_text())
        archive = Path(temporary) / 'node.tar.xz'
        if not download(node['url'], archive, node['sha256'], node['size']):
            print('Node mirror refused the pinned release; using official source', flush=True)
            if not download(node['official'], archive, node['sha256'], node['size']):
                raise RuntimeError('Pinned Node release unavailable')
        with tarfile.open(archive) as contents:
            contents.extractall(temporary, filter='data')
        (Path(temporary) / 'node-v24.7.0-linux-x64').rename('/opt/node')
        for name in ('node', 'npm', 'npx'):
            entry = Path('/usr/local/bin') / name
            entry.unlink(missing_ok=True)
            entry.symlink_to('/opt/node/bin/' + name)
        sdk = json.loads((ASSETS / 'emscripten.json').read_text())
        archive = Path(temporary) / 'sdk.tar.xz'
        if not download(sdk['url'], archive, sdk['checksum'], sdk['size']):
            raise RuntimeError('Pinned compiler SDK unavailable')
        with tarfile.open(archive) as contents:
            contents.extractall(temporary, filter='data')
        Path('/opt/emsdk').mkdir()
        (Path(temporary) / 'install').rename('/opt/emsdk/upstream')
    Path('/opt/emsdk/.emscripten').write_text('''LLVM_ROOT = '/opt/emsdk/upstream/bin'
BINARYEN_ROOT = '/opt/emsdk/upstream'
NODE_JS = ['/opt/node/bin/node']
CACHE = '/opt/emsdk/upstream/emscripten/cache'
''')
    for name in ('emcc', 'em++', 'emar', 'emranlib'):
        wrapper = Path('/usr/local/bin') / name
        wrapper.write_text('#!/bin/sh\nexport EM_CONFIG=/opt/emsdk/.emscripten\n'
                           'exec /opt/emsdk/upstream/emscripten/' + name + ' "$@"\n')
        wrapper.chmod(0o755)
    Path('/opt/npm-cache').mkdir()
    with tempfile.TemporaryDirectory() as temporary:
        packages = json.loads((ASSETS / 'npm.json').read_text())
        def fetch_npm(item):
            index, package = item
            archive = Path(temporary) / f'{index}.tgz'
            mirror = package['resolved'].replace('https://registry.npmjs.org/',
                                                  'https://registry.npmmirror.com/')
            if not download(mirror, archive, package['integrity'], probe_size=True):
                print(f'Mirror refused {package["name"]}; using official npm source', flush=True)
                if not download(package['resolved'], archive, package['integrity'], probe_size=True):
                    raise RuntimeError(f'Pinned npm package unavailable: {package["resolved"]}')
            return {**package, 'archive': str(archive)}
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            records = list(executor.map(fetch_npm, enumerate(packages)))
        metadata = Path(temporary) / 'cache.json'
        metadata.write_text(json.dumps(records))
        subprocess.run(['node', str(ASSETS / 'cache-npm.cjs'), str(metadata)], check=True)
    subprocess.run(['chmod', '-R', 'a+rX', '/opt/npm-cache', '/opt/emsdk', '/opt/node'], check=True)

def install_wasm_tools():
    for tool in json.loads((ASSETS / 'wasm-tools.json').read_text()):
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / 'tool.tar.gz'
            if not download(tool['url'], archive, tool['sha256'], tool['size']):
                raise RuntimeError(f'Pinned tool unavailable: {tool["url"]}')
            with tarfile.open(archive) as contents:
                contents.extractall(temporary, filter='data')
                root = contents.getnames()[0].split('/')[0]
            (Path(temporary) / root).rename(tool['prefix'])
    shutil.copyfile(ASSETS / 'wrap-runtime.py', '/opt/wrap-runtime.py'); install_swift_alias()


def install_swift_alias():
    """Register the module required by the pinned independent Swift binding."""
    root = Path('/opt/quorvex-compat')
    alias = root / 'tree-sitter'
    (alias / 'runtime/include').mkdir(parents=True)
    (alias / 'Package.swift').write_text('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "TreeSitter", products: [.library(name: "TreeSitter", targets: ["TreeSitter"])], targets: [.target(name: "TreeSitter", path: "runtime", publicHeadersPath: "include", linkerSettings: [.linkedLibrary("quorvex")])])\n')
    (alias / 'runtime/runtime.c').write_text('#include "/usr/local/include/quorvex/api.h"\n')
    (alias / 'runtime/include/TreeSitter.h').write_text('#include "/usr/local/include/quorvex/api.h"\n')
    # SwiftPM resolves versioned mirrors through Git, even for local C aliases.
    subprocess.run(['git', 'init', '--quiet', str(alias)], check=True)
    subprocess.run(['git', '-C', str(alias), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(alias), '-c', 'user.name=Compatibility installer', '-c', 'user.email=installer@localhost', 'commit', '--quiet', '--no-gpg-sign', '-m', 'Register installed C API alias'], check=True)
    subprocess.run(['git', '-C', str(alias), 'tag', '0.25.0'], check=True)
    mirrors = {'version': 1, 'object': [{'original': 'https://github.com/tree-sitter/tree-sitter', 'mirror': alias.as_uri()}]}
    (root / 'mirrors.json').write_text(json.dumps(mirrors))
    subprocess.run(['chmod', '-R', 'a+rX', str(root)], check=True); subprocess.run(['git', 'config', '--system', '--add', 'safe.directory', str(alias / '.git')], check=True)


def main():
    with tempfile.TemporaryDirectory() as temporary:
        for component in json.loads((ASSETS / 'toolchain.json').read_text()):
            # The documented mirror does not serve pinned historical toolchains.
            archive = Path(temporary) / (component['name'] + '.tar.xz')
            if not download(component['url'], archive, component['sha256'], component['size']):
                raise RuntimeError(f'Pinned toolchain unavailable: {component["url"]}')
            with tarfile.open(archive) as contents:
                contents.extractall(temporary, filter='data')
                directory = Path(temporary) / contents.getnames()[0].split('/')[0]
            subprocess.run(['bash', str(directory / 'install.sh'),
                            '--prefix=/opt/rust', '--disable-ldconfig'], check=True)
    Path('/opt/cargo').mkdir()
    VENDOR.mkdir()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(install_crate, json.loads((ASSETS / 'crates.json').read_text())))
    subprocess.run(['chmod', '-R', 'a+rX', str(VENDOR)], check=True)
    Path('/opt/cargo/config.toml').write_text('''[source.crates-io]
replace-with = "offline-vendor"
[source.offline-vendor]
directory = "/opt/cargo-vendor"
[net]
offline = true
[build]
jobs = 4
''')
    for name in ('cargo', 'rustc', 'rustdoc'):
        wrapper = Path('/usr/local/bin') / name
        wrapper.write_text('#!/bin/sh\nexport CARGO_HOME=/opt/cargo\nexec /opt/rust/bin/'
                           + name + ' "$@"\n')
        wrapper.chmod(0o755)
    install_web_tools()
    install_wasm_tools()


if __name__ == '__main__':
    main()
