# feature: F13
"""Project-management commands and direct readers for generated declarations."""
import ctypes
import json
import os
from pathlib import Path
import re
import tomllib
import tarfile

from F01_build import CLI, ROOT, Node, native_runtime, native_runtime_path
from _helpers import PtyStep, parse_json, read_json, resolve_executable, run_command, run_pty, write_file


TARGETS = ('c', 'go', 'java', 'node', 'python', 'rust', 'swift', 'zig')
DEFAULT_TARGETS = {'c', 'go', 'node', 'python', 'rust', 'swift'}


def project_command(project, *args):
    return run_command(CLI, args, product_dir=project, env=os.environ, timeout=120)


def require_success(result):
    assert result.returncode == 0, (result.argv, result.stdout, result.stderr)
    return result


def create_project_config(project, name='release_probe', version='2.7.9', targets=()):
    project.mkdir(parents=True, exist_ok=True)
    config = {
        'grammars': [{'name': name, 'camelcase': ''.join(p.title() for p in name.split('_')),
                      'scope': 'source.' + name, 'path': '.', 'file-types': [name]}],
        'metadata': {'version': version, 'license': 'MIT', 'description': 'Project lifecycle acceptance grammar',
                     'authors': [{'name': 'Grammar Author', 'email': 'author@example.org'}],
                     'links': {'repository': 'https://example.org/grammars/' + name}},
        'bindings': {target: target in targets for target in TARGETS},
    }
    write_file(project / 'quorvex.json', json.dumps(config, indent=2) + '\n')
    return config


def interactive_project(project, name):
    # Dialoguer uses stderr for its UI. Redirect it to the terminal before exec,
    # so the shared bounded PTY transport can observe field labels directly.
    launcher = 'import os,sys; os.dup2(1,2); os.execv(sys.argv[1],sys.argv[1:])'
    answers = [
        ('Parser name', name), ('CamelCase name', 'LifecycleLanguage'),
        ('Title (human-readable name)', 'Lifecycle Language'),
        ('Description', 'An acceptance grammar'),
        ('Repository URL', 'https://example.org/lifecycle'),
        ('Funding URL', 'https://example.org/sponsor'),
        ('TextMate scope', 'source.lifecycle'),
        ('File types (space-separated)', 'life lifec'), ('Version', '3.5.8'),
        ('License', 'MIT'), ('Author name', 'Ada Example'),
        ('Author email', 'ada@example.org'), ('Author URL', 'https://example.org/ada'),
        ('Package namespace', 'org.example.grammar'), ('Bindings', ''),
    ]
    steps = [PtyStep(label.encode(), (answer + '\r').encode()) for label, answer in answers]
    steps.append(PtyStep(b'Your current configuration:', b'y\r'))
    result = run_pty('python3', ['-c', launcher, str(CLI), 'init'], steps=steps,
                     product_dir=project, env=dict(os.environ, TERM='dumb', NO_COLOR='1'), timeout=45)
    require_success(result)
    return read_json(project / 'quorvex.json')


def install_caller_grammar(project, name, *, commonjs=False):
    export = 'module.exports =' if commonjs else 'export default'
    write_file(project / 'grammar.js', f'''{export} grammar({{
  name: {json.dumps(name)},
  rules: {{
    document: $ => repeat1($.pair),
    pair: $ => seq($.key, ':', $.number, ';'),
    key: $ => /[a-z]+/,
    number: $ => /[0-9]+/
  }}
}});
''')


def generate_project(project):
    require_success(project_command(project, 'generate'))


def exercise_c_project(project, name):
    require_success(run_command('make', [f'TS={CLI}', '-j2'], product_dir=project,
                                env=os.environ, timeout=120))
    dashed = name.replace('_', '-')
    consumer = project / 'header_consumer.cc'
    write_file(consumer, f'''#include <quorvex/quorvex-{dashed}.h>
extern "C" const TSLanguage *language_from_header() {{
    return quorvex_{name}();
}}
''')
    output = project / 'header_consumer.so'
    require_success(run_command('c++', ['-shared', '-fPIC', '-I', str(project / 'bindings/c'),
                                       str(consumer), str(project / f'libquorvex-{dashed}.a'),
                                       '-o', str(output)], product_dir=project, env=os.environ))
    library = ctypes.CDLL(str(output))
    library.language_from_header.restype = ctypes.c_void_p
    exercise_language_pointer(library.language_from_header())


def exercise_language_pointer(language):
    runtime = native_runtime()
    signatures = {
        'ts_parser_new': ([], ctypes.c_void_p),
        'ts_parser_set_language': ([ctypes.c_void_p, ctypes.c_void_p], ctypes.c_bool),
        'ts_parser_parse_string': ([ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32], ctypes.c_void_p),
        'ts_tree_root_node': ([ctypes.c_void_p], Node),
        'ts_node_has_error': ([Node], ctypes.c_bool),
        'ts_node_type': ([Node], ctypes.c_char_p),
        'ts_node_named_child_count': ([Node], ctypes.c_uint32),
        'ts_node_named_child': ([Node, ctypes.c_uint32], Node),
        'ts_node_start_byte': ([Node], ctypes.c_uint32),
        'ts_node_end_byte': ([Node], ctypes.c_uint32),
        'ts_tree_delete': ([ctypes.c_void_p], None),
        'ts_parser_delete': ([ctypes.c_void_p], None),
    }
    for name, (args, result) in signatures.items():
        function = getattr(runtime, name)
        function.argtypes, function.restype = args, result
    parser = runtime.ts_parser_new()
    assert parser
    try:
        assert runtime.ts_parser_set_language(parser, language)
        for source, pairs in ((b'alpha:17;', 1), (b'beta:3; gamma:42;', 2)):
            tree = runtime.ts_parser_parse_string(parser, None, source, len(source))
            assert tree
            try:
                root = runtime.ts_tree_root_node(tree)
                assert not runtime.ts_node_has_error(root)
                assert runtime.ts_node_type(root) == b'document'
                assert runtime.ts_node_named_child_count(root) == pairs
                for index in range(pairs):
                    pair = runtime.ts_node_named_child(root, index)
                    assert runtime.ts_node_type(pair) == b'pair'
                    assert runtime.ts_node_named_child_count(pair) == 2
                    for offset, kind in enumerate((b'key', b'number')):
                        child = runtime.ts_node_named_child(pair, offset)
                        assert runtime.ts_node_type(child) == kind
                        text = source[runtime.ts_node_start_byte(child):runtime.ts_node_end_byte(child)]
                        expected = ((b'alpha', b'17'),) if pairs == 1 else ((b'beta', b'3'), (b'gamma', b'42'))
                        assert text == expected[index][offset]
            finally:
                runtime.ts_tree_delete(tree)
    finally:
        runtime.ts_parser_delete(parser)


def declaration_versions(project):
    """Read explicit declaration carriers, not numbers extracted from prose."""
    cmake = (project / 'CMakeLists.txt').read_text()
    cmake_version = re.search(r'\bVERSION\s+"([^"\n]+)"', cmake)
    assert cmake_version, cmake
    zig = (project / 'build.zig.zon').read_text()
    zig_version = re.search(r'^\s*\.version\s*=\s*"([^"\n]+)"\s*,\s*$', zig, re.M)
    assert zig_version, zig
    make = (project / 'Makefile').read_text()
    make_version = re.search(r'^VERSION\s*:=\s*(\S+)\s*$', make, re.M)
    assert make_version, make
    return {
        'configuration': read_json(project / 'quorvex.json')['metadata']['version'],
        'node': read_json(project / 'package.json')['version'],
        'rust': tomllib.loads((project / 'Cargo.toml').read_text())['package']['version'],
        'python': tomllib.loads((project / 'pyproject.toml').read_text())['project']['version'],
        'make': make_version.group(1), 'cmake': cmake_version.group(1), 'zig': zig_version.group(1),
    }


def snapshot_project(project):
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob('*') if path.is_file()}


def release_project(project, version='2.7.9'):
    create_project_config(project, version=version, targets=TARGETS)
    require_success(project_command(project, 'init'))
    return project


def has_esm_default_export(project):
    """Use the environment's independent JavaScript AST parser for module syntax."""
    tsc = Path(resolve_executable('tsc', product_dir=project, env=os.environ))
    parser = tsc.parent.parent / 'lib/typescript.js'
    script = r"""
const ts = require(process.argv[1]);
const fs = require('node:fs');
const source = ts.createSourceFile('grammar.js', fs.readFileSync(process.argv[2], 'utf8'),
                                   ts.ScriptTarget.Latest, true, ts.ScriptKind.JS);
if (source.parseDiagnostics.length) throw new Error('Invalid JavaScript syntax');
console.log(JSON.stringify({esm_default: source.statements.some(
    statement => ts.isExportAssignment(statement) && !statement.isExportEquals)}));
"""
    result = require_success(run_command('node', ['-e', script, str(parser), str(project / 'grammar.js')],
                                         product_dir=project, env=os.environ))
    return parse_json(result.stdout)['esm_default']



def binding_tools(destination):
    """Unpack pinned independent toolchains; never download during acceptance."""
    assets = Path(__file__).parent / 'F13_tools'
    destination.mkdir()
    roots = {}
    for name, directory in (('go', 'go'), ('swift', 'swift-6.0.3-RELEASE-ubuntu24.04'),
                            ('zig', 'zig-x86_64-linux-0.16.0'),
                            ('jdk', 'amazon-corretto-23.0.2.7.1-linux-x64')):
        extension = 'tar.xz' if name == 'zig' else 'tar.gz'
        filename = 'F13_go_local.tar.gz' if name == 'go' else f'F13_{name}.{extension}'
        with tarfile.open(assets / filename) as archive:
            archive.extractall(destination, filter='data')
        roots[name] = destination / directory
    with tarfile.open(assets / 'F13_swift_system_libs.tar.gz') as archive:
        archive.extractall(destination, filter='data')
    roots['swift_system'] = destination / 'swift-system-libs'
    return roots


def binding_environment(tools, cache):
    cache.mkdir()
    env = dict(os.environ)
    env.update({
        'PATH': os.pathsep.join(str(tools[t] / ('usr/bin' if t == 'swift' else 'bin'))
                               for t in ('go', 'jdk', 'swift')) + os.pathsep + str(tools['zig']) + os.pathsep + env['PATH'],
        'LD_LIBRARY_PATH': str(tools['swift_system']) + os.pathsep + env.get('LD_LIBRARY_PATH', ''),
        'GOTOOLCHAIN': 'local', 'GOPROXY': 'off', 'GOSUMDB': 'off',
        'GOCACHE': str(cache / 'go'), 'GOMAXPROCS': '4', 'CARGO_HOME': '/opt/cargo',
        'CARGO_TARGET_DIR': str(cache / 'rust'),
        'ZIG_GLOBAL_CACHE_DIR': str(cache / 'zig-global'),
        'ZIG_LOCAL_CACHE_DIR': str(cache / 'zig-local'),
    })
    return env


def compile_binding_probe(directory, env):
    directory.mkdir()
    source = Path(__file__).parent / 'F13_binding_probe.c'
    output = directory / 'libF13_probe.so'
    runtime_library = native_runtime_path()
    link_name = directory / 'libquorvex.so'
    link_name.symlink_to(runtime_library)
    # The delivered library may carry a versioned ELF SONAME without an
    # installed alias outside /app. Supply that loader alias in our temporary
    # workspace, using the candidate's metadata rather than a fixed version.
    dynamic = require_success(run_command('readelf', ['--dynamic', str(runtime_library)],
                                          product_dir=directory, env=env))
    soname = re.search(rb'\(SONAME\)[^\n]*\[([^\]]+)\]', dynamic.stdout)
    if soname:
        name = os.fsdecode(soname.group(1))
        if Path(name).name == name and name != link_name.name:
            (directory / name).symlink_to(runtime_library)
    env['LD_LIBRARY_PATH'] = str(directory) + os.pathsep + env.get('LD_LIBRARY_PATH', '')
    require_success(run_command('cc', ['-shared', '-fPIC', '-I/app/lib/include', str(source),
                                      str(runtime_library), '-Wl,-rpath,' + str(directory),
                                      '-o', str(output)],
                                product_dir=directory, env=env))
    return output


def binding_run(project, argv, env, *, timeout=300):
    return require_success(run_command(argv[0], argv[1:], product_dir=project, env=env, timeout=timeout))


def exercise_python_binding(project, name, env):
    binding_run(project, ['python3', 'setup.py', 'build_ext', '--inplace'], env)
    script = """
import ctypes, importlib, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[2])
from F13_helpers import exercise_language_pointer
binding = importlib.import_module('quorvex_' + sys.argv[3])
get_pointer = ctypes.pythonapi.PyCapsule_GetPointer
get_pointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
get_pointer.restype = ctypes.c_void_p
exercise_language_pointer(get_pointer(binding.language(), b'quorvex.Language'))
"""
    binding_run(project, ['python3', '-c', script, str(Path(__file__).parent),
                          str(project / 'bindings/python'), name], env)


def exercise_node_binding(project, name, probe, env):
    with tarfile.open(Path(__file__).parent / 'F13_tools/F13_node_deps.tar.gz') as archive:
        archive.extractall(project, filter='data')
    binding_run(project, ['node', 'node_modules/node-gyp/bin/node-gyp.js', 'rebuild', '--nodedir=/opt/node'], env)
    consumer = project / 'node_consumer.cc'
    write_file(consumer, r"""#include <napi.h>
extern "C" int suite_validate_language(const void *);
Napi::Value validate(const Napi::CallbackInfo &info) {
  return Napi::Number::New(info.Env(), suite_validate_language(info[0].As<Napi::External<void>>().Data()));
}
Napi::Object initialize(Napi::Env env, Napi::Object exports) {
  exports.Set("validate", Napi::Function::New(env, validate));
  return exports;
}
NODE_API_MODULE(f13_consumer, initialize)
""")
    output = project / 'node_consumer.node'
    binding_run(project, ['c++', '-shared', '-fPIC', '-I/opt/node/include/node',
                          '-I' + str(project / 'node_modules/node-addon-api'), str(consumer), str(probe),
                          '-o', str(output)], env)
    script = r"""
import {createRequire} from 'node:module';
const require = createRequire(import.meta.url);
const binding = (await import(process.argv[1])).default;
const checker = require(process.argv[2]);
if (checker.validate(binding.language) !== 0) throw new Error('Binding parser validation failed');
"""
    binding_run(project, ['node', '--input-type=module', '-e', script,
                          str(project / 'bindings/node/index.js'), str(output)], env)


def exercise_rust_binding(project, name, probe, env):
    dashed = name.replace('_', '-')
    consumer = project / 'rust-consumer'
    write_file(consumer / 'Cargo.toml', f"""[package]
name = "f13-consumer"
version = "0.1.0"
edition = "2024"
[workspace]
[dependencies]
grammar = {{package = "quorvex-{dashed}", path = ".."}}
[patch.crates-io]
quorvex-language = {{path = "/app/crates/language"}}
""")
    write_file(consumer / 'src/main.rs', r"""
unsafe extern "C" { fn suite_validate_language(language: *const ()) -> i32; }
fn main() {
    let language = unsafe { grammar::LANGUAGE.into_raw()() };
    assert_eq!(unsafe { suite_validate_language(language) }, 0);
}
""")
    write_file(consumer / 'build.rs', f'''fn main() {{
    println!("cargo:rustc-link-search=native={probe.parent}");
    println!("cargo:rustc-link-lib=dylib=F13_probe");
    println!("cargo:rustc-link-arg=-Wl,-rpath,{probe.parent}");
}}
''')
    binding_run(consumer, ['cargo', 'run', '--offline', '--quiet'], env, timeout=600)


def exercise_go_binding(project, name, probe, env):
    consumer = project / 'go-consumer'
    write_file(consumer / 'go.mod', f'''module acceptance.example/consumer

go 1.22
require example.org/grammars/{name} v0.0.0
replace example.org/grammars/{name} => ..
''')
    write_file(consumer / 'main.go', f'''package main
/*
#cgo LDFLAGS: {probe} -Wl,-rpath,{probe.parent}
int suite_validate_language(const void *language);
*/
import "C"
import grammar "example.org/grammars/{name}/bindings/go"
func main() {{
  if C.suite_validate_language(grammar.Language()) != 0 {{ panic("Binding parser validation failed") }}
}}
''')
    binding_run(consumer, ['go', 'run', '.'], env, timeout=600)


def exercise_java_binding(project, name, probe, env):
    camelcase = ''.join(part.title() for part in name.split('_'))
    class_name = 'Quorvex' + camelcase
    package = 'io.github.quorvex.jquorvex.' + name.replace('_', '')
    source = project / ('bindings/java/main/' + package.replace('.', '/') + '/' + class_name + '.java')
    classes = project / 'java-classes'
    consumer = project / 'BindingConsumer.java'
    write_file(consumer, f'''import java.lang.foreign.*;
import {package}.{class_name};
public class BindingConsumer {{
  public static void main(String[] args) throws Throwable {{
    try (Arena arena = Arena.ofConfined()) {{
      var grammar = SymbolLookup.libraryLookup(args[0], arena);
      var language = {class_name}.language(grammar);
      var checker = SymbolLookup.libraryLookup(args[1], arena);
      var validate = Linker.nativeLinker().downcallHandle(
        checker.find("suite_validate_language").orElseThrow(),
        FunctionDescriptor.of(ValueLayout.JAVA_INT, ValueLayout.ADDRESS));
      if ((int)validate.invokeExact(language) != 0) throw new AssertionError("Binding parser validation failed");
    }}
  }}
}}
''')
    binding_run(project, ['javac', '--release', '23', '-d', str(classes), str(source), str(consumer)], env)
    # Java's public wrapper takes a symbol lookup; the native parser library is
    # compiled from the identical caller-generated source used by other targets.
    library = project / 'java-language.so'
    binding_run(project, ['cc', '-shared', '-fPIC', '-Isrc', 'src/parser.c', '-o', str(library)], env)
    binding_run(project, ['java', '--enable-native-access=ALL-UNNAMED', '-cp', str(classes),
                          'BindingConsumer', str(library), str(probe)], env)


def zon_root_members(text):
    """Tokenize ZON, retaining root member value spans, not physical lines."""
    token = re.compile(r'//[^\n]*|\s+|@?"(?:\\.|[^"\\])*"|[A-Za-z_][A-Za-z0-9_]*|[0-9][A-Za-z0-9_]*|.', re.S)
    tokens = [(m.group(), m.start(), m.end()) for m in token.finditer(text)
              if not m.group().isspace() and not m.group().startswith('//')]
    assert [t[0] for t in tokens[:2]] == ['.', '{'], text
    depth, members, i = 1, {}, 2
    while i < len(tokens):
        value = tokens[i][0]
        if value in ('{', '[', '('):
            depth += 1
        elif value in ('}', ']', ')'):
            depth -= 1
        elif depth == 1 and value == '.' and i + 3 < len(tokens) and tokens[i + 2][0] == '=':
            key = tokens[i + 1][0]
            start = i + 3
            end, nesting = start, 0
            while end < len(tokens):
                v = tokens[end][0]
                if nesting == 0 and v in (',', '}'):
                    break
                if v in ('{', '[', '('): nesting += 1
                elif v in ('}', ']', ')'): nesting -= 1
                end += 1
            assert end > start and key not in members, (key, text)
            members[key] = tokens[start:end]
            i = end - 1
        i += 1
    assert depth == 0, text
    return members


def stable_zig_fingerprint(project):
    """Supply the caller-owned valid Zig identity before the real build."""
    import zlib
    path = project / 'build.zig.zon'
    text = path.read_text()
    members = zon_root_members(text)
    assert 'name' in members and 'fingerprint' in members, text
    name, fingerprint = members['name'], members['fingerprint']
    assert len(name) == 2 and name[0][0] == '.', name
    package = name[1][0]
    if package.startswith('@"'):
        package = json.loads(package[1:])
    else:
        assert re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', package), package
    assert len(fingerprint) == 1 or (len(fingerprint) == 2 and fingerprint[0][0] == '-'), fingerprint
    # Validate the existing integer expression, regardless of radix or separators.
    integer = ''.join(token[0] for token in fingerprint).replace('_', '')
    magnitude = integer.removeprefix('-')
    int(integer, 0 if magnitude.lower().startswith(('0x', '0o', '0b')) else 10)
    expected = (zlib.crc32(package.encode()) << 32) | 1
    start, end = fingerprint[0][1], fingerprint[-1][2]
    text = text[:start] + hex(expected) + text[end:]
    path.write_text(text)
    actual = zon_root_members(path.read_text())['fingerprint']
    assert len(actual) == 1 and int(actual[0][0], 0) == expected


def exercise_zig_binding(project, name, probe, env):
    stable_zig_fingerprint(project)
    binding_run(project, ['zig', 'build', '-j4', '-Doptimize=ReleaseFast'], env, timeout=600)
    consumer = project / 'zig_consumer.zig'
    write_file(consumer, r"""
const grammar = @import("grammar");
extern fn suite_validate_language(language: *const anyopaque) c_int;
pub fn main() void {
    if (suite_validate_language(grammar.language()) != 0) @panic("Binding parser validation failed");
}
""")
    output = project / 'zig-consumer'
    binding_run(project, ['zig', 'build-exe', '-lc', '--dep', 'grammar', '-Mroot=' + str(consumer),
                          '-Mgrammar=' + str(project / 'bindings/zig/root.zig'),
                          '-L' + str(project / 'zig-out/lib'), '-lquorvex-' + name,
                          str(probe), '-rpath', str(project / 'zig-out/lib'),
                          '-rpath', str(probe.parent), '-femit-bin=' + str(output)], env, timeout=600)
    binding_run(project, [str(output)], env)


def exercise_swift_binding(project, name, probe, env, dependencies):
    """Build a consumer with SwiftPM's documented root dependency overrides."""
    assets = Path(__file__).parent / 'F13_tools'
    with tarfile.open(assets / 'F13_swift_tree_sitter.tar.gz') as archive:
        archive.extractall(dependencies, filter='data')
    swift_dependency = dependencies / 'swift-tree-sitter'
    (dependencies / 'swift-tree-sitter-0.10.0').rename(swift_dependency)
    # The upstream archive omits its Git submodule. Supply the real, pinned
    # submodule sources rather than synthesizing a dependency package.
    with tarfile.open(assets / 'F13_swift_submodule.tar.gz') as archive:
        archive.extractall(dependencies, filter='data')
    submodule = dependencies / 'tree-sitter-swift-eda05af7ac41adb4eb19c346883c0fa32fe3bdd8'
    target = swift_dependency / 'tree-sitter-swift'
    if target.exists():
        target.rmdir()
    target.symlink_to(submodule, target_is_directory=True)
    # The independent SwiftTreeSitter dependency imports the TreeSitter module.
    # Override its C alias locally too: the environment's alias requires an
    # installed runtime/header. This alias exposes only the candidate C API.
    runtime = dependencies / 'tree-sitter'
    runtime_library = probe.parent / 'libquorvex.so'
    write_file(runtime / 'Package.swift', '''// swift-tools-version:5.9
import PackageDescription
let package = Package(name: "TreeSitter", products: [.library(name: "TreeSitter", targets: ["TreeSitter"])],
  targets: [.target(name: "TreeSitter", path: "runtime", publicHeadersPath: "include",
                    cSettings: [.unsafeFlags(["-I/usr/local/include"])],
                    linkerSettings: [.unsafeFlags(["-L/usr/local/lib", "-Xlinker", "-rpath", "-Xlinker", "/usr/local/lib"]), .linkedLibrary("quorvex")])])
'''.replace('/usr/local/include', str(ROOT / 'lib/include'))
       .replace('/usr/local/lib', str(runtime_library.parent)))
    write_file(runtime / 'runtime/runtime.c', '#include <quorvex/api.h>\n')
    write_file(runtime / 'runtime/include/TreeSitter.h', '#include <quorvex/api.h>\n')
    consumer = project / 'swift-consumer'
    class_name = 'Quorvex' + ''.join(part.title() for part in name.split('_'))
    write_file(consumer / 'Package.swift', f'''// swift-tools-version:5.9
import PackageDescription
let package = Package(name: "F13Consumer", dependencies: [
  .package(path: "{project}"), .package(path: "{swift_dependency}"), .package(path: "{runtime}")
], targets: [
  .target(name: "CProbe", path: "CProbe", publicHeadersPath: "include", linkerSettings: [.unsafeFlags(["{probe}"])]),
  .executableTarget(name: "F13Consumer", dependencies: [
    .product(name: "{class_name}", package: "{project.name}"), "CProbe"])
])
''')
    write_file(consumer / 'CProbe/empty.c', '#include "probe.h"\n')
    write_file(consumer / 'CProbe/include/probe.h', 'int suite_validate_language(const void *language);\n')
    write_file(consumer / 'Sources/F13Consumer/main.swift', f'''import {class_name}
import CProbe
precondition(suite_validate_language(UnsafeRawPointer(quorvex_{name}()!)) == 0)
''')
    binding_run(consumer, ['env', 'swift', 'build', '--disable-sandbox', '--jobs', '4', '--product', 'F13Consumer'], env, timeout=600)
    binding_run(consumer, [str(consumer / '.build/debug/F13Consumer')], env)
