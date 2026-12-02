import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib

STORE = Path('/opt/offline')
ROOT = Path.cwd()
os.environ.update(CARGO_HOME='/opt/cargo', CARGO_NET_OFFLINE='true', CARGO_BUILD_JOBS='4')
os.environ['PATH'] = str(ROOT / 'node_modules/.bin') + ':' + os.environ['PATH']


def run(*args):
    subprocess.run(args, check=True)


def compatible(package):
    for field, value in [('os', 'linux'), ('cpu', 'x64'), ('libc', 'glibc')]:
        choices = package.get(field, [])
        if f'!{value}' in choices or (choices and not all(x.startswith('!') for x in choices) and value not in choices):
            return False
    return True


manifest = json.loads(Path('package.json').read_text())
lock = json.loads(Path('package-lock.json').read_text())
interfaces = json.loads((STORE / 'external-interfaces.json').read_text())
source_names = {manifest['name'], *(interface['name'] for interface in interfaces)}
export = json.loads((STORE / 'npm-packages.json').read_text())
for field in ['dependencies', 'devDependencies', 'optionalDependencies']:
    if lock['packages'][''].get(field, {}) != manifest.get(field, {}):
        raise RuntimeError(f'Manifest and lock disagree: {field}')
if Path('node_modules').exists():
    shutil.rmtree('node_modules')
for path, package in sorted(lock['packages'].items(), key=lambda item: item[0].count('/')):
    if not path:
        continue
    name = path.split('node_modules/')[-1]
    if name in source_names or any(name.startswith('@' + own + '/' + own + '-') for own in source_names):
        continue
    if export.get(path) != package:
        raise RuntimeError(f'Dependency is not in the pinned environment: {path}')
    if not compatible(package):
        continue
    key = hashlib.sha256(package['integrity'].encode()).hexdigest()
    target = ROOT / path
    shutil.copytree(STORE / 'npm' / key / 'content', target, dirs_exist_ok=True, symlinks=True)
    for binary, source in package.get('bin', {}).items():
        bindir = target.parent / '.bin'
        if name.startswith('@'):
            bindir = target.parent.parent / '.bin'
        bindir.mkdir(exist_ok=True)
        link = bindir / binary
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(os.path.relpath(target / source, bindir))
        (target / source).chmod((target / source).stat().st_mode | 0o555)
run('node', 'node_modules/esbuild/install.js')
run('npm', 'run', 'prepare:patch')
run('npm', 'run', 'build:ast-converters')
workspace = Path('rust')
for crate, target in [('bindings_napi', None), ('bindings_wasm', 'wasm32-unknown-unknown')]:
    args = ['cargo', 'build', '--manifest-path', str(workspace / 'Cargo.toml'), '--locked', '--offline', '--release', '-p', crate]
    if target:
        args.extend(['--target', target])
    run(*args)
crate = tomllib.loads((workspace / 'bindings_napi/Cargo.toml').read_text())['package']['name']
shutil.copy2(workspace / 'target/release' / f'lib{crate}.so', f"{manifest['name']}.linux-x64-gnu.node")
Path('wasm').mkdir(exist_ok=True)
run('wasm-bindgen', str(workspace / 'target/wasm32-unknown-unknown/release/bindings_wasm.wasm'), '--out-dir', 'wasm', '--target', 'web')
wasm_manifest = tomllib.loads((workspace / 'bindings_wasm/Cargo.toml').read_text())
options = wasm_manifest['package']['metadata']['wasm-pack']['profile']['release']['wasm-opt']
wasm = Path('wasm/bindings_wasm_bg.wasm')
run('wasm-opt', str(wasm), '-o', str(wasm) + '.optimized', *options)
Path(str(wasm) + '.optimized').replace(wasm)
run('node', str(STORE / 'bootstrap.mjs'))
run('npm', 'run', 'build:copy-native')
for name in [manifest['name']]:
    link = ROOT / 'node_modules' / name
    link.unlink()
    link.symlink_to(ROOT, target_is_directory=True)
