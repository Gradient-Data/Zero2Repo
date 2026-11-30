"""Results of commands run in a container carry their whole output (2026-11-30).

The 4000-character tail is for messages only. The denylist probe parsed the tail: a long probe output lost its first
rows (missed bans) and a row cut at the boundary was read as another kind of row (a false ban).
"""
from types import SimpleNamespace

from cbrun import denylist
from cbrun.docker_env import ExecResult, _tail, full_output


def test_full_output_prefers_the_whole_output():
    whole = "x" * 9000 + "\nend"
    res = ExecResult(exit_code=0, tail=_tail(whole), output=whole)
    assert full_output(res) == whole
    assert len(res.tail) == 4000


def test_a_test_double_with_only_a_tail_still_reads():
    assert full_output(SimpleNamespace(tail="a\nb")) == "a\nb"


def test_probe_rows_are_parsed_from_the_whole_output():
    rows = [f"nmdir\tpkg{i:04d}\tABSENT" for i in range(400)]
    rows.insert(0, "early_banned\t/usr/lib/python3/early_banned/__init__.py")
    whole = "\n".join(rows) + "\n"
    cut = _tail(whole)
    assert "early_banned" not in cut  # the old parser never saw it
    assert denylist._parse_probe_rows(whole, ["early_banned"]) == {
        "early_banned": "/usr/lib/python3/early_banned/__init__.py"}
