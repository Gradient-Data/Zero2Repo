# feature: F20
"""Isolated Python binding probes, using the same process driver as CLI tests."""
import textwrap
import json
from _helpers import run_cli
from F01_helpers import f01_success


def f20_python(ws, source):
    observations = ws.root / 'binding-observations.json'
    observations.unlink(missing_ok=True)
    prelude = '''import sys
import json
checks = []
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / 'build'))
import virela
from datetime import date, datetime
from decimal import Decimal

def quantity(amount):
    return Decimal(str(amount.number()))
'''
    # The probe writes its own transport, so incidental product diagnostics
    # cannot be mistaken for observations or constrained by a JSON stdout rule.
    finish = f'\nPath({str(observations)!r}).write_text(json.dumps(checks))\n'
    f01_success(run_cli('/usr/bin/python3',
        ['-c', prelude + textwrap.dedent(source) + finish],
        env=ws.env, product_dir=ws.product_dir))
    assert observations.is_file(), 'Python probe exited without completing its observations'
    return json.loads(observations.read_text())
