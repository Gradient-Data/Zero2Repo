# feature: F17
"""Python delivery consumers and an isolated ordinary-Python runtime."""
import importlib.machinery
import json
from pathlib import Path
import shutil
import sys
import sysconfig

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import make_environment, run_command, write_text
from F00_candidate import PRODUCT_ROOT
from F00_configuration_support import require_success


PYTHON_PROGRAM = '''
from numpy import array, int64

def adjust(x: int):
    return x * x - 3

def calculate(n: int):
    values = [2, -5]
    total = 0
    for i in range(n):
        if i == 2:
            continue
        values.append(adjust(i))
        total += values[-1]
    a = array(values, dtype=int64)
    a[0] += n
    if n > 3:
        total -= a[0]
    else:
        total += a[1]
    return total, a, values

if __name__ == '__main__':
    print(calculate(4)[0])
    print(calculate(6)[0])
'''


def require_python_only(root):
    """Check delivery trees, excluding the sibling installation copy."""
    for path in root.rglob('*'):
        if path.is_file():
            assert not any(path.name.endswith(s) for s in importlib.machinery.EXTENSION_SUFFIXES), path
            assert path.read_bytes()[:4] != b"\x7fELF", path


def read_python_calls(root, module, expression, *, runtime=None):
    """Execute the delivered file in a fresh interpreter and read driver JSON."""
    driver = f'''
import sys, json
sys.path[:0] = {[str(root)] + ([str(runtime)] if runtime else [])!r}
import {module} as delivered
import numpy as np
values = {expression}
def encode(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)
print(json.dumps(values, default=encode))
'''
    result = run_command([sys.executable, *(['-I', '-S'] if runtime else []), '-c', driver],
                         cwd=root, env=make_environment({'PYTHONPATH': None}), timeout=120)
    require_success(result)
    return json.loads(result.stdout)


def isolated_python_support(root):
    """Expose Python annotation support and dependencies without native artifacts."""
    root.mkdir()
    def ignore_native(directory, names):
        ignored = []
        for name in names:
            path = Path(directory) / name
            if name in {'__pycache__', '.git', '.agents', '.aws', '.codex'}:
                ignored.append(name)
            elif path.is_file():
                with path.open('rb') as stream:
                    native = stream.read(4) == b'\x7fELF'
                if native or path.suffix == '.pyc' or any(
                        name.endswith(s) for s in importlib.machinery.EXTENSION_SUFFIXES):
                    ignored.append(name)
        return ignored
    shutil.copytree(PRODUCT_ROOT, root, ignore=ignore_native,
                    copy_function=shutil.copyfile, dirs_exist_ok=True)
    # Retain ordinary installed dependencies without exposing another installed
    # copy of any candidate module whose native artifacts were removed above.
    product_modules = {path.name.split('.')[0] for path in PRODUCT_ROOT.iterdir()}
    for dependency in Path(sysconfig.get_path('purelib')).iterdir():
        if dependency.name.split('.')[0] not in product_modules:
            (root / dependency.name).symlink_to(dependency,
                                              target_is_directory=dependency.is_dir())
    return root
