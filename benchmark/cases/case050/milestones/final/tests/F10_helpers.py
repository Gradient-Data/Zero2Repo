# feature: F10
"""Read vet status, category prefixes, and diagnostic path/source slots."""
import re

from F06_helpers import assert_package_rejected


def assert_vet_success(result):
    assert result.returncode == 0, result
    assert result.stdout == b"", result
    assert result.stderr == b"", result


def assert_vet_diagnostic(result, *, field=None, sources=(), spans=None):
    assert_package_rejected(result)
    lines = result.stderr.decode("utf-8").splitlines()
    if field is not None:
        # A diagnostic header starts with the VELNORA path followed by a colon.
        assert any(line.startswith(field + ":") for line in lines), result
    for filename in sources:
        # Source slots carry a filename and positive one-based line/column.
        pattern = r"\s+\./" + re.escape(filename) + r":[1-9][0-9]*:[1-9][0-9]*"
        assert any(re.fullmatch(pattern, line) for line in lines), result
    if spans:
        for filename, regions in spans.items():
            pattern = r"\s+\./" + re.escape(filename) + r":([1-9][0-9]*):([1-9][0-9]*)"
            positions = [tuple(map(int, match.groups())) for line in lines
                         if (match := re.fullmatch(pattern, line))]
            assert any(line == row and start <= column <= end
                       for line, column in positions for row, start, end in regions), result


def assert_vet_category(result, *, field, markers, sources, spans=None):
    """Read the fixed category prefix of a field diagnostic, leaving detail free."""
    assert_vet_diagnostic(result, field=field, sources=sources, spans=spans)
    prefixes = tuple(field + ": " + marker for marker in markers)
    headers = [line for line in result.stderr.decode("utf-8").splitlines()
               if line.startswith(field + ":")]
    assert headers, result
    # Emitting every category for every failure must not satisfy classification.
    assert all(any(line == prefix or line.startswith(prefix + " ")
                   or line.startswith(prefix + ":") for prefix in prefixes)
               for line in headers), result
