# feature: F06
"""Object contracts observed through CLI JSON diagnostics and type revelations."""
from F04_helpers import expression_case


def test_construction_inheritance_and_binding():
    expression_case('''
        class Parent:
            label: str
            def __init__(self, label: str): self.label = label
            def instance(self, value: int) -> bytes: return b"ok"
            @classmethod
            def class_method(cls, value: str) -> float: return 1.0
            @staticmethod
            def static_method(value: bytes) -> int: return len(value)
        class Child(Parent): pass
        child = Child("ready")
        reveal_type(child)  # type: Child
        reveal_type(child.label)  # type: str
        reveal_type(child.instance(1))  # type: bytes
        reveal_type(Child.instance(child, 1))  # type: bytes
        reveal_type(child.class_method("s"))  # type: float
        reveal_type(Child.class_method("s"))  # type: float
        reveal_type(child.static_method(b"s"))  # type: int
        reveal_type(Child.static_method(b"s"))  # type: int
        Child(1)  # error: reportArgumentType
        Child()  # error: reportCallIssue
        child.instance("s")  # error: reportArgumentType
        Child.instance(1)  # error: reportCallIssue
        child.class_method(1)  # error: reportArgumentType
        Child.class_method(child, "s")  # error: reportCallIssue
        child.static_method(child, b"s")  # error: reportCallIssue
        Child.static_method("s")  # error: reportArgumentType
        class Allocated:
            def __new__(cls, size: int) -> "Allocated": return super().__new__(cls)
        reveal_type(Allocated(2))  # type: Allocated
        Allocated("s")  # error: reportArgumentType
    ''')


def test_properties_and_descriptors():
    expression_case('''
        from typing import overload
        class Descriptor:
            @overload
            def __get__(self, obj: None, owner: type[object]) -> bytes: ...
            @overload
            def __get__(self, obj: "Record", owner: type[object]) -> int: ...
            def __get__(self, obj: object | None, owner: type[object]) -> bytes | int: return 1
            def __set__(self, obj: object, value: str) -> None: pass
        class Record:
            item = Descriptor()
            @property
            def text(self) -> str: return "text"
            @text.setter
            def text(self, value: str | int) -> None: pass
            @property
            def locked(self) -> bytes: return b"locked"
        def inspect(record: Record):
            reveal_type(record.text)  # type: str
            record.text = "s"
            record.text = 3
            record.text = b"bad"  # error: reportAttributeAccessIssue
            reveal_type(record.locked)  # type: bytes
            record.locked = b"bad"  # error: reportAttributeAccessIssue
            record.missing  # error: reportAttributeAccessIssue
            reveal_type(record.item)  # type: int
            reveal_type(Record.item)  # type: bytes
            record.item = "accepted"
            record.item = 3  # error: reportAttributeAccessIssue|reportArgumentType
    ''')


def test_variable_categories():
    expression_case('''
        from typing import ClassVar
        class State:
            shared: ClassVar[int] = 1
            regular: str = "base"
            def __init__(self): self.instance: bytes = b"value"
        def inspect(state: State, n: int, s: str, b: bytes):
            reveal_type(State.shared)  # type: int
            reveal_type(state.shared)  # type: int
            State.shared = n
            state.shared = n  # error: reportAttributeAccessIssue
            State.shared = s  # error: reportAttributeAccessIssue
            reveal_type(State.regular)  # type: str
            reveal_type(state.regular)  # type: str
            state.regular = s
            State.regular = s
            state.regular = b  # error: reportAttributeAccessIssue
            reveal_type(state.instance)  # type: bytes
            state.instance = b
            State.instance  # error: reportAttributeAccessIssue
            state.instance = s  # error: reportAttributeAccessIssue
    ''')


def test_method_and_mutable_variable_overrides():
    expression_case('''
        class Base:
            value: int = 1
            def method(self, x: int, *, label: str = "x") -> object: return x
            def result(self) -> str: return "s"
        class Good(Base):
            value: int = 2
            def method(self, x: object, *, label: str = "x") -> str: return str(x)
        class Narrow(Base):
            def method(self, x: bool, *, label: str = "x") -> str: return "s"  # error: reportIncompatibleMethodOverride
        class MissingKeyword(Base):
            def method(self, x: int) -> str: return "s"  # error: reportIncompatibleMethodOverride
        class RequiredDefault(Base):
            def method(self, x: int, *, label: str) -> str: return "s"  # error: reportIncompatibleMethodOverride
        class WrongResult(Base):
            def result(self) -> bytes: return b"s"  # error: reportIncompatibleMethodOverride
        class NarrowMutable(Base):
            value: bool = True  # error: reportIncompatibleVariableOverride
        def inspect(good: Good):
            reveal_type(good.result)  # type: () -> str
            reveal_type(good.method(1))  # type: str
            reveal_type(good.method("wide", label="ok"))  # type: str
            reveal_type(good.value)  # type: int
    ''', {'reportIncompatibleMethodOverride': 'error', 'reportIncompatibleVariableOverride': 'error'})


def test_multiple_inheritance_precedence():
    expression_case('''
        class Root:
            def pick(self) -> object: return object()
        class Left(Root):
            def pick(self) -> str: return "left"
        class Right(Root):
            def pick(self) -> bytes: return b"right"
        class LR(Left, Right): pass
        class RL(Right, Left): pass
        class Unchanged(Root): pass
        class Diamond(Unchanged, Right): pass
        def inspect(lr: LR, rl: RL, diamond: Diamond):
            reveal_type(lr.pick())  # type: str
            reveal_type(rl.pick())  # type: bytes
            reveal_type(diamond.pick())  # type: bytes
            text: str = lr.pick()
            data: bytes = rl.pick()
            wrong_text: str = rl.pick()  # error: reportAssignmentType
            wrong_data: bytes = lr.pick()  # error: reportAssignmentType
    ''', {'reportIncompatibleMethodOverride': 'none'})


def test_abstract_and_protocol_instantiation():
    expression_case('''
        from abc import ABC, abstractmethod
        from typing import Protocol
        class Abstract(ABC):
            @abstractmethod
            def run(self) -> str: ...
            @property
            @abstractmethod
            def size(self) -> int: ...
        class Partial(Abstract):
            def run(self) -> str: return "done"
        class Concrete(Partial):
            @property
            def size(self) -> int: return 2
        class Interface(Protocol):
            def run(self) -> str: ...
        class Implementation(Interface):
            def run(self) -> str: return "done"
        Abstract()  # error: reportAbstractUsage
        Partial()  # error: reportAbstractUsage
        Interface()  # error: reportAbstractUsage
        reveal_type(Concrete())  # type: Concrete
        reveal_type(Concrete().run())  # type: str
        reveal_type(Concrete().size)  # type: int
        reveal_type(Implementation())  # type: Implementation
        reveal_type(Implementation().run())  # type: str
    ''')


def test_final_and_explicit_override():
    expression_case('''
        from typing import Final, final
        from typing_extensions import override
        @final
        class Sealed: pass
        reveal_type(Sealed())  # type: Sealed
        class IllegalChild(Sealed): pass  # error: reportGeneralTypeIssues
        class Base:
            @final
            def fixed(self) -> int: return 1
            def replaceable(self) -> str: return "s"
        class Good(Base):
            @override
            def replaceable(self) -> str: return "good"
        class Bad(Base):
            def fixed(self) -> int: return 2  # error: reportIncompatibleMethodOverride
            @override
            def absent(self) -> str: return "bad"  # error: reportGeneralTypeIssues
        token: Final[int] = 1
        token = 2  # error: reportGeneralTypeIssues|reportAssignmentType
        class Holder:
            def __init__(self): self.key: Final[str] = "key"
        holder = Holder()
        holder.key = "other"  # error: reportAttributeAccessIssue|reportGeneralTypeIssues
        reveal_type(Good().replaceable())  # type: str
        reveal_type(Good().fixed())  # type: int
    ''')


def test_self_and_implicit_receivers():
    expression_case('''
        from typing import Self
        class Base:
            def fluent(self: Self) -> Self: return self
            def implicit(self): return self
            @classmethod
            def explicit_make(cls) -> Self: return cls()
            @classmethod
            def implicit_make(cls): return cls()
            def receiver(self):
                reveal_type(self.fluent())  # type: Self@Base
            @classmethod
            def class_receiver(cls):
                reveal_type(cls.explicit_make())  # type: Self@Base
        class Child(Base):
            def only_child(self) -> bytes: return b"child"
        def inspect(base: Base, child: Child):
            reveal_type(base.fluent())  # type: Base
            reveal_type(child.fluent())  # type: Child
            reveal_type(child.implicit())  # type: Child
            reveal_type(Child.explicit_make())  # type: Child
            reveal_type(Child.implicit_make())  # type: Child
            reveal_type(child.fluent().only_child())  # type: bytes
            accepted: Child = child.fluent()
            rejected: Child = base.fluent()  # error: reportAssignmentType
    ''')


def test_inherited_parameter_annotations():
    expression_case('''
        from typing import overload
        class Base:
            def inherited(self, value: int | str = 1) -> object: return value
            def renamed(self, value: str) -> object: return value
            def count(self, value: str) -> object: return value
            @overload
            def overloaded(self, value: str) -> str: ...
            @overload
            def overloaded(self, value: int) -> int: ...
            def overloaded(self, value: int | str) -> int | str: return value
        class Child(Base):
            def inherited(self, value=1):
                reveal_type(value)  # type: int | str
                return str(value)
            def renamed(self, other=b"default"):
                reveal_type(other)  # type: bytes
                return other
            def count(self, value=b"default", extra=1):
                reveal_type(value)  # type: bytes
                return value
            def overloaded(self, value=1.0):
                reveal_type(value)  # type: float
                return value
        def inspect(child: Child):
            reveal_type(child.inherited())  # type: str
            reveal_type(child.inherited("s"))  # type: str
            child.inherited(b"bad")  # error: reportArgumentType
            reveal_type(child.renamed())  # type: bytes
            reveal_type(child.count())  # type: bytes
            reveal_type(child.overloaded())  # type: float
    ''', {'reportIncompatibleMethodOverride': 'none'})
