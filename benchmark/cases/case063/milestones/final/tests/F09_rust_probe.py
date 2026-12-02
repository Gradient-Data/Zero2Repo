# feature: F09
import ctypes as C
import os
import shutil

import pytest

from F01_build import CLI, FIXTURE, ROOT
from F06_helpers import traversal_tree
from F09_ranges import query_api
from _helpers import run_command


@pytest.fixture(scope='session')
def rust_query_probe(tmp_path_factory):
    project = tmp_path_factory.mktemp('query-rust')
    shutil.copy(FIXTURE / 'F09_grammar.js', project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'grammar'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    (project / 'src').mkdir()
    shutil.copy(FIXTURE / 'F09_probe.rs', project / 'src' / 'main.rs')
    (project / 'Cargo.toml').write_text('''[package]
name = "query-probe"
version = "0.1.0"
edition = "2021"
[dependencies]
quorvex = { path = "/app/lib" }
quorvex-language = { path = "/app/crates/language" }
streaming-iterator = "0.1.9"
[build-dependencies]
cc = "1"
''')
    (project / 'build.rs').write_text('''fn main() {
    cc::Build::new().include("grammar").file("grammar/parser.c").compile("traversal");
}''')
    env = dict(os.environ, CARGO_HOME='/opt/cargo', CARGO_TARGET_DIR=str(project / 'target'))
    result = run_command('cargo', ['build', '--offline', '--quiet', '--manifest-path', str(project / 'Cargo.toml')], product_dir=ROOT, env=env, timeout=1200)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return project / 'target/debug/query-probe', env


def run_rust_query_scenario(rust_query_probe, scenario):
    executable, env = rust_query_probe
    result = run_command(executable, [scenario], product_dir=ROOT, env=env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_f09_t02(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't02')


def test_f09_t01(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't01')


def test_f09_t03(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't03')


def test_f09_t04(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't04')


def test_f09_t05(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't05')


def test_f09_t06(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't06')


def test_f09_t07(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't07')


def test_f09_t10(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't10')


def test_f09_t13(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't13')


def test_f09_t11(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't11')


def test_f09_t12(rust_query_probe, tmp_path):
    run_rust_query_scenario(rust_query_probe, 't12')
    with traversal_tree(tmp_path) as (runtime, language, _, _, _, _, _):
        query_api(runtime)
        runtime.ts_query_string_value_for_id.argtypes = [C.c_void_p, C.c_uint32, C.POINTER(C.c_uint32)]
        runtime.ts_query_string_value_for_id.restype = C.c_void_p
        runtime.ts_query_string_count.argtypes = [C.c_void_p]
        runtime.ts_query_string_count.restype = C.c_uint32
        text = b'((binding) @name (#eq? @name "alpha"))'
        offset, error = C.c_uint32(), C.c_int()
        query = runtime.ts_query_new(language, text, len(text), C.byref(offset), C.byref(error))
        assert query, (offset.value, error.value)
        try:
            values = []
            for index in range(runtime.ts_query_string_count(query)):
                length = C.c_uint32()
                pointer = runtime.ts_query_string_value_for_id(query, index, C.byref(length))
                values.append(C.string_at(pointer, length.value))
            assert b'alpha' in values
        finally:
            runtime.ts_query_delete(query)


def test_f09_t14(rust_query_probe):
    run_rust_query_scenario(rust_query_probe, 't14')
