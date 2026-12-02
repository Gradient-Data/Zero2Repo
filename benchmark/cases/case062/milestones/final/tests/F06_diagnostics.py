# feature: F06
"""Diagnostics and recovery through single-source public analysis.

Diagnostics use public locations and text. The suppression count is read only
from the documented summary form, never from diagnostic order or zero ranges.
"""
from F02_helpers import f02_child, f02_assert_tree, f02_node as N
from F06_helpers import (
    f06_probe, f06_annotation_source, f06_assert_annotation_sites,
)


def test_diagnostics_preserve_tree_and_report_source_locations(f06_probe):
    """F06.T01 / FP-06.01; checks reporting and source attribution, not message classification."""
    prefix = 'let intact = 47\n'
    # The first two pairs isolate lexical and syntax errors. Semantic errors
    # use an undeclared annotation; messages are observations, not classifiers.
    scenarios = [
        ('let broken = "unfinished', 'let broken = "unfinished"', 14),
        ('let broken = 8 + * 3\n', 'let broken = 8 + 3\n', 18),
        ('let broken = 8 - / 3\n', 'let broken = 8 - 3\n', 18),
        ('let broken = 8 + % 3\n', 'let broken = 8 + 3\n', 18),
        ('var broken: AbsentQuartz\n', 'struct AbsentQuartz {}\nvar broken: AbsentQuartz\n', 13),
    ]
    natures = {}
    for malformed, complete, column in scenarios:
        clean = f06_probe(prefix + complete)
        assert clean['errors'] == [], clean['errors']
        f02_assert_tree(f02_child(clean['root'], 'AST_LET_DECL', 'intact'),
                        N('LET_DECL', N('INTEGER_LITERAL', value=47), name='intact'))
        result = f06_probe(prefix + malformed)
        f02_assert_tree(f02_child(result['root'], 'AST_LET_DECL', 'intact'),
                        N('LET_DECL', N('INTEGER_LITERAL', value=47), name='intact'))
        located = [error for error in result['errors']
                   if error['line'] == 2 and (column <= error['col'] <= len(malformed.rstrip('\n')) + 1
                       if malformed.startswith('let broken = "') else
                       1 <= error['col'] <= len(malformed.rstrip('\n'))
                       if malformed.startswith('var ') else
                       1 <= error['col'] <= len(malformed.rstrip('\n')) + 1)]
        assert located, result['errors']
        assert all(isinstance(error['message'], str) and error['message']
                   for error in located), located
        natures[malformed] = {error['message'] for error in located}
    # Diagnostics identify the nature of the problem: an unterminated string,
    # a malformed operator expression and an undeclared annotation are three
    # different natures, so none may carry exactly another's messages. Only
    # inequality is checked; the wording is the implementation's.
    lexical, syntax, semantic = (natures[scenarios[i][0]] for i in (0, 1, 4))
    assert len({frozenset(lexical), frozenset(syntax), frozenset(semantic)}) == 3, natures


def test_recovery_retains_complete_declarations_and_function_body(f06_probe):
    """F06.T02 / FP-06.02; no assertion on private repaired-node choices."""
    prefix = 'let intact = 47\nstruct Cargo {}\n'
    for suffix in ['func unfinished(', 'struct Unfinished {', 'let unfinished =']:
        root = f06_probe(prefix + suffix)['root']
        f02_assert_tree(f02_child(root, 'AST_LET_DECL', 'intact'),
                        N('LET_DECL', N('INTEGER_LITERAL', value=47), name='intact'))
        f02_assert_tree(f02_child(root, 'AST_STRUCT_DECL', 'Cargo'),
                        N('STRUCT_DECL', N('BLOCK'), name='Cargo'))
    root = f06_probe('func kept() {\nlet local = 13\nreturn\n')['root']
    function = f02_child(root, 'AST_FUNC_DECL', 'kept')
    body = f02_child(function, 'AST_BLOCK')
    f02_assert_tree(f02_child(body, 'AST_LET_DECL', 'local'),
                    N('LET_DECL', N('INTEGER_LITERAL', value=13), name='local'))
    f02_child(body, 'AST_RETURN_STMT')
    source = 'let broken = 8 + * 3\nfunc next() -> Int { return 31 }\nlet tail = 29\nstruct Later {}\n'
    result = f06_probe(source)
    function = f02_child(result['root'], 'AST_FUNC_DECL', 'next')
    body = f02_child(function, 'AST_BLOCK')
    f02_assert_tree(f02_child(body, 'AST_RETURN_STMT'), N('RETURN_STMT', N('INTEGER_LITERAL', value=31)))
    assert result['errors'], 'Malformed operator expression must be diagnosed'
    f02_assert_tree(f02_child(result['root'], 'AST_LET_DECL', 'tail'),
                    N('LET_DECL', N('INTEGER_LITERAL', value=29), name='tail'))
    f02_assert_tree(f02_child(result['root'], 'AST_STRUCT_DECL', 'Later'),
                    N('STRUCT_DECL', N('BLOCK'), name='Later'))


def test_undeclared_annotations_have_independent_source_ranges(f06_probe):
    """F06.T03 / FP-06.03; no guessed code/subject fields from free text."""
    # Repeating a name at a different site catches de-duplication by name.
    names = ['AbsentQuartz', 'AbsentRiver', 'AbsentQuartz', 'No', 'absentLeaf', 'AbsentMeadow']
    source, sites = f06_annotation_source(names, contexts=[
        ('var item0: ', ''), ('let item1: ', ''), ('var item2: ', ''),
        ('var item3: [', ']'), ('func use(value: ', ') {}'),
        ('func make() -> ', ' { fatalError() }'),
    ])
    source += '// struct AbsentQuartz {}\nlet decoy = "struct AbsentRiver {}"\n'

    result = f06_probe(source)
    f06_assert_annotation_sites(result['errors'], sites)
    assert result['root'] is not None
    declarations = ''.join(f'struct {name} {{}}\n' for name in dict.fromkeys(names))
    resolved = f06_probe(declarations + source)
    assert resolved['errors'] == [], resolved['errors']
    assert resolved['root'] is not None
    for root in (result['root'], resolved['root']):
        for index in (0, 2):
            declaration = f02_child(root, 'AST_VAR_DECL', f'item{index}')
            assert f02_child(declaration, 'AST_TYPE_IDENT')['token'] == names[index]
        declaration = f02_child(root, 'AST_LET_DECL', 'item1')
        assert f02_child(declaration, 'AST_TYPE_IDENT')['token'] == names[1]


def test_semantic_diagnostic_capacity_preserves_independent_sites(f06_probe):
    """F06.T04 / FP-06.04, FP-06.03; individual capacity and the documented overflow summary."""
    # The complete below-limit list must correspond to distinct input sites.
    # The exact limit comes from FP-06.04, not from an internal capacity macro.
    for count in (200, 99999, 100003, 100007):
        source, sites = f06_annotation_source(['AbsentQuartz'] * count, scoped=True)
        if count == 200:
            errors = f06_probe(source, read_tree=False)['errors']
            f06_assert_annotation_sites(errors, sites)
        elif count > 99999:
            import re
            errors = f06_probe(source, read_tree=False)['errors']
            summaries = [e for e in errors if e['message'].startswith('... and ')]
            assert len(summaries) == 1, summaries
            match = re.fullmatch(r'\.\.\. and ([0-9]+) (.+)', summaries[0]['message'])
            assert match, summaries[0]
            individual = [e for e in errors if e not in summaries]
            assert len(individual) == 99999
            assert len(errors) == 100000
            assert int(match[1]) == count - len(individual)
            lines = {e['line'] for e in individual}
            assert len(lines) == len(individual)
            retained = {site: name for site, name in sites.items() if site[0] in lines}
            f06_assert_annotation_sites(individual, retained)
        else:
            # Extra lexical/syntax diagnostics must not consume the semantic
            # budget. Source coordinates identify the input sites; they do not
            # stand in for the unavailable diagnostic phase/code fields.
            next_line = source.count('\n') + 1
            mixed = source + 'let broken = 8 + * 3\nlet text = "unfinished'
            errors = f06_probe(mixed, read_tree=False)['errors']
            annotation_errors = [e for e in errors if e['line'] < next_line]
            f06_assert_annotation_sites(annotation_errors, sites)
            for line, col in [(next_line, 18), (next_line + 1, 12)]:
                located = [e for e in errors if e['line'] == line and
                           (col <= e['col'] <= len('let text = "unfinished') + 1
                            if line == next_line + 1 else
                            1 <= e['col'] <= len('let broken = 8 + * 3') + 1)]
                assert located, (line, col)
                assert all(isinstance(e['message'], str) and e['message'] for e in located)

