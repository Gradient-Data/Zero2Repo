# feature: F16
import json

from F03_selection import environment, invoke, project
from _helpers import parse_sexpression


def case(name, source='hello', expected='(document (alpha))', attrs=()):
    return '================\n' + name + '\n' + ''.join(':' + a + '\n' for a in attrs) + '================\n' + source + '\n---\n' + expected + '\n\n'


def setup_project(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'quorvex-sample', [
        {'name': 'alpha', 'path': '.', 'scope': 'source.alpha', 'file-types': ['aa']},
    ])
    corpus = repo / 'test/corpus'
    corpus.mkdir(parents=True)
    return repo, corpus, env


def report(repo, env, *args):
    result = invoke(['test', '--json-summary', *args], repo, env)
    return result, json.loads(result.stdout)


def cases(nodes):
    found = []
    for node in nodes:
        if 'children' in node:
            found.extend(cases(node['children']))
        else:
            found.append(node)
    return found


def example_identity_and_source(content):
    """Read header identity, exact source and expectation using logical delimiters."""
    lines = content.splitlines(keepends=True)
    headers = [i for i, line in enumerate(lines) if set(line.rstrip('\r\n')) == {'='}]
    assert len(headers) == 2
    opening, closing = headers
    assert lines[opening].rstrip('\r\n') == lines[closing].rstrip('\r\n')
    identity = tuple(line.strip() for line in lines[opening + 1:closing] if line.strip())
    dividers = [i for i in range(closing + 1, len(lines))
                if set(lines[i].rstrip('\r\n')) == {'-'}]
    assert len(dividers) == 1
    source = ''.join(lines[closing + 1:dividers[0]])
    return identity, source.removesuffix('\n').removesuffix('\r'), ''.join(lines[dividers[0] + 1:])


def test_f16_t01(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    nested = corpus / 'nested'
    nested.mkdir()
    (nested / 'cases.txt').write_text(case('correct') + case('wrong', expected='(document (other))'))
    result, data = report(repo, env)
    assert result.returncode != 0
    assert {x['name']: x['outcome'] for x in cases(data['parse_results'])} == {'correct': 'Passed', 'wrong': 'Failed'}
    failure, = data['parse_failures']
    assert failure['name'] == 'wrong' and not failure['is_cst']
    assert parse_sexpression(failure['actual']) == ('document', ('alpha',))
    assert parse_sexpression(failure['expected']) == ('document', ('other',))
    grammar = repo / 'grammar.js'
    grammar.write_text("module.exports = grammar({name:'alpha',rules:{document: $ => $.assignment, assignment: $ => seq(field('key', $.identifier), '=', field('value', $.number)), identifier: $ => /[a-z]+/, number: $ => /[0-9]+/}});\n")
    generated = invoke(['generate', '--output', str(repo / 'src'), str(grammar)], repo, env)
    assert generated.returncode == 0, generated.stderr.decode()
    cst = ('0:0  - 0:11   document\n'
           '0:0  - 0:11     assignment\n'
           '0:0  - 0:5        key: identifier `value`\n'
           '0:6  - 0:7        "="\n'
           '0:8  - 0:11       value: number `321`')
    (nested / 'cases.txt').write_text(
        case('fields', source='value = 321', expected='(document (assignment key: (identifier) value: (number)))')
        + case('wrong field', source='value = 321', expected='(document (assignment value: (identifier) key: (number)))')
        + case('concrete', source='value = 321', expected=cst, attrs=('cst',))
        + case('wrong concrete', source='value = 321', expected=cst.replace('"="', '"+"'), attrs=('cst',)))
    result, data = report(repo, env, '--rebuild')
    assert result.returncode != 0
    assert {x['name']: x['outcome'] for x in cases(data['parse_results'])} == {
        'fields': 'Passed', 'wrong field': 'Failed', 'concrete': 'Passed', 'wrong concrete': 'Failed'}
    failures = {x['name']: x for x in data['parse_failures']}
    assert not failures['wrong field']['is_cst']
    assert failures['wrong concrete']['is_cst']


def test_f16_t02(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    (corpus / 'one.txt').write_text(case('apple') + case('apricot'))
    (corpus / 'two.txt').write_text(case('berry'))
    for args, wanted in [((), {'apple', 'apricot', 'berry'}), (('--file-name', 'one.txt'), {'apple', 'apricot'}), (('--exclude', 'ap'), {'berry'}), (('--include', 'apple', '--exclude', 'apple'), {'apple'})]:
        result, data = report(repo, env, *args)
        assert result.returncode == 0
        assert {x['name'] for x in cases(data['parse_results']) if x['outcome'] == 'Passed'} == wanted


def test_f16_t03(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    (corpus / 'cases.txt').write_text(case('live') + case('skipped', attrs=('skip',)) + case('elsewhere', attrs=('platform(windows)',)) + case('error', source='123', expected='', attrs=('error',)) + case('stop', expected='(document (other))', attrs=('fail-fast',)) + case('later'))
    result, data = report(repo, env)
    assert result.returncode != 0
    outcomes = {x['name']: x['outcome'] for x in cases(data['parse_results'])}
    # Unexecuted cases may be omitted or explicitly reported as skipped.
    assert outcomes.pop('later', 'Skipped') == 'Skipped'
    assert outcomes == {'live': 'Passed', 'skipped': 'Skipped', 'elsewhere': 'Platform', 'error': 'Passed', 'stop': 'Failed'}
    result, data = report(repo, env, '--include', 'live|skipped|elsewhere')
    assert result.returncode == 0
    outcomes = {x['name']: x['outcome'] for x in cases(data['parse_results'])}
    for name in ('error', 'stop', 'later'):
        assert outcomes.pop(name, 'Skipped') == 'Skipped'
    assert not data['parse_failures']
    assert outcomes == {
        'live': 'Passed', 'skipped': 'Skipped', 'elsewhere': 'Platform'}
    (corpus / 'cases.txt').write_text(case('passing stop', attrs=('fail-fast',)) + case('after'))
    result, data = report(repo, env)
    assert result.returncode == 0
    assert {x['name']: x['outcome'] for x in cases(data['parse_results'])} == {
        'passing stop': 'Passed', 'after': 'Passed'}
    # An error annotation is judged by the presence of a parse error.
    (corpus / 'cases.txt').write_text(case('clean', source='hello', expected='', attrs=('error',)) + case('after'))
    result, data = report(repo, env)
    assert result.returncode != 0
    assert {x['name']: x['outcome'] for x in cases(data['parse_results'])} == {
        'clean': 'Failed', 'after': 'Passed'}


def test_f16_t04(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'quorvex-pair', [
        {'name': 'zeta', 'path': 'zeta', 'scope': 'source.zeta', 'file-types': ['zz']},
        {'name': 'alpha', 'path': 'alpha', 'scope': 'source.alpha', 'file-types': ['aa']},
    ])
    corpus = repo / 'test/corpus'
    corpus.mkdir(parents=True)
    (corpus / 'cases.txt').write_text(case('default', expected='(document (zeta))') + case('explicit', expected='(document (alpha))', attrs=('language(alpha)',)) + case('both', expected='(document (zeta))', attrs=('language(zeta)', 'language(alpha)')))
    result, data = report(repo, env)
    assert result.returncode != 0
    outcomes = {x['name']: x['outcome'] for x in cases(data['parse_results'])}
    assert outcomes['explicit'] == 'Passed' and outcomes['default'] == 'Passed' and outcomes['both'] == 'Failed'
    failure, = data['parse_failures']
    assert failure['name'] == 'both'
    assert parse_sexpression(failure['actual']) == ('document', ('alpha',))


def test_f16_t05(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    path = corpus / 'cases.txt'
    source = ' \thello\n  \t'
    path.write_text(case('refresh', source=source, expected='(document (other))', attrs=('language(alpha)',)))
    result, data = report(repo, env, '--update')
    assert result.returncode == 0
    assert cases(data['parse_results'])[0]['outcome'] == 'Updated'
    content = path.read_text()
    # FP-16.04 retains the complete source and case identity, not a substring.
    identity, actual_source, expectation = example_identity_and_source(content)
    assert identity == ('refresh', ':language(alpha)')
    assert actual_source == source
    # Pin the written expectation independently of the next product test run.
    assert parse_sexpression(expectation) == ('document', ('alpha',))
    result, data = report(repo, env)
    assert result.returncode == 0 and cases(data['parse_results'])[0]['outcome'] == 'Passed'
    path.write_text(case('broken', source='123', expected='(document (other))'))
    before = path.read_text()
    result, data = report(repo, env, '--update')
    assert result.returncode != 0
    identity, actual_source, expectation = example_identity_and_source(path.read_text())
    assert parse_sexpression(expectation) == parse_sexpression(example_identity_and_source(before)[2])
    assert (identity, actual_source) == (('broken',), '123')
    grammar = repo / 'grammar.js'
    grammar.write_text("module.exports = grammar({name: 'alpha', rules: {document: $ => repeat($.statement), statement: $ => seq($.name, '=', $.value, ';'), name: $ => /[a-z]+/, value: $ => /[^;\\s]+/}});\n")
    generated = invoke(['generate', '--output', str(repo / 'src'), str(grammar)], repo, env)
    assert generated.returncode == 0, generated.stderr.decode()
    path.write_text(case('missing', source='alpha=one; beta=two', expected='(document (other))'))
    before = path.read_text()
    result, data = report(repo, env, '--update', '--rebuild')
    assert result.returncode != 0
    identity, actual_source, expectation = example_identity_and_source(path.read_text())
    assert parse_sexpression(expectation) == parse_sexpression(example_identity_and_source(before)[2])
    assert (identity, actual_source) == (('missing',), 'alpha=one; beta=two')
    failure, = data['parse_failures']
    assert failure['name'] == 'missing' and 'MISSING' in failure['actual']


def test_f16_t06(tmp_path):
    repo, corpus, env = setup_project(tmp_path)
    grammar = repo / 'grammar.js'
    grammar.write_text("module.exports = grammar({name: 'alpha', extras: $ => [/\\s/, $.comment], rules: {document: $ => repeat($.alpha), alpha: $ => /[a-z]+/, comment: $ => /#[^\\n]*/}});\n")
    generated = invoke(['generate', '--output', str(repo / 'src'), str(grammar)], repo, env)
    assert generated.returncode == 0, generated.stderr.decode()
    queries = repo / 'queries'
    queries.mkdir()
    (queries / 'highlights.scm').write_text('(alpha) @keyword\n')
    highlights = repo / 'test/highlight'
    highlights.mkdir()
    source = highlights / 'example.aa'
    source.write_text('hello\n# <- keyword\n')
    result, data = report(repo, env)
    assert result.returncode == 0, result.stderr.decode()
    item, = cases(data['highlight_results'])
    assert item['name'] == 'example.aa'
    assert item['outcome']['AssertionPassed']['assertion_count'] == 1
    source.write_text('hello\n# <- string\n')
    result, data = report(repo, env)
    assert result.returncode != 0
    item, = cases(data['highlight_results'])
    assert item['name'] == 'example.aa' and 'AssertionFailed' in item['outcome']
    source.write_text('hello   world\n#     ^ keyword\n')
    result, data = report(repo, env)
    assert result.returncode != 0
    item, = cases(data['highlight_results'])
    assert item['name'] == 'example.aa' and 'AssertionFailed' in item['outcome']
