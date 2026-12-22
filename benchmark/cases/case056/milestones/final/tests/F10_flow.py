# feature: F10
"""Flow facts observed through CLI revelations and located diagnostics."""
from F04_helpers import expression_case


def test_assignment_conditions_and_joins():
    expression_case('''
        from typing import Literal
        module_flag = True
        reveal_type(module_flag) # type: Literal[True]
        module_flag = False
        reveal_type(module_flag) # type: Literal[False]
        class Text:
            kind: Literal['text'] = 'text'
            value: str = ''
        class Number:
            kind: Literal['number'] = 'number'
            value: int = 0
        def run(x: str | None, y: int | str, cls: type[int] | type[str],
                tag: Literal['red', 'blue'], item: Text | Number,
                pair: tuple[int] | tuple[str, str], flag: bool):
            assigned: int | str = 'ready'
            reveal_type(assigned) # type: Literal['ready']
            local_flag = False
            reveal_type(local_flag) # type: Literal[False]
            local_flag = True
            reveal_type(local_flag) # type: Literal[True]
            if x is not None:
                reveal_type(x) # type: str
                x.upper()
            else:
                reveal_type(x) # type: None
            reveal_type(x) # type: str | None
            x.upper() # error: reportOptionalMemberAccess
            if not isinstance(y, str):
                reveal_type(y) # type: int
                y + 1
            else:
                reveal_type(y) # type: str
            reveal_type(y) # type: int | str
            if issubclass(cls, str):
                reveal_type(cls) # type: type[str]
            else:
                reveal_type(cls) # type: type[int]
            if tag == 'red':
                reveal_type(tag) # type: Literal['red']
            else:
                reveal_type(tag) # type: Literal['blue']
            if item.kind == 'text':
                reveal_type(item) # type: Text
                item.value.upper()
            else:
                reveal_type(item) # type: Number
                item.value + 1
            if len(pair) == 1:
                reveal_type(pair) # type: tuple[int]
            else:
                reveal_type(pair) # type: tuple[str, str]
            if flag:
                joined = 1
            else:
                joined = 'other'
            reveal_type(joined) # type: Literal[1, 'other']
    ''')


def test_truthiness_assertions_and_early_exits():
    expression_case('''
        from typing import Literal
        def truth(x: Literal[0, 2] | list[str] | None):
            if x:
                reveal_type(x) # type: Literal[2] | list[str]
            else:
                reveal_type(x) # type: Literal[0] | list[str] | None
        def variable(x: list[int] | None):
            if x:
                reveal_type(x) # type: list[int]
            else:
                reveal_type(x) # type: list[int] | None
        def asserted(x: str | None):
            assert x is not None
            reveal_type(x) # type: str
            x.upper()
        def returned(x: str | None):
            if x is None:
                return
            reveal_type(x) # type: str
            x.upper()
        def raised(x: int | str):
            if isinstance(x, str):
                raise ValueError()
            reveal_type(x) # type: int
            x + 1
    ''')


def test_typeguard_and_typeis():
    expression_case('''
        from typing import TypeGuard
        from typing_extensions import TypeIs
        def guard(x: int | str) -> TypeGuard[str]: return isinstance(x, str)
        def exact(x: int | str) -> TypeIs[str]: return isinstance(x, str)
        def invalid(x: int) -> TypeIs[str]: return False # error: reportGeneralTypeIssues
        def bad_result(x: object) -> TypeGuard[int]:
            return 'wrong' # error: reportReturnType
        def run(x: int | str):
            if guard(x):
                reveal_type(x) # type: str
                x.upper()
            else:
                reveal_type(x) # type: int | str
                x.upper() # error: reportAttributeAccessIssue
            if exact(x):
                reveal_type(x) # type: str
            else:
                reveal_type(x) # type: int
                x + 1
    ''')


def test_boolean_aliases_and_stale_conditions():
    expression_case('''
        def truth_alias(x: int | None):
            exists = not not x
            if exists:
                reveal_type(x) # type: int
        def null_alias(x: str | None):
            present = x is not None
            if present:
                reveal_type(x) # type: str
                x.upper()
        def instance_alias(x: int | str):
            text = isinstance(x, str)
            if text:
                reveal_type(x) # type: str
                x.upper()
            else:
                reveal_type(x) # type: int
        def subclass_alias(x: type[int] | type[str]):
            text = issubclass(x, str)
            if text:
                reveal_type(x) # type: type[str]
            else:
                reveal_type(x) # type: type[int]
        def stale(x: str | None):
            present = x is not None
            x = None
            if present:
                x.upper() # error: reportAttributeAccessIssue|reportOptionalMemberAccess
        def stale_alias(x: str | None):
            present = x is not None
            present = True
            if present:
                x.upper() # error: reportOptionalMemberAccess
    ''')


def test_captured_local_narrowing():
    expression_case('''
        def stable(x: str | None):
            if x is not None:
                def inner():
                    reveal_type(x) # type: str
                    return x.upper()
                return inner
        def later(x: str | None):
            if x is not None:
                def inner():
                    reveal_type(x) # type: str | None
                    return x.upper() # error: reportOptionalMemberAccess
                x = None
                return inner
        def nonlocal_write(x: str | None):
            def mutate():
                nonlocal x
                x = None
            if x is not None:
                def inner():
                    reveal_type(x) # type: str | None
                    return x.upper() # error: reportOptionalMemberAccess
                return inner, mutate
    ''')


def test_patterns_and_exhaustiveness():
    source = '''
        from typing import Literal
        class Record:
            __match_args__ = ('label', 'count')
            label: str
            count: int
        def match_value(x: Record | tuple[int, str] | None):
            match x:
                case Record(label, count):
                    reveal_type(x) # type: Record
                    reveal_type(label) # type: str
                    reveal_type(count) # type: int
                    label.upper()
                    count + 1
                case (number, text):
                    reveal_type(x) # type: tuple[int, str]
                    reveal_type(number) # type: int
                    reveal_type(text) # type: str
                case None:
                    reveal_type(x) # type: None
        def guarded(x: int | str):
            match x:
                case value if isinstance(value, str):
                    reveal_type(value) # type: str
                    value.upper()
                case _:
                    reveal_type(x) # type: int | str
        def partial(x: Literal['a', 'b']):
            match x: # PARTIAL
                case 'a': pass
        def guarded_partial(x: int | str):
            match x: # GUARDED
                case int() if x > 0: pass
                case str(): pass
        def complete(x: Literal['a', 'b']):
            match x:
                case 'a': pass
                case 'b': pass
    '''
    expression_case(source)
    enabled = source.replace('# PARTIAL', '# error: reportMatchNotExhaustive').replace(
        '# GUARDED', '# error: reportMatchNotExhaustive')
    expression_case(enabled, {'reportMatchNotExhaustive': 'error'})
    expression_case(enabled, {'typeCheckingMode': 'strict', 'reportUnusedVariable': 'none', 'reportUnusedExpression': 'none'})


def test_binding_and_exhaustive_paths():
    expression_case('''
        from typing import Literal
        from enum import Enum
        class Choice(Enum):
            FIRST = 1
            SECOND = 2
        def all_paths(flag: bool):
            if flag: value = 1
            else: value = 2
            reveal_type(value) # type: Literal[1, 2]
            value + 1
        def some_paths(flag: bool):
            if flag: value = 1
            print(value) # error: reportPossiblyUnboundVariable
        def no_paths():
            print(value) # error: reportUnboundVariable
            value = 1
        def exhaustive(x: int | str):
            if isinstance(x, int): value = 1
            elif isinstance(x, str): value = 2
            reveal_type(value) # type: Literal[1, 2]
        def enum_paths(x: Choice):
            if x == Choice.FIRST: value = 'one'
            elif x == Choice.SECOND: value = 'two'
            reveal_type(value) # type: Literal['one', 'two']
        def eliminated(x: Literal['a', 'b']):
            if x == 'a': return
            elif x == 'b': return
            print(x) # error: reportUnreachable
    ''', {'reportPossiblyUnboundVariable': 'error', 'reportUnreachable': 'error'})


def test_typed_dictionary_presence_scope():
    expression_case('''
        from typing import TypedDict, NotRequired
        class Data(TypedDict):
            title: NotRequired[str]
            count: NotRequired[int]
        def read(d: Data):
            d['title'] # error: reportTypedDictNotRequiredAccess
            if 'title' in d:
                reveal_type(d['title']) # type: str
                d['title'].upper()
                d['count'] # error: reportTypedDictNotRequiredAccess
            d['title'] # error: reportTypedDictNotRequiredAccess
            if 'title' in d:
                d['missing'] # error: reportGeneralTypeIssues|reportIndexIssue
            if 'title' not in d:
                d['title'] # error: reportTypedDictNotRequiredAccess
            else:
                reveal_type(d['title']) # type: str
    ''')


def test_typed_dictionary_presence_invalidation():
    expression_case('''
        from typing import TypedDict, NotRequired, Literal
        class Data(TypedDict):
            title: NotRequired[str]
            count: NotRequired[int]
        def replace(d: Data, other: Data):
            if 'title' in d:
                reveal_type(d['title']) # type: str
                d = other
                d['title'] # error: reportTypedDictNotRequiredAccess
        def delete(d: Data):
            if 'title' in d:
                reveal_type(d['title']) # type: str
                del d['title']
                d['title'] # error: reportTypedDictNotRequiredAccess
        def key_changed(d: Data):
            key: Literal['title', 'count'] = 'title'
            if key in d:
                reveal_type(d[key]) # type: str
                key = 'count'
                d[key] # error: reportTypedDictNotRequiredAccess
    ''')


def test_cli_reachability_controls():
    source = '''
        import sys
        if sys.version_info >= (3, 12):
            version = 'new'
        else:
            version = 1
        reveal_type(version) # type: Literal['new']
        if sys.platform == 'linux':
            platform = 'linux'
        else:
            platform = 1
        reveal_type(platform) # type: Literal['linux']
        FLAG = False
        if FLAG:
            constant = 'on'
        else:
            constant = 1
        reveal_type(constant) # type: Literal['on']
        def structural():
            return
            print('dead') # STRUCTURAL
        def narrowed(x: str):
            if not isinstance(x, str):
                print(x) # NARROWED
            reveal_type(x) # type: str
    '''
    settings = {'pythonVersion': '3.13', 'pythonPlatform': 'Linux', 'defineConstant': {'FLAG': True}}
    expression_case(source, settings)
    expression_case(source.replace('# STRUCTURAL', '# error: reportUnreachable').replace(
        '# NARROWED', '# error: reportUnreachable'), {**settings, 'reportUnreachable': 'error'})


def test_editor_reachability_hints():
    from F10_helpers import flow_editor_diagnostics
    from _helpers import project
    from F02_helpers import diagnostic_run
    source = ('def run(x: str):\n'
              '    if not isinstance(x, str):\n'
              '        print(x)\n'
              '    missing_flow_name\n')
    for mode in ('off', 'basic', 'standard', 'strict'):
        for disabled in (False, True):
            settings = {'typeCheckingMode': mode, 'reportUndefinedVariable': 'error'}
            if disabled:
                settings['enableReachabilityAnalysis'] = False
            diagnostics = flow_editor_diagnostics(source, settings)
            ordinary = [d for d in diagnostics if d.get('code') == 'reportUndefinedVariable']
            assert ordinary and all(d['severity'] == 1 for d in ordinary), diagnostics
            assert all(d['range']['start']['line'] == 3 for d in ordinary), diagnostics
            hints = [d for d in diagnostics if 1 in d.get('tags', [])
                     and d['range']['start']['line'] == 2]
            assert bool(hints) == (mode != 'off' and not disabled), diagnostics
            if hints:
                assert all(d['severity'] == 4 for d in hints), diagnostics
            with project({'main.py': source}) as root:
                report = diagnostic_run(root, settings)
                assert any(d.get('rule') == 'reportUndefinedVariable'
                           and d['severity'] == 'error' for d in report['generalDiagnostics']), report
                assert not any(d['range']['start']['line'] == 2 for d in report['generalDiagnostics']), report
