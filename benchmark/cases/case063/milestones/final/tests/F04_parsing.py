# feature: F04
import ctypes as C
import os
import shutil

from F04_helpers import Decode, Input, Options, Read, descendants, reader_input, source_language
from F01_build import CLI, FIXTURE, ROOT, build, prepare_project
from _helpers import run_command, parse_sexpression


def test_f04_t01(tmp_path):
    r, library, language = source_language(tmp_path)
    parser = r.ts_parser_new()
    source = b'alpha=one; beta=two;'
    assert not r.ts_parser_parse_string(parser, None, source, len(source))
    assert r.ts_parser_set_language(parser, language)
    tree = r.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    root = r.ts_tree_root_node(tree)
    assert not r.ts_node_has_error(root)
    assert [r.ts_node_type(n) for n in descendants(r, root)] == [b'document', b'statement', b'name', b'=', b'value', b';', b'statement', b'name', b'=', b'value', b';']
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)
    project = tmp_path / 'grammar'
    module = tmp_path / 'language.wasm'
    env = dict(os.environ, QUORVEX_WASI_SDK_PATH='/opt/wasi-sdk')
    result = run_command(CLI, ['build', '--wasm', '--output', str(module), str(project)], product_dir=ROOT, env=env, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    result = run_command('node', [str(FIXTURE / 'F04_binding_probe.mjs'), str(module)], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    expected = ('document', ('statement', ('name',), ('value',)), ('statement', ('name',), ('value',)))
    assert parse_sexpression(result.stdout) == expected
    probe = tmp_path / 'probe'
    (probe / 'src').mkdir(parents=True)
    shutil.copy(FIXTURE / 'F04_binding_probe.rs', probe / 'src/main.rs')
    (probe / 'Cargo.toml').write_text('''[package]
name = "parsing-probe"
version = "0.1.0"
edition = "2021"
[dependencies]
quorvex = { path = "/app/lib" }
quorvex-language = { path = "/app/crates/language" }
[build-dependencies]
cc = "1"
''')
    (probe / 'build.rs').write_text('''fn main() { cc::Build::new().include("../grammar/src").file("../grammar/src/parser.c").compile("source_probe"); }''')
    env = dict(os.environ, CARGO_HOME='/opt/cargo', CARGO_TARGET_DIR=str(probe / 'target'))
    result = run_command('cargo', ['run', '--offline', '--quiet', '--manifest-path', str(probe / 'Cargo.toml')], product_dir=ROOT, env=env, timeout=1200)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert parse_sexpression(result.stdout) == expected

def test_f04_t02(tmp_path):
    r, library, language = source_language(tmp_path, 'choice("é😀", "two")')
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, language)
    source = 'alpha=é😀;\nbeta=two;'.encode()
    requests, buffers = [], []
    lines = source.splitlines(keepends=True)
    @Read
    def read(_payload, offset, point, length):
        requests.append((offset, point.row, point.column))
        position = sum(map(len, lines[:point.row])) + point.column
        part = source[position:position + 4]
        length[0] = len(part)
        if not part:
            return None
        buffer = C.create_string_buffer(part)
        buffers.append(buffer)
        return C.addressof(buffer)
    input_ = Input(None, read, 0, Decode())
    tree = r.ts_parser_parse_with_options(parser, None, input_, Options(None, None))
    assert tree
    root = r.ts_tree_root_node(tree)
    assert not r.ts_node_has_error(root)
    assert [source[r.ts_node_start_byte(n):r.ts_node_end_byte(n)] for n in descendants(r, root) if r.ts_node_type(n) == b'value'] == ['é😀'.encode(), b'two']
    assert requests
    for offset, row, column in requests:
        prefix = source[:offset]
        assert 0 <= offset <= len(source)
        assert (row, column) == (prefix.count(b'\n'), len(prefix.rsplit(b'\n', 1)[-1]))
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f04_t03(tmp_path):
    r, library, language = source_language(tmp_path, '"é😀"')
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, language)
    for encoding, codec in [(0, 'utf-8'), (1, 'utf-16-le'), (2, 'utf-16-be')]:
        data = 'alpha=é😀;'.encode(codec)
        tree = r.ts_parser_parse_string_encoding(parser, None, data, len(data), encoding)
        assert tree
        root = r.ts_tree_root_node(tree)
        assert not r.ts_node_has_error(root)
        value, = [n for n in descendants(r, root) if r.ts_node_type(n) == b'value']
        assert data[r.ts_node_start_byte(value):r.ts_node_end_byte(value)].decode(codec) == 'é😀'
        r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f04_t04(tmp_path):
    r, library, language = source_language(tmp_path, '"é😀"')
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, language)
    source = b'alpha=xy;'
    @Decode
    def decode(data, length, point):
        if not length:
            return 0
        point[0] = {ord('x'): 0xE9, ord('y'): 0x1F600}.get(data[0], data[0])
        return 1
    input_, offsets, buffers = reader_input(source, 3, decode)
    tree = r.ts_parser_parse_with_options(parser, None, input_, Options(None, None))
    assert tree
    root = r.ts_tree_root_node(tree)
    assert not r.ts_node_has_error(root)
    value, = [n for n in descendants(r, root) if r.ts_node_type(n) == b'value']
    assert source[r.ts_node_start_byte(value):r.ts_node_end_byte(value)] == b'xy'
    r.ts_tree_delete(tree)
    # FP-04.04: changing the decoder changes the interpreted characters,
    # despite identical original bytes and original byte coordinates.
    @Decode
    def different(data, length, point):
        if not length:
            return 0
        point[0] = {ord('x'): 0xE9, ord('y'): 0x1F642}.get(data[0], data[0])
        return 1
    other, _, kept = reader_input(source, 3, different)
    tree = r.ts_parser_parse_with_options(parser, None, other, Options(None, None))
    assert tree and r.ts_node_has_error(r.ts_tree_root_node(tree))
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f04_t05(tmp_path):
    r, library, language = source_language(tmp_path)
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, language)
    for source, kind in [(b'alpha=one; @ beta=two;', 'error'), (b'alpha=one; beta=two', 'missing')]:
        tree = r.ts_parser_parse_string(parser, None, source, len(source))
        assert tree
        root = r.ts_tree_root_node(tree)
        nodes = list(descendants(r, root))
        assert r.ts_node_has_error(root)
        assert [source[r.ts_node_start_byte(n):r.ts_node_end_byte(n)] for n in nodes if r.ts_node_type(n) == b'value'] == [b'one', b'two']
        if kind == 'error':
            errors = [n for n in nodes if r.ts_node_is_error(n)]
            assert errors and any(b'@' in source[r.ts_node_start_byte(n):r.ts_node_end_byte(n)] for n in errors)
        else:
            missing = [n for n in nodes if r.ts_node_is_missing(n)]
            assert missing and all(r.ts_node_start_byte(n) == r.ts_node_end_byte(n) for n in missing)
            # FP-04.05: recovery represents the omitted final terminator.
            assert any(r.ts_node_type(n) == b';' and r.ts_node_start_byte(n) == len(source) for n in missing)
        r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f04_t06(tmp_path):
    fixture = tmp_path / 'native'
    fixture.mkdir()
    r, library, language = source_language(fixture)
    project = prepare_project(tmp_path)
    path = tmp_path / 'scanner.so'
    result = build(project, path)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    scanner = C.CDLL(str(path))
    scanner.quorvex_external_tokens.restype = C.c_void_p
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, scanner.quorvex_external_tokens())
    source = b'alpha + %(nested (content))'
    tree = r.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    root = r.ts_tree_root_node(tree)
    assert not r.ts_node_has_error(root)
    strings = [n for n in descendants(r, root) if r.ts_node_type(n) == b'string']
    assert len(strings) == 1
    assert source[r.ts_node_start_byte(strings[0]):r.ts_node_end_byte(strings[0])] == b'%(nested (content))'
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)

    grammar = project / 'grammar.js'
    grammar.write_text(r'''module.exports = grammar({name: 'external_tokens',
      externals: $ => [$._percent_string, $._percent_string_start, $._percent_string_end],
      rules: {expression: $ => choice($.string, $.ordinary),
              string: $ => $._percent_string, ordinary: $ => /%\([a-z]+\)/}});''')
    generated = run_command(CLI, ['generate', '--output', str(project / 'src'), str(grammar)],
                            product_dir=ROOT, env=os.environ, timeout=120)
    assert generated.returncode == 0, generated.stderr.decode(errors='replace')
    path = tmp_path / 'competition.so'
    built = build(project, path)
    assert built.returncode == 0, built.stderr.decode(errors='replace')
    competition = C.CDLL(str(path))
    competition.quorvex_external_tokens.restype = C.c_void_p
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, competition.quorvex_external_tokens())
    source = b'%(hello)'
    tree = r.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    root = r.ts_tree_root_node(tree)
    assert not r.ts_node_has_error(root)
    r.ts_node_is_named.argtypes, r.ts_node_is_named.restype = [type(root)], C.c_bool
    assert [(r.ts_node_type(n), r.ts_node_start_byte(n), r.ts_node_end_byte(n))
            for n in descendants(r, root) if r.ts_node_is_named(n)] == [
                (b'expression', 0, 8), (b'string', 0, 8)]
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)


def test_f04_t09(tmp_path):
    r, library, language = source_language(tmp_path, 'choice("é😀", "ok")')
    parser = r.ts_parser_new()
    assert r.ts_parser_set_language(parser, language)
    source = 'a=é😀;\nb=ok;'.encode()
    tree = r.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    root = r.ts_tree_root_node(tree)
    assert not r.ts_node_has_error(root)
    values = [n for n in descendants(r, root) if r.ts_node_type(n) == b'value']
    assert [(r.ts_node_start_byte(n), r.ts_node_end_byte(n)) for n in values] == [(2, 8), (12, 14)]
    assert [(r.ts_node_start_point(n).row, r.ts_node_start_point(n).column, r.ts_node_end_point(n).row, r.ts_node_end_point(n).column) for n in values] == [(0, 2, 0, 8), (1, 2, 1, 4)]
    r.ts_tree_delete(tree)
    r.ts_parser_delete(parser)
