import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import tarfile
import tempfile
import tomllib

def verified_archive(path, checksum):
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError(f'checksum mismatch: {path.name}')
    return tarfile.open(path)


def fetch(url, destination, headers=()):
    subprocess.run(['curl', '-fLsS', '--connect-timeout', '30', '--retry', '5', '--retry-delay', '2',
                    '--speed-time', '30', '--speed-limit', '1024',
                    *headers, '-o', str(destination), url], check=True)

def load_metadata(path):
    metadata = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    for package in metadata['packages']:
        if 'metadata' not in package:
            continue
        pin = package['metadata']
        with tempfile.TemporaryDirectory() as temp:
            raw = pathlib.Path(temp) / 'record'
            fetch(pin['url'], raw, ('-H', 'Accept: application/vnd.github.raw+json'))
            content = raw.read_bytes()
        if hashlib.sha256(content).hexdigest() != pin['sha256']:
            raise ValueError('dependency metadata checksum mismatch: ' + pin['url'])
        entries = [json.loads(line) for line in content.decode('utf-8').splitlines()]
        matches = [entry for entry in entries if entry['vers'] == package['version']]
        if len(matches) != 1 or matches[0]['cksum'] != package['checksum']:
            raise ValueError('pinned index checksum mismatch: ' + pin['url'])
        package['name'] = matches[0]['name']
    return metadata


def checked_entries(name, entries, versions, checksums):
    if name in versions:
        entries = [entry for entry in entries if entry['vers'] in versions[name]]
        if {entry['vers'] for entry in entries} != versions[name]:
            raise ValueError(f'missing pinned index entry: {name}')
    for entry in entries:
        key = (name, entry['vers'])
        if key in checksums and entry['cksum'] != checksums[key]:
            raise ValueError(f'index checksum mismatch: {name} {entry["vers"]}')
        if key in checksums and entry["yanked"] is not False:
            raise ValueError(f'pinned version unavailable for fresh offline resolution: {name} {entry["vers"]}')
    return entries


def main():
    metadata = load_metadata('/env-assets/crates.json')
    packages = metadata['packages']
    registries = metadata['registries']
    index = pathlib.Path('/opt/cargo/registry/index/index.crates.io-1949cf8c6b5b557f')
    cache = pathlib.Path('/opt/cargo/registry/cache/index.crates.io-1949cf8c6b5b557f')
    sources = pathlib.Path('/opt/cargo/registry/src/index.crates.io-1949cf8c6b5b557f')
    cache.mkdir(parents=True, exist_ok=True)
    sources.mkdir(parents=True, exist_ok=True)
    (index / '.cache').mkdir(parents=True, exist_ok=True)
    (index / 'config.json').write_text('{"dl":"https://static.crates.io/crates","api":"https://crates.io"}')
    checksums = {(p['name'], p['version']): p['checksum'] for p in packages}
    versions = {}
    for p in packages:
        versions.setdefault(p['name'], set()).add(p['version'])

    def install(package):
        name, version, checksum = (package[k] for k in ('name', 'version', 'checksum'))
        archive = cache / f'{name}-{version}.crate'
        if 'artifact_url' in package:
            url = package['artifact_url']
        else:
            url = registries[package['registry']].format(name=name, version=version)
        fetch(url, archive)
        with verified_archive(archive, checksum) as tar:
            manifest = tomllib.loads(tar.extractfile(f'{name}-{version}/Cargo.toml').read().decode())
            # Provision every pinned source now: the offline judge cannot extract
            # archives into this root-owned cache. Reject paths outside the crate.
            prefix = f'{name}-{version}'
            for member in tar.getmembers():
                if pathlib.PurePosixPath(member.name).parts[0] != prefix:
                    raise ValueError(f'archive path outside crate: {member.name}')
            tar.extractall(sources, filter='data')
        source = sources / f'{name}-{version}'
        # Cargo uses this completion marker to avoid re-extracting the archive.
        (source / '.cargo-ok').write_text('{"v":1}')
        # Archive modes are not a runtime permission policy (e.g. fnv has 0640
        # files). Normalize before any build, including for never-built packages.
        for path in [source, *source.rglob('*')]:
            path.chmod(0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644)
        names = set()
        def dependencies(table):
            for section in ('dependencies', 'build-dependencies'):
                for key, value in table.get(section, {}).items():
                    names.add(value.get('package', key) if isinstance(value, dict) else key)
        dependencies(manifest)
        for table in manifest.get('target', {}).values():
            dependencies(table)
        return names

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
        names = set(versions)
        for dependencies in executor.map(install, packages):
            names.update(dependencies)

    def index_path(name):
        name = name.lower()
        if len(name) == 1:
            return '1/' + name
        if len(name) == 2:
            return '2/' + name
        if len(name) == 3:
            return '3/' + name[0] + '/' + name
        return name[:2] + '/' + name[2:4] + '/' + name

    def get_index(name):
        path = index_path(name)
        dest = index / '.cache' / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as temp:
            raw = pathlib.Path(temp) / 'index'
            fetch('https://index.crates.io/' + path, raw)
            entries = [json.loads(line) for line in raw.read_text().splitlines()]
        entries = checked_entries(name, entries, versions, checksums)
        data = bytearray(b'\x03\x02\x00\x00\x00etag: "offline"\x00')
        for entry in entries:
            data.extend(entry['vers'].encode() + b'\x00' + json.dumps(entry, separators=(',', ':')).encode() + b'\x00')
        dest.write_bytes(data)

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
        list(executor.map(get_index, names))


if __name__ == '__main__':
    main()
