# feature: F15
import json

from F14_generation import generate_input, load_parser, parse
from _helpers import parse_sexpression


def generate(project, rules, declarations='', *options):
    source = "module.exports = grammar({name:'probe'," + declarations + 'rules:{' + rules + '}})'
    result = generate_input(project, 'grammar.js', source, *options)
    return result


def descriptions(project):
    return json.loads((project / 'src' / 'node-types.json').read_text())


def identities(items):
    return {(item['type'], item['named']) for item in items}


def entry(items, name, named=True):
    matches = [item for item in items if (item['type'], item['named']) == (name, named)]
    assert len(matches) == 1
    return matches[0]


def test_f15_t01(tmp_path):
    result = generate(tmp_path, "document: $ => seq('same', alias($.word, $.same), alias($.number, 'number_alias')), word: $ => /[a-z]+/, number: $ => /[0-9]+/,")
    assert result.returncode == 0, result.stderr
    items = descriptions(tmp_path)
    pairs = [(item['type'], item['named']) for item in items]
    assert len(pairs) == len(set(pairs))
    assert set(pairs) == {('document', True), ('same', False), ('same', True), ('number_alias', False)}


def test_f15_t02(tmp_path):
    result = generate(tmp_path, "document: $ => seq(field('one', $.a), optional(field('maybe', $.b)), repeat1(field('many', $.c)), optional($.d), repeat1($.e)), a: $ => 'a', b: $ => 'b', c: $ => 'c', d: $ => 'd', e: $ => 'e',")
    assert result.returncode == 0, result.stderr
    node = entry(descriptions(tmp_path), 'document')
    for field, required, multiple, kind in [('one', True, False, 'a'), ('maybe', False, False, 'b'), ('many', True, True, 'c')]:
        value = node['fields'][field]
        assert (value['required'], value['multiple']) == (required, multiple)
        assert identities(value['types']) == {(kind, True)}
    children = node['children']
    assert (children['required'], children['multiple']) == (True, True)
    assert identities(children['types']) == {('d', True), ('e', True)}
    other = tmp_path / 'optional'
    result = generate(other, "document: $ => seq('start', optional($.item)), item: $ => 'item',")
    assert result.returncode == 0, result.stderr
    children = entry(descriptions(other), 'document')['children']
    assert (children['required'], children['multiple']) == (False, False)
    assert identities(children['types']) == {('item', True)}


def test_f15_t03(tmp_path):
    result = generate(tmp_path, "document: $ => seq($._value, $._inline), _value: $ => choice($.a, $.b), _inline: $ => $.c, a: $ => 'a', b: $ => 'b', c: $ => 'c',", "supertypes: $ => [$._value, $._inline], inline: $ => [$._inline],")
    assert result.returncode == 0, result.stderr
    items = descriptions(tmp_path)
    assert identities(entry(items, '_value')['subtypes']) == {('a', True), ('b', True)}
    assert ('_inline', True) not in identities(items)
    assert {('document', True), ('a', True), ('b', True), ('c', True)} <= identities(items)
    runtime, library, language, parser = load_parser(tmp_path)
    assert parse(runtime, parser, 'ac') == (False, parse_sexpression('(document (a) (c))'))
    assert parse(runtime, parser, 'bc') == (False, parse_sexpression('(document (b) (c))'))
    runtime.ts_parser_delete(parser)


def test_f15_t04(tmp_path):
    declaration = 'supertypes: $ => [$._value],'
    good = generate(tmp_path / 'good', "document: $ => $._value, _value: $ => choice($.a, $.b), a: $ => 'a', b: $ => 'b',", declaration)
    assert good.returncode == 0, good.stderr
    assert identities(entry(descriptions(tmp_path / 'good'), '_value')['subtypes']) == {('a', True), ('b', True)}
    bad = generate(tmp_path / 'bad', "document: $ => $._value, _value: $ => choice($._pair, $.c), _pair: $ => seq($.a, $.b), a: $ => 'a', b: $ => 'b', c: $ => 'c',", declaration)
    assert bad.returncode != 0 and bad.stderr


def test_f15_t05(tmp_path):
    result = generate(tmp_path, "document: $ => seq(field('value', $._value), alias($.word, $.renamed)), _value: $ => choice($.a, $.b), a: $ => 'a', b: $ => 'b', word: $ => /[xy]+/,", 'supertypes: $ => [$._value],', '--no-parser')
    assert result.returncode == 0, result.stderr
    items = descriptions(tmp_path)
    assert ('renamed', True) in identities(items)
    assert identities(entry(items, '_value')['subtypes']) == {('a', True), ('b', True)}
    field = entry(items, 'document')['fields']['value']
    assert (field['required'], field['multiple']) == (True, False)
    # A supertype reference and its expanded alternatives describe the same
    # possible visible children. Resolve references before judging the kinds.
    by_identity = {(item['type'], item['named']): item for item in items}
    def visible_types(references, ancestors=frozenset()):
        result = set()
        for identity in identities(references):
            assert identity not in ancestors, 'Cyclic supertype description'
            description = by_identity[identity]
            if 'subtypes' in description:
                result.update(visible_types(description['subtypes'], ancestors | {identity}))
            else:
                result.add(identity)
        return result
    assert visible_types(field['types']) == {('a', True), ('b', True)}
    assert not (tmp_path / 'src' / 'parser.c').exists()
