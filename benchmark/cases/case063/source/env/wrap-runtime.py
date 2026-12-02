#!/usr/bin/env python3
"""Give compiled executables access to the system-installed Wasm toolchains."""
from pathlib import Path
import shlex
import sys

directory = Path(sys.argv[1])
real_directory = directory / '.runtime-bin'
real_directory.mkdir(exist_ok=True)
for executable in directory.iterdir():
    if not executable.is_file() or executable.is_symlink():
        continue
    with executable.open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            continue
    real = real_directory / executable.name
    executable.rename(real)
    executable.write_text(
        '#!/bin/sh\n'
        'export QUORVEX_WASI_SDK_PATH=/opt/wasi-sdk\n'
        'export QUORVEX_BINARYEN_PATH=/opt/binaryen\n'
        'exec "$(dirname -- "$0")"/.runtime-bin/'
        + shlex.quote(executable.name) + ' "$@"\n'
    )
    executable.chmod(0o755)
