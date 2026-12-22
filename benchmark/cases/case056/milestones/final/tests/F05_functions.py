# feature: F05
from itertools import product
import textwrap
from F01_helpers import config_expect, config_revelations
from F04_helpers import expression_case, fixture_program
from F02_helpers import diagnostic_run, diagnostic_at, located
from _helpers import project


def test_parameter_binding():
    expression_case('''
        def call(a: int, /, b: str, default: float = 1.0, *, key: bytes, flag: bool = False) -> str:
            return b
        reveal_type(call(1, "s", key=b"k"))  # type: str
        call(1, b="s", default=2.0, key=b"k", flag=True)
        call(a=1, b="s", key=b"k")  # error: reportCallIssue
        call(1, "s")  # error: reportCallIssue
        call(1, key=b"k")  # error: reportCallIssue
        call(1, "s", b="again", key=b"k")  # error: reportCallIssue
        call(1, "s", key=b"k", extra=1)  # error: reportCallIssue
        call(1, "s", 1.0, b"k")  # error: reportCallIssue
        call("bad", "s", key=b"k")  # error: reportArgumentType
        call(1, "s", key="bad")  # error: reportArgumentType
        def variadic(*items: int, **options: str) -> bytes: return b"ok"
        reveal_type(variadic(1, 2, color="blue"))  # type: bytes
        variadic("bad")  # error: reportArgumentType
        variadic(color=1)  # error: reportArgumentType
    ''')


def test_known_unpacking():
    expression_case('''
        from typing import TypedDict
        class Keywords(TypedDict):
            label: str
        class BadKeywords(TypedDict):
            label: int
        def call(count: int, *, label: str) -> bytes: return b"ok"
        def bad_keywords(words: BadKeywords):
            call(1, **words)  # error: reportArgumentType
        def check(pair: tuple[int], bad: tuple[str], excess: tuple[int, int], words: Keywords,
                  numbers: tuple[int, ...], mapping: dict[str, str]):
            reveal_type(call(*pair, **words))  # type: bytes
            call(*bad, **words)  # error: reportArgumentType
            call(*excess, **words)  # error: reportCallIssue
            call(*pair, label="x", **words)  # error: reportCallIssue
            def flexible(*args: int, **kwargs: str) -> float: return 1.0
            reveal_type(flexible(*numbers, **mapping))  # type: float
        reveal_type(call(*(1,), **{"label": "x"}))  # type: bytes
    ''')


def test_return_paths():
    expression_case('''
        def declared() -> int:
            return "bad"  # error: reportReturnType
        def missing(flag: bool) -> int:  # error: reportReturnType
            if flag: return 1
        def optional(flag: bool) -> int | None:
            if flag: return 1
        def inferred(flag: bool, n: int, s: str):
            if flag: return n
            return s
            return b"unreachable"
        def fallthrough(flag: bool, n: int):
            if flag: return n
        reveal_type(inferred(True, 1, "s"))  # type: int | str
        reveal_type(fallthrough(False, 1))  # type: int | None
        reveal_type(optional(False))  # type: int | None
    ''')


def test_nonreturning_and_abstract():
    with project({'main.py': textwrap.dedent('''
        from abc import ABC, abstractmethod
        def fail(): raise RuntimeError()
        def spin():
            while True: pass
        class Base(ABC):
            @abstractmethod
            def placeholder(self): raise NotImplementedError()
        def inspect(value: Base):
            reveal_type(value.placeholder())
            wrong: int = "bad"
        def first():
            reveal_type(fail())
        def second():
            reveal_type(spin())
    ''').strip() + '\n'}) as root:
        report = diagnostic_run(root)
        diagnostic_at(report, root, 'main.py', 'reportAssignmentType', line=9)
        values = config_revelations(report, root)['main.py']
        assert len(values) == 3, report
        assert values[0] == 'Unknown', report
        assert all(value in ('Never', 'NoReturn') for value in values[1:]), report


def test_unannotated_bodies_and_defaults():
    source = '''
        def body(value):
            1 + "bad"  # error: reportOperatorIssue
        def defaults(count=1, text="x", empty=None):
            reveal_type(count)  # type: int
            reveal_type(text)  # type: str
            reveal_type(empty)  # type: Unknown | None
        def outside() -> str: return "live"
        reveal_type(outside())  # type: str
    '''
    expression_case(source)
    # Keep the identical program; skipping also emits informational notices
    # whose explanatory prose is not part of the oracle.
    with project({'main.py': fixture_program(textwrap.dedent(source).strip() + '\n')}) as root:
        report = diagnostic_run(root, {'analyzeUnannotatedFunctions': False}, status=0)
        assert not [d for d in report['generalDiagnostics'] if d['severity'] == 'error'], report
        config_expect({'generalDiagnostics': located(report, root, 'main.py', None, line=7)},
                      root, {'main.py': ['str']})


def test_implicit_optionality():
    source = '''
        def default(value: int = None):  # error: reportArgumentType
            reveal_type(value)  # type: int
        default(None)  # error: reportArgumentType
        default(1)
    '''
    expression_case(source)
    expression_case(source.replace('  # error: reportArgumentType', '').replace('# type: int', '# type: int | None'),
                    {'strictParameterNoneValue': False})


def test_callsite_and_lambda_inference():
    expression_case('''
        from typing import Callable
        def identity(value):
            reveal_type(value)  # type: Unknown
            return value
        def ordinary(value, annotated: int):
            reveal_type(value)  # type: Unknown
            return value
        def inspect(n: int, s: str):
            reveal_type(identity(n))  # type: int
            reveal_type(identity(s))  # type: str
        def apply(callback: Callable[[str], int]) -> int: return callback("text")
        reveal_type(apply(lambda text: len(text)))  # type: int
        callback: Callable[[str], str] = lambda text: text.upper()
        wrong: Callable[[str], int] = lambda text: text.upper()  # error: reportAssignmentType
        reveal_type(callback("x"))  # type: str
    ''')


def test_concrete_overloads():
    expression_case('''
        from typing import overload
        @overload
        def choose(x: int) -> int: ...
        @overload
        def choose(x: str) -> bytes: ...
        def choose(x: int | str) -> int | bytes: return 1 if isinstance(x, int) else b"x"
        reveal_type(choose(1))  # type: int
        reveal_type(choose("s"))  # type: bytes
        choose([])  # error: reportCallIssue
        @overload
        def order(x: int) -> str: ...
        @overload
        def order(x: object) -> bytes: ...
        def order(x: object) -> str | bytes: return "x"
        reveal_type(order(1))  # type: str
        @overload
        def packed(x: int, /) -> int: ...
        @overload
        def packed(*x: int) -> str: ...
        def packed(*x: int) -> int | str: return "x"
        def inspect(values: tuple[int, ...]):
            reveal_type(packed(*values))  # type: str
        reveal_type(packed(1))  # type: int
    ''', {'reportOverlappingOverload': 'none'})


def test_union_overload_expansion():
    # Six independent binary arguments require exactly 64 alternatives; result
    # has a distinct declared result for each combination so lost branches are visible.
    declarations = ['from typing import Literal, overload']
    for index, combination in enumerate(product(('int', 'str'), repeat=6)):
        parameters = ', '.join(f'x{i}: {kind}' for i, kind in enumerate(combination))
        result = f'Literal[{index}]'
        declarations.extend(['@overload', f'def choose({parameters}, /) -> {result}: ...'])
    declarations.append('def choose(*args: object) -> int: return 0')
    params = ', '.join(f'x{i}: int | str' for i in range(6))
    args = ', '.join(f'x{i}' for i in range(6))
    results = ', '.join(str(index) for index in range(64))
    declarations.extend([f'def inspect({params}):',
                         f'    reveal_type(choose({args}))  # type: Literal[{results}]'])
    expression_case('\n'.join(declarations))
    expression_case('''
        from typing import overload
        @overload
        def whole(x: int | str) -> bytes: ...
        @overload
        def whole(x: object) -> object: ...
        def whole(x: object) -> object: return b"x"
        def broad(x: int | str):
            reveal_type(whole(x))  # type: bytes
    ''')


def test_gradual_overload_ambiguity():
    expression_case('''
        from typing import Any, Literal, overload
        @overload
        def broad(x: int) -> Literal["yes"]: ...
        @overload
        def broad(x: str) -> str: ...
        def broad(x: int | str) -> str: return "yes"
        @overload
        def unrelated(x: int) -> int: ...
        @overload
        def unrelated(x: str) -> bytes: ...
        def unrelated(x: int | str) -> int | bytes: return 1
        def inspect(dynamic: Any, unknown):
            reveal_type(broad(dynamic))  # type: str
            reveal_type(broad(unknown))  # type: str
            reveal_type(unrelated(dynamic))  # type: Unknown
            reveal_type(unrelated(unknown))  # type: Unknown
    ''')


def test_overload_declarations():
    expression_case('''
        from typing import overload
        @overload
        def badarg(x: int) -> int: ...
        @overload
        def badarg(x: str) -> int: ...
        def badarg(x: int) -> int: return x  # error: reportInconsistentOverload
        @overload
        def badresult(x: int) -> str: ...
        @overload
        def badresult(x: str) -> str: ...
        def badresult(x: int | str) -> int: return 1  # error: reportInconsistentOverload
        @overload
        def overlapping(x: bool) -> str: ...  # error: reportOverlappingOverload
        @overload
        def overlapping(x: int) -> int: ...
        def overlapping(x: int) -> int | str: return x
    ''', diagnostic_locations={'reportOverlappingOverload':
                              ('def overlapping(x: bool)', 'def overlapping(x: int) -> int: ...')})
    declarations = 'from typing import overload\n@overload\ndef missing(x: int) -> int: ...\n@overload\ndef missing(x: str) -> str: ...\n'
    for suffix in ('py', 'pyi'):
        with project({'api.' + suffix: declarations, 'main.py': 'from api import missing\na: int = missing(1)\nb: str = missing("s")\n'}) as root:
            report = diagnostic_run(root, {'include': ['api.' + suffix, 'main.py']}, status=1 if suffix == 'py' else 0)
            if suffix == 'py':
                diagnostic_at(report, root, 'api.py', 'reportNoOverloadImplementation')
            else:
                assert not [d for d in report['generalDiagnostics'] if d['severity'] == 'error'], report


def test_generator_channels():
    expression_case('''
        from typing import Generator
        def declared() -> Generator[int, str, bytes]:
            sent = yield 1
            reveal_type(sent)  # type: str
            yield "bad"  # error: reportReturnType
            return "bad"  # error: reportReturnType
        def inferred(n: int, s: str):
            yield n
            return s
        def inspect(n: int, s: str):
            g = declared()
            reveal_type(next(g))  # type: int
            reveal_type(g.send("ready"))  # type: int
            g.send(1)  # error: reportArgumentType
            reveal_type(next(inferred(n, s)))  # type: int
            result = yield from inferred(n, s)
            reveal_type(result)  # type: str
    ''')


def test_async_results_and_generators():
    expression_case('''
        from typing import AsyncGenerator
        async def declared() -> bytes: return b"x"
        async def inferred(n: int): return n
        async def broken() -> int:
            return "bad"  # error: reportReturnType
        async def stream() -> AsyncGenerator[int, str]:
            sent = yield 1
            reveal_type(sent)  # type: str
            yield "bad"  # error: reportReturnType
        async def inferred_stream(n: int): yield n
        async def inspect(n: int):
            reveal_type(await declared())  # type: bytes
            reveal_type(await inferred(n))  # type: int
            reveal_type(await stream().asend("ready"))  # type: int
            await stream().asend(1)  # error: reportArgumentType
            async for item in inferred_stream(n):
                reveal_type(item)  # type: int
            await n  # error: reportGeneralTypeIssues
    ''')


def test_typed_decorators():
    expression_case('''
        from typing import Callable, ParamSpec, TypeVar
        P = ParamSpec("P")
        R = TypeVar("R")
        def replace(fn: Callable[[int], str]) -> bytes: return b"replacement"
        @replace
        def replaced(x: int) -> str: return str(x)
        reveal_type(replaced)  # type: bytes
        replaced(1)  # error: reportCallIssue
        wrong: str = replaced  # error: reportAssignmentType
        def preserve(fn: Callable[P, R]) -> Callable[P, R]: return fn
        @preserve
        def kept(x: int, *, label: str) -> float: return 1.0
        reveal_type(kept(1, label="x"))  # type: float
        kept("bad", label="x")  # error: reportArgumentType
        kept(1)  # error: reportCallIssue
    ''')
