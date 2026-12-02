# feature: F15
"""Result-builder composition, observed through aro_analyze's public tree.

Synthetic node token stamps, inferred types and execution of builder methods
are not part of these requirements. Only call identities and contribution trees
are compared, using F02's public AST transport and ordered-tree assertions.
"""
from F02_helpers import f02_assert_tree, f02_child, f02_node as n
from F15_helpers import f15_builder_call, f15_assert_composition, f15_probe


def test_builder_contributions_and_conversions(f15_probe):
    # Each optional operation has an independent effect; the fourth arm checks
    # their composition. These are one planned test, not collected parameters.
    for builder, expression, final in [
        ('Pieces', False, False),
        ('Converted', True, False),
        ('Finished', False, True),
        ('Complete', True, True),
    ]:
        methods = ' static func buildBlock(_ items: Int...) -> Int { return 0 }\n'
        if expression:
            methods += ' static func buildExpression(_ item: Int) -> Int { return item }\n'
        if final:
            methods += ' static func buildFinalResult(_ item: Int) -> Int { return item }\n'
        source = (
            f'@resultBuilder struct {builder} {{\n{methods}}}\n'
            'func echo(_ value: Int) -> Int { return value }\n'
            f'@{builder} func assembled() -> Int {{\n 13\n echo(27)\n 4 + 8\n}}\n'
            f'@{builder} func single() -> Int {{ 31 }}\n'
        )
        root = f15_probe(source)['root']
        # Distinct literal, call and arithmetic contributions expose omission,
        # reordering, flattening and replacement by a canned result.
        for function, contributions in [
            ('assembled', [
                n('INTEGER_LITERAL', value=13),
                n('CALL_EXPR', n('IDENT_EXPR', token='echo'),
                  n('INTEGER_LITERAL', value=27)),
                n('BINARY_EXPR', n('INTEGER_LITERAL', value=4),
                  n('INTEGER_LITERAL', value=8), op='+'),
            ]),
            ('single', [n('INTEGER_LITERAL', value=31)]),
        ]:
            arguments = [f15_builder_call(builder, 'buildExpression', item)
                         for item in contributions] if expression else contributions
            result = f15_builder_call(builder, 'buildBlock', *arguments)
            if final:
                result = f15_builder_call(builder, 'buildFinalResult', result)
            body = f02_child(f02_child(root, 'AST_FUNC_DECL', function), 'AST_BLOCK')
            f15_assert_composition(body, n('BLOCK', n('EXPR_STMT', result)), root)

    # Registry identity, attribute order, nominal kind and method order vary in
    # one source; both builders must retain their own operation composition.
    # The annotated functions precede the builder declarations: the PRD puts no
    # order on declarations within a file.
    source = (
        '@First func one() -> Int { 17; 23 }\n'
        '@discardableResult @Second func two() -> Int { 31; 47 }\n'
        '@resultBuilder enum First { static func buildBlock(_ x: Int...) -> Int { return 0 } }\n'
        '@resultBuilder class Second {\n'
        ' static func buildExpression(_ x: Int) -> Int { return x }\n'
        ' static func buildFinalResult(_ x: Int) -> Int { return x }\n'
        ' static func buildBlock(_ x: Int...) -> Int { return 0 }\n}\n')
    root = f15_probe(source)['root']
    for name, builder, values in [('one', 'First', (17, 23)), ('two', 'Second', (31, 47))]:
        args = [n('INTEGER_LITERAL', value=v) for v in values]
        if builder == 'Second':
            args = [f15_builder_call(builder, 'buildExpression', arg) for arg in args]
        result = f15_builder_call(builder, 'buildBlock', *args)
        if builder == 'Second':
            result = f15_builder_call(builder, 'buildFinalResult', result)
        body = f02_child(f02_child(root, 'AST_FUNC_DECL', name), 'AST_BLOCK')
        f15_assert_composition(body, n('BLOCK', n('EXPR_STMT', result)), root)


def test_nested_closures_and_untransformed_bodies(f15_probe):
    # All arms start fresh with identical expressions. Only the annotation or
    # the declared block-combining method differs from the live baseline.
    for annotated, has_block in [(True, True), (False, True), (True, False)]:
        methods = (' static func buildBlock(_ items: Int...) -> Int { return 0 }\n'
                   if has_block else '')
        annotation = '@Layers ' if annotated else '@discardableResult '
        source = (
            f'@resultBuilder struct Layers {{\n{methods}}}\n'
            'func wrap(_ make: () -> Int) -> Int { return make() }\n'
            f'{annotation}func assembled() -> Int {{\n'
            ' 13\n wrap { 5; wrap { 9; 2 }; 6 }\n 21\n}\n'
        )
        root = f15_probe(source)['root']
        body = f02_child(f02_child(root, 'AST_FUNC_DECL', 'assembled'), 'AST_BLOCK')

        if annotated and has_block:
            # Explicit expected levels: their distinct contents make outer-only
            # rewriting and reuse of one closure's result observable.
            inner = f15_builder_call(
                'Layers', 'buildBlock', n('INTEGER_LITERAL', value=9),
                n('INTEGER_LITERAL', value=2))
            middle = f15_builder_call(
                'Layers', 'buildBlock', n('INTEGER_LITERAL', value=5),
                n('CALL_EXPR', n('IDENT_EXPR', token='wrap'),
                  n('CLOSURE_EXPR', n('EXPR_STMT', inner))),
                n('INTEGER_LITERAL', value=6))
            result = f15_builder_call(
                'Layers', 'buildBlock', n('INTEGER_LITERAL', value=13),
                n('CALL_EXPR', n('IDENT_EXPR', token='wrap'),
                  n('CLOSURE_EXPR', n('EXPR_STMT', middle))),
                n('INTEGER_LITERAL', value=21))
            expected = n('BLOCK', n('EXPR_STMT', result))
        else:
            # Positive preserved-state assertions, not just absence of calls.
            inner = n('CLOSURE_EXPR', n('EXPR_STMT', n('INTEGER_LITERAL', value=9)),
                      n('EXPR_STMT', n('INTEGER_LITERAL', value=2)))
            middle = n('CLOSURE_EXPR', n('EXPR_STMT', n('INTEGER_LITERAL', value=5)),
                       n('EXPR_STMT', n('CALL_EXPR', n('IDENT_EXPR', token='wrap'), inner)),
                       n('EXPR_STMT', n('INTEGER_LITERAL', value=6)))
            expected = n('BLOCK', n('EXPR_STMT', n('INTEGER_LITERAL', value=13)),
                         n('EXPR_STMT', n('CALL_EXPR', n('IDENT_EXPR', token='wrap'), middle)),
                         n('EXPR_STMT', n('INTEGER_LITERAL', value=21)))
        if annotated and has_block:
            f15_assert_composition(body, expected, root)
        else:
            f02_assert_tree(body, expected)

    source = ('@resultBuilder struct Layers { static func buildBlock(_ x: Int...) -> Int { return 0 } }\n'
              'func wrap(_ make: () -> Int) -> Int { return make() }\n'
              '@Layers func nested() -> Int { 1 + wrap { 7; 12 } }\n')
    root = f15_probe(source)['root']
    inner = f15_builder_call('Layers', 'buildBlock', n('INTEGER_LITERAL', value=7),
                            n('INTEGER_LITERAL', value=12))
    result = f15_builder_call('Layers', 'buildBlock',
        n('BINARY_EXPR', n('INTEGER_LITERAL', value=1),
          n('CALL_EXPR', n('IDENT_EXPR', token='wrap'),
            n('CLOSURE_EXPR', n('EXPR_STMT', inner))), op='+'))
    body = f02_child(f02_child(root, 'AST_FUNC_DECL', 'nested'), 'AST_BLOCK')
    f15_assert_composition(body, n('BLOCK', n('EXPR_STMT', result)), root)
