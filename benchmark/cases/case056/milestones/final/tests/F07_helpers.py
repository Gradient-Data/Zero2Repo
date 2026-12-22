# feature: F07
"""Additional observation of gradual, unspecified generic arguments."""
from _helpers import project
from F02_helpers import diagnostic_run
from F01_helpers import config_revelations


def gradual_omission_case():
    # Both gradual spellings are accepted; neither may become a concrete default.
    source = '''from typing import Generic, TypeVar
T = TypeVar("T")
class Open(Generic[T]):
    value: T
class ModernOpen[T]:
    value: T
def inspect(old: Open, new: ModernOpen):
    reveal_type(old.value)
    reveal_type(new.value)
    text: str = old.value
    number: int = old.value
    modern_text: str = new.value
    modern_number: int = new.value
'''
    with project({'main.py': source}) as root:
        report = diagnostic_run(root, status=0)
        values = config_revelations(report, root)['main.py']
        assert len(values) == 2, report
        assert all(value in ('Any', 'Unknown') for value in values), report
        assert not [d for d in report['generalDiagnostics'] if d['severity'] == 'error'], report
