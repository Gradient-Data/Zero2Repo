# feature: F09
"""Hierarchical facet filtering, query-scoped counts and public path input."""
import pytest
from F09_helpers import ProbeBuilder, FACET_SOURCE, facet_run, child_counts


@pytest.fixture(scope="module")
def facet_probe():
    with ProbeBuilder() as builder:
        yield builder.build(FACET_SOURCE)


def test_F09_T01(facet_probe):
    docs = [{"facets": paths} for paths in [
        ["/Library"], ["/Library/Science/Physics"], ["/Library/Science"],
        ["/Library/Sciences"], ["/library/Science"], ["/Library/Science fiction"],
        ["/Library/SCIENCE"], ["/Elsewhere/Science"], ["/LibraryExtra/Science"],
        ["/"], []]]
    got = facet_run(facet_probe, docs, search=[None, "/", "/Library", "/Library/Science",
        "/Library/Sciences", "/library", "/Library/science", "/Library/Science fiction",
        "/Library/Science/Physics", "/Library/Sci"])
    assert got["search"] == [
        list(range(10)), list(range(10)), [0, 1, 2, 3, 5, 6], [1, 2],
        [3], [4], [], [5], [1], []]


def test_F09_T02(facet_probe):
    docs = [
        {"facets": ["/Shop/Books/Novel", "/Shop/Books/Poetry", "/Shop/Books/Novel", "/Shop/Games/Board"]},
        {"facets": ["/Shop/Books"]},
        {"facets": ["/Shop/Books/Novel"], "group": "excluded"},
        {"facets": ["/Shop"]},
        {"facets": ["/Shop/Games/Board/Chess", "/Shop/Games/Card"]},
        {"facets": ["/Shop/Books/Poetry", "/Shop/Music"]},
        {"facets": ["/Other/Books"]}, {"facets": []}]
    parents = ["/Shop", "/Shop/Music", "/Absent", "/"]
    got = facet_run(facet_probe, docs, collect=[
        {"parent": parent, "group": "selected"} for parent in parents] + [
            {"parents": ["/Shop/Books", "/Shop/Games"], "group": "selected"}, {"parent": "/Shop"}])
    # FP-09.02 / add_facet: both registered disjoint parents retain their counts.
    counts = got["counts"]
    got["counts"] = [counts[0], *counts[4], *counts[1:4], counts[5]]
    assert [child_counts(rows) for rows in got["counts"]] == [
        {("Shop", "Books"): 3, ("Shop", "Games"): 2, ("Shop", "Music"): 1},
        {("Shop", "Books", "Novel"): 1, ("Shop", "Books", "Poetry"): 2},
        {("Shop", "Games", "Board"): 2, ("Shop", "Games", "Card"): 1},
        {}, {}, {("Shop",): 5, ("Other",): 1},
        {("Shop", "Books"): 4, ("Shop", "Games"): 2, ("Shop", "Music"): 1}]


def test_F09_T03(facet_probe):
    paths = ["/Atlas/Maps", ["Atlas", "Maps"], r"/Atlas/North\/West/Town",
             ["Atlas", "North/West", "Town"], "/", [], "", "Atlas/Maps", "relative"]
    parsed = facet_probe.run_json(operation="parse", payload=paths)
    assert parsed["root"] is True
    # Root's component rendering is intentionally not prescribed.
    for i in (4, 5):
        assert parsed["parsed"][i]["root"] is True
    assert parsed["parsed"][:4] == [
        {"path": ["Atlas", "Maps"], "root": False},
        {"path": ["Atlas", "Maps"], "root": False},
        {"path": ["Atlas", "North/West", "Town"], "root": False},
        {"path": ["Atlas", "North/West", "Town"], "root": False}]
    assert parsed["parsed"][6:] == [{"error": "FacetParseError"}] * 3
    docs = [{"facets": [paths[0]]}, {"facets": [paths[1]]},
            {"facets": [paths[2]]}, {"facets": [paths[3]]},
            {"facets": ["/Atlas/North/West/Town"]}, {"facets": ["/"]}]
    got = facet_run(facet_probe, docs, search=[*paths[:6], ["Atlas", "North/West"],
                    r"/Atlas/North\/West", "/Atlas/North"])
    assert got["search"] == [[0, 1], [0, 1], [2, 3], [2, 3],
                             list(range(6)), list(range(6)), [2, 3], [2, 3], [4]]
