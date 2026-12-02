"""Download a public archive in independently retriable HTTP byte ranges."""

import concurrent.futures
import hashlib
import pathlib
import subprocess
import sys
import tempfile


url, destination, checksum = sys.argv[1:]
chunk_size = 256 * 1024

with tempfile.TemporaryDirectory() as temporary:
    directory = pathlib.Path(temporary)

    def fetch(start, end, expected_total=None):
        part = directory / str(start)
        headers = directory / f'{start}.headers'
        subprocess.run([
            'curl', '-fLSs', '--retry', '5', '--retry-all-errors',
            '--connect-timeout', '20', '--max-time', '120',
            '--speed-time', '30', '--speed-limit', '1024',
            '--range', f'{start}-{end}', '--dump-header', str(headers),
            '--output', str(part), url,
        ], check=True)
        ranges = [line.split(':', 1)[1].strip() for line in
                  headers.read_text().splitlines()
                  if line.lower().startswith('content-range:')]
        if not ranges:
            raise ValueError(f'Missing Content-Range from {url}')
        unit, interval = ranges[-1].split(' ', 1)
        bounds, total_text = interval.split('/')
        first, last = map(int, bounds.split('-'))
        total = int(total_text)
        if (unit != 'bytes' or first != start or last != min(end, total - 1)
                or part.stat().st_size != last - first + 1
                or (expected_total is not None and total != expected_total)):
            raise ValueError(f'Invalid Content-Range {ranges[-1]!r} from {url}')
        return total

    total = fetch(0, chunk_size - 1)
    starts = list(range(0, total, chunk_size))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda start: fetch(start, min(start + chunk_size, total) - 1, total), starts[1:]))
    digest = hashlib.sha256()
    with pathlib.Path(destination).open('wb') as output:
        for start in starts:
            content = (directory / str(start)).read_bytes()
            digest.update(content)
            output.write(content)
    if digest.hexdigest() != checksum:
        raise ValueError(f'Checksum mismatch for {url}')
