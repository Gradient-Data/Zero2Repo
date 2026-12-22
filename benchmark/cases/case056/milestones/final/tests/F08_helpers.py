# feature: F08
"""Retained-alternative type display observations through the ordinary CLI."""
import re
import textwrap
from pathlib import Path
from _helpers import project
from F00_revelations import revelation
from F02_helpers import diagnostic_run, diagnostic_at
from F04_helpers import expression_type, fixture_program


def retained_display(text):
    parsed = expression_type(text)
    def normalize(value):
        if isinstance(value, tuple):
            name, args = value
            if name == 'literal':
                return value
            if name == 'OverloadResult':
                normalized = frozenset(normalize(arg) for arg in args)
                return next(iter(normalized)) if len(normalized) == 1 else (name, normalized)
            if name == 'union':
                return (name, frozenset(normalize(arg) for arg in args))
            return (name, tuple(normalize(arg) for arg in args))
        return value
    return normalize(parsed)


def retained_case(source):
    source = textwrap.dedent(source).strip() + '\n'
    errors, types = {}, {}
    for line, text in enumerate(source.splitlines()):
        if '# error: ' in text:
            errors[line] = text.split('# error: ')[1].split(',')
        if '# type: ' in text:
            types[line] = text.split('# type: ')[1]
    with project({'main.py': fixture_program(source)}) as root:
        report = diagnostic_run(root, status=1 if errors else 0)
        actual_errors, revealed = set(), {}
        for d in report['generalDiagnostics']:
            assert Path(d['file']) == root / 'main.py', report
            line = d['range']['start']['line']
            if d['severity'] == 'error':
                actual_errors.add((line, d.get('rule')))
            elif d['severity'] == 'information':
                match = revelation(d)
                assert match and line not in revealed, d
                revealed[line] = retained_display(match[1])
        assert {(line, rule) for line, rules in errors.items() for rule in rules} <= actual_errors, report
        assert all(line in errors for line, _ in actual_errors), report
        for line, rules in errors.items():
            for rule in rules:
                diagnostic_at(report, root, 'main.py', rule, line=line)
        assert revealed == {line: retained_display(value) for line, value in types.items()}, report
        return report


LIST_PRODUCER = '''from typing import Any, Generic, TypeVar, overload, assert_type
T = TypeVar("T")
@overload
def select(value: list[int]) -> list[int]: ...
@overload
def select(value: list[str]) -> list[str]: ...
def select(value: Any) -> Any: return value
'''

METHOD_PRODUCER = '''
class Source(Generic[T]):
    @overload
    def get(self: "Source[int]") -> list[int]: ...
    @overload
    def get(self: "Source[str]") -> list[str]: ...
    def get(self) -> Any: ...
    @overload
    def take(self: "Source[int]", value: list[int]) -> list[int]: ...
    @overload
    def take(self: "Source[str]", value: list[str]) -> list[str]: ...
    def take(self, value: Any) -> Any: return value
'''
