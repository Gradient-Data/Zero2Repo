#!/usr/bin/env python3
"""Build the Go entry points using the independently installed build selection."""
import json
from pathlib import Path
import re
import subprocess

FIXTURE = Path('/opt/offline/build-fixture.json')


def release_version(path=FIXTURE):
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or set(data) != {'release_version'}:
        raise ValueError('build fixture must contain exactly release_version')
    value = data['release_version']
    if value is not None and (not isinstance(value, str) or
                              re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+_-]*', value) is None):
        raise ValueError('release_version must be a nonempty version token or null')
    return value


def version_symbol():
    # Use the active tree's release configuration, which owns linker metadata.
    # Require one unambiguous declaration; never guess a dependency namespace.
    targets = set()
    for pattern in ('.*.yml', '.*.yaml'):
        for path in Path('.').glob(pattern):
            targets.update(re.findall(
                r'-X\s+([^\s=]+\.Version)=\{\{\.Version\}\}', path.read_text()))
    if len(targets) != 1:
        raise ValueError('release configuration must declare exactly one version linker target')
    return targets.pop()


def main():
    version = release_version()
    # Command directory names follow the product tree's public vocabulary.
    # Ignore leftover directories that do not contain an entry point.
    packages = ['./' + str(path.parent) for path in sorted(Path('cmd').glob('*/main.go'))]
    if not packages:
        raise ValueError('no command entry points found under cmd/')
    # Judge source trees need not include usable VCS metadata. Release versions
    # come from the explicit fixture below, independently of automatic stamping.
    command = ['go', 'build', '-buildvcs=false', '-mod=readonly', '-p', '4', '-tags', 'netgo,builtinassets']
    if version is not None:
        command += ['-ldflags', '-X ' + version_symbol() + '=' + version]
    command += ['-o', '.', *packages]
    subprocess.run(command, check=True, env={**__import__('os').environ, 'GOWORK': 'off'})


if __name__ == '__main__':
    main()
