import json
import os
from pathlib import Path
import subprocess
import tempfile

from download import download


def run(*args, **kwargs):
    result = subprocess.run(args, **kwargs)
    if result.returncode and result.stdout:
        print(result.stdout, flush=True)
    result.check_returncode()
    return result


dependencies = json.loads(Path(__file__).with_name('dependencies.json').read_text())
with tempfile.TemporaryDirectory(prefix='toolchain-install-') as temporary:
    for toolchain in dependencies['toolchains']:
        print(f"Installing {toolchain['name']} {toolchain['version']} from {toolchain['url']}", flush=True)
        archive = Path(temporary) / toolchain['url'].rsplit('/', 1)[1]
        download(toolchain, archive)
        destination = Path(toolchain['directory'])
        destination.mkdir(parents=True, exist_ok=True)
        run('tar', '-xf', str(archive), '-C', str(destination), '--strip-components=1')

for name, target in {
    'go': '/usr/local/go/bin/go',
    'gofmt': '/usr/local/go/bin/gofmt',
    'node': '/opt/node/bin/node',
    'npm': '/opt/node/bin/npm',
    'npx': '/opt/node/bin/npx',
}.items():
    run('ln', '-sfn', target, '/usr/local/bin/' + name)

# The default Go environment is shared by root builds and non-root API users.
configuration = Path('/usr/local/go/go.env')
settings = {
    'GOMODCACHE': '/opt/go-mod',
    'GOPROXY': 'off',
    'GOSUMDB': 'off',
    'GOTOOLCHAIN': 'local',
}
lines = [line for line in configuration.read_text().splitlines()
         if line.split('=', 1)[0] not in settings]
configuration.write_text('\n'.join(lines + [f'{k}={v}' for k, v in settings.items()]) + '\n')

for module in dependencies['go_modules']:
    print(f"Caching {module['path']}@{module['version']}", flush=True)
    environment = dict(os.environ, GOENV='off', GOMODCACHE='/opt/go-mod',
                       GOPROXY=module['proxy'], GOSUMDB='off', GOTOOLCHAIN='local')
    downloaded = json.loads(run('/usr/local/go/bin/go', 'mod', 'download', '-json',
        module['path'] + '@' + module['version'], cwd='/', env=environment,
        stdout=subprocess.PIPE, text=True).stdout)
    if downloaded['Sum'] != module['sum'] or downloaded['GoModSum'] != module['go_mod_sum']:
        raise RuntimeError(f"Module checksum mismatch: {downloaded}")

run('chmod', '-R', 'a+rX', '/opt/go-mod')
