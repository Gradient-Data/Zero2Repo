# feature: F09
"""Independent oracle for the regular-language subset used by F09.

Explicit variable predicates use disjoint single-character row labels; an
undefined variable is supplied as a wildcard. Consequently SQL row
pattern concatenation, alternatives, quantifiers and partition anchors reduce
to the same ordered regular-language choices as Python's independent `re`
engine. Expressions are supplied separately in SQL and regex notation; this
module neither parses SQL nor reads product output. PERMUTE is represented by
all permutations of distinct labels, where only one alternative can match.
Exclusion affects emitted membership, not recognition or measures.

This is a deliberately restricted oracle, not a general SQL:2016 interpreter.
The cases avoid overlapping predicates, nullable loops and alternate matches
whose priority differs between regex dialects. No expected result is computed
by the product under test.
"""
import re
from collections import defaultdict


def regular_partition_matches(records, expression):
    """Return (partition, match number, ordered partition, start, stop) records.

    The environment's stdlib regex engine supplies match selection. Matches
    must consume at least one row in these scenarios: empty output has its own
    dedicated SQL test. The caller supplies records (partition, seq, label, v).
    """
    groups = defaultdict(list)
    for partition, seq, label, value in records:
        assert len(label) == 1
        groups[partition].append((seq, label, value))
    result = []
    for partition, values in sorted(groups.items()):
        ordered = sorted(values)
        assert len({row[0] for row in ordered}) == len(ordered)
        text = ''.join(row[1] for row in ordered)
        for number, match in enumerate(re.finditer(expression, text), 1):
            start, stop = match.span()
            assert stop > start, 'This oracle only handles nonempty matches'
            result.append((partition, number, ordered, start, stop))
    return result
