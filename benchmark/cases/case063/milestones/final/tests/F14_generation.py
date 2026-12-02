# feature: F14
import ctypes as C
import json
import os
import shutil

from F01_build import CLI, ROOT, Node, build, prepare_project, native_runtime
from F06_helpers import inspection_runtime
from _helpers import run_command, parse_sexpression


def make_parser(tmp_path, rules, *options, declarations=''):
    tmp_path.mkdir(parents=True)
    grammar = tmp_path / 'grammar.js'
    grammar.write_text("module.exports = grammar({name: 'probe', " + declarations + " rules: {" + rules + "}});\n")
    result = run_command(CLI, ['generate', '--output', str(tmp_path / 'src'), *options, str(grammar)], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return load_parser(tmp_path)


def load_parser(tmp_path, name='probe'):
    output = tmp_path / 'language.so'
    result = build(tmp_path, output)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    library = C.CDLL(str(output))
    language_fn = getattr(library, 'quorvex_' + name)
    language_fn.restype = C.c_void_p
    runtime = native_runtime()
    for name, args, ret in [
        ('ts_parser_new', [], C.c_void_p),
        ('ts_parser_set_language', [C.c_void_p, C.c_void_p], C.c_bool),
        ('ts_parser_parse_string', [C.c_void_p, C.c_void_p, C.c_char_p, C.c_uint32], C.c_void_p),
        ('ts_tree_root_node', [C.c_void_p], Node),
        ('ts_node_has_error', [Node], C.c_bool),
        ('ts_node_string', [Node], C.c_void_p),
        ('ts_tree_delete', [C.c_void_p], None),
        ('ts_parser_delete', [C.c_void_p], None),
        ('ts_language_abi_version', [C.c_void_p], C.c_uint32),
    ]:
        fn = getattr(runtime, name)
        fn.argtypes, fn.restype = args, ret
    language = language_fn()
    parser = runtime.ts_parser_new()
    assert runtime.ts_parser_set_language(parser, language)
    return runtime, library, language, parser


def parse(runtime, parser, source):
    data = source.encode()
    tree = runtime.ts_parser_parse_string(parser, None, data, len(data))
    assert tree
    root = runtime.ts_tree_root_node(tree)
    error = runtime.ts_node_has_error(root)
    ptr = runtime.ts_node_string(root)
    assert ptr
    text = C.string_at(ptr).decode()
    libc = C.CDLL(None)
    libc.free.argtypes = [C.c_void_p]
    libc.free(ptr)
    runtime.ts_tree_delete(tree)
    return error, parse_sexpression(text)


def test_f14_t03(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'grammar', r'''
      document: $ => seq(choice('a', 'b'), optional($.item), repeat($.comma), repeat1($.digit)),
      item: $ => /[xy]+/,
      comma: $ => ',',
      digit: $ => /[0-9]/,
    ''')
    for source, expected in [('a1', '(document (digit))'), ('bxy,,23', '(document (item) (comma) (comma) (digit) (digit))'), ('ax9', '(document (item) (digit))')]:
        assert parse(runtime, parser, source) == (False, parse_sexpression(expected))
    for source in ('a', 'c1', 'b,'):
        assert parse(runtime, parser, source)[0]
    runtime.ts_parser_delete(parser)


def test_f14_t11(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'grammar', r'''
      document: $ => choice($.left, $.right, $.number),
      left: $ => prec.left(seq($.document, '+', $.document)),
      right: $ => prec.right(seq($.document, '^', $.document)),
      number: $ => /[0-9]/,
    ''')
    assert parse(runtime, parser, '1+2+3') == (False, parse_sexpression('(document (left (document (left (document (number)) (document (number)))) (document (number))))'))
    assert parse(runtime, parser, '1^2^3') == (False, parse_sexpression('(document (right (document (number)) (document (right (document (number)) (document (number))))))'))
    runtime.ts_parser_delete(parser)


def test_f14_t19(tmp_path):
    for index, (options, version) in enumerate((((), 15), (('--abi', '14'), 14), (('--abi', '15'), 15))):
        runtime, library, language, parser = make_parser(tmp_path / str(index), "document: $ => 'ok',", *options)
        assert runtime.ts_language_abi_version(language) == version
        assert parse(runtime, parser, 'ok') == (False, parse_sexpression('(document)'))
        runtime.ts_parser_delete(parser)
    for version in ('13', '16'):
        project = tmp_path / ('invalid' + version)
        project.mkdir()
        grammar = project / 'grammar.js'
        grammar.write_text("module.exports = grammar({name:'probe', rules:{document: $ => 'ok'}});\n")
        result = run_command(CLI, ['generate', '--abi', version, '--output', str(project / 'src'), str(grammar)], product_dir=ROOT, env=os.environ, timeout=120)
        assert result.returncode != 0 and result.stderr


def test_f14_t04(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'patterns', r'''
      document: $ => seq($.classed, $.grouped, $.unicode, $.property, $.folded, $.intersection, $.difference),
      classed: $ => /[a-c0-2]+/,
      grouped: $ => /(xy|z)+/,
      unicode: $ => /\u03bb+/,
      property: $ => /\p{Greek}+/,
      folded: $ => /abc/i,
      intersection: $ => /[a-z&&[d-f]]+/,
      difference: $ => /[a-z--[m-z]]+/,
    ''')
    assert parse(runtime, parser, 'ab02 xyz λλ Ω ABC def abc') == (False, parse_sexpression('(document (classed) (grouped) (unicode) (property) (folded) (intersection) (difference))'))
    assert parse(runtime, parser, 'd xyz λλ Ω ABC def abc')[0]
    assert parse(runtime, parser, 'ab02 xyz λλ Ω ABC abc abc')[0]
    assert parse(runtime, parser, 'ab02 xyz λλ Ω ABC def xyz')[0]
    runtime.ts_parser_delete(parser)


def test_f14_t06(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'default', r'''
      document: $ => seq('start', $.joined, token.immediate('!')),
      joined: $ => token(seq('x', 'y')),
    ''')
    assert parse(runtime, parser, 'start \t\r\nxy!') == (False, parse_sexpression('(document (joined))'))
    assert parse(runtime, parser, 'start xy !')[0]
    assert parse(runtime, parser, 'start x y!')[0]
    runtime.ts_parser_delete(parser)
    runtime, library, language, parser = make_parser(tmp_path / 'extras', r'''
      document: $ => seq('a', 'b'), comment: $ => /#[a-z]+!/, 
    ''', declarations='extras: $ => [$.comment],')
    assert parse(runtime, parser, 'a#note!b') == (False, parse_sexpression('(document (comment))'))
    assert parse(runtime, parser, 'a b')[0]
    runtime.ts_parser_delete(parser)


def test_f14_t08(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'words', r'''
      document: $ => choice($.statement, $.identifier),
      statement: $ => seq('if', '(', $.identifier, ')'),
      identifier: $ => /[a-z]+/,
    ''', declarations='word: $ => $.identifier,')
    assert parse(runtime, parser, 'if(x)') == (False, parse_sexpression('(document (statement (identifier)))'))
    assert parse(runtime, parser, 'iffy') == (False, parse_sexpression('(document (identifier))'))
    assert parse(runtime, parser, 'iffy(x)')[0]
    runtime.ts_parser_delete(parser)


def test_f14_t10(tmp_path):
    rules = r'''
      document: $ => choice($.number, $.add, $.multiply),
      add: $ => prec.left(PREC_ADD, seq($.document, '+', $.document)),
      multiply: $ => prec.left(PREC_MUL, seq($.document, '*', $.document)),
      number: $ => /[0-9]/,
    '''
    for index, (add, multiply, declarations) in enumerate((('0', '1', ''), ("'sum'", "'product'", "precedences: $ => [['product', 'sum']],"))):
        runtime, library, language, parser = make_parser(tmp_path / str(index), rules.replace('PREC_ADD', add).replace('PREC_MUL', multiply), declarations=declarations)
        assert parse(runtime, parser, '1+2*3') == (False, parse_sexpression('(document (add (document (number)) (document (multiply (document (number)) (document (number))))))'))
        runtime.ts_parser_delete(parser)

    for explicit, kind in [(-1, 'plain'), (1, 'explicit')]:
        default_rules = "document: $ => seq(choice($.plain, $.explicit), ';'), plain: $ => seq('x', optional('y')), explicit: $ => prec(" + str(explicit) + ", seq('x', optional('z'))),"
        runtime, library, language, parser = make_parser(tmp_path / f'default-{explicit}', default_rules)
        assert parse(runtime, parser, 'x;') == (False, ('document', (kind,)))
        runtime.ts_parser_delete(parser)


def test_f14_t15(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'shape', r'''
      document: $ => choice(seq($._hidden, $.inlined, $._value, field('label', alias($.word, $.renamed)), alias($.ending, 'marker')), seq('other', $.word, $.ending)),
      _hidden: $ => $.first,
      inlined: $ => $.second,
      _value: $ => choice($.third, $.fourth),
      first: $ => 'a', second: $ => 'b', third: $ => 'c', fourth: $ => 'd', word: $ => seq(/[xy]+/, ':'), ending: $ => seq('!', '?'),
    ''', declarations='inline: $ => [$.inlined], supertypes: $ => [$._value],')
    assert parse(runtime, parser, 'abcxy:!?') == (False, parse_sexpression('(document (first) (second) (third) label: (renamed))'))
    assert parse(runtime, parser, 'abdx:!?') == (False, parse_sexpression('(document (first) (second) (fourth) label: (renamed))'))
    runtime = inspection_runtime()
    tree = runtime.ts_parser_parse_string(parser, None, b'abcxy:!?', 8)
    assert tree
    root = runtime.ts_tree_root_node(tree)
    named = runtime.ts_node_child_by_field_name(root, b'label', 5)
    anonymous = runtime.ts_node_child(root, 4)
    assert (runtime.ts_node_type(named), runtime.ts_node_grammar_type(named), runtime.ts_node_is_named(named)) == (b'renamed', b'word', True)
    assert (runtime.ts_node_type(anonymous), runtime.ts_node_grammar_type(anonymous), runtime.ts_node_is_named(anonymous)) == (b'marker', b'ending', False)
    runtime.ts_tree_delete(tree)
    runtime.ts_parser_delete(parser)


def test_f14_t18(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'eof', r'''
      document: $ => choice(seq('end', $.ending), seq('end', eof(), 'after')),
      ending: $ => eof(),
    ''')
    assert parse(runtime, parser, 'end') == (False, parse_sexpression('(document (ending))'))
    assert parse(runtime, parser, 'endafter')[0]
    runtime.ts_node_named_child.argtypes = [Node, C.c_uint32]
    runtime.ts_node_named_child.restype = Node
    for name in ('ts_node_start_byte', 'ts_node_end_byte'):
        fn = getattr(runtime, name)
        fn.argtypes, fn.restype = [Node], C.c_uint32
    tree = runtime.ts_parser_parse_string(parser, None, b'end', 3)
    assert tree
    node = runtime.ts_node_named_child(runtime.ts_tree_root_node(tree), 0)
    assert (runtime.ts_node_start_byte(node), runtime.ts_node_end_byte(node)) == (3, 3)
    runtime.ts_tree_delete(tree)
    runtime.ts_parser_delete(parser)
    result = generate_input(tmp_path / 'invalid-eof', 'grammar.js',
                            "module.exports = grammar({name:'probe',rules:{document: $ => token(seq('end', eof()))}})")
    assert result.returncode != 0 and result.stderr


def generate_input(project, filename, content, *options):
    project.mkdir(parents=True, exist_ok=True)
    grammar = project / filename
    grammar.write_text(content)
    return run_command(CLI, ['generate', '--json-summary', '--output', str(project / 'src'), *options, str(grammar)], product_dir=ROOT, env=os.environ, timeout=120)


def test_f14_t01(tmp_path):
    body = "grammar({name:'probe', rules:{document: $ => seq('hello', $.word), word: $ => /[a-z]+/}})"
    for kind, prefix, suffix in [('cjs', 'module.exports = ', ';'), ('esm', 'export default ', ';')]:
        project = tmp_path / kind
        if kind == 'esm':
            project.mkdir()
            (project / 'package.json').write_text('{"type":"module"}')
        result = generate_input(project, 'grammar.js', prefix + body + suffix)
        assert result.returncode == 0, result.stderr
        runtime, library, language, parser = load_parser(project)
        assert parse(runtime, parser, 'hello world') == (False, parse_sexpression('(document (word))'))
        assert parse(runtime, parser, 'hello 123')[0]
        runtime.ts_parser_delete(parser)
    source = (tmp_path / 'cjs/src/grammar.json').read_text()
    project = tmp_path / 'json'
    result = generate_input(project, 'grammar.json', source, '--js-runtime', '/nonexistent/runtime')
    assert result.returncode == 0, result.stderr
    shutil.copy(project / 'grammar.json', project / 'src/grammar.json')
    runtime, library, language, parser = load_parser(project)
    assert parse(runtime, parser, 'hello world') == (False, parse_sexpression('(document (word))'))
    assert parse(runtime, parser, 'hello 123')[0]
    runtime.ts_parser_delete(parser)


def test_f14_t02(tmp_path):
    good = generate_input(tmp_path / 'good', 'grammar.js', "module.exports = grammar({name:'probe',rules:{document: $ => 'ok'}})")
    assert good.returncode == 0
    assert json.loads(good.stderr)['error'] is None
    for name, filename, content in [('evaluation', 'grammar.js', 'throw new Error("failed")'), ('json', 'grammar.json', '{')]:
        result = generate_input(tmp_path / name, filename, content)
        assert result.returncode != 0
        assert result.stderr
    result = run_command(CLI, ['generate', '--json-summary', str(tmp_path / 'missing.json')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode != 0
    assert json.loads(result.stderr)['error'] is not None


def test_f14_t05(tmp_path):
    for index, pattern in enumerate((r'(?=a)a', r'(?!a)b', r'(?<=a)b', r'(?<!a)b', r'(a)\1', r'^a', r'a$')):
        content = "module.exports = grammar({name:'probe',rules:{document: $ => token(new RustRegex(" + json.dumps(pattern) + "))}})"
        result = generate_input(tmp_path / str(index), 'grammar.js', content)
        assert result.returncode != 0, pattern
        assert json.loads(result.stderr)['error'] is not None


def test_f14_t13(tmp_path):
    cases = [
        ('undefined', "document: $ => $.missing,", ''),
        ('inline', "document: $ => $.loop, loop: $ => choice('x', seq('a', $.loop)),", 'inline: $ => [$.loop],'),
        ('extra', "document: $ => 'x', blank: $ => optional('z'),", 'extras: $ => [$.blank],'),
        ('conflict', "document: $ => choice($.first_reading, $.second_reading), first_reading: $ => seq('x', optional('y')), second_reading: $ => seq('x', optional('z')),", ''),
    ]
    for name, rules, declarations in cases:
        result = generate_input(tmp_path / name, 'grammar.js', "module.exports = grammar({name:'probe'," + declarations + 'rules:{' + rules + '}})')
        assert result.returncode != 0, name
        if name == 'undefined':
            assert result.stderr
        else:
            error = json.loads(result.stderr)['error']
            assert error is not None
            if name == 'conflict':
                assert {'first_reading', 'second_reading'} <= json_strings(error), error


def json_strings(value):
    if isinstance(value, str):
        return {value}
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return set().union(*(json_strings(item) for item in items))


def test_f14_t14(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'empty', "document: $ => optional('x'), unused: $ => optional('y'),")
    assert parse(runtime, parser, '') == (False, parse_sexpression('(document)'))
    runtime.ts_parser_delete(parser)
    runtime, library, language, parser = make_parser(tmp_path / 'end', "document: $ => $.ending, ending: $ => choice('x', eof()),")
    assert parse(runtime, parser, '') == (False, parse_sexpression('(document (ending))'))
    runtime.ts_parser_delete(parser)
    result = generate_input(tmp_path / 'invalid', 'grammar.js', "module.exports = grammar({name:'probe',rules:{document: $ => $.empty, empty: $ => optional('x')}})")
    assert result.returncode != 0
    assert json.loads(result.stderr)['error'] is not None


def test_f14_t20(tmp_path):
    declaration = "word: $ => $.identifier, reserved: {global: $ => [ITEM]},"
    rules = "document: $ => choice('if', $.identifier), identifier: $ => /[a-z]+/, other: $ => seq('a', 'b'), unused: $ => 'unused',"
    good = generate_input(tmp_path / 'good', 'grammar.js', "module.exports = grammar({name:'probe'," + declaration.replace('ITEM', "'if'") + 'rules:{' + rules + '}})')
    assert good.returncode == 0, good.stderr
    for name, item in [('undefined', '$.missing')]:
        result = generate_input(tmp_path / name, 'grammar.js', "module.exports = grammar({name:'probe'," + declaration.replace('ITEM', item) + 'rules:{' + rules + '}})')
        assert result.returncode != 0, name
        if name == 'undefined':
            assert result.stderr
        else:
            assert json.loads(result.stderr)['error'] is not None


def test_f14_t07(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'tokens', r'''
      document: $ => repeat(choice($.high, $.long, $.literal, $.pattern, $.early, $.late)),
      high: $ => token(prec(1, /ab/)), long: $ => /abc/,
      literal: $ => 'if', pattern: $ => /[a-z]+/,
      early: $ => /[0-9]+/, late: $ => /[0-9][0-9]?/,
    ''')
    assert parse(runtime, parser, 'ab') == (False, parse_sexpression('(document (high))'))
    assert parse(runtime, parser, 'abc') == (False, parse_sexpression('(document (high) (pattern))'))
    assert parse(runtime, parser, 'if') == (False, parse_sexpression('(document (literal))'))
    assert parse(runtime, parser, 'ifx') == (False, parse_sexpression('(document (pattern))'))
    assert parse(runtime, parser, '42') == (False, parse_sexpression('(document (early))'))
    runtime.ts_parser_delete(parser)


def test_f14_t09(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'reserved', r'''
      document: $ => choice(seq('global', $.identifier), seq('local', reserved('local', $.identifier)), seq('free', reserved('empty', $.identifier)), 'if', 'while'),
      identifier: $ => /[a-z]+/,
    ''', declarations="word: $ => $.identifier, reserved: {baseline: $ => ['if'], local: $ => ['while'], empty: $ => []},")
    for source in ('global while', 'local if', 'free if', 'free while'):
        assert not parse(runtime, parser, source)[0], source
    for source in ('global if', 'local while'):
        assert parse(runtime, parser, source)[0], source
    runtime.ts_parser_delete(parser)


def test_f14_t12(tmp_path):
    runtime, library, language, parser = make_parser(tmp_path / 'dynamic', r'''
      document: $ => choice($.declaration, $.expression),
      expression: $ => choice(prec.left(seq($.expression, '*', $.expression)), $.identifier),
      declaration: $ => seq($.type, $.declarator),
      declarator: $ => prec.dynamic(1, seq('*', $.identifier)),
      type: $ => $.identifier, identifier: $ => /[a-z]+/,
    ''', declarations='conflicts: $ => [[$.expression, $.type]],')
    assert parse(runtime, parser, 'a*b') == (False, parse_sexpression('(document (declaration (type (identifier)) (declarator (identifier))))'))
    runtime.ts_parser_delete(parser)
    runtime, library, language, parser = make_parser(tmp_path / 'totals', r'''
      document: $ => choice($.a, $.b),
      a: $ => seq($.atom, $.atom),
      atom: $ => prec.dynamic(2, 'x'),
      b: $ => prec.dynamic(3, seq('x', 'x')),
    ''', declarations='conflicts: $ => [[$.atom, $.b]],')
    assert parse(runtime, parser, 'xx') == (False, parse_sexpression('(document (a (atom) (atom)))'))
    runtime.ts_parser_delete(parser)


def test_f14_t16(tmp_path):
    project = tmp_path / 'inherit'
    project.mkdir()
    (project / 'base.js').write_text("module.exports = grammar({name:'base', extras: $ => [/ +/], rules:{document: $ => seq($.kept, $.changed), kept: $ => 'a', changed: $ => 'b'}})")
    (project / 'grammar.js').write_text("const base = require('./base'); module.exports = grammar(base, {name:'probe', rules:{changed: ($, previous) => choice(previous, 'c')}})")
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr
    runtime, library, language, parser = load_parser(project)
    for source in ('a b', 'a c'):
        assert parse(runtime, parser, source) == (False, parse_sexpression('(document (kept) (changed))'))
    assert parse(runtime, parser, 'a\tc')[0]
    runtime.ts_parser_delete(parser)


def test_f14_t17(tmp_path):
    project = prepare_project(tmp_path)
    runtime, library, language, parser = load_parser(project, 'external_tokens')
    assert parse(runtime, parser, 'x + %(nested (text))') == (False, parse_sexpression('(expression (sum (expression (identifier)) (expression (string))))'))
    assert parse(runtime, parser, '%(a #{x} b)') == (False, parse_sexpression('(expression (string (expression (identifier))))'))
    runtime.ts_parser_delete(parser)
