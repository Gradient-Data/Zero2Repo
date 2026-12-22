#!/usr/bin/env python3
"""Install maintained dnsmasq and routing for judge-owned offline DNS fixtures."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ASSETS = Path('/env-assets')


def main():
    lock = json.loads((ASSETS / 'dns.json').read_text())
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        archive = tmp / 'dnsmasq.tar.gz'
        subprocess.run([
            'curl', '-fLsS', '--retry', '4', '--retry-all-errors', '--retry-delay', '2',
            '--connect-timeout', '30', '--speed-limit', '1024', '--speed-time', '60',
            lock['url'], '-o', str(archive),
        ], check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != lock['sha256']:
            raise RuntimeError('dnsmasq archive integrity mismatch')
        with tarfile.open(archive) as source:
            source.extractall(tmp, filter='data')
        source = tmp / ('dnsmasq-' + lock['version'])
        subprocess.run(['make', '-j4'], cwd=source, check=True)
        shutil.copy2(source / 'src/dnsmasq', '/usr/local/sbin/dnsmasq')
        Path('/usr/local/sbin/dnsmasq').chmod(0o755)
        # PATH for every caller, including the unprivileged judge.
        link = Path('/usr/local/bin/dnsmasq')
        link.unlink(missing_ok=True)
        link.symlink_to('/usr/local/sbin/dnsmasq')
    shutil.copy2(ASSETS / 'offline-dns.sh', '/etc/profile.d/offline-dns.sh')
    Path('/etc/profile.d/offline-dns.sh').chmod(0o644)
    subprocess.run(['/usr/local/bin/dnsmasq', '--version'], check=True)


if __name__ == '__main__':
    main()
