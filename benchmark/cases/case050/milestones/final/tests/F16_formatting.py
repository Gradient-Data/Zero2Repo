# feature: F16
import re

import pytest

from _helpers import candidate_cli, run_process
from F02_helpers import (
    assert_constraint_failure, assert_constraint_value,
    build_constraint_driver, inspect_constraints,
)
from F06_helpers import assert_package_rejected, run_package_cli, write_package_files
from F09_helpers import conversion_success
from F16_helpers import (
    apply_format_diff, build_format_driver, formatted_api_source,
    formatted_stdin, observe_format_api, source_field_comments,
)


@pytest.fixture(scope="module")
def formatting_drivers(tmp_path_factory):
    directory = tmp_path_factory.mktemp("f16-drivers")
    return (build_format_driver(directory / "format"),
            build_constraint_driver(directory / "constraints"))


def test_consistent_format_preserves_meaning_and_comments(formatting_drivers, tmp_path):
    formatter, constraints = formatting_drivers
    source = '''// Bounds documentation
limit :    >=2 & <=9
// Computed count documentation
count :    3+4 // Count explanation
text :    "kept"
items :    [2, 5+1, 9]
#Spec :    {tag: string, size: int & >=1}
chosen :    #Spec & {tag: "ready", size: 4}
optional? :    bool
'''
    # Only horizontal whitespace differs; all layout and comment anchors agree.
    variant = source.replace(" :    ", ": ").replace("3+4", "3 + 4").replace("5+1", "5 + 1")
    for format_source in (lambda s: formatted_api_source(formatter, s),
                          lambda s: formatted_stdin(tmp_path, s)):
        formatted = format_source(source)
        assert formatted == format_source(variant)
        assert format_source(formatted) == formatted
        fields = observe_format_api(formatter, formatted, mode="inspect")["fields"]
        assert set(fields) == {"limit", "count", "text", "items", "#Spec", "chosen", "optional"}
        anchored = source_field_comments(formatted)
        for field, comments in {
            "limit": ["Bounds documentation"],
            "count": ["Computed count documentation", "Count explanation"],
        }.items():
            for comment in comments:
                assert comment in anchored[field], anchored

        # Known values and accepted/rejected refinements are independent oracles,
        # rather than comparing the formatter's output only with its own input.
        for limit in (2, 9):
            observed = inspect_constraints(constraints, formatted, f"limit: {limit}")
            assert_constraint_value(observed, {
                "limit": limit, "count": 7, "text": "kept", "items": [2, 6, 9],
                "chosen": {"tag": "ready", "size": 4},
            })
        assert_constraint_value(inspect_constraints(
            constraints, formatted, "limit: 5\noptional: true", path="optional"), True)
        assert_constraint_value(inspect_constraints(
            constraints, formatted + '\nlimit: 5\nprobe: #Spec & {tag: "x", size: 1}',
            path="probe"), {"tag": "x", "size": 1})
        for refinement, path in [("limit: 1", ["limit"]), ("limit: 10", ["limit"]),
                                 ('limit: "wrong"', ["limit"]),
                                 ("limit: 5\noptional: 1", ["optional"]),
                                 ('limit: 5\nprobe: #Spec & {tag: "x", size: 0}', ["probe", "size"])]:
            assert_constraint_failure(inspect_constraints(constraints, formatted + "\n" + refinement), path)


def test_file_direct_input_and_check_only(tmp_path):
    raw = '// Selected source\nvalue :      {count: 6+5, label: "harbor"}\n'
    raw_other = 'other :     [3, 8+2]\n'
    formatted = formatted_stdin(tmp_path, raw)
    other_formatted = formatted_stdin(tmp_path, raw_other)
    if raw == formatted:
        raw = raw.replace('value :', 'value  :')
    if raw_other == other_formatted:
        raw_other = raw_other.replace('other :', 'other  :')
    assert formatted_stdin(tmp_path, raw) == formatted and raw != formatted
    assert formatted_stdin(tmp_path, raw_other) == other_formatted and raw_other != other_formatted
    # Direct output remains available even when the supplied source is formatted.
    assert formatted_stdin(tmp_path, formatted) == formatted
    write_package_files(tmp_path, {
        "ready.velnora": formatted, "first.velnora": raw,
        "second.velnora": raw_other, "unselected.velnora": raw_other,
    })
    selected = ["ready.velnora", "first.velnora", "second.velnora"]
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*.velnora")}
    checked = run_package_cli(tmp_path, "fmt", "--check", *selected)
    assert checked.returncode == 1, checked
    # The public check carrier is a newline-delimited list of relative paths.
    assert sorted(checked.stdout.decode().splitlines()) == ["first.velnora", "second.velnora"]
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.velnora")} == before

    conversion_success(run_package_cli(tmp_path, "fmt", *selected))
    assert (tmp_path / "ready.velnora").read_text() == formatted
    assert (tmp_path / "first.velnora").read_text() == formatted
    assert (tmp_path / "second.velnora").read_text() == other_formatted
    assert (tmp_path / "unselected.velnora").read_text() == raw_other
    after = {p.name: p.read_bytes() for p in tmp_path.glob("*.velnora")}
    clean = run_package_cli(tmp_path, "fmt", "--check", *selected)
    assert clean.returncode == 0, clean
    assert clean.stdout == b""
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.velnora")} == after

    # A formatted first input cannot hide a later unformatted direct input.
    for source, status, names in [(raw_other, 1, ["-"]), (other_formatted, 0, [])]:
        result = run_process([candidate_cli(), "fmt", "--check", "ready.velnora", "-"],
                             cwd=tmp_path, stdin=source)
        assert result.returncode == status, result
        assert result.stdout.decode().splitlines() == names
        assert {p.name: p.read_bytes() for p in tmp_path.glob("*.velnora")} == after


def test_difference_preview_and_malformed_source(formatting_drivers, tmp_path):
    formatter, _ = formatting_drivers
    source = '// Preview documentation\nalpha :     11+2\nbeta :    {name: "meadow", flags: [true,false]}\n'
    formatted = formatted_stdin(tmp_path, source)
    if source == formatted:
        source = source.replace('alpha :', 'alpha  :')
    assert formatted_stdin(tmp_path, source) == formatted
    assert formatted != source
    path = tmp_path / "preview.velnora"
    path.write_text(source, encoding="utf-8")
    for flags, status in [(["--diff"], 0), (["--check", "--diff"], 1)]:
        result = run_package_cli(tmp_path, "fmt", *flags, path.name)
        assert result.returncode == status, result
        assert apply_format_diff(tmp_path, source, result.stdout) == formatted
        assert path.read_text() == source
    direct = run_process([candidate_cli(), "fmt", "--diff", "-"], cwd=tmp_path, stdin=source)
    assert direct.returncode == 0, direct
    assert apply_format_diff(tmp_path, source, direct.stdout) == formatted
    path.write_text(formatted, encoding="utf-8")
    clean = run_package_cli(tmp_path, "fmt", "--diff", path.name)
    assert clean.returncode == 0, clean
    assert clean.stdout == b""
    assert path.read_text() == formatted

    malformed = 'broken: {\n  list: [1, 2\n'
    path.write_text(malformed, encoding="utf-8")
    for flags in ([], ["--check"], ["--diff"]):
        result = run_package_cli(tmp_path, "fmt", *flags, path.name)
        assert_package_rejected(result)
        assert re.search(rb"(?m)^\s+(?:\./)?preview\.velnora:[1-9][0-9]*:[1-9][0-9]*\s*$", result.stderr), result
        assert result.stdout == b""
        assert path.read_text() == malformed
    direct = run_process([candidate_cli(), "fmt", "-"], cwd=tmp_path, stdin=malformed)
    assert_package_rejected(direct)
    assert re.search(rb"(?m)^\s+-:[1-9][0-9]*:[1-9][0-9]*\s*$", direct.stderr), direct
    assert direct.stdout == b""
    invalid = observe_format_api(formatter, malformed)
    assert invalid["error"] is True, invalid
