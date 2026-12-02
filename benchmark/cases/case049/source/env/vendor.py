"""Install checksum-verified registry sources from the exported lock entries."""
import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import tarfile
import tempfile


def install(package):
    name = package['name'] + '-' + package['version']
    with tempfile.TemporaryDirectory() as temp:
        archive = pathlib.Path(temp) / 'package.crate'
        subprocess.run([
            'curl', '-fsSL', '--retry', '5', '--connect-timeout', '30',
            '--speed-limit', '1024', '--speed-time', '60',
            package['url'], '-o', str(archive),
        ], check=True)
        assert hashlib.sha256(archive.read_bytes()).hexdigest() == package['checksum'], name
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                path = pathlib.PurePosixPath(member.name)
                if path.parts[0] != name or '..' in path.parts or member.issym() or member.islnk():
                    raise ValueError(member.name)
            tar.extractall('/opt/vendor')
    root = pathlib.Path('/opt/vendor') / name
    files = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in root.rglob('*') if p.is_file() and p.name != '.cargo-checksum.json'}
    (root / '.cargo-checksum.json').write_text(json.dumps({'files': files, 'package': package['checksum']}))
    print('Vendored', name, flush=True)


packages = json.loads(pathlib.Path('/env-assets/crates.json').read_text())
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
    list(pool.map(install, packages))
