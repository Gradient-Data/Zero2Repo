#!/bin/sh
set -eu
export CARGO_HOME=/opt/case-cargo
# Read package identities from this checkout; recipe replay and judging may use
# different product names. Require both native targets before starting the build.
python3 - <<'PY'
import pathlib
import subprocess
import sys
import tomllib

workspace = pathlib.Path('rust')
members = tomllib.loads((workspace / 'Cargo.toml').read_text())['workspace']['members']
packages = []
for suffix in ('-cli', '-c'):
    matches = [member for member in members if member.endswith(suffix)]
    if len(matches) != 1:
        sys.exit(f'Expected one native {suffix} workspace member, found {matches}')
    manifest = workspace / matches[0] / 'Cargo.toml'
    packages.extend(['-p', tomllib.loads(manifest.read_text())['package']['name']])
sys.exit(subprocess.call(['cargo', 'build', '--offline', *packages], cwd=workspace))
PY
cd javascript
if [ ! -e node_modules ]; then
    ln -s /opt/case-node/node_modules node_modules
fi
mkdir -p dist
WASM_CARGO=/opt/case-tools/wasm-cargo node scripts/build.mjs
