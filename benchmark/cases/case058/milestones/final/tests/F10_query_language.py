# feature: F10
"""Acceptance of the textual query language through parsed search outcomes."""
import pytest
from F10_helpers import ProbeBuilder, QUERY_LANGUAGE_SOURCE, language_results, language_ids


@pytest.fixture(scope="module")
def language_probe():
    with ProbeBuilder() as builder:
        yield builder.build(QUERY_LANGUAGE_SOURCE)


def test_F10_T01(language_probe):
    docs = [{"a": "red", "b": "blue"}, {"a": "red blue"},
            {"b": "red blue"}, {"a": "blue", "b": "red"}, {"a": "green"}]
    queries = [{"q": q, "defaults": ["b"], "conjunction": True} for q in
               ["a:red blue", "a:(red blue)", "a:(red b:blue)"]]
    queries += [{"q": q, "defaults": ["a", "b"], "conjunction": True}
                for q in ["red", "red blue"]]
    got = language_results(language_probe, docs, queries)
    assert [language_ids(r) for r in got] == [[0], [1], [0], [0, 1, 2, 3], [0, 1, 2, 3]]


def test_F10_T02(language_probe):
    docs = [{"a": s} for s in ["red", "blue", "green", "red blue", "red green", "blue green", "red blue green", "other"]]
    queries = ["red blue", {"q": "red blue", "conjunction": True},
               "red OR blue AND green", "(red OR blue) AND green",
               "+red blue", "red", "(red -blue) OR green", "red -blue", "(+red blue) OR green"]
    got = language_results(language_probe, docs, queries)
    assert [language_ids(r) for r in got] == [
        [0, 1, 3, 4, 5, 6], [3, 6], [0, 3, 4, 5, 6], [4, 5, 6],
        [0, 3, 4, 6], [0, 3, 4, 6], [0, 2, 4, 5, 6], [0, 4], [0, 2, 3, 4, 5, 6]]
    optional, baseline = [dict(r["hits"]) for r in got[4:6]]
    assert optional[3] > baseline[3]
    assert optional[0] == pytest.approx(baseline[0])


def test_F10_T03(language_probe):
    docs = [{"a": "red blue", "i": -2}, {"a": "red gap blue", "i": 0},
            {"a": "blue red", "i": 2}, {"a": "red gap gap blue", "i": 4},
            {"a": "green", "i": 6}, {}]
    queries = ['a:"red blue"', 'a:"red blue"~1', 'a:"red blue"~2',
               'i:[0 TO 4]', 'i:{0 TO 4}', 'i: IN [-2 4]', 'a:*', '*',
               'a:red', 'a:red^3', 'a:red^0']
    got = language_results(language_probe, docs, queries)
    assert [language_ids(r) for r in got] == [[0], [0, 1], [0, 1, 2, 3],
        [1, 2, 3], [2], [0, 3], [0, 1, 2, 3, 4], list(range(6)),
        [0, 1, 2, 3], [0, 1, 2, 3], [0, 1, 2, 3]]
    for identity, score in got[8]["hits"]:
        assert dict(got[9]["hits"])[identity] == pytest.approx(score * 3)
    assert all(score == 0 for _, score in got[10]["hits"])


def test_F10_T04(language_probe):
    queries = ['a:red', '(', 'a:red^-2', 'missing:red', 'hidden:red',
               {"q": "red", "defaults": []}, '-red', 'no_positions:"red blue"']
    got = language_results(language_probe, [{"a": "red blue", "hidden": "red", "no_positions": "red blue"}], queries)
    assert language_ids(got[0]) == [0]
    assert got[1] == {"error": "SyntaxError"}
    assert got[2].get("error") in {"SyntaxError", "UnsupportedQuery"}
    assert got[3:] == [{"error": e} for e in [
        "FieldDoesNotExist", "FieldNotIndexed", "NoDefaultFieldDeclared",
        "AllButQueryForbidden", "FieldDoesNotHavePositionsIndexed"]]


def test_F10_T05(language_probe):
    docs = [{"a": s, "text": s, "raw": raw} for s, raw in zip(
        ["red blue", "red gap blue", "blue red", "red", "green"],
        ["MiXeD", "mixed", "zulu", "MIXED", "other"])]
    queries = ['a:"!!!"', 'a:"RED!!!"', 'a:"RED blue"', '',
               'text:[BLUE TO GREEN]', 'text:[red-blue TO green]', 'text:[!!! TO green]']
    got = language_results(language_probe, docs, queries)
    assert [language_ids(r) for r in got[:5]] == [[], [0, 1, 2, 3], [0], [], [0, 1, 2, 4]]
    assert got[5].get("error") in {"UnsupportedQuery", "RangeMustNotHavePhrase"}
    assert got[6].get("error") in {"UnsupportedQuery", "RangeMustNotHavePhrase"}
    # FP-10.03: range bounds use their target field's analyzer too.
    raw = language_results(language_probe, docs,
                           ['raw:[MiXeD TO MiXeD]', 'raw:[mixed TO mixed]'])
    assert [language_ids(r) for r in raw] == [[0], [1]]


def test_F10_T06(language_probe):
    docs = [{"a": "cedar 7", "i": -7, "u": 9, "f": 2.5, "flag": True,
             "ip": "192.0.2.9", "bytes": "AP9h", "facet": "/plants/oak"},
            {"a": "birch", "i": 8, "u": 7, "f": -1.5, "flag": False,
             "ip": "2001:db8::9", "bytes": "Yg==", "facet": "/plants/elm"}]
    valid = ['i:-7', 'u:7', 'f:2.5', 'flag:true', 'ip:"192.0.2.9"',
             'bytes:AP9h', 'facet:"/plants/oak"', 'flag:false', 'ip:"2001:db8::9"',
             {"q": "cedar", "defaults": ["i", "a"]}, {"q": "7", "defaults": ["a", "u"]}]
    invalid = ['i:no', 'u:-1', 'i:9223372036854775808', 'i:-9223372036854775809',
               'u:18446744073709551616', 'f:no', 'flag:no', 'ip:no', 'bytes:%%%', 'facet:invalid']
    got = language_results(language_probe, docs, valid + invalid)
    assert [language_ids(r) for r in got[:len(valid)]] == [[0], [1]] + [[0]] * 5 + [[1], [1], [0], [0, 1]]
    assert got[len(valid):] == [{"error": e} for e in ["ExpectedInt"] * 5 +
                              ["ExpectedFloat", "ExpectedBool", "IpFormatError", "ExpectedBase64", "FacetFormatError"]]


def test_F10_T07(language_probe):
    docs = [{"nanos": -9223372036854775808}, {"nanos": 0},
            {"nanos": 9223372036854775807}, {"nanos": 1577934245000000000}]
    queries = ['date:"1000-01-01T00:00:00Z"', 'date:"9999-01-01T00:00:00Z"',
               'date:[1000-01-01T00:00:00Z TO 1970-01-01T00:00:00Z]',
               'date:[2020-01-02T04:04:05+01:00 TO 9999-01-01T00:00:00Z]',
               'date:"2020-01-02T04:04:05+01:00"', 'date:"2020-01-02T03:04:05Z"',
               'date:not-a-date', 'date:"2023-02-29T00:00:00Z"']
    got = language_results(language_probe, docs, queries)
    assert [language_ids(r) for r in got[:6]] == [[0], [2], [0, 1], [2, 3], [3], [3]]
    assert got[6:] == [{"error": "DateFormatError"}] * 2


def test_F10_T08(language_probe):
    docs = [{"a": "cedar", "j": {"a": "wrong", "nest": {"n": 7, "flag": True}, "leaf": "cedar"}},
            {"j": {"a": "cedar", "nest": {"n": "7", "flag": "true"}}},
            {"k": {"nest": {"n": 7, "flag": False}}},
            {"j": {"other": {"n": 7}, "nest": {"child": "cedar"}}},
            {"j": {"nest": 7}}, {"j": {"nest": {"n": 8}}}]
    queries = ['j.nest.n:7', 'j.nest.flag:true', 'j.nest:7',
               {"q": "a:cedar", "defaults": ["j"]},
               {"q": "nest.n:7", "defaults": ["j", "k"]},
               {"q": "cedar", "defaults": ["j", "k"]}, 'j.nest:*', 'j.nest.n:*']
    got = language_results(language_probe, docs, queries)
    assert [language_ids(r) for r in got] == [[0, 1], [0, 1], [4], [0], [0, 1, 2], [], [0, 1, 3, 4, 5], [0, 1, 5]]
