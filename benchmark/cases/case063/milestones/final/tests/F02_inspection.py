# feature: F02
from F02_helpers import language_fixture, symbol, symbols, parse, lookahead, collect

def test_f02_t01(tmp_path):
    r, lang, library = language_fixture(tmp_path)
    kinds = {r.ts_language_symbol_name(lang, i) for i in range(r.ts_language_symbol_count(lang))}
    assert {b'document', b'identifier', b'number', b'let', b'=', b';', b'_expression', b'_tail'} <= kinds
    for name, named, category in [(b'identifier', True, 0), (b'let', False, 1), (b'_expression', True, 2)]:
        ident = symbol(r, lang, name, named)
        assert ident and r.ts_language_symbol_name(lang, ident) == name
        assert r.ts_language_symbol_type(lang, ident) == category
    hidden = next(i for i in range(r.ts_language_symbol_count(lang)) if r.ts_language_symbol_name(lang, i) == b'_tail')
    assert r.ts_language_symbol_type(lang, hidden) == 3
    assert not symbol(r, lang, b'_tail')
    assert not symbol(r, lang, b'identifie')
    assert not r.ts_language_symbol_name(lang, r.ts_language_symbol_count(lang))
    fields = {r.ts_language_field_name_for_id(lang, i) for i in range(1, r.ts_language_field_count(lang) + 1)}
    assert fields == {b'item', b'value'}
    for name in fields:
        ident = r.ts_language_field_id_for_name(lang, name, len(name))
        assert ident and r.ts_language_field_name_for_id(lang, ident) == name
    assert not r.ts_language_field_id_for_name(lang, b'ite', 3)
    assert not r.ts_language_field_name_for_id(lang, r.ts_language_field_count(lang) + 1)


def test_f02_t02(tmp_path):
    for index, (abi, version) in enumerate([(14, '0.255.7'), (15, '0.255.0'), (15, '255.0.255')]):
        folder = tmp_path / str(index)
        folder.mkdir()
        r, lang, library = language_fixture(folder, abi, version)
        assert r.ts_language_abi_version(lang) == abi
        if abi == 15:
            assert r.ts_language_name(lang) == b'inspection'
            metadata = r.ts_language_metadata(lang).contents
            assert (metadata.major, metadata.minor, metadata.patch) == tuple(map(int, version.split('.')))
        else:
            assert not r.ts_language_name(lang)
            assert not r.ts_language_metadata(lang)


def test_f02_t03(tmp_path):
    r, lang, library = language_fixture(tmp_path)
    assert symbols(r, lang, r.ts_language_supertypes) == {b'_expression'}
    sup = symbol(r, lang, b'_expression')
    assert symbols(r, lang, r.ts_language_subtypes, sup) == {b'identifier', b'number'}
    assert symbols(r, lang, r.ts_language_subtypes, symbol(r, lang, b'document')) == set()


def test_f02_t04(tmp_path):
    r, lang, library = language_fixture(tmp_path)
    parser, tree, root = parse(r, lang)
    keyword = r.ts_node_child(root, 0)
    state = r.ts_node_next_parse_state(keyword)
    count = r.ts_language_state_count(lang)
    assert state < count
    assert not r.ts_lookahead_iterator_new(lang, count)
    it = lookahead(r, lang, state)
    first = collect(r, lang, it)
    assert b'identifier' in first
    assert not r.ts_lookahead_iterator_next(it)
    assert r.ts_lookahead_iterator_reset_state(it, state)
    assert collect(r, lang, it) == first
    assert not r.ts_lookahead_iterator_reset_state(it, count)
    r.ts_lookahead_iterator_delete(it)
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f02_t05(tmp_path):
    r, lang, library = language_fixture(tmp_path)
    parser, tree, root = parse(r, lang)
    node = r.ts_node_child(root, 1)
    grammar_id = r.ts_node_grammar_symbol(node)
    assert r.ts_language_symbol_name(lang, grammar_id) == b'identifier'
    assert r.ts_language_symbol_name(lang, r.ts_node_symbol(node)) == b'binding'
    state = r.ts_node_parse_state(node)
    next_state = r.ts_node_next_parse_state(node)
    assert next_state == r.ts_language_next_state(lang, state, grammar_id)
    it = lookahead(r, lang, next_state)
    assert b'=' in collect(r, lang, it)
    r.ts_lookahead_iterator_delete(it)
    r.ts_tree_delete(tree)
    # The same grammar kind in two positions has different continuations.
    # Global per-kind follow sets cannot represent these parsing contexts.
    source = b'let alpha = omega;'
    tree = r.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    root = r.ts_tree_root_node(tree)
    item, value = r.ts_node_child(root, 1), r.ts_node_child(root, 3)
    assert r.ts_node_grammar_symbol(item) == r.ts_node_grammar_symbol(value) == grammar_id
    for current, required, forbidden in [(item, b'=', b';'), (value, b';', b'=')]:
        before = r.ts_node_parse_state(current)
        after = r.ts_node_next_parse_state(current)
        assert after == r.ts_language_next_state(lang, before, grammar_id)
        it = lookahead(r, lang, after)
        try:
            available = collect(r, lang, it)
            assert required in available
            assert forbidden not in available
        finally:
            r.ts_lookahead_iterator_delete(it)
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)
