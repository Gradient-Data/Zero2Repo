# feature: F08
"""Acceptance of bounded local ambiguous overload results."""
from F08_helpers import retained_case, LIST_PRODUCER, METHOD_PRODUCER


def test_direct_named_alternatives():
    retained_case(LIST_PRODUCER + '''
def inspect(value: list[Any]):
    result = select(value)
    reveal_type(result)  # type: OverloadResult[list[int], list[str]]

class Token(Generic[T]): pass
@overload
def nominal(value: Token[bytes]) -> Token[bytes]: ...
@overload
def nominal(value: Token[float]) -> Token[float]: ...
def nominal(value: Any) -> Any: return value
def inspect_nominal(value: Token[Any]):
    result = nominal(value)
    reveal_type(result)  # type: OverloadResult[Token[bytes], Token[float]]
''')


def test_aliases_and_independent_assignments():
    retained_case(LIST_PRODUCER + '''
def inspect(value: list[Any]):
    result = select(value)
    alias = result
    second = alias
    integers: list[int] = second
    strings: list[str] = second
    invalid: list[bytes] = second  # error: reportAssignmentType
    reveal_type(alias)  # type: OverloadResult[list[int], list[str]]
    reveal_type(second)  # type: OverloadResult[list[int], list[str]]
''')


def test_member_results_and_missing_members():
    retained_case(LIST_PRODUCER + '''
def inspect(value: list[Any]):
    result = select(value)
    result.append(7)
    result.append("text")
    result.append(b"bad")  # error: reportArgumentType
    result.absent_member()  # error: reportAttributeAccessIssue
    reveal_type(result)  # type: OverloadResult[list[int], list[str]]

def projections(value: list[Any]):
    result = select(value)
    number: int = result.pop()
    text: str = result.pop()
    invalid: bytes = result.pop()  # error: reportAssignmentType
    reveal_type(number)  # type: int
    reveal_type(text)  # type: str
''')


def test_member_call_requires_one_complete_witness():
    retained_case(LIST_PRODUCER + '''
def inspect(value: list[Any]):
    result = select(value)
    result.extend([1, 2])
    result.extend(["a", "b"])
    result.extend([1, "a"])  # error: reportArgumentType
    reveal_type(result)  # type: OverloadResult[list[int], list[str]]
''')


def test_specialized_instance_receivers():
    retained_case(LIST_PRODUCER + METHOD_PRODUCER + '''
def zero(receiver: Source[Any]):
    result = receiver.get()
    reveal_type(result)  # type: OverloadResult[list[int], list[str]]
    result.append(1)
    result.append("a")
    result.append(b"bad")  # error: reportArgumentType

def one(receiver: Source[Any], value: list[Any]):
    result = receiver.take(value)
    reveal_type(result)  # type: OverloadResult[list[int], list[str]]
    integers: list[int] = result
    strings: list[str] = result
    invalid: list[bytes] = result  # error: reportAssignmentType
''')


def test_inline_complete_chains_and_type_assertions():
    retained_case(LIST_PRODUCER + METHOD_PRODUCER + '''
def function_chain(value: list[Any]):
    result = select(value)
    text: str = result.copy().pop().upper()
    number: int = result.copy().pop().bit_length()
    reveal_type(text)  # type: str
    reveal_type(number)  # type: int
    invalid: bytes = result.copy().pop()  # error: reportAssignmentType
    assert_type(text, str)
    assert_type(text, int)  # error: reportAssertTypeFailure

def method_chain(receiver: Source[Any]):
    reveal_type(receiver.get().copy().pop().upper())  # type: str

def method_assertion(receiver: Source[Any]):
    assert_type(receiver.get().copy().pop().bit_length(), str)  # error: reportAssertTypeFailure
''')


def test_nested_invariance_and_eight_local_statements():
    retained_case(LIST_PRODUCER + '''
@overload
def nested(value: list[list[int]]) -> list[list[int]]: ...
@overload
def nested(value: list[list[str]]) -> list[list[str]]: ...
def nested(value: Any) -> Any: return value
def inspect(value: list[list[Any]]):
    result = nested(value)
    alias = result
    integers: list[list[int]] = alias
    strings: list[list[str]] = alias
    result.append([1])
    result.append(["a"])
    result.append([1, "a"])  # error: reportArgumentType
    reveal_type(alias)  # type: OverloadResult[list[list[int]], list[list[str]]]

class NestedSource(Generic[T]):
    @overload
    def get(self: "NestedSource[list[int]]") -> list[list[int]]: ...
    @overload
    def get(self: "NestedSource[list[str]]") -> list[list[str]]: ...
    def get(self) -> Any: ...
def method(receiver: NestedSource[list[Any]]):
    result = receiver.get()
    alias = result
    integers: list[list[int]] = alias
    strings: list[list[str]] = alias
    result.append([1])
    result.append(["a"])
    result.append([b"bad"])  # error: reportArgumentType
    reveal_type(alias)  # type: OverloadResult[list[list[int]], list[list[str]]]
''')


def test_ordinary_concrete_and_unsupported_receivers():
    retained_case(LIST_PRODUCER + METHOD_PRODUCER + '''
def concrete(value: list[str]):
    result = select(value)
    reveal_type(result)  # type: list[str]
    result.append(1)  # error: reportArgumentType

class Constructed(Generic[T]):
    @overload
    def __init__(self: "Constructed[int]", value: list[int]) -> None: ...
    @overload
    def __init__(self: "Constructed[str]", value: list[str]) -> None: ...
    def __init__(self, value: Any) -> None: pass
class Factories:
    @overload
    @classmethod
    def make(cls, value: list[int]) -> list[int]: ...
    @overload
    @classmethod
    def make(cls, value: list[str]) -> list[str]: ...
    @classmethod
    def make(cls, value: Any) -> Any: return value
    @overload
    @staticmethod
    def build(value: list[int]) -> list[int]: ...
    @overload
    @staticmethod
    def build(value: list[str]) -> list[str]: ...
    @staticmethod
    def build(value: Any) -> Any: return value
class Child(Source[T]): pass

def constructor(value: list[Any]):
    result = Constructed(value)
    reveal_type(result)  # type: Constructed[int]
    invalid: Constructed[str] = result  # error: reportAssignmentType

def class_method(value: list[Any]):
    result = Factories.make(value)
    reveal_type(result)  # type: list[int]

def static_method(value: list[Any]):
    result = Factories.build(value)
    reveal_type(result)  # type: list[int]

def inherited(receiver: Child[Any]):
    result = receiver.get()
    reveal_type(result)  # type: list[int]
    result.append("bad")  # error: reportArgumentType
''')


def test_escaping_and_merged_values_remain_ordinary():
    retained_case(LIST_PRODUCER + '''
class Storage:
    value: object

def returned(value: list[Any]):
    result = select(value)
    result.append("bad")  # error: reportArgumentType
    reveal_type(result)  # type: list[int]
    return result

def container(value: list[Any]):
    result = select(value)
    result.append("bad")  # error: reportArgumentType
    reveal_type(result)  # type: list[int]
    items = [result]

def attribute(value: list[Any], box: Storage):
    result = select(value)
    result.append("bad")  # error: reportArgumentType
    reveal_type(result)  # type: list[int]
    box.value = result

def captured(value: list[Any]):
    result = select(value)
    result.append("bad")  # error: reportArgumentType
    reveal_type(result)  # type: list[int]
    def inner():
        return result

def merged(value: list[Any], condition: bool):
    result = select(value)
    if condition:
        result = [1]
    reveal_type(result)  # type: list[int]
    result.append("bad")  # error: reportArgumentType
''')
