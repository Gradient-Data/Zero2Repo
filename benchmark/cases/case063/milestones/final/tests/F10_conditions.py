# feature: F10
import ctypes as C
import os
import re
import shutil

import pytest

from F03_selection import config, environment, invoke, project
from F06_helpers import traversal_tree
from F09_ranges import query_api, run_matches
from F01_build import CLI, FIXTURE, ROOT
from _helpers import run_command


@pytest.fixture(scope='session')
def predicate_consumers(tmp_path_factory):
    project = tmp_path_factory.mktemp('predicate-consumers')
    shutil.copy(FIXTURE / 'F09_grammar.js', project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    module = project / 'language.wasm'
    env = dict(os.environ, QUORVEX_WASI_SDK_PATH='/opt/wasi-sdk')
    result = run_command(CLI, ['build', '--wasm', '--output', str(module), str(project)], product_dir=ROOT, env=env, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    rust = project / 'probe'
    (rust / 'src').mkdir(parents=True)
    shutil.copy(FIXTURE / 'F10_probe.rs', rust / 'src/main.rs')
    (rust / 'Cargo.toml').write_text('''[package]
name = "predicate-probe"
version = "0.1.0"
edition = "2021"
[dependencies]
quorvex = { path = "/app/lib" }
quorvex-language = { path = "/app/crates/language" }
streaming-iterator = "0.1.9"
[build-dependencies]
cc = "1"
''')
    (rust / 'build.rs').write_text('''fn main() { cc::Build::new().include("../src").file("../src/parser.c").compile("traversal"); }''')
    rust_env = dict(os.environ, CARGO_HOME='/opt/cargo', CARGO_TARGET_DIR=str(rust / 'target'))
    result = run_command('cargo', ['build', '--offline', '--quiet', '--manifest-path', str(rust / 'Cargo.toml')], product_dir=ROOT, env=rust_env, timeout=1200)
    assert result.returncode == 0, result.stderr.decode(errors='replace')

    def run(scenario):
        for executable, args, run_env in [
            (rust / 'target/debug/predicate-probe', [scenario], rust_env),
            ('node', [str(FIXTURE / 'F10_web_probe.mjs'), str(module), scenario], os.environ),
        ]:
            result = run_command(executable, args, product_dir=ROOT, env=run_env, timeout=120)
            assert result.returncode == 0, result.stderr.decode(errors='replace')
    return run


class PredicateStep(C.Structure):
    _fields_ = [('type', C.c_int), ('value_id', C.c_uint32)]


def test_f10_t01(tmp_path):
    with traversal_tree(tmp_path, b'let alpha = 42;') as (r, language, _, _, root, _, _):
        query_api(r)
        r.ts_query_predicates_for_pattern.argtypes = [C.c_void_p, C.c_uint32, C.POINTER(C.c_uint32)]
        r.ts_query_predicates_for_pattern.restype = C.POINTER(PredicateStep)
        for name in ('capture_name', 'string_value'):
            fn = getattr(r, 'ts_query_' + name + '_for_id')
            fn.argtypes = [C.c_void_p, C.c_uint32, C.POINTER(C.c_uint32)]
            fn.restype = C.c_void_p
        text = b'((binding) @item (#eq? @item "other") (#set! "role" "name"))'
        offset, error = C.c_uint32(), C.c_int()
        query = r.ts_query_new(language, text, len(text), C.byref(offset), C.byref(error))
        assert query, (offset.value, error.value)
        cursor = r.ts_query_cursor_new()
        assert cursor
        try:
            count = C.c_uint32()
            steps = r.ts_query_predicates_for_pattern(query, 0, C.byref(count))
            observed = []
            for step in steps[:count.value]:
                if step.type == 0:
                    observed.append(None)
                else:
                    length = C.c_uint32()
                    fn = r.ts_query_capture_name_for_id if step.type == 1 else r.ts_query_string_value_for_id
                    value = fn(query, step.value_id, C.byref(length))
                    observed.append((step.type, C.string_at(value, length.value)))
            conditions, current = [], []
            for step in observed:
                if step is None:
                    conditions.append(tuple(current))
                    current = []
                else:
                    current.append(step)
            assert not current
            assert sorted(conditions) == sorted([
                ((2, b'eq?'), (1, b'item'), (2, b'other')),
                ((2, b'set!'), (2, b'role'), (2, b'name')),
            ])
            assert len(run_matches(r, query, cursor, root, capture_count=1)) == 1
        finally:
            r.ts_query_cursor_delete(cursor)
            r.ts_query_delete(query)


@pytest.fixture
def cli_query(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-sample', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'input.sample'
    query = tmp_path / 'query.scm'

    def run(value, condition):
        source.write_text(value)
        query.write_text('((sample) @word ' + condition + ')\n')
        result = invoke(['query', '--config-path', str(cfg), '--captures', str(query), str(source)], repo, env)
        return result

    return run


def captured(result):
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    records = result.stdout.decode().splitlines()[1:]
    values = []
    for record in records:
        match = re.fullmatch(r'\s*pattern:\s*\d+, capture: \d+ - word, start: \(\d+, \d+\), end: \(\d+, \d+\), text: `([^`]*)`', record)
        assert match, record
        values.append(match.group(1))
    return values


def test_f10_t02(cli_query, predicate_consumers):
    for condition, expected in [('#eq? @word "alpha"', ['alpha']),
                                ('#not-eq? @word "alpha"', []),
                                ('#eq? @word "beta"', []),
                                ('#not-eq? @word "beta"', ['alpha'])]:
        assert captured(cli_query('alpha', '(' + condition + ')')) == expected
    predicate_consumers('equality')


def test_f10_t03(cli_query, predicate_consumers):
    for condition, expected in [('#match? @word "ph"', ['alpha']),
                                ('#not-match? @word "ph"', []),
                                ('#match? @word "zz"', []),
                                ('#not-match? @word "zz"', ['alpha'])]:
        assert captured(cli_query('alpha', '(' + condition + ')')) == expected
    predicate_consumers('regex')


def test_f10_t04(cli_query, predicate_consumers):
    for condition, expected in [('#any-of? @word "beta" "alpha"', ['alpha']),
                                ('#not-any-of? @word "beta" "alpha"', []),
                                ('#any-of? @word "alph"', []),
                                ('#not-any-of? @word "alph"', ['alpha']),
                                ('#any-of? @word', []),
                                ('#not-any-of? @word', ['alpha'])]:
        assert captured(cli_query('alpha', '(' + condition + ')')) == expected
    predicate_consumers('membership')


def test_f10_t05(cli_query, predicate_consumers):
    assert captured(cli_query('alpha', '(#eq? @word "alpha")')) == ['alpha']
    for condition in ['#eq? @word', '#eq? @word "alpha" "extra"',
                      '#not-eq? "alpha" @word', '#match? @word',
                      '#match? @word "alpha" "extra"',
                      '#match? "alpha" "alpha"', '#not-match? @word @word',
                      '#any-of?', '#any-of? "alpha"', '#any-of? @word @word',
                      '#not-any-of? @word @word']:
        result = cli_query('alpha', '(' + condition + ')')
        assert result.returncode != 0
        assert result.stderr
    result = cli_query('alpha', '(#match? @word "[")')
    assert result.returncode != 0 and result.stderr
    predicate_consumers('invalid')


def test_f10_t06(cli_query, predicate_consumers):
    for condition in ['(#set! "role" "name")', '(#is? "local")',
                      '(#is-not? "external")', '(#custom? @word "value")']:
        assert captured(cli_query('alpha', condition)) == ['alpha']
    predicate_consumers('metadata')


def test_f10_t07(cli_query, predicate_consumers):
    for condition, expected in [
        ('(#eq? @word "alpha") (#match? @word "ph")', ['alpha']),
        ('(#eq? @word "alpha") (#match? @word "zz")', []),
        ('(#eq? @word "Alpha")', []),
        ('(#eq? @word " alpha ")', []),
    ]:
        assert captured(cli_query('alpha', condition)) == expected
    predicate_consumers('whole-text')
