# feature: F07
"""Generic relationships observed through the public CLI JSON interface."""
from F04_helpers import expression_case
from F07_helpers import gradual_omission_case


def test_specialization_and_context():
    expression_case('''
        from typing import Generic, TypeVar, TypeAlias
        T = TypeVar("T")
        class Box(Generic[T]):
            def __init__(self, value: T): self.value = value
            def get(self) -> T: return self.value
        def identity(value: T) -> T: return value
        def empty() -> list[T]: return []
        Pair: TypeAlias = tuple[T, list[T]]
        type ModernPair[U] = tuple[U, list[U]]
        class ModernBox[U]:
            def __init__(self, value: U): self.value = value
        def modern_identity[U](value: U) -> U: return value
        def inspect(n: int, s: str, pair: Pair[int], modern: ModernPair[str]):
            explicit = Box[str](s)
            inferred = Box(n)
            reveal_type(explicit.value)  # type: str
            reveal_type(inferred.get())  # type: int
            reveal_type(identity(n))  # type: int
            reveal_type(identity(s))  # type: str
            reveal_type(pair[0])  # type: int
            reveal_type(pair[1])  # type: list[int]
            reveal_type(modern[0])  # type: str
            reveal_type(modern[1])  # type: list[str]
            reveal_type(ModernBox[bytes](b"x").value)  # type: bytes
            reveal_type(modern_identity(s))  # type: str
            contextual: list[bytes] = empty()
            reveal_type(contextual)  # type: list[bytes]
            expected: Box[object] = Box(s)
            reveal_type(expected.value)  # type: object
            wrong: bytes = inferred.get()  # error: reportAssignmentType
            Box[int](s)  # error: reportArgumentType
            wrong_pair: Pair[str] = pair  # error: reportAssignmentType
    ''')


def test_variance_counts_bounds_and_constraints():
    expression_case('''
        from typing import Generic, TypeVar
        class Animal: pass
        class Dog(Animal): pass
        Co = TypeVar("Co", covariant=True)
        Contra = TypeVar("Contra", contravariant=True)
        Inv = TypeVar("Inv")
        B = TypeVar("B", bound=Animal)
        C = TypeVar("C", str, bytes)
        class Producer(Generic[Co]): pass
        class Consumer(Generic[Contra]): pass
        class Cell(Generic[Inv]): pass
        class Bounded(Generic[B]): pass
        class Constrained(Generic[C]): pass
        class ModernProducer[T]:
            def get(self) -> T: raise RuntimeError()
        class ModernConsumer[T]:
            def put(self, value: T) -> None: pass
        class ModernCell[T]:
            def __init__(self, value: T): self.value = value
        def inspect(p: Producer[Dog], c: Consumer[Animal], cell: Cell[Dog],
                    mp: ModernProducer[Dog], mc: ModernConsumer[Animal], mi: ModernCell[Dog]):
            wide: Producer[Animal] = p
            narrow: Consumer[Dog] = c
            reveal_type(p)  # type: Producer[Dog]
            reveal_type(mp.get())  # type: Dog
            modern_wide: ModernProducer[Animal] = mp
            modern_narrow: ModernConsumer[Dog] = mc
            wrong_cell: Cell[Animal] = cell  # error: reportAssignmentType
            wrong_modern: ModernCell[Animal] = mi  # error: reportAssignmentType
        def reverse(p: Producer[Animal], c: Consumer[Dog], mp: ModernProducer[Animal], mc: ModernConsumer[Dog]):
            bad_p: Producer[Dog] = p  # error: reportAssignmentType
            bad_c: Consumer[Animal] = c  # error: reportAssignmentType
            bad_mp: ModernProducer[Dog] = mp  # error: reportAssignmentType
            bad_mc: ModernConsumer[Animal] = mc  # error: reportAssignmentType
        valid_bound: Bounded[Dog] = Bounded()
        valid_constraint: Constrained[str] = Constrained()
        invalid_bound: Bounded[int]  # error: reportInvalidTypeArguments
        invalid_constraint: Constrained[int]  # error: reportInvalidTypeArguments
        too_many: Cell[int, str]  # error: reportInvalidTypeArguments
        class ModernBound[T: Animal]: pass
        class ModernConstraint[T: (str, bytes)]: pass
        good_modern_bound: ModernBound[Dog] = ModernBound()
        good_modern_constraint: ModernConstraint[bytes] = ModernConstraint()
        bad_modern_bound: ModernBound[str]  # error: reportInvalidTypeArguments
        bad_modern_constraint: ModernConstraint[float]  # error: reportInvalidTypeArguments
        too_many_modern: ModernBound[Dog, Animal]  # error: reportInvalidTypeArguments
    ''')


def test_constrained_calls_and_correlated_results():
    expression_case('''
        from typing import TypeVar
        C = TypeVar("C", str, bytes)
        def combine(left: C, right: C) -> C: return left + right
        def preserve(value: C) -> C:
            return value
        def broken(value: C) -> C:
            return "unrelated"  # error: reportReturnType
        class Text(str): pass
        def inspect(s: str, b: bytes, sub: Text):
            reveal_type(combine(s, s))  # type: str
            reveal_type(combine(b, b))  # type: bytes
            reveal_type(combine(sub, s))  # type: str
            reveal_type(preserve(b))  # type: bytes
            combine(s, b)  # error: reportArgumentType
            combine(b, s)  # error: reportArgumentType
            wrong: str = preserve(b)  # error: reportAssignmentType|reportArgumentType
        def modern[C: (str, bytes)](left: C, right: C) -> C: return left + right
        reveal_type(modern(b"x", b"y"))  # type: bytes
        modern("x", b"y")  # error: reportArgumentType
    ''')


def test_paramspec_and_concatenate():
    expression_case('''
        from typing import Callable, Concatenate, ParamSpec, TypeVar
        P = ParamSpec("P")
        R = TypeVar("R")
        def preserve(fn: Callable[P, R]) -> Callable[P, R]: return fn
        def bind(fn: Callable[Concatenate[int, P], R]) -> Callable[P, R]:
            def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
                return fn(7, *args, **kwargs)
            return wrapped
        @preserve
        def original(count: int, /, text: str, *, enabled: bool) -> bytes: return b"x"
        @bind
        def stripped(context: int, label: str, *, limit: float = 1.0) -> str: return label
        reveal_type(original(1, "s", enabled=True))  # type: bytes
        reveal_type(stripped("s"))  # type: str
        reveal_type(stripped(label="s", limit=2.0))  # type: str
        original("bad", "s", enabled=True)  # error: reportArgumentType
        original(1, "s")  # error: reportCallIssue
        original(count=1, text="s", enabled=True)  # error: reportCallIssue
        original(1, "s", enabled=True, extra=1)  # error: reportCallIssue
        stripped(1)  # error: reportArgumentType
        stripped("s", limit="bad")  # error: reportArgumentType
        stripped(1, "s")  # error: reportCallIssue
        wrong: int = original(1, "s", enabled=True)  # error: reportAssignmentType
        def incompatible(context: str, label: str) -> str: return label
        bind(incompatible)  # error: reportArgumentType
    ''')


def test_ordered_variadic_packs():
    expression_case('''
        from typing import Generic, TypeVarTuple, Unpack
        Ts = TypeVarTuple("Ts")
        def preserve(value: tuple[Unpack[Ts]]) -> tuple[Unpack[Ts]]: return value
        class Pack(Generic[Unpack[Ts]]):
            def __init__(self, values: tuple[Unpack[Ts]]): self.values = values
        def modern[*Us](value: tuple[*Us]) -> tuple[*Us]: return value
        def inspect(pair: tuple[int, str], reverse: tuple[str, int], triple: tuple[int, str, bytes], empty: tuple[()]):
            reveal_type(preserve(pair))  # type: tuple[int, str]
            reveal_type(preserve(reverse))  # type: tuple[str, int]
            reveal_type(preserve(empty))  # type: tuple[()]
            reveal_type(modern(triple))  # type: tuple[int, str, bytes]
            packed = Pack(pair)
            reveal_type(packed)  # type: Pack[int, str]
            reveal_type(packed.values)  # type: tuple[int, str]
            explicit = Pack[int, str](pair)
            reveal_type(explicit.values)  # type: tuple[int, str]
            wrong_order: tuple[str, int] = preserve(pair)  # error: reportAssignmentType
            wrong_length: tuple[int, str, bytes] = preserve(pair)  # error: reportAssignmentType
            Pack[int, str](reverse)  # error: reportArgumentType
            Pack[int, str](triple)  # error: reportArgumentType
    ''')


def test_defaults_and_gradual_omission():
    expression_case('''
        from typing import Generic
        from typing_extensions import TypeVar
        T = TypeVar("T", default=str)
        U = TypeVar("U", default=list[T])
        class Defaults(Generic[T, U]):
            first: T
            second: U
        class Modern[T = bytes, U = list[T]]:
            first: T
            second: U
        def inspect(plain: Defaults, partial: Defaults[int], full: Defaults[int, bytes],
                    modern: Modern, specialized: Modern[str]):
            reveal_type(plain.first)  # type: str
            reveal_type(plain.second)  # type: list[str]
            reveal_type(partial.first)  # type: int
            reveal_type(partial.second)  # type: list[int]
            reveal_type(full.second)  # type: bytes
            reveal_type(modern.first)  # type: bytes
            reveal_type(modern.second)  # type: list[bytes]
            reveal_type(specialized.second)  # type: list[str]
            wrong: bytes = partial.second  # error: reportAssignmentType
        class BadOrder[T = int, U]: pass  # error: reportGeneralTypeIssues|reportInvalidTypeArguments|syntax
        class BadBound[T: int = str]: pass  # error: reportGeneralTypeIssues|reportInvalidTypeArguments
        class BadConstraint[T: (str, bytes) = int]: pass  # error: reportGeneralTypeIssues|reportInvalidTypeArguments
        InvalidBound = TypeVar("InvalidBound", bound=int, default=str)  # error: reportGeneralTypeIssues|reportInvalidTypeArguments
        InvalidConstraint = TypeVar("InvalidConstraint", str, bytes, default=int)  # error: reportGeneralTypeIssues|reportInvalidTypeArguments
    ''')
    gradual_omission_case()


def test_generic_inheritance_substitutions():
    expression_case('''
        from typing import Generic, TypeVar
        T = TypeVar("T")
        U = TypeVar("U")
        class Base(Generic[T]):
            def __init__(self, value: T): self.value = value
            def get(self) -> T: return self.value
            def put(self, value: T) -> None: self.value = value
        class Middle(Base[list[U]], Generic[U]): pass
        class Concrete(Middle[str]): pass
        class Modern[T](Base[tuple[T, bytes]]): pass
        def inspect(child: Concrete, numbers: Middle[int], modern: Modern[str]):
            reveal_type(child.value)  # type: list[str]
            reveal_type(child.get())  # type: list[str]
            reveal_type(numbers.get())  # type: list[int]
            reveal_type(modern.get())  # type: tuple[str, bytes]
            child.put(["s"])
            numbers.put([1])
            modern.put(("s", b"x"))
            child.put([1])  # error: reportArgumentType
            numbers.put(["s"])  # error: reportArgumentType
            modern.put((b"x", "s"))  # error: reportArgumentType
            wrong: list[int] = child.get()  # error: reportAssignmentType
            base: Base[list[str]] = child
            incompatible: Base[list[int]] = child  # error: reportAssignmentType
        reveal_type(Concrete(["s"]).get())  # type: list[str]
        Concrete([1])  # error: reportArgumentType
    ''')
