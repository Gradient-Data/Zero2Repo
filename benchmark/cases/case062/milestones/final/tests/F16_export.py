# feature: F16
"""Syntax tree export through public stream and returned-string entries."""
from F02_helpers import f02_child, f02_assert_tree, f02_node
from F16_helpers import (
    f16_probe, f16_examples, f16_escaped_example, f16_exports,
    f16_assert_content, f16_node, f16_shape, F16_READERS,
)


def test_json_export_preserves_tree_and_escaped_payloads(f16_probe):
    """F16.T01: JSON grammar, nested declaration payloads and source strings."""
    for source, expected in [*f16_examples(), f16_escaped_example()]:
        observed = f16_probe(source, 'json')
        for tree in f16_exports(observed, 'json'):
            f16_assert_content(tree, expected)


def test_text_export_preserves_indentation_and_payloads(f16_probe):
    """F16.T02: Read unambiguous raw payloads, not a whole-text snapshot."""
    for source, expected in f16_examples():
        observed = f16_probe(source, 'text')
        for tree in f16_exports(observed, 'text'):
            f16_assert_content(tree, expected)


def test_sexpr_export_preserves_scalars_and_ordered_nesting(f16_probe):
    """F16.T03: Independently parse node lists and escaped scalar values."""
    for source, expected in [*f16_examples(), f16_escaped_example()]:
        observed = f16_probe(source, 'sexpr')
        for tree in f16_exports(observed, 'sexpr'):
            f16_assert_content(tree, expected)


def test_exports_preserve_state_and_support_recovery_empty_and_absence(f16_probe):
    """F16.T04: Observe the same result before and after every export entry."""
    prefix, suffix = 'let kept = 23\n', 'let tail = 29\n'
    scenarios = [
        (prefix + 'let broken = 8 + 3\n' + suffix, False),
        (prefix + 'let broken = 8 + * 3\n' + suffix, True),
        ('', False),
    ]
    for source, recovered in scenarios:
        observed = f16_probe(source)
        before = observed['before']
        assert before['analysis']['source'] == source
        root = before['analysis']['root']
        assert root['kind'] == 'AST_SOURCE_FILE'
        if recovered:
            assert before['diagnostics'], 'Recovery scenario must have a live diagnostic'
            assert all(isinstance(d['message'], str) and d['message']
                       for d in before['diagnostics'])
        else:
            assert before['diagnostics'] == [], before['diagnostics']
        if source:
            # These complete declarations are independent content anchors, so
            # matching an empty public tree to an empty export cannot pass.
            for name, value in [('kept', 23), ('tail', 29)]:
                f02_assert_tree(f02_child(root, 'AST_LET_DECL', name),
                                f02_node('LET_DECL', f02_node('INTEGER_LITERAL', value=value), name=name))
        else:
            assert root['children'] == []
        assert [(e['format'], e['route']) for e in observed['exports']] == [
            (format, route) for format in ('json', 'text', 'sexpr')
            for route in ('stream', 'string')]
        for exported in observed['exports']:
            assert exported['after'] == before, (exported['format'], exported['route'])
            assert isinstance(exported['text'], str), exported
            tree = F16_READERS[exported['format']](exported['text'])
            assert f16_shape(tree) == f16_shape(before['typed_tree'])
            if source:
                for name, value in [('kept', 23), ('tail', 29)]:
                    matches = [c for c in tree['children'] if c.get('value') == name]
                    assert len(matches) == 1, (name, tree)
                    f16_assert_content(matches[0], f16_node('var_decl',
                        f16_node('integer_literal_expr', value=value), value=name))
            else:
                f16_assert_content(tree, f16_node('source_file'))
        # NULL is the positive public absence carrier, not missing output text.
        assert observed['missing'] == {'json': None, 'text': None, 'sexpr': None}
