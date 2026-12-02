# feature: F04
"""Term equality, Boolean membership and live match totals."""
import pytest
from F04_helpers import ProbeBuilder, SEARCH_SOURCE, selected, supplied_fixture, assert_supplied


@pytest.fixture(scope="module")
def search_probe():
    with ProbeBuilder() as builder:
        yield builder.build(SEARCH_SOURCE)


def test_F04_T01(search_probe):
    assert search_probe.run_json(operation="term") == {
        "tag": selected([11, 37, 41, 59]),
        "other": selected([23, 59, 67, 73]),
        "number": selected([11, 37]), "missing": selected([]),
        "all": selected([11, 23, 37, 41, 59, 67, 73, 89]),
        "empty": selected([])}

    terms, docs = supplied_fixture()
    common = "allrows"
    docs = [row + [common] for row in docs]
    assert_supplied(search_probe, docs, [{"kind": "all"}, {"kind": "empty"},
                    {"kind": "term", "term": common}, {"kind": "term", "term": terms[-1]}])


def test_F04_T02(search_probe):
    assert search_probe.run_json(operation="boolean") == [selected(ids) for ids in [
        [11, 23, 37, 41, 59], [37, 59], [11, 37, 41, 59], [11, 37],
        [11, 23, 37], [], [], [37], [37, 41, 59]]]

    terms, docs = supplied_fixture()
    assert_supplied(search_probe, docs, [
        {"clauses": [("should", t) for t in terms]},
        {"clauses": [("must", t) for t in terms]},
        {"clauses": [("must", terms[0])] + [("should", t) for t in terms[1:-1]] + [("not", terms[-1])]}])


def test_F04_T03(search_probe):
    assert search_probe.run_json(operation="deleted") == {
        "before": selected([11, 37, 41, 59]),
        "term": selected([11, 41, 59]), "boolean": selected([11, 41, 59]),
        "all": selected([11, 41, 59, 67, 73, 89]),
        "empty": selected([]), "page_len": 2}


def test_F04_T04(search_probe):
    assert search_probe.run_json(operation="minimum") == [
        [selected(ids) for ids in row] for row in [
            [[11, 23, 37, 41, 59, 67], [11, 23, 37, 41, 59, 67], [37, 41, 59], [59], []],
            [[11, 37, 41, 59], [37, 41, 59], [59], [], []],
            [[11, 23, 37], [11, 23, 37], [37], [], []],
            [[11, 37, 41, 59], [], [], [], []],
            [[], [], [], [], []], [[], [], [], [], []]]]

    terms, docs = supplied_fixture()
    assert_supplied(search_probe, docs, [
        {"clauses": [("should", t) for t in terms], "minimum": 4},
        {"clauses": [("should", t) for t in terms], "minimum": 7}])
