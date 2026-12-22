# feature: F07
"""Whole-module behavior through the public module API."""
from F01_helpers import f01_assert_tokens
from F02_helpers import f02_child, f02_expr_tree, f02_assert_tree, f02_node
from F06_helpers import f06_annotation_source
from F07_helpers import f07_probe, f07_assert_file, f07_typed_root, f07_ordered_files


def test_sibling_declarations_and_owned_per_file_results(f07_probe):
    files = [
        ('amber.swift', 'struct Amber {}\nfunc amberText() -> String { return "ready" }\n'
         'var berylView: Beryl\nlet berylResult = berylFlag()\n'),
        ('beryl.swift', 'struct Beryl {}\nfunc berylFlag() -> Bool { return true }\n'
         'var amberView: Amber\nlet amberResult = amberText()\n'),
    ]
    # Each direction includes both a sibling type and a sibling function.
    for ordered in (files, files[::-1]):
        observed = f07_probe(ordered)
        assert observed['add_status'] == [0, 0]
        assert observed['status'] == 0
        module = observed['module']
        assert module['errors'] == []
        assert module['file_count'] == 2
        for (filename, source), file in zip(ordered, f07_ordered_files(module, ordered)):
            f07_assert_file(file, filename, source)
            root = f07_typed_root(file)
            own, function, scalar, literal_kind, literal, other, variable, result, callee, result_type = (
                ('Amber', 'amberText', 'String', 'STRING_LIT', '"ready"', 'Beryl',
                 'berylView', 'berylResult', 'berylFlag', 'BOOL') if filename == 'amber.swift' else
                ('Beryl', 'berylFlag', 'Bool', 'KEYWORD', 'true', 'Amber',
                 'amberView', 'amberResult', 'amberText', 'STRING')
            )
            significant = [t for t in file['tokens'] if t['type'] not in
                           ('TOK_WHITESPACE', 'TOK_NEWLINE', 'TOK_COMMENT')]
            f01_assert_tokens(significant, source, [
                ('KEYWORD', 'struct'), ('IDENTIFIER', own), ('PUNCT', '{'), ('PUNCT', '}'),
                ('KEYWORD', 'func'), ('IDENTIFIER', function), ('PUNCT', '('), ('PUNCT', ')'),
                ('OPERATOR', '->'), ('IDENTIFIER', scalar), ('PUNCT', '{'),
                ('KEYWORD', 'return'), (literal_kind, literal), ('PUNCT', '}'),
                ('KEYWORD', 'var'), ('IDENTIFIER', variable), ('PUNCT', ':'), ('IDENTIFIER', other),
                ('KEYWORD', 'let'), ('IDENTIFIER', result), ('OPERATOR', '='),
                ('IDENTIFIER', callee), ('PUNCT', '('), ('PUNCT', ')'),
            ])
            assert len(root['children']) == 4
            f02_child(root, 'AST_STRUCT_DECL', own)
            f02_child(root, 'AST_FUNC_DECL', function)
            annotation = f02_child(root, 'AST_VAR_DECL', variable)
            assert annotation['type'] == ['NAMED', other]
            assert f02_child(annotation, 'AST_TYPE_IDENT')['type'] == ['NAMED', other]
            declaration = f02_child(root, 'AST_LET_DECL', result)
            assert declaration['type'] == [result_type]
            call = f02_child(declaration, 'AST_CALL_EXPR')
            assert call['type'] == [result_type]
            assert f02_child(call, 'AST_IDENT_EXPR')['token'] == callee
    declarations = [('class', 'RemoteClass'), ('enum', 'RemoteEnum'),
                    ('protocol', 'RemoteProtocol'), ('actor', 'RemoteActor')]
    use = ''.join(f'var value{i}: {name}\n' for i, (_, name) in enumerate(declarations))
    many = [('use.swift', use)] + [(name + '.swift', f'{kind} {name} {{}}\n')
                                   for kind, name in declarations]
    many.append(('alias.swift', 'typealias RemoteAlias = Int\n'))
    observed = f07_probe(many)
    assert observed['add_status'] == [0] * len(many)
    assert observed['status'] == 0 and observed['module']['errors'] == []
    files = f07_ordered_files(observed['module'], many)
    for (name, source), file in zip(many, files):
        f07_assert_file(file, name, source)
    for i, (_, name) in enumerate(declarations):
        assert f02_child(f07_typed_root(files[0]), 'AST_VAR_DECL', f'value{i}')['type'] == ['NAMED', name]
    source = 'let prefix = 31\0\nlet suffix = 62'
    counted = f07_probe([('owner.swift', 'struct Owner {}'), ('counted.swift', source)])
    assert counted['add_status'] == [0, 0]
    retained = f07_ordered_files(counted['module'], [('owner.swift', ''), ('counted.swift', '')])[1]
    assert retained['source'] == {'data': source, 'len': len(source), 'filename': 'counted.swift'}



def test_module_status_and_diagnostic_file_origins(f07_probe):
    names = ['AbsentFirst', 'AbsentSecond', 'AbsentThird']
    source, sites = f06_annotation_source(names)
    lines = source.splitlines(keepends=True)
    # Unique declarations across files; a leading blank line in the second
    # file makes wrong reuse of another file's coordinates observable.
    inputs = [('north/shared.swift', lines[0]), ('south/shared.swift', '\n' + ''.join(lines[1:]))]
    for declared in (False, True):
        declarations = 'struct Defined {}\n'
        if declared:
            declarations += ''.join(f'struct {name} {{}}\n' for name in names)
        files = [('declarations.swift', declarations), *inputs]
        observed = f07_probe(files)
        assert observed['add_status'] == [0, 0, 0]
        assert observed['status'] == (0 if declared else 1)
        module = observed['module']
        assert module['file_count'] == len(files)
        for (filename, text), file in zip(files, f07_ordered_files(module, files)):
            f07_assert_file(file, filename, text)
        ordered_files = f07_ordered_files(module, files)
        f02_child(ordered_files[0]['root'], 'AST_STRUCT_DECL', 'Defined')
        for index, name in enumerate(names):
            file = ordered_files[1 if index == 0 else 2]
            declaration = f02_child(f07_typed_root(file), 'AST_VAR_DECL', f'item{index}')
            annotation = f02_child(declaration, 'AST_TYPE_IDENT')
            assert annotation['token'] == name
            if declared:
                assert annotation['type'] == ['NAMED', name]
        if declared:
            assert module['errors'] == []
        else:
            expected = {('north/shared.swift' if line == 1 else 'south/shared.swift', line, col, end-start)
                        for line, col, start, end in sites}
            from F08_helpers import f08_assert_diagnostics
            expected_sites = [(filename, (line, col, 0, length))
                              for filename, line, col, length in expected]
            f08_assert_diagnostics(module['errors'], expected_sites, 'module')
            # D.phase/code/subject do not exist in the original API. The ledger
            # records that classification is unmeasured; free prose is not parsed.


def test_lifecycle_refusals_preserve_files_and_query_absence(f07_probe):
    files = [('number.swift', 'let number = 37\n'), ('flag.swift', 'var flag = false\n')]
    observed = f07_probe(files, mode='lifecycle')
    assert observed['missing_source'] != 0 and observed['missing_bytes'] != 0
    assert observed['empty_count'] == 0
    assert observed['empty_status'] < 0
    assert observed['vocab_before'] == observed['sdk_before'] == 0
    assert observed['add_status'] == [0, 0]
    assert observed['status'] == 0
    before = observed['module']
    assert before['file_count'] == 2
    assert before['errors'] == []
    for (filename, source), file in zip(files, f07_ordered_files(before, files)):
        f07_assert_file(file, filename, source)
    number = f02_child(f07_typed_root(f07_ordered_files(before, files)[0]), 'AST_LET_DECL', 'number')
    flag = f02_child(f07_typed_root(f07_ordered_files(before, files)[1]), 'AST_VAR_DECL', 'flag')
    assert number['type'] == ['INT']
    assert f02_child(number, 'AST_INTEGER_LITERAL')['value'] == 37
    assert flag['type'] == ['BOOL']
    assert f02_child(flag, 'AST_BOOL_LITERAL')['value'] == 0
    for operation in ('add_after', 'bytes_after', 'vocab_after', 'sdk_after'):
        assert observed[operation] != 0, (operation, observed)
    assert observed['repeat_status'] < 0
    assert observed['after'] == before
    assert observed['out_of_range'] == [
        {'name': None, 'source': None, 'tokens': None, 'token_count': 0, 'root': None, 'types': None},
        {'name': None, 'source': None, 'tokens': None, 'token_count': 0, 'root': None, 'types': None},
    ]
    diagnosed = f07_probe([('problem.swift', 'var absent: MissingType\n')], mode='lifecycle')
    assert diagnosed['add_status'] == [0] and diagnosed['status'] == 1
    assert diagnosed['module']['errors']
    for operation in ('add_after', 'bytes_after', 'vocab_after', 'sdk_after'):
        assert diagnosed[operation] != 0, (operation, diagnosed)
    assert diagnosed['repeat_status'] < 0
    assert diagnosed['after'] == diagnosed['module']



def test_entry_file_uses_first_executable_content(f07_probe):
    declarations = [
        ('main.swift', 'struct Header { var field: Int }\n'),
        ('functions.swift', 'func helper() { let local = 1 }\nimport Swift\n'
         'class Plain {}\nenum Choice {}\nprotocol Behavior {}\nactor Worker {}\n'
         'typealias Alias = Int\nextension Plain {}\n'),
    ]
    executable = [
        ('zeta.swift', '3 + 4\n'),
        ('constants.swift', 'let chosen = 6\n'),
        ('variables.swift', 'var chosen = false\n'),
        ('control.swift', 'if true { let local = 9 }\n'),
        # Loops and switches are top-level executable statements as well.
        ('loop.swift', 'for item in [1, 2] { let local = item }\n'),
        ('choice.swift', 'switch 1 { default: break }\n'),
    ]
    scenarios = [(declarations, None)]
    # Separate statement, constant and variable entry triggers, then the
    # ordering choice with two eligible files and a different first index.
    scenarios.extend(([*declarations, candidate], 2) for candidate in executable)
    scenarios.extend([
        ([declarations[0], executable[0], executable[1]], 1),
        ([executable[1], declarations[0], executable[0]], 0),
    ])
    for files, expected in scenarios:
        observed = f07_probe(files)
        assert observed['add_status'] == [0] * len(files)
        assert observed['status'] == 0
        module = observed['module']
        assert module['errors'] == []
        assert module['file_count'] == len(files)
        for (filename, source), file in zip(files, f07_ordered_files(module, files)):
            f07_assert_file(file, filename, source)
        if expected is None:
            assert module['entry'] == module['size_max']
        else:
            assert 0 <= module['entry'] < module['file_count']
            assert module['files'][module['entry']]['name'] == files[expected][0]


def test_bare_expression_results_remain_owned_by_module(f07_probe):
    expressions = ['31 + 7 * 2', '(11 - 4) / 7', 'lhsValue = rhsValue = 9',
                   'target(23)', 'flag ? 5 : 8', '[1, 6]']
    observed = f07_probe(mode='expressions', expressions=expressions)
    assert observed['added'] == observed['analyzed'] == 0
    assert observed['without_tokens'] == 53
    expected_tokens = [
        [('INTEGER_LIT', '31'), ('OPERATOR', '+'), ('INTEGER_LIT', '7'), ('OPERATOR', '*'), ('INTEGER_LIT', '2')],
        [('PUNCT', '('), ('INTEGER_LIT', '11'), ('OPERATOR', '-'), ('INTEGER_LIT', '4'), ('PUNCT', ')'), ('OPERATOR', '/'), ('INTEGER_LIT', '7')],
        [('IDENTIFIER', 'lhsValue'), ('OPERATOR', '='), ('IDENTIFIER', 'rhsValue'), ('OPERATOR', '='), ('INTEGER_LIT', '9')],
        [('IDENTIFIER', 'target'), ('PUNCT', '('), ('INTEGER_LIT', '23'), ('PUNCT', ')')],
        [('IDENTIFIER', 'flag'), ({'OPERATOR', 'PUNCT'}, '?'), ('INTEGER_LIT', '5'), ('PUNCT', ':'), ('INTEGER_LIT', '8')],
        [('PUNCT', '['), ('INTEGER_LIT', '1'), ('PUNCT', ','), ('INTEGER_LIT', '6'), ('PUNCT', ']')],
    ]
    for phase in ('immediate', 'retained'):
        results = observed[phase]
        assert len(results) == len(expressions)
        for result, source, expected in zip(results, expressions, expected_tokens):
            significant = [t for t in result['tokens'] if t['type'] not in
                           ('TOK_WHITESPACE', 'TOK_NEWLINE', 'TOK_COMMENT')]
            f01_assert_tokens(significant, source, expected)
        assert f02_expr_tree(results[0]['root']) == ('AST_BINARY_EXPR', '+', 31, ('AST_BINARY_EXPR', '*', 7, 2))
        assert f02_expr_tree(results[1]['root']) == ('AST_BINARY_EXPR', '/', ('AST_PAREN_EXPR', ('AST_BINARY_EXPR', '-', 11, 4)), 7)
        assert f02_expr_tree(results[2]['root']) == ('AST_ASSIGN_EXPR', '=', 'lhsValue', ('AST_ASSIGN_EXPR', '=', 'rhsValue', 9))
        f02_assert_tree(results[3]['root'], f02_node('CALL_EXPR',
            f02_node('IDENT_EXPR', token='target'), f02_node('INTEGER_LITERAL', value=23)))
        f02_assert_tree(results[4]['root'], f02_node('TERNARY_EXPR',
            f02_node('IDENT_EXPR', token='flag'), f02_node('INTEGER_LITERAL', value=5),
            f02_node('INTEGER_LITERAL', value=8)))
        f02_assert_tree(results[5]['root'], f02_node('ARRAY_LITERAL',
            f02_node('INTEGER_LITERAL', value=1), f02_node('INTEGER_LITERAL', value=6)))
