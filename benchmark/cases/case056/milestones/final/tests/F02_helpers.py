# feature: F02
"""Located report observations and diagnostic-control fixtures."""
from pathlib import Path
import re
from _helpers import write_json, run_command, position_offset, uri_path
from F01_helpers import F01_CLI, config_cli, config_report, config_revelations


def diagnostic_run(root, settings=None, *args, status=1):
    write_json(root / 'velnoraconfig.json', {'include': ['*.py'], 'pythonVersion': '3.13', **(settings or {})})
    return config_report(root, *args, status=status)


def located(report, root, file, rule, line=None):
    return [d for d in report['generalDiagnostics']
            if Path(d['file']) == root / file and d.get('rule') == rule
            and (line is None or d['range']['start']['line'] == line)]


def diagnostic_at(report, root, file, rule, severity='error', line=None):
    matches = located(report, root, file, rule, line)
    assert matches, (file, rule, line, report)
    for d in matches:
        assert d['severity'] == severity, d
        assert isinstance(d['message'], str) and d['message'].strip(), d
        start, end = d['range']['start'], d['range']['end']
        text = (root / file).read_text()
        assert position_offset(text, end) >= position_offset(text, start), d
    return matches


def diagnostic_absent(report, root, file, rule, line=None):
    # Callers first establish the same category on a live baseline. The parsed
    # report and successful/unsuccessful analysis status are positive carriers.
    assert not located(report, root, file, rule, line), report


def report_totals(report, files, errors, warnings, information):
    summary = report['summary']
    assert {k: summary[k] for k in ('filesAnalyzed', 'errorCount', 'warningCount', 'informationCount')} == {
        'filesAnalyzed': files, 'errorCount': errors, 'warningCount': warnings, 'informationCount': information}, report
    for severity, count in [('error', errors), ('warning', warnings), ('information', information)]:
        assert sum(d['severity'] == severity for d in report['generalDiagnostics']) == count, report


STANDARD_FILES = {
    'method.py': 'class Base:\n    def run(self, x: int) -> int: return x\nclass Child(Base):\n    def run(self, x: str) -> int: return 1\n',
    'variable.py': 'class Base:\n    value: int = 1\nclass Child(Base):\n    value: str = "s"\n',
    'overload.py': 'from typing import overload\n@overload\ndef choose(x: int) -> int: ...\n@overload\ndef choose(x: bool) -> str: ...\ndef choose(x: int) -> int | str: return x\n',
    'function.py': 'def work() -> None: pass\nwork.custom = 1\n',
    'possibly.py': 'def work(flag: bool) -> int:\n    if flag:\n        value = 1\n    return value\n',
}
STANDARD_RULES = {
    'method.py': 'reportIncompatibleMethodOverride', 'variable.py': 'reportIncompatibleVariableOverride',
    'overload.py': 'reportOverlappingOverload', 'function.py': 'reportFunctionMemberAccess',
    'possibly.py': 'reportPossiblyUnboundVariable',
}
STRICT_FILES = {
    'annotation.py': 'def work(value):\n    return value\nclass Receiver:\n    def method(self) -> None: pass\n    @classmethod\n    def make(cls) -> None: pass\n',
    'generic.py': 'def work(value: list) -> None: pass\n',
    'unknown.py': 'def work(value):\n    local = value\n    consume(local)\ndef consume(value: int) -> None: pass\nclass Box:\n    def __init__(self, value):\n        self.value = value\n    unknown_member = []\ndef read(box: Box): return box.unknown_member\ncallback = lambda value: value\n',
    'decorators.py': 'from dynamic import decorate, Base\n@decorate\ndef work() -> int: return 1\n@decorate\nclass Box: pass\nclass Child(Base): pass\n',
    'unused.py': 'import os\nclass _Private: pass\ndef _private() -> None: pass\ndef work() -> None:\n    unused = 1\n    _allowed = 2\n',
    'cast.py': 'from typing import cast\ndef work(value: int) -> int:\n    return cast(int, value)\n',
    'deprecated.py': 'from typing_extensions import deprecated\n@deprecated("use replacement")\ndef old() -> int: return 1\nresult = old()\n',
}
STRICT_SUPPORT = {'dynamic.py': 'decorate = missing_decorator\nBase = missing_base\n'}
STRICT_RULES = {
    'annotation.py': ['reportMissingParameterType', 'reportUnknownParameterType'],
    'generic.py': ['reportMissingTypeArgument'],
    'unknown.py': ['reportUnknownVariableType', 'reportUnknownMemberType', 'reportUnknownParameterType',
                   'reportUnknownArgumentType', 'reportUnknownLambdaType'],
    'decorators.py': ['reportUntypedFunctionDecorator', 'reportUntypedClassDecorator', 'reportUntypedBaseClass'],
    'unused.py': ['reportUnusedImport', 'reportUnusedClass', 'reportUnusedFunction', 'reportUnusedVariable'],
    'cast.py': ['reportUnnecessaryCast'], 'deprecated.py': ['reportDeprecated'],
}

# Each independent file elicits one configurable category; imported support
# sources are excluded from initial selection, but remain available to analysis.
CATEGORY_FILES = {
    'assignment.py': ('reportAssignmentType', 'value: int = "bad"\n'),
    'argument.py': ('reportArgumentType', 'def work(x: int) -> None: pass\nwork("bad")\n'),
    'return.py': ('reportReturnType', 'def work() -> int: return "bad"\n'),
    'member.py': ('reportAttributeAccessIssue', 'value = (1).absent\n'),
    'call.py': ('reportCallIssue', 'def work(x: int) -> None: pass\nwork()\n'),
    'index.py': ('reportIndexIssue', 'value = 1\nresult = value[0]\n'),
    'operator.py': ('reportOperatorIssue', 'value = 1 + "bad"\n'),
    'annotation.py': ('reportInvalidTypeForm', 'value: int() = 1\n'),
    'generic.py': ('reportMissingTypeArgument', 'def work(value: list) -> None: pass\n'),
    'override.py': ('reportIncompatibleMethodOverride', STANDARD_FILES['method.py']),
    'optional.py': ('reportOptionalMemberAccess', 'def work(value: str | None) -> str: return value.upper()\n'),
    'missing.py': ('reportMissingImports', 'import nowhere_f02\n'),
    'source.py': ('reportMissingModuleSource', 'import stubonly\n'),
    'stub.py': ('reportMissingTypeStubs', 'import untyped_f02\n'),
    'unknown.py': ('reportUnknownVariableType', 'def work(value):\n    local = value\n    return local\n'),
    'unused.py': ('reportUnusedImport', 'import os\n'),
    'deprecated.py': ('reportDeprecated', STRICT_FILES['deprecated.py']),
    'unreachable.py': ('reportUnreachable', 'def work() -> int:\n    return 1\n    print("unreachable")\n'),
    'match.py': ('reportMatchNotExhaustive', 'from typing import Literal\ndef work(value: Literal["a", "b"]) -> None:\n    match value:\n        case "a": pass\n'),
    'suppression.py': ('reportUnnecessaryTypeIgnoreComment', 'value = 1  # velnora: ignore\n'),
}


def human_cli(root, *args):
    return run_command(['node', str(F01_CLI), *map(str, args)], cwd=root, timeout=60)


def dependency_sections(text):
    """Read dependency module headings and their two labeled path lists."""
    sections, counts = {}, {}
    current = label = None
    for line in text.splitlines():
        heading = re.fullmatch(r' (Imports|Imported by) +(\d+) (file|files)', line)
        if heading:
            assert current is not None, text
            label, count, noun = heading.groups()
            assert label not in counts[current], text
            counts[current][label] = int(count)
            sections[current][label] = []
        elif line.startswith('  ') and current is not None and label is not None:
            entry = line.strip()
            sections[current][label].append(uri_path(entry))
        else:
            match = re.fullmatch(r'([^ \t].*\.pyi?)', line)
            if match:
                current = match[1]
                assert current not in sections, text
                sections[current], counts[current] = {}, {}
            label = None
    assert sections, text
    for module, lists in sections.items():
        assert set(lists) == {'Imports', 'Imported by'}, (module, text)
        for label, entries in lists.items():
            assert len(entries) == counts[module][label], (module, label, text)
    return sections
