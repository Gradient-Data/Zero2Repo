import concurrent.futures
import hashlib
import json
import os
import pathlib
import subprocess
import tarfile
import tempfile

root = pathlib.Path('/opt/case-cargo')
vendor = root / 'vendor'
vendor.mkdir(parents=True, exist_ok=True)
entries = sorted({tuple(line.split('\t')) for name in ('crates.tsv', 'stdlib-crates.tsv') for line in (pathlib.Path('/env-assets') / name).read_text().splitlines()})

def fetch(entry):
    name, version, checksum = entry
    with tempfile.TemporaryDirectory() as tmp:
        archive = pathlib.Path(tmp) / 'crate.tar.gz'
        url = f'https://mirrors.aliyun.com/crates/api/v1/crates/{name}/{version}/download'
        subprocess.run(['curl', '-fLSs', '--retry', '5', '--retry-all-errors', '--connect-timeout', '20', '--speed-time', '30', '--speed-limit', '1024', '-o', str(archive), url], check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != checksum:
            raise ValueError(f'Checksum mismatch for {name} {version}')
        with tarfile.open(archive) as tar:
            tar.extractall(vendor, filter='data')
    directory = vendor / f'{name}-{version}'
    files = {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.rglob('*') if p.is_file()}
    (directory / '.cargo-checksum.json').write_text(json.dumps({'files': files, 'package': checksum}))

with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
    list(executor.map(fetch, entries))

(root / 'config.toml').write_text('[source.crates-io]\nreplace-with = "vendored-sources"\n[source.vendored-sources]\ndirectory = "/opt/case-cargo/vendor"\n[net]\noffline = true\n')
