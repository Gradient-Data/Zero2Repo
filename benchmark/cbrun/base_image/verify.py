"""Validate the installed toolchain against the recorded package inventory."""
import glob
import importlib.metadata
import json
import subprocess
from pathlib import Path


def main():
    data = json.loads(Path('/tmp/reference.json').read_text())
    reference, = [item for item in data.values() if 'conda' in item]
    actual = {}
    actual['dpkg'] = subprocess.check_output(
        ['dpkg-query', '-W', '-f', '${Package}:${Architecture}=${Version} ${db:Status-Status}\\n'],
        text=True,
    ).splitlines()
    actual['node'] = subprocess.check_output(['node', '--version'], text=True).strip()
    actual['conda'] = []
    for path in glob.glob('/opt/conda/conda-meta/*.json'):
        pkg = json.loads(Path(path).read_text())
        actual['conda'].append([pkg['name'], pkg['version'], pkg['build'], pkg.get('sha256')])
    actual['python_distributions'] = [
        [d.name, d.version] for d in importlib.metadata.distributions()
    ]
    for key, value in actual.items():
        expected = reference[key]
        if isinstance(value, list):
            value.sort()
            expected = sorted(expected)
        if value != expected:
            raise SystemExit(f'{key} differs from the reference image: {value!r}')
        print(f'Verified {key}')


if __name__ == '__main__':
    main()
