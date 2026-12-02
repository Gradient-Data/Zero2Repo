#!/usr/bin/env python3
"""Install a pinned Go toolchain and checksum-verified offline modules."""
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

GO_VERSION = '1.26.0'
GO_SHA256 = 'aac1b08a0fb0c4e0a7c1555beb7b59180b05dfc5a3d62e40e9de90cd42f88235'
ASSETS = Path('/env-assets')


def run(args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


with tempfile.TemporaryDirectory(prefix='go-install-') as tmp:
    archive = str(Path(tmp) / 'go.tar.gz')
    run(['curl', '--fail', '--location', '--retry', '5', '--connect-timeout', '30',
         '--speed-limit', '10240', '--speed-time', '60', '--output', archive,
         f'https://mirrors.aliyun.com/golang/go{GO_VERSION}.linux-amd64.tar.gz'])
    run(['sha256sum', '--check', '-'], input=f'{GO_SHA256}  {archive}\n')
    run(['tar', '-xzf', archive, '-C', '/usr/local'])

# System-wide entry point: the judge's user has the same offline defaults as root.
Path('/usr/local/bin/go').write_text('''#!/bin/sh
export GOTOOLCHAIN=local
export GOMODCACHE=/opt/go-modules
export GOPROXY=off
export GOSUMDB=off
exec /usr/local/go/bin/go "$@"
''')
Path('/usr/local/bin/go').chmod(0o755)
Path('/usr/local/bin/gofmt').symlink_to('/usr/local/go/bin/gofmt')
Path('/opt/go-modules').mkdir(parents=True, exist_ok=True)

env = dict(os.environ, GOTOOLCHAIN='local', GOMODCACHE='/opt/go-modules',
           GOPROXY='https://mirrors.aliyun.com/goproxy/,https://proxy.golang.org',
           GOSUMDB='sum.golang.org', GOWORK='off')


def download(module):
    spec = module['path'] + '@' + module['version']
    result = run(['/usr/local/go/bin/go', 'mod', 'download', '-json', spec],
                 env=env, cwd='/', stdout=subprocess.PIPE)
    metadata = json.loads(result.stdout)
    for key, field in [('sum', 'Sum'), ('go_mod_sum', 'GoModSum')]:
        if key in module and metadata.get(field) != module[key]:
            raise RuntimeError(f'Checksum mismatch for {spec} ({field}): '
                               f"expected {module[key]}, received {metadata.get(field)}")
    print(f'Verified {spec}', flush=True)


with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    list(pool.map(download, json.loads((ASSETS / 'modules.json').read_text())))
