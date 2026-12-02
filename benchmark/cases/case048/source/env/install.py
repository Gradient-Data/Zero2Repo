import base64
import concurrent.futures
import hashlib
import json
import os
import pathlib
import subprocess

cache = pathlib.Path('/opt/go-mod/cache/download')
entries = {}
for line in pathlib.Path('/env-assets/modules.sum').read_text().splitlines():
    module, version, checksum = line.split()
    mod_only = version.endswith('/go.mod')
    version = version.removesuffix('/go.mod')
    entries.setdefault((module, version), {})['mod' if mod_only else 'zip'] = checksum

env = os.environ.copy()
env.update(GOMODCACHE='/opt/go-mod', GOPROXY='file:///opt/go-mod/cache/download', GOSUMDB='off', GOTOOLCHAIN='local')

def download(module, version, suffix):
    escaped = ''.join('!' + c.lower() if c.isupper() else c for c in module)
    path = f'{escaped}/@v/{version}.{suffix}'
    target = cache / path
    target.parent.mkdir(parents=True, exist_ok=True)
    for source in ('https://mirrors.aliyun.com/goproxy/', 'https://proxy.golang.org/'):
        url = source + path
        p = subprocess.run(['curl', '-fsSL', '--retry', '4', '--connect-timeout', '20', '--speed-time', '30', '--speed-limit', '1024', '-w', '%{http_code}', '-o', str(target), url], text=True, capture_output=True)
        if p.returncode == 0:
            return target
        if source == 'https://mirrors.aliyun.com/goproxy/' and p.stdout in ('403', '404', '410'):
            print(f'{url}: HTTP {p.stdout}; trying the official Go module proxy', flush=True)
            continue
        raise RuntimeError(f'{url}: curl exit {p.returncode}: {p.stderr}')

def fetch(item):
    (module, version), sums = item
    target = download(module, version, 'mod')
    if 'mod' in sums:
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        actual = 'h1:' + base64.b64encode(hashlib.sha256((digest + '  go.mod\n').encode()).digest()).decode()
        if actual != sums['mod']:
            raise ValueError(f'{module}@{version}: go.mod checksum mismatch')
    if 'zip' in sums:
        download(module, version, 'info')
        download(module, version, 'zip')
        p = subprocess.run(['/usr/local/go/bin/go', 'mod', 'download', '-json', module + '@' + version], env=env, text=True, capture_output=True)
        if p.returncode:
            raise RuntimeError(f'{module}@{version}: go mod download exited {p.returncode}:\n{p.stdout}\n{p.stderr}')
        result = json.loads(p.stdout)
        for field, key in [('Sum', 'zip'), ('GoModSum', 'mod')]:
            if key in sums and result[field] != sums[key]:
                raise ValueError(f'{module}@{version}: {field} mismatch')

with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    list(pool.map(fetch, entries.items()))
