"""Download pinned third-party artifacts and check their complete SHA-256."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile


def run(*args):
    return subprocess.run(args, check=True)


def download(record, destination):
    def fetch(target, byte_range=None):
        if byte_range is None:
            command = ['curl', '--fail', '--silent', '--show-error', '--location',
                       '--retry', '10', '--retry-delay', '2', '--retry-all-errors',
                       '--connect-timeout', '30', '--speed-limit', '1024',
                       '--speed-time', '60', '--max-time', '1200',
                       '--output', str(target), record['url']]
            run(*command)
        else:
            # Preserve verified range progress across interrupted transfers.
            # Never append a response until its Content-Range matches the request.
            import re
            import time
            target.touch()
            expected = byte_range[1] - byte_range[0] + 1
            for attempt in range(11):
                received = target.stat().st_size
                if received == expected:
                    break
                offset = byte_range[0] + received
                part = target.with_suffix('.partial')
                headers = target.with_suffix('.headers')
                result = subprocess.run([
                    'curl', '--fail', '--silent', '--show-error', '--location',
                    '--connect-timeout', '30', '--speed-limit', '1024',
                    '--speed-time', '60', '--max-time', '120',
                    '--dump-header', str(headers), '--output', str(part),
                    '--range', f'{offset}-{byte_range[1]}', record['url']])
                ranges = re.findall(r'(?im)^content-range:\s*bytes (\d+)-(\d+)/(\d+)',
                                    headers.read_text() if headers.exists() else '')
                amount = part.stat().st_size if part.exists() else 0
                if amount:
                    if not ranges or tuple(map(int, ranges[-1])) != (offset, byte_range[1], record['size']):
                        raise RuntimeError(f"Unexpected Content-Range from {record['url']}: {ranges}")
                    if amount > expected - received:
                        raise RuntimeError(f"Oversized response from {record['url']}")
                    with target.open('ab') as output, part.open('rb') as source:
                        shutil.copyfileobj(source, output)
                part.unlink(missing_ok=True)
                headers.unlink(missing_ok=True)
                if result.returncode:
                    print(f"Transfer interrupted ({result.returncode}); retained {target.stat().st_size}/{expected} bytes for {record['url']}", flush=True)
                if target.stat().st_size == expected:
                    break
                if attempt == 10:
                    result.check_returncode()
                    raise RuntimeError(f"Incomplete range from {record['url']}: {byte_range}")
                time.sleep(2)
            if target.stat().st_size != expected:
                raise RuntimeError(f"Unexpected range length from {record['url']}: {byte_range}")
        return target

    # The pinned large archives support byte ranges. Parallel transfers
    # bound installation time on connections with low per-request throughput.
    size = record.get('size', 0)
    if size > 8 * 1024 * 1024:
        chunk_size = 256 * 1024
        chunk_count = (size + chunk_size - 1) // chunk_size
        with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
            def fetch_part(index):
                return fetch(Path(temporary) / str(index),
                             (chunk_size * index, min(chunk_size * (index + 1), size) - 1))

            with ThreadPoolExecutor(max_workers=16) as pool:
                parts = list(pool.map(fetch_part, range(chunk_count)))
            with destination.open('wb') as output:
                for part in parts:
                    with part.open('rb') as source:
                        shutil.copyfileobj(source, output)
    else:
        fetch(destination)
    with destination.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    if digest != record['sha256']:
        raise RuntimeError(f"Checksum mismatch for {record['url']}: {digest}")
    return destination

