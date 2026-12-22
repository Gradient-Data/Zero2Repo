"""Install the pinned third-party tools used by the source's JS build.

No source checkout is needed or installed here. See README.md for provenance.
"""
import base64
import hashlib
import json
import pathlib
import subprocess
import tarfile
import tempfile

assets = pathlib.Path('/env-assets')


def download(url, path, checksum=None):
    subprocess.run(['curl', '-fLSs', '--retry', '5', '--retry-all-errors',
                    '--connect-timeout', '20', '--max-time', '600',
                    '--speed-time', '30', '--speed-limit', '1024',
                    '-o', str(path), url], check=True)
    if checksum and hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError(f'Checksum mismatch: {url}')


with tempfile.TemporaryDirectory() as tmp:
    temporary = pathlib.Path(tmp)
    for component in json.loads((assets / 'nightly.json').read_text())['components']:
        archive = temporary / component['url'].rsplit('/', 1)[1]
        subprocess.run(['python3', str(assets / 'download.py'), component['url'],
                        str(archive), component['sha256']], check=True)
        with tarfile.open(archive) as tar:
            top = tar.getnames()[0].split('/')[0]
            tar.extractall(temporary, filter='data')
        subprocess.run(['sh', str(temporary / top / 'install.sh'),
                        '--prefix=/opt/case-wasm', '--disable-ldconfig'], check=True)
        subprocess.run(['rm', '-rf', str(temporary / top), str(archive)], check=True)

    archive = temporary / 'bindgen.tar.gz'
    download('https://github.com/wasm-bindgen/wasm-bindgen/releases/download/0.2.127/'
             'wasm-bindgen-0.2.127-x86_64-unknown-linux-musl.tar.gz', archive,
             '61d4a7dc85acfa0d2354ccc0b8361928c7e52a746d17f28ebaa795ed3dc1614a')
    with tarfile.open(archive) as tar:
        tar.extractall(temporary, filter='data')
    subprocess.run(['install', '-m', '755', str(temporary /
                    'wasm-bindgen-0.2.127-x86_64-unknown-linux-musl/wasm-bindgen'),
                    '/usr/local/bin/wasm-bindgen'], check=True)

    modules = pathlib.Path('/opt/case-node/node_modules')
    for package in json.loads((assets / 'npm-build.json').read_text()):
        archive = temporary / 'package.tgz'
        download(package['url'], archive)
        algorithm, expected = package['integrity'].split('-', 1)
        if base64.b64encode(hashlib.new(algorithm, archive.read_bytes()).digest()).decode() != expected:
            raise ValueError(f"Integrity mismatch: {package['name']}")
        target = modules / package['name']
        target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                # npm archives have one prefix, including @types archives.
                member.name = '/'.join(member.name.split('/')[1:])
                if member.name:
                    tar.extract(member, target, filter='data')
    (modules / '.bin').mkdir(exist_ok=True)
    (modules / '.bin/tsc').symlink_to('../typescript/bin/tsc')

    cmake = json.loads((assets / 'cmake.json').read_text())
    wheel = temporary / cmake['filename']
    download(cmake['url'], wheel, cmake['sha256'])
    subprocess.run(['python3', '-m', 'pip', '--isolated', 'install', '--no-index',
                    '--no-deps', str(wheel)], check=True)
    subprocess.run(['cmake', '--version'], check=True)

tools = pathlib.Path('/opt/case-tools')
tools.mkdir(exist_ok=True)
for name in ('build.sh', 'wasm-cargo'):
    subprocess.run(['install', '-m', '755', str(assets / name), str(tools / name)], check=True)
