"""Download pinned official compiler components with resumable byte ranges."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import shutil
import subprocess
import tempfile

COMPONENTS = [
    ('rustc', 82519204, '48c2a42de9e92fcae8c24568f5fe40d5734696a6f80e83cc6d46eef1a78f13c9'),
    ('cargo', 10679724, '9853db03d68578a30972e2755c89c66aec035fec641cf8f3a7117c81eec2578d'),
    ('rust-std', 29115852, '663f4ab7945b392d5e5294dec1b050a66820a20e86f084ec37eeb0f2f7ff5569'),
]
CHUNK = 128 * 1024


def download(component, size, checksum):
    name = f'{component}-1.90.0-x86_64-unknown-linux-gnu.tar.xz'
    url = 'https://static.rust-lang.org/dist/' + name
    with tempfile.TemporaryDirectory(prefix='toolchain-download-') as directory:
        def fetch(start):
            end = min(start + CHUNK, size) - 1
            part = Path(directory) / str(start)
            part.touch()
            for attempt in range(20):
                offset = start + part.stat().st_size
                if offset == end + 1:
                    return part
                received = part.with_suffix('.received')
                received.unlink(missing_ok=True)
                result = subprocess.run([
                    'curl', '--fail', '--location', '--connect-timeout', '30',
                    '--speed-limit', '1024', '--speed-time', '30', '--max-time', '120',
                    '--silent', '--show-error', '--write-out', '%{http_code}',
                    '--range', f'{offset}-{end}', url, '--output', str(received),
                ], capture_output=True, text=True)
                # Only partial HTTP 206 bodies belong to this exact byte range.
                if result.stdout == '206' and received.exists():
                    if received.stat().st_size > end - offset + 1:
                        raise RuntimeError(f'Server exceeded requested byte range: {url}')
                    with part.open('ab') as output, received.open('rb') as source:
                        shutil.copyfileobj(source, output)
                elif result.returncode == 0:
                    raise RuntimeError(f'Server refused byte range: {url}: HTTP {result.stdout}')
                if result.returncode:
                    print(f'{component} range {offset}-{end}, attempt {attempt + 1}: '
                          f'{result.stderr.strip()} (HTTP {result.stdout}); retaining received bytes', flush=True)
            if part.stat().st_size != end - start + 1:
                raise RuntimeError(f'Download incomplete after retries: {url}: {start}-{end}')
            return part

        starts = range(0, size, CHUNK)
        with ThreadPoolExecutor(max_workers=32) as executor:
            parts = []
            for part in executor.map(fetch, starts):
                parts.append(part)
                if len(parts) % 64 == 0:
                    print(f'{component}: verified range lengths through {len(parts) * CHUNK} bytes', flush=True)
        destination = Path('/tmp') / name
        with destination.open('wb') as output:
            for part in parts:
                with part.open('rb') as source:
                    shutil.copyfileobj(source, output)
        actual = hashlib.sha256(destination.read_bytes()).hexdigest()
        if actual != checksum:
            raise RuntimeError(f'Toolchain checksum mismatch for {name}: {actual}')
    print(f'{name}: official SHA-256 verified.', flush=True)


for component, size, checksum in COMPONENTS:
    download(component, size, checksum)
