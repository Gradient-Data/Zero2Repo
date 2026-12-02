# feature: F04
from F04_helpers import expression_case


def test_assignments_and_unions():
    expression_case('''
        def check(n: int, s: str, flag: bool):
            good: int = n
            bad: int = s  # error: reportAssignmentType
            choice: int | str = n if flag else s
            reveal_type(choice)  # type: int | str
            rejected: int | str = []  # error: reportAssignmentType
            duplicate: int = n  # error: reportRedeclaration
            duplicate: str = s
            reveal_type(good)  # type: int
    ''', diagnostic_locations={'reportRedeclaration': ('duplicate: int', 'duplicate: str')})


def test_dynamic_unknown_and_concrete():
    expression_case('''
        from typing import Any
        def inspect(dynamic: Any, unknown, concrete: int):
            reveal_type(dynamic)  # type: Any
            reveal_type(unknown)  # type: Unknown
            reveal_type(concrete)  # type: int
            dynamic.nonexistent()[0] + "text"
            unknown.nonexistent()[0]
            concrete.nonexistent()  # error: reportAttributeAccessIssue
            concrete + "text"  # error: reportOperatorIssue
    ''')


def test_legacy_byte_promotion():
    source = '''
        def check(a: bytearray, m: memoryview, b: bytes):
            immutable: bytes = b
            first: bytes = a  # error: reportAssignmentType
            second: bytes = m  # error: reportAssignmentType
            reveal_type(immutable)  # type: bytes
    '''
    expression_case(source)
    expression_case(source.replace('  # error: reportAssignmentType', ''),
                    {'disableBytesTypePromotions': False})


def test_bindings_iteration_and_destructuring():
    expression_case('''
        def check(flag: bool, numbers: list[int], pair: tuple[int, str], n: int, s: str):
            if flag:
                value = n
            else:
                value = s
            reveal_type(value)  # type: int | str
            for number in numbers:
                reveal_type(number)  # type: int
            copied = [number for number in numbers]
            reveal_type(copied)  # type: list[int]
            first, second = pair
            reveal_type(first)  # type: int
            reveal_type(second)  # type: str
            a, b, c = pair  # error: reportAssignmentType
    ''')


def test_empty_branch_joins():
    for empty_first in (True, False):
        a, b = ('[]', '[1]') if empty_first else ('[1]', '[]')
        c, d = ('{}', '{"key": 1}') if empty_first else ('{"key": 1}', '{}')
        expression_case(f'''
            def check(flag: bool):
                if flag:
                    items = {a}
                    mapping = {c}
                else:
                    items = {b}
                    mapping = {d}
                reveal_type(items)  # type: list[int]
                reveal_type(mapping)  # type: dict[str, int]
        ''')


def test_contextual_collections():
    expression_case('''
        from typing import assert_type
        def accept(items: list[float], mapping: dict[str, float], values: set[float]): pass
        items: list[float] = [1, 2]
        mapping: dict[str, float] = {"one": 1}
        values: set[float] = {1, 2}
        reveal_type(items)  # type: list[float]
        reveal_type(mapping)  # type: dict[str, float]
        reveal_type(values)  # type: set[float]
        accept([], {}, set())
        accept([1], {"one": 1}, {2})
        bad: list[int] = ["bad"]  # error: reportAssignmentType
        accept(["bad"], {}, set())  # error: reportArgumentType
        accept([], {1: "bad"}, set())  # error: reportArgumentType
        accept([], {}, {"bad"})  # error: reportArgumentType
    ''')


def test_uncontextualized_collections():
    expression_case('''
        items = [1, 2]
        values = {"red", "blue"}
        mapping = {"one": 1, "two": 2}
        empty_list = []
        empty_set = set()
        empty_dict = {}
        reveal_type(items)  # type: list[int]
        reveal_type(values)  # type: set[str]
        reveal_type(mapping)  # type: dict[str, int]
        reveal_type(empty_list)  # type: list[Unknown]
        reveal_type(empty_set)  # type: set[Unknown]
        reveal_type(empty_dict)  # type: dict[Unknown, Unknown]
    ''')


def test_independent_strict_inference():
    template = '''
        items = [1, "s"]
        values = {1, "s"}
        keys = {1: 1, "s": 2}
        vals = {"a": 1, "b": "s"}
        reveal_type(items)  # type: list[LIST]
        reveal_type(values)  # type: set[SET]
        reveal_type(keys)  # type: dict[DICT, int]
        reveal_type(vals)  # type: dict[str, DICT]
    '''
    # Defaults and each independent control must affect its own collection kind.
    settings_list = [{'typeCheckingMode': m} for m in ('off', 'basic', 'standard', 'strict')]
    settings_list += [{key: True} for key in ('strictListInference', 'strictSetInference', 'strictDictionaryInference')]
    settings_list += [{'typeCheckingMode': 'strict', key: False} for key in
                      ('strictListInference', 'strictSetInference', 'strictDictionaryInference')]
    for settings in settings_list:
        source = template
        for token, key in [('LIST', 'strictListInference'), ('SET', 'strictSetInference'), ('DICT', 'strictDictionaryInference')]:
            enabled = settings.get(key, settings.get('typeCheckingMode') == 'strict')
            source = source.replace(token, 'int | str' if enabled else 'Unknown')
        # Strict unknown diagnostics are orthogonal to the type payload measured here.
        expression_case(source, {**settings, 'reportUnknownVariableType': 'none'})


def test_tuple_literal_retention_and_nesting():
    expression_case('''
        direct = (1, "s", True)
        nested = ((1, "s"),)
        items = [(1, "s")]
        values = {(1, "s")}
        keys = {(1, "s"): 2}
        vals = {"a": (1, "s")}
        reveal_type(direct)  # type: tuple[Literal[1], Literal['s'], Literal[True]]
        reveal_type(nested)  # type: tuple[tuple[int, str]]
        reveal_type(items)  # type: list[tuple[int, str]]
        reveal_type(values)  # type: set[tuple[int, str]]
        reveal_type(keys)  # type: dict[tuple[int, str], int]
        reveal_type(vals)  # type: dict[str, tuple[int, str]]
    ''')


def test_literal_and_builtin_annotations():
    expression_case('''
        from typing import Literal
        selected: Literal["left", "right"] = "left"
        rejected: Literal["left", "right"] = "middle"  # error: reportAssignmentType
        items: list[int | str] = [1, "word"]
        mapping: dict[str, set[int]] = {"key": {1}}
        invalid: dict[str, set[int]] = {"key": {"bad"}}  # error: reportAssignmentType
        def inspect_literal(value: Literal['left', 'right']):
            reveal_type(value)  # type: Literal['left', 'right']
        reveal_type(items)  # type: list[int | str]
        reveal_type(mapping)  # type: dict[str, set[int]]
    ''')


def test_declared_operations_and_optional_values():
    expression_case('''
        from typing import Generator
        class Operations:
            label: str = "label"
            def __getitem__(self, key: int | slice) -> bytes: return b"x"
            def __add__(self, other: int) -> float: return 1.0
            def __lt__(self, other: int) -> bool: return True
            def __iter__(self) -> Generator[str, None, None]: yield "x"
            def __enter__(self) -> bytes: return b"x"
            def __exit__(self, *args: object) -> None: pass
            def __await__(self) -> Generator[None, None, str]:
                yield None
                return "done"
        async def check(value: Operations, optional: Operations | None):
            reveal_type(value.label)  # type: str
            reveal_type(value[0])  # type: bytes
            reveal_type(value[:2])  # type: bytes
            reveal_type(value + 1)  # type: float
            reveal_type(value < 1)  # type: bool
            for item in value:
                reveal_type(item)  # type: str
            with value as entered:
                reveal_type(entered)  # type: bytes
            reveal_type(await value)  # type: str
            value.missing  # error: reportAttributeAccessIssue
            value["bad"]  # error: reportArgumentType
            value + "bad"  # error: reportOperatorIssue|reportArgumentType
            value < "bad"  # error: reportOperatorIssue|reportArgumentType
            optional.label  # error: reportOptionalMemberAccess
            optional[0]  # error: reportOptionalSubscript
            optional + 1  # error: reportOptionalOperand
            optional < 1  # error: reportOptionalOperand
            for element in optional: pass  # error: reportOptionalIterable
            with optional: pass  # error: reportOptionalContextManager
            await optional  # error: reportGeneralTypeIssues
            if optional is not None:
                reveal_type(optional[0])  # type: bytes
                reveal_type(await optional)  # type: str
        async def absent(value: int):
            value[0]  # error: reportIndexIssue
            for item in value: pass  # error: reportGeneralTypeIssues
            with value: pass  # error: reportGeneralTypeIssues
            await value  # error: reportGeneralTypeIssues
    ''')


def test_aliases_and_forward_annotations():
    expression_case('''
        from __future__ import annotations
        from typing import TypeAlias, assert_type
        Plain = list[int]
        Explicit: TypeAlias = dict[str, int]
        Recursive: TypeAlias = int | list["Recursive"]
        type Modern = tuple[int, str]
        plain: Plain = [1]
        explicit: Explicit = {"x": 2}
        recursive: Recursive = [1, [2, [3]]]
        modern: Modern = (1, "s")
        assert_type(plain, list[int])
        assert_type(explicit, dict[str, int])
        def inspect_modern(value: Modern):
            assert_type(value, tuple[int, str])
        bad_plain: Plain = ["s"]  # error: reportAssignmentType
        bad_explicit: Explicit = {"x": "s"}  # error: reportAssignmentType
        bad_recursive: Recursive = [1, ["s"]]  # error: reportAssignmentType
        bad_modern: Modern = ("s", 1)  # error: reportAssignmentType
        def later(value: Later, quoted: "Later"):
            reveal_type(value)  # type: Later
            reveal_type(quoted)  # type: Later
        class Later: pass
        def unresolved(value: Missing): pass  # error: reportUndefinedVariable
        invalid: 1 + 2  # error: reportInvalidTypeForm
    ''')


def test_source_revelation_and_assertions():
    expression_case('''
        from typing import assert_type, reveal_type
        def check(items: list[int], text: str):
            reveal_type(items[0])  # type: int
            reveal_type(text.upper())  # type: str
            assert_type(items[0], int)
            assert_type(text.upper(), str)
            assert_type(items[0], str)  # error: reportAssertTypeFailure
            assert_type(text.upper(), int)  # error: reportAssertTypeFailure
    ''')


def test_literal_string_origins():
    expression_case('''
        from typing import LiteralString
        def sink(query: LiteralString): pass
        def check(runtime: str, literal: LiteralString):
            sink("select " + "constant")
            sink(literal + " suffix")
            sink(runtime)  # error: reportArgumentType
            sink("prefix " + runtime)  # error: reportArgumentType
            reveal_type(literal + " suffix")  # type: LiteralString
            reveal_type("prefix " + runtime)  # type: str
    ''')


def test_represented_type_forms():
    expression_case('''
        from typing import Any
        from typing_extensions import TypeForm
        integer: TypeForm[int] = int
        union: TypeForm[int | str] = int | str
        collection: TypeForm[list[int]] = list[int]
        bad: TypeForm[int] = str  # error: reportAssignmentType
        bad_value: TypeForm[int] = 42  # error: reportAssignmentType
        bad_collection: TypeForm[list[int]] = list[str]  # error: reportAssignmentType
        def inspect(integer: TypeForm[int], union: TypeForm[int | str], collection: TypeForm[list[int]]):
            reveal_type(integer)  # type: TypeForm[int]
            reveal_type(union)  # type: TypeForm[int | str]
            reveal_type(collection)  # type: TypeForm[list[int]]
    ''')
