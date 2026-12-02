# feature: F01
import ctypes
import os
from pathlib import Path
import shutil

from _helpers import parse_sexpression, run_command


ROOT = Path('/app')
CLI = ROOT / 'target/release/quorvex'
FIXTURE = Path(__file__).resolve().parent


def native_runtime_path():
    """Use the candidate library carried with the delivered product tree."""
    return (ROOT / 'libquorvex.so').resolve(strict=True)


def native_runtime():
    # Fresh ctypes wrappers keep each caller's signatures independent.
    return ctypes.CDLL(str(native_runtime_path()))


class Node(ctypes.Structure):
    _fields_ = [('context', ctypes.c_uint32 * 4), ('id', ctypes.c_void_p), ('tree', ctypes.c_void_p)]


def prepare_project(tmp_path, abi=None):
    project = tmp_path / 'grammar'
    project.mkdir()
    shutil.copy(FIXTURE / 'F01_external_grammar.js', project / 'grammar.js')
    args = ['generate', '--output', str(project / 'src')]
    if abi is not None:
        args.extend(['--abi', str(abi)])
    result = run_command(CLI, [*args, str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    shutil.copy(FIXTURE / 'F01_external_scanner.c', project / 'src/scanner.c')
    return project


def build(project, output):
    return run_command(CLI, ['build', '--output', str(output), str(project)], product_dir=ROOT, env=os.environ, timeout=120)


def test_f01_t01(tmp_path):
    project = prepare_project(tmp_path)
    library = tmp_path / 'language.so'
    result = build(project, library)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    runtime = native_runtime()
    language_lib = ctypes.CDLL(str(library))
    language_lib.quorvex_external_tokens.restype = ctypes.c_void_p
    runtime.ts_parser_new.restype = ctypes.c_void_p
    runtime.ts_parser_set_language.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    runtime.ts_parser_set_language.restype = ctypes.c_bool
    runtime.ts_parser_parse_string.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    runtime.ts_parser_parse_string.restype = ctypes.c_void_p
    runtime.ts_tree_root_node.argtypes = [ctypes.c_void_p]
    runtime.ts_tree_root_node.restype = Node
    runtime.ts_node_has_error.argtypes = [Node]
    runtime.ts_node_has_error.restype = ctypes.c_bool
    runtime.ts_tree_delete.argtypes = [ctypes.c_void_p]
    runtime.ts_parser_delete.argtypes = [ctypes.c_void_p]
    parser = runtime.ts_parser_new()
    assert runtime.ts_parser_set_language(parser, language_lib.quorvex_external_tokens())
    source = b'x + %(sup (external) scanner?)'
    tree = runtime.ts_parser_parse_string(parser, None, source, len(source))
    assert tree
    assert not runtime.ts_node_has_error(runtime.ts_tree_root_node(tree))
    runtime.ts_tree_delete(tree)
    runtime.ts_parser_delete(parser)
    source_path = tmp_path / 'source'
    source_path.write_bytes(source)
    result = run_command(CLI, ['parse', '--no-ranges', '--lib-path', str(library),
                               '--lang-name', 'external_tokens', str(source_path)],
                         product_dir=project, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert parse_sexpression(result.stdout) == ('expression', ('sum', ('expression', ('identifier',)), ('expression', ('string',))))


def test_f01_t02(tmp_path):
    project = prepare_project(tmp_path)
    output = tmp_path / 'language.so'
    good = build(project, output)
    assert good.returncode == 0, good.stderr.decode(errors='replace')
    parser = project / 'src/parser.c'
    scanner = project / 'src/scanner.c'
    scanner.write_text(scanner.read_text() + '\nconst TSLanguage *quorvex_external_tokens(void) { return 0; }\n')
    for source in (parser, scanner):
        compiled = run_command('cc', ['-c', '-I', str(project / 'src'), str(source),
                                      '-o', str(tmp_path / (source.stem + '.o'))],
                               product_dir=project, env=os.environ, timeout=120)
        assert compiled.returncode == 0, compiled.stderr.decode(errors='replace')
    linked = build(project, output)
    assert linked.returncode != 0 and linked.stderr
    parser.unlink()
    missing = build(project, output)
    assert missing.returncode != 0 and missing.stderr
    parser.write_text('this is not valid C\n')
    broken = build(project, output)
    assert broken.returncode != 0 and broken.stderr


def prepare_wasm(tmp_path):
    project = tmp_path / 'wasm_grammar'
    project.mkdir()
    shutil.copy(FIXTURE / 'F01_epsilon_grammar.js', project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    shutil.copy(FIXTURE / 'F01_epsilon_scanner.c', project / 'src/scanner.c')
    output = tmp_path / 'language.wasm'
    env = dict(os.environ, QUORVEX_WASI_SDK_PATH='/opt/wasi-sdk')
    result = run_command(CLI, ['build', '--wasm', '--output', str(output), str(project)], product_dir=ROOT, env=env, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return output


def test_f01_t03(tmp_path):
    module = prepare_wasm(tmp_path)
    script = """
import { Parser, Language } from '/app/lib/binding_web/web-quorvex.js';
await Parser.init();
const language = await Language.load(process.argv[1]);
const parser = new Parser();
parser.setLanguage(language);
const tree = parser.parse('hello');
if (tree.rootNode.hasError) process.exit(1);
console.log(tree.rootNode.toString());
const denied = parser.parse('bye');
if (!denied || !denied.rootNode.hasError) process.exit(2);
"""
    result = run_command('node', ['--input-type=module', '-e', script, str(module)], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert parse_sexpression(result.stdout) == ('document', ('zero_width',))


def test_f01_t04(tmp_path):
    project = prepare_project(tmp_path)
    library = tmp_path / 'language.so'
    result = build(project, library)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    source = tmp_path / 'source'
    source.write_text('alpha')
    def parse_with(path, language):
        return run_command(CLI, ['parse', '--no-ranges', '--lib-path', str(path),
                                 '--lang-name', language, str(source)],
                           product_dir=project, env=os.environ, timeout=120)

    valid = parse_with(library, 'external_tokens')
    assert valid.returncode == 0, valid.stderr.decode(errors='replace')
    assert parse_sexpression(valid.stdout) == ('expression', ('identifier',))
    invalid_library = tmp_path / 'invalid.so'
    invalid_library.write_bytes(b'not a native library')
    for path, language in [(library, 'absent_language'),
                           (tmp_path / 'missing.so', 'external_tokens'),
                           (invalid_library, 'external_tokens')]:
        rejected = parse_with(path, language)
        assert rejected.returncode != 0 and rejected.stderr

    module = prepare_wasm(tmp_path)
    invalid = tmp_path / 'invalid.wasm'
    invalid.write_bytes(b'not a wasm module')
    script = """
import { Parser, Language } from '/app/lib/binding_web/web-quorvex.js';
await Parser.init();
await Language.load(process.argv[1]);
for (const path of process.argv.slice(2)) {
  let rejected = false;
  try { await Language.load(path); } catch (error) { rejected = true; }
  if (!rejected) process.exit(1);
}
"""
    result = run_command('node', ['--input-type=module', '-e', script, str(module), str(invalid), str(tmp_path / 'missing.wasm')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_f01_t05(tmp_path):
    runtime = native_runtime()
    runtime.ts_parser_new.restype = ctypes.c_void_p
    runtime.ts_parser_set_language.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    runtime.ts_parser_set_language.restype = ctypes.c_bool
    runtime.ts_language_abi_version.argtypes = [ctypes.c_void_p]
    runtime.ts_language_abi_version.restype = ctypes.c_uint32
    runtime.ts_parser_parse_string.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    runtime.ts_parser_parse_string.restype = ctypes.c_void_p
    runtime.ts_tree_root_node.argtypes = [ctypes.c_void_p]
    runtime.ts_tree_root_node.restype = Node
    runtime.ts_node_has_error.argtypes = [Node]
    runtime.ts_node_has_error.restype = ctypes.c_bool
    runtime.ts_tree_delete.argtypes = [ctypes.c_void_p]
    runtime.ts_parser_delete.argtypes = [ctypes.c_void_p]
    for abi in (14, 15):
        folder = tmp_path / str(abi)
        folder.mkdir()
        project = prepare_project(folder, abi)
        library = folder / 'language.so'
        result = build(project, library)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        language_lib = ctypes.CDLL(str(library))
        language_lib.quorvex_external_tokens.restype = ctypes.c_void_p
        language = language_lib.quorvex_external_tokens()
        assert runtime.ts_language_abi_version(language) == abi
        parser = runtime.ts_parser_new()
        assert runtime.ts_parser_set_language(parser, language)
        tree = runtime.ts_parser_parse_string(parser, None, b'alpha', 5)
        assert tree
        assert not runtime.ts_node_has_error(runtime.ts_tree_root_node(tree))
        runtime.ts_tree_delete(tree)
        runtime.ts_parser_delete(parser)
    # The same ABI 14 language labelled with each version: 13 through 15 are
    # assignable, the versions just outside that range are refused.
    project = tmp_path / '14' / 'grammar'
    (project / 'src/relabel.c').write_text(RELABEL_SHIM.replace('NAME', 'external_tokens'))
    shim = tmp_path / 'relabel.so'
    compiled = run_command('cc', ['-shared', '-fPIC', '-I', str(project / 'src'), str(project / 'src/relabel.c'),
                                  str(project / 'src/parser.c'), str(project / 'src/scanner.c'), '-o', str(shim)],
                           product_dir=project, env=os.environ, timeout=120)
    assert compiled.returncode == 0, compiled.stderr.decode(errors='replace')
    relabel = ctypes.CDLL(str(shim))
    relabel.relabeled_language.argtypes = [ctypes.c_uint32]
    relabel.relabeled_language.restype = ctypes.c_void_p
    for abi, accepted in ((12, False), (13, True), (14, True), (15, True), (16, False)):
        language = relabel.relabeled_language(abi)
        assert runtime.ts_language_abi_version(language) == abi
        parser = runtime.ts_parser_new()
        assert runtime.ts_parser_set_language(parser, language) == accepted, abi
        runtime.ts_parser_delete(parser)


# Copies a generated language and gives the copy another parser ABI version
# (the leading member of the language object).
RELABEL_SHIM = """#include <stdlib.h>
#include <string.h>
#include "quorvex/parser.h"
const TSLanguage *quorvex_NAME(void);
const TSLanguage *relabeled_language(uint32_t abi) {
  TSLanguage *copy = malloc(sizeof(TSLanguage));
  memcpy(copy, quorvex_NAME(), sizeof(TSLanguage));
  *(uint32_t *)copy = abi;
  return copy;
}
"""


def test_f01_t07(tmp_path):
    first = prepare_wasm(tmp_path)
    project = tmp_path / 'second'
    project.mkdir()
    fixture = FIXTURE / 'F01_basic_grammar.js'
    shutil.copy(fixture, project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'src'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    second = tmp_path / 'second.wasm'
    env = dict(os.environ, QUORVEX_WASI_SDK_PATH='/opt/wasi-sdk')
    result = run_command(CLI, ['build', '--wasm', '--output', str(second), str(project)], product_dir=ROOT, env=env, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    probe = tmp_path / 'probe'
    (probe / 'src').mkdir(parents=True)
    (probe / 'Cargo.toml').write_text('''[package]
name = "language_probe"
version = "0.1.0"
edition = "2021"
[dependencies]
quorvex = { path = "/app/lib", features = ["wasm"] }
''')
    (probe / 'src/main.rs').write_text('''
use quorvex::{wasmtime, LanguageError, Parser, WasmStore};
fn main() {
    let paths: Vec<_> = std::env::args().skip(1).collect();
    let engine = wasmtime::Engine::default();
    let mut store = WasmStore::new(&engine).unwrap();
    assert!(store.load_language("absent_language", &std::fs::read(&paths[0]).unwrap()).is_err());
    let first = store.load_language("epsilon_external_tokens", &std::fs::read(&paths[0]).unwrap()).unwrap();
    let second = store.load_language("basic_cst", &std::fs::read(&paths[1]).unwrap()).unwrap();
    let mut unavailable = Parser::new();
    assert!(matches!(unavailable.set_language(&first), Err(LanguageError::Wasm)));
    let mut parser = Parser::new();
    parser.set_wasm_store(store).unwrap();
    for (language, source) in [
        (&first, "hello"),
        (&second, "answer = 42"),
        (&first, "hello"),
    ] {
        parser.set_language(language).unwrap();
        let tree = parser.parse(source, None).unwrap();
        assert!(!tree.root_node().has_error());
        print!("{}\\0", tree.root_node().to_sexp());
    }
    parser.set_language(&first).unwrap();
    let denied = parser.parse("bye", None).unwrap();
    assert!(denied.root_node().has_error());
}
''')
    env = dict(os.environ, CARGO_HOME='/opt/cargo', CARGO_TARGET_DIR=str(tmp_path / 'cargo-target'))
    result = run_command('cargo', ['run', '--offline', '--quiet', '--manifest-path', str(probe / 'Cargo.toml'), '--', str(first), str(second)], product_dir=ROOT, env=env, timeout=1200)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    records = result.stdout.split(b'\0')
    assert records[-1] == b'' and len(records) == 4
    assert [parse_sexpression(record) for record in records[:-1]] == [
        ('document', ('zero_width',)),
        ('document', ('assignment', 'name:', ('identifier',), 'value:', ('number',))),
        ('document', ('zero_width',)),
    ]
