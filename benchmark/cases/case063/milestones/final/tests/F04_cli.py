# feature: F04
from collections import Counter
import xml.etree.ElementTree as ET

from F03_selection import config, environment, invoke, project
from _helpers import parse_sexpression


def tree_prefix(output, count):
    """Read complete consecutive tree expressions before optional diagnostics."""
    text = output.decode() if isinstance(output, bytes) else output
    position, trees = 0, []
    for _ in range(count):
        while position < len(text) and text[position].isspace(): position += 1
        assert position < len(text) and text[position] == '(', text[position:]
        start, depth, quoted, escaped = position, 0, False, False
        while position < len(text):
            char = text[position]
            position += 1
            if quoted:
                if escaped: escaped = False
                elif char == '\\': escaped = True
                elif char == '"': quoted = False
            elif char == '"': quoted = True
            elif char == '(': depth += 1
            elif char == ')':
                depth -= 1
                if depth == 0: break
        assert depth == 0 and not quoted, 'Incomplete tree expression'
        trees.append(parse_sexpression(text[start:position]))
    return trees


def test_f04_t07(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-parse', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    cfg = config(tmp_path, repo.parent)
    a, b = tmp_path / 'a.sample', tmp_path / 'b.sample'
    a.write_text('alpha')
    b.write_text('beta gamma')
    base = ['parse', '--no-ranges', '--config-path', str(cfg)]
    # Distinct input structures make a repeated first result observable.
    grammar = repo / 'grammar.js'
    grammar.write_text(grammar.read_text().replace('document: $ => $.sample', 'document: $ => repeat1($.sample)'))
    generated = invoke(['generate'], repo, env)
    assert generated.returncode == 0, generated.stderr.decode(errors='replace')
    expected = ('document', ('sample',))
    second = ('document', ('sample',), ('sample',))
    for source, tree in ((a, expected), (b, second)):
        result = invoke([*base, str(source)], repo, env)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        assert parse_sexpression(result.stdout) == tree
    for args in ([str(tmp_path / '*.sample')], ['--paths', str(tmp_path / 'paths.txt')]):
        (tmp_path / 'paths.txt').write_text(f'{a}\n{b}\n')
        result = invoke([*base, *args], repo, env)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        assert Counter(parse_sexpression(b'(' + result.stdout + b')')) == Counter([expected, second])
        xml_result = invoke(['parse', '--xml', '--config-path', str(cfg), *args], repo, env)
        assert xml_result.returncode == 0, xml_result.stderr.decode(errors='replace')
        root = ET.fromstring(xml_result.stdout)
        assert root.tag == 'sources'
        records = {}
        for record in root:
            assert record.tag == 'source' and len(record) == 1
            document = record[0]
            assert document.tag == 'document'
            assert all(leaf.tag == 'sample' and len(leaf) == 0 for leaf in document)
            name = record.attrib['name']
            assert len(document) == (1 if name == str(a) else 2)
            name = record.attrib['name']
            assert name not in records
            records[name] = [leaf.text for leaf in document]
        assert records == {str(a): ['alpha'], str(b): ['beta', 'gamma']}
    from _helpers import run_command
    from F01_build import CLI
    result = run_command(CLI, base, product_dir=repo, env=env, input=b'alpha')
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert parse_sexpression(result.stdout) == expected
    b.write_text('123')
    result = invoke([*base, str(a), str(b)], repo, env)
    assert result.returncode != 0
    forest = tree_prefix(result.stdout, 2)
    assert len(forest) == 2 and expected in forest
    erroneous = next(tree for tree in forest if tree != expected)
    def has_error(tree):
        return isinstance(tree, tuple) and (tree[:1] == ('ERROR',)
               or any(has_error(child) for child in tree[1:]))
    assert has_error(erroneous)
    missing = invoke([*base, str(tmp_path / 'missing.sample')], repo, env)
    assert missing.returncode != 0 and missing.stderr


def test_f04_t08(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-parse', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'input.sample'
    base = ['parse', '--no-ranges', '--config-path', str(cfg)]
    for data, options in [
        ('hello'.encode(), []),
        ('hello'.encode(), ['--encoding', 'utf8']),
        (b'\xff\xfe' + 'hello'.encode('utf-16-le'), []),
        ('hello'.encode('utf-16-le'), ['--encoding', 'utf16-le']),
    ]:
        source.write_bytes(data)
        result = invoke([*base, *options, str(source)], repo, env)
        assert result.returncode == 0, (data, options, result.stdout, result.stderr)
        assert parse_sexpression(result.stdout) == ('document', ('sample',))
