# feature: F08
"""Observable typed range, indexed-set and fast-field presence acceptance."""
import pytest
from F08_helpers import ProbeBuilder, RANGE_SOURCE, run_selection, check_ordered_ranges


@pytest.fixture(scope="module")
def selection_probe():
    with ProbeBuilder() as builder:
        yield builder.build(RANGE_SOURCE)


def test_F08_T01(selection_probe):
    for kind, values in [("i", [-100, -9, 2, 30]),
                         ("u", [2, 9, 30, 100]),
                         ("f", [-10.5, -0.25, 2.5, 30.75]),
                         ("i", [-(2**63), -(2**53)-1, -(2**53), 2**63-1]),
                         ("u", [0, 2**53, 2**53+1, 2**64-1]),
                         ("f", [1.0, 1.0+2**-40, 1.0+2**-39, 2.0])]:
        for fast in (False, True):
            check_ordered_ranges(selection_probe, kind, values, fast)


def test_F08_T02(selection_probe):
    for kind, values in [("text", ["a", "aa", "b", "z"]),
                         ("date", [-86400, 0, 86400, 172800]),
                         ("ip", ["::1", "192.0.2.9", "192.0.2.10", "2001:db8::1"]),
                         ("bytes", [[0], [0, 255], [1], [255]])]:
        for fast in (False, True):
            check_ordered_ranges(selection_probe, kind, values, fast)
    assert run_selection(selection_probe, "bool", [False, True, [False, True], None], [
        {"lo": [False, True], "hi": [True, True]},
        {"lo": [False, False]}, {"hi": [True, False]},
        {"lo": [False, False], "hi": [True, False]}]) == [
            {"ids": ids} for ids in [[0, 1, 2], [1, 2], [0, 2], []]]


def test_F08_T03(selection_probe):
    docs = [{"a": {"x": -12}}, {"a": {"x": 2}}, {"a": {"x": [4, 40]}},
            {"a": {"other": 3}, "x": 3}, {"a": {"x": "blue"}},
            {"a": {"x": "cedar"}}, {"a": {"x": "2000-01-01T00:00:00Z"}},
            {"a": {"x": "2000-01-03T00:00:00Z"}}, {"a": {"x": False}}, {}]
    specs = [
        {"type": "i", "path": "a.x", "lo": [2, True], "hi": [4, True]},
        {"type": "f", "path": "a.x", "lo": [2.5, True], "hi": [4.5, False]},
        {"type": "text", "path": "a.x", "lo": ["blue", False], "hi": ["cedar", True]},
        {"type": "date", "path": "a.x", "lo": [946684800, True], "hi": [946857600, False]},
        {"type": "bool", "path": "a.x", "lo": [False, True]}]
    assert run_selection(selection_probe, "json", docs, specs, fast=True) == [
        {"ids": [1, 2]}, {"ids": [2]}, {"ids": [5]}, {"ids": [6]}, {"error": "InvalidArgument"}]
    # FP-08.01: the same valid JSON range requires fast access.
    assert run_selection(selection_probe, "json", docs, specs[:1], fast=False) == [{"error": "InvalidArgument"}]


def test_F08_T04(selection_probe):
    docs = ["amber", "blue", ["amber", "blue"], "cedar", "ambergris", None]
    assert run_selection(selection_probe, "text", docs, [
        {"members": ["amber", "blue"]}, {"members": ["blue", "amber", "amber"]},
        {"members": []}, {"members": ["cedar", "absent"]}], mode="set") == [
            {"ids": [0, 1, 2]}, {"ids": [0, 1, 2]}, {"ids": []}, {"ids": [3]}]
    assert run_selection(selection_probe, "i", [-12, 2, [2, 30], 30, None], [
        {"members": [-12, 30]}, {"members": []}], mode="set") == [{"ids": [0, 2, 3]}, {"ids": []}]


    # Membership must consume the whole set, including values late in either order.
    import secrets
    terms = [secrets.token_hex(6) for _ in range(9)]
    docs = terms + [[terms[0], terms[-1]], "notamember", None]
    specs = [{"members": terms}, {"members": list(reversed(terms))},
             {"members": terms[::2]}]
    expected = [{"ids": list(range(10))}, {"ids": list(range(10))},
                {"ids": [0, 2, 4, 6, 8, 9]}]
    assert run_selection(selection_probe, "text", docs, specs, mode="set") == expected
    # The indexed scalar types share set semantics, but distinct public term types.
    import base64
    from datetime import datetime, timezone
    for kind, vals in [("u", [0, 2**53, 2**53+1, 2**64-1]),
                       ("f", [-2.5, 0.0, 1.25, 8.5]), ("bool", [False, True]),
                       ("date", [-86400, 0, 86400, 172800]),
                       ("ip", ["::1", "192.0.2.9", "192.0.2.10", "2001:db8::1"]),
                       ("bytes", [[0], [0, 255], [1], [255]])]:
        encode = lambda v: v
        if kind == "date":
            encode = lambda v: datetime.fromtimestamp(v, timezone.utc).isoformat().replace("+00:00", "Z")
        elif kind == "bytes":
            encode = lambda v: base64.b64encode(bytes(v)).decode("ascii")
        docs = [encode(v) for v in vals] + [[encode(vals[0]), encode(vals[-1])], None]
        queries = [{"members": [vals[-1], vals[0], vals[-1]]}, {"members": []}]
        assert run_selection(selection_probe, kind, docs, queries, mode="set") == [
            {"ids": [0, len(vals)-1, len(vals)]}, {"ids": []}], kind


def test_F08_T05(selection_probe):
    specs = [{"field": "v.p", "desc": False}, {"field": "v.p", "desc": True},
             {"field": "v", "desc": False}, {"field": "v", "desc": True},
             {"field": "unknown", "desc": True}]
    docs = [None, {}, {"p": None}, {"p": []}, {"p": {}}, {"p": 0}, {"p": False},
            {"p": {"child": "leaf"}}, {"p": [None, 7]}, {"peer": 9}, {"prefix": 8}]
    assert run_selection(selection_probe, "json", docs, specs, fast=True, mode="exists") == [
        {"ids": [5, 6, 8]}, {"ids": [5, 6, 7, 8]}, {"ids": []},
        {"ids": [5, 6, 7, 8, 9, 10]}, {"error": "FieldNotFound"}]
    for kind, docs in [("i", [None, 0, [2, 3]]), ("bool", [None, False, True])]:
        for fast in (False, True):
            assert run_selection(selection_probe, kind, docs, [{"field": "v", "desc": False}],
                        fast=fast, mode="exists") == ([{"ids": [1, 2]}] if fast else [{"error": "SchemaError"}])

    # FP-08.03 applies existence to each supported fast-field value type.
    # Reuse the existing public query and stored-identity observation.
    for kind, docs in [
            ("u", [None, 0, [2, 3]]),
            ("f", [None, 0.0, [-1.25, 2.5]]),
            ("text", [None, "", ["first", "second"]]),
            ("bytes", [None, "", ["", "AA=="]]),
            ("date", [None, "1970-01-01T00:00:00Z",
                      ["1969-12-31T00:00:00Z", "1970-01-02T00:00:00Z"]]),
            ("ip", [None, "::", ["::1", "192.0.2.9"]])]:
        assert run_selection(selection_probe, kind, docs,
                             [{"field": "v", "desc": False}],
                             fast=True, mode="exists") == [{"ids": [1, 2]}], kind
