# feature: F09
"""Structural and declarative typing through the CLI's located JSON results."""
from F04_helpers import expression_case


def test_structural_protocol_members():
    expression_case('''
        from typing import Protocol
        class Named(Protocol):
            name: str
        class Node[T](Named, Protocol):
            def read(self) -> T: ...
            def next(self) -> "Node[T]": ...
        class Good:
            name: str = "node"
            def read(self) -> int: return 1
            def next(self) -> "Good": return self
        class Missing:
            def read(self) -> int: return 1
            def next(self) -> "Missing": return self
        class Wrong(Good):
            name: int = 1  # error: reportIncompatibleVariableOverride
        class BadCall:
            name: str = "node"
            def read(self, required: int) -> int: return required
            def next(self) -> Good: return Good()
        class BadRecursive:
            name: str = "node"
            def read(self) -> int: return 1
            def next(self) -> int: return 1
        def inspect(node: Node[int]):
            reveal_type(node.name)  # type: str
            reveal_type(node.read())  # type: int
            reveal_type(node.next())  # type: Node[int]
        inspect(Good())
        inspect(Missing())  # error: reportArgumentType
        inspect(Wrong())  # error: reportArgumentType
        inspect(BadCall())  # error: reportArgumentType
        inspect(BadRecursive())  # error: reportArgumentType
        other: Node[str] = Good()  # error: reportAssignmentType
    ''')


def test_callback_capabilities():
    expression_case('''
        from typing import Protocol, overload
        class Callback(Protocol):
            def __call__(self, value: int, *, label: str = "") -> str: ...
        class NamedCallable(Protocol):
            __name__: str
        class Tagged(Protocol):
            tag: str
        class Collection(Protocol):
            def __len__(self) -> int: ...
            def __getitem__(self, index: int) -> str: ...
        def plain(value: int, *, label: str = "") -> str: return label
        def wrong(value: str) -> str: return value
        @overload
        def multi(value: int, *, label: str = "") -> str: ...
        @overload
        def multi(value: str, *, label: str = "") -> int: ...
        def multi(value: int | str, *, label: str = "") -> str | int: return label
        class Owner:
            def method(self, value: int, *, label: str = "") -> str: return label
        def use(cb: Callback):
            reveal_type(cb(1, label="x"))  # type: str
        use(plain)
        use(multi)
        use(Owner().method)
        use(wrong)  # error: reportArgumentType
        def named(value: NamedCallable):
            reveal_type(value.__name__)  # type: str
        named(plain)
        named(multi)
        def tagged(value: Tagged): pass
        def collection(value: Collection): pass
        tagged(plain)  # error: reportArgumentType
        tagged(multi)  # error: reportArgumentType
        tagged(Owner().method)  # error: reportArgumentType
        collection(plain)  # error: reportArgumentType
        collection(multi)  # error: reportArgumentType
        collection(Owner().method)  # error: reportArgumentType
        class Actual:
            tag: str = "ok"
            def __len__(self) -> int: return 1
            def __getitem__(self, index: int) -> str: return "ok"
        tagged(Actual())
        collection(Actual())
    ''')


def test_typed_dictionary_keys_and_presence():
    expression_case('''
        from typing import TypedDict, Required, NotRequired
        class Record(TypedDict, total=False):
            name: Required[str]
            count: NotRequired[int]
        good: Record = {"name": "a", "count": 2}
        minimal: Record = {"name": "a"}
        missing: Record = {}  # error: reportAssignmentType
        wrong: Record = {"name": 3}  # error: reportAssignmentType
        extra: Record = {"name": "a", "other": 2}  # error: reportAssignmentType
        def inspect(record: Record):
            reveal_type(record["name"])  # type: str
            record["name"] = "b"
            record["name"] = 3  # error: reportGeneralTypeIssues|reportArgumentType|reportAssignmentType|reportIndexIssue
            record["other"] = 2  # error: reportGeneralTypeIssues|reportIndexIssue
            record["count"]  # error: reportTypedDictNotRequiredAccess
            if "count" in record:
                reveal_type(record["count"])  # type: int
            record["count"] = 3
            del record["count"]
            del record["name"]  # error: reportGeneralTypeIssues|reportIndexIssue
            record["absent"]  # error: reportGeneralTypeIssues|reportIndexIssue
    ''')


def test_readonly_and_extra_dictionary_items():
    expression_case('''
        from typing_extensions import TypedDict, ReadOnly, NotRequired
        class View(TypedDict):
            value: ReadOnly[int]
            optional: NotRequired[ReadOnly[int]]
        class Mutable(TypedDict):
            value: int
            optional: NotRequired[int]
        class Extras(TypedDict, extra_items=int):
            name: str
        class Closed(TypedDict, closed=True):
            name: str
        def view(item: View):
            reveal_type(item["value"])  # type: int
            item["value"] = 1  # error: reportGeneralTypeIssues|reportIndexIssue|reportArgumentType|reportAssignmentType
            del item["value"]  # error: reportGeneralTypeIssues|reportIndexIssue
            item["optional"]
            if "optional" in item:
                reveal_type(item["optional"])  # type: int
            del item["optional"]  # error: reportGeneralTypeIssues|reportIndexIssue
        def compatible(item: Mutable, frozen: View):
            view(item)
            del item["optional"]
            bad: Mutable = frozen  # error: reportAssignmentType
        extras: Extras = {"name": "a", "one": 1, "two": 2}
        bad_extra: Extras = {"name": "a", "one": "x"}  # error: reportAssignmentType
        closed: Closed = {"name": "a"}
        bad_closed: Closed = {"name": "a", "one": 1}  # error: reportAssignmentType
        def edit(item: Extras):
            if "other" in item:
                reveal_type(item["other"])  # type: int
            item["other"] = 4
            item["other"] = "x"  # error: reportGeneralTypeIssues|reportArgumentType|reportAssignmentType|reportIndexIssue
            del item["other"]
    ''', {'reportTypedDictNotRequiredAccess': 'none'})


def test_keyword_dictionary_unpacking():
    expression_case('''
        from typing import TypedDict, NotRequired, Unpack
        class Options(TypedDict):
            path: str
            retries: NotRequired[int]
        def load(**kwargs: Unpack[Options]) -> bytes: return b"data"
        reveal_type(load(path="a"))  # type: bytes
        reveal_type(load(path="a", retries=2))  # type: bytes
        load()  # error: reportCallIssue
        load(path=3)  # error: reportArgumentType
        load(path="a", retries="two")  # error: reportArgumentType
        load(path="a", unknown=True)  # error: reportCallIssue
        def forward(options: Options):
            reveal_type(load(**options))  # type: bytes
    ''')


def test_dataclass_fields_and_constructors():
    expression_case('''
        from dataclasses import dataclass, field
        @dataclass
        class Base:
            key: str
        @dataclass
        class Row(Base):
            size: int = 2
            cache: list[int] = field(default_factory=list, init=False)
            label: str = field(default="x", kw_only=True)
        row = Row("a", 3, label="b")
        Row("a")
        reveal_type(row.key)  # type: str
        reveal_type(row.size)  # type: int
        reveal_type(row.cache)  # type: list[int]
        Row()  # error: reportCallIssue
        Row(3)  # error: reportArgumentType
        Row("a", "bad")  # error: reportArgumentType
        Row("a", cache=[])  # error: reportCallIssue
        Row("a", 2, "b")  # error: reportCallIssue
        @dataclass
        class BadOrder:
            first: int = 1
            second: str  # error: reportGeneralTypeIssues
        @dataclass(frozen=True)
        class Frozen:
            value: int
        frozen = Frozen(1)
        reveal_type(frozen.value)  # type: int
        frozen.value = 2  # error: reportAttributeAccessIssue
        row.size = 4
        row.size = "bad"  # error: reportAttributeAccessIssue
    ''')


def test_declared_dataclass_transform():
    expression_case('''
        from typing import dataclass_transform
        @dataclass_transform(kw_only_default=True, frozen_default=True)
        def model[T](cls: type[T]) -> type[T]: return cls
        @model
        class Base:
            key: str
        @model
        class Model(Base):
            count: int = 1
        obj = Model(key="a")
        Model(key="b", count=3)
        reveal_type(obj.key)  # type: str
        reveal_type(obj.count)  # type: int
        Model()  # error: reportCallIssue
        Model("a")  # error: reportCallIssue
        Model(key=3)  # error: reportArgumentType
        Model(key="a", count="bad")  # error: reportArgumentType
        obj.count = 2  # error: reportAttributeAccessIssue
    ''')


def test_named_tuple_fields_defaults_and_immutability():
    expression_case('''
        from typing import NamedTuple
        class Entry(NamedTuple):
            title: str
            amount: int = 3
        entry = Entry("a")
        Entry("b", 4)
        Entry(title="c", amount=5)
        reveal_type(entry.title)  # type: str
        reveal_type(entry.amount)  # type: int
        reveal_type(entry[0])  # type: str
        reveal_type(entry[1])  # type: int
        reveal_type(entry[-1])  # type: int
        Entry()  # error: reportCallIssue
        Entry(3)  # error: reportArgumentType
        Entry("a", "b")  # error: reportArgumentType
        Entry("a", 1, 2)  # error: reportCallIssue
        entry.title = "b"  # error: reportAttributeAccessIssue
        entry[0] = "b"  # error: reportIndexIssue
    ''')


def test_enum_members_and_branch_identity():
    expression_case('''
        from enum import Enum
        from typing import Literal
        class Signal(Enum):
            READY = 1
            BUSY = 2
        reveal_type(Signal.READY)  # type: Literal[Signal.READY]
        reveal_type(Signal.BUSY)  # type: Literal[Signal.BUSY]
        def inspect(signal: Signal):
            if signal is Signal.READY:
                reveal_type(signal)  # type: Literal[Signal.READY]
            else:
                reveal_type(signal)  # type: Literal[Signal.BUSY]
        def accept(signal: Signal): pass
        accept(Signal.READY)
        accept(1)  # error: reportArgumentType
        number: int = Signal.READY  # error: reportAssignmentType
        ready: Literal[Signal.READY] = Signal.BUSY  # error: reportAssignmentType
    ''')


def test_annotated_nominal_and_deprecated_types():
    expression_case('''
        from typing import Annotated, NewType
        from typing_extensions import deprecated
        Identity = NewType("Identity", int)
        def annotated(value: Annotated[int, "metadata"]):
            reveal_type(value)  # type: int
            base: int = value
            text: str = value  # error: reportAssignmentType
        annotated(2)
        annotated("bad")  # error: reportArgumentType
        def nominal(value: Identity):
            reveal_type(value)  # type: Identity
            base: int = value
        nominal(Identity(2))
        nominal(2)  # error: reportArgumentType
        alias: Identity = 2  # error: reportAssignmentType
        @deprecated("use replacement")
        def old() -> str: return "old"
        def current() -> int: return 1
        old()  # error: reportDeprecated
        reveal_type(current())  # type: int
    ''', {'reportDeprecated': 'error'})
