# feature: F13
import semver
import shutil

from _helpers import read_json, write_file
from F13_helpers import (
    DEFAULT_TARGETS, TARGETS, create_project_config, declaration_versions,
    exercise_c_project, generate_project, has_esm_default_export, install_caller_grammar,
    interactive_project, project_command, release_project, require_success,
    snapshot_project, binding_tools, binding_environment, compile_binding_probe,
    exercise_python_binding, exercise_node_binding, exercise_rust_binding, exercise_go_binding,
    exercise_java_binding, exercise_zig_binding, exercise_swift_binding,
)


def test_f13_t01(tmp_path):
    project = tmp_path / 'interactive'
    project.mkdir()
    name = 'lifecycle_language'
    config = interactive_project(project, name)
    grammar = config['grammars'][0]
    assert grammar['name'] == name
    assert grammar['camelcase'] == 'LifecycleLanguage'
    assert grammar['title'] == 'Lifecycle Language'
    assert grammar['scope'] == 'source.lifecycle'
    assert set(grammar['file-types']) == {'life', 'lifec'}
    metadata = config['metadata']
    assert metadata['version'] == '3.5.8'
    assert metadata['license'] == 'MIT'
    assert metadata['description'] == 'An acceptance grammar'
    assert metadata['authors'] == [{'name': 'Ada Example', 'email': 'ada@example.org', 'url': 'https://example.org/ada'}]
    assert metadata['links'] == {'repository': 'https://example.org/lifecycle', 'funding': 'https://example.org/sponsor'}
    assert config['bindings'] == {target: target in DEFAULT_TARGETS for target in TARGETS}
    generate_project(project)
    assert read_json(project / 'src/grammar.json')['name'] == name
    install_caller_grammar(project, name)
    generate_project(project)
    exercise_c_project(project, name)


def test_f13_t02(tmp_path):
    defaults = tmp_path / 'defaults'
    defaults.mkdir()
    config = interactive_project(defaults, 'default_bindings')
    assert config['bindings'] == {target: target in DEFAULT_TARGETS for target in TARGETS}
    tools = binding_tools(tmp_path / 'toolchains')
    env = binding_environment(tools, tmp_path / 'build-cache')
    probe = compile_binding_probe(tmp_path / 'native-probe', env)
    source = tmp_path / 'source'
    name = 'binding_probe'
    create_project_config(source, name=name)
    require_success(project_command(source, 'init'))
    install_caller_grammar(source, name)
    generate_project(source)
    write_file(source / 'queries/highlights.scm', '(key) @key\n')
    entries = {
        'c': 'Makefile', 'go': 'go.mod', 'java': 'pom.xml',
        'node': 'binding.gyp', 'python': 'setup.py', 'rust': 'Cargo.toml',
        'swift': 'Package.swift', 'zig': 'build.zig',
    }
    for target in TARGETS:
        enabled = tmp_path / ('enabled-' + target)
        disabled = tmp_path / ('disabled-' + target)
        for project, targets in ((enabled, (target,)), (disabled, ())):
            create_project_config(project, name=name, targets=targets)
            shutil.copy(source / 'grammar.js', project / 'grammar.js')
            shutil.copytree(source / 'src', project / 'src')
            shutil.copytree(source / 'queries', project / 'queries')
            require_success(project_command(project, 'init'))
        # The disabled arm is anchored by successful initialization and the
        # live enabled arm below, which must build and parse through its export.
        assert not (disabled / entries[target]).exists(), target
        assert (enabled / entries[target]).is_file(), target
        assert read_json(enabled / 'quorvex.json')['bindings'][target] is True
        if target == 'c':
            exercise_c_project(enabled, name)
        elif target == 'python':
            exercise_python_binding(enabled, name, env)
        elif target == 'node':
            exercise_node_binding(enabled, name, probe, env)
        elif target == 'rust':
            exercise_rust_binding(enabled, name, probe, env)
        elif target == 'go':
            exercise_go_binding(enabled, name, probe, env)
        elif target == 'java':
            exercise_java_binding(enabled, name, probe, env)
        elif target == 'zig':
            exercise_zig_binding(enabled, name, probe, env)
        elif target == 'swift':
            exercise_swift_binding(enabled, name, probe, env, tmp_path / 'swift-dependencies')


def test_f13_t03(tmp_path):
    project = tmp_path / 'existing'
    name = 'preserved_language'
    create_project_config(project, name=name, targets=('c',))
    install_caller_grammar(project, name, commonjs=True)
    write_file(project / 'package.json', '{\n  "name": "user-package",\n  "version": "1.2.3",\n  "repository": "https://example.org/user"\n}\n')
    write_file(project / 'README.md', 'User-owned documentation.\n')
    write_file(project / '.editorconfig', 'root = true\n')
    before = snapshot_project(project)
    require_success(project_command(project, 'init'))
    for path, content in before.items():
        assert (project / path).read_bytes() == content, path
    # Prove missing support is usable, then delete it and prove init fills it
    # again while preserving every existing project file.
    generate_project(project)
    exercise_c_project(project, name)
    (project / 'Makefile').unlink()
    (project / 'bindings/c/quorvex/quorvex-preserved-language.h').unlink()
    before = snapshot_project(project)
    require_success(project_command(project, 'init'))
    for path, content in before.items():
        assert (project / path).read_bytes() == content, path
    exercise_c_project(project, name)
    require_success(project_command(project, 'init', '--update'))
    assert has_esm_default_export(project)
    generate_project(project)
    exercise_c_project(project, name)


def test_f13_t04(tmp_path):
    for index, version in enumerate(('4.13.2', '0.8.1-beta.3+build.17')):
        project = release_project(tmp_path / str(index), version)
        before = snapshot_project(project)
        result = require_success(project_command(project, 'version'))
        # One labeled stderr record, not free-text digit extraction.
        assert result.stderr.decode() == f'Current version: {version}\n'
        assert snapshot_project(project) == before


def test_f13_t05(tmp_path):
    # semver is an independent SemVer 2.0.0 implementation in the judge image.
    # Each valid replacement starts from the same plain-version declarations.
    for index, replacement in enumerate(('7.12.0-rc.2+build.81', '0.4.13')):
        assert str(semver.Version.parse(replacement)) == replacement
        project = release_project(tmp_path / f'valid-{index}')
        require_success(project_command(project, 'version', replacement))
        assert set(declaration_versions(project).values()) == {replacement}
    for index, previous in enumerate(('2.7.9-rc.1', '2.7.9+build.4')):
        project = release_project(tmp_path / f'suffixed-{index}')
        path = project / 'CMakeLists.txt'
        text = path.read_text()
        assert 'VERSION "2.7.9"' in text
        path.write_text(text.replace('VERSION "2.7.9"', f'VERSION "{previous}"'))
        before = path.read_bytes()
        require_success(project_command(project, 'version', '3.1.4'))
        versions = declaration_versions(project)
        assert versions.pop('cmake') == previous
        assert set(versions.values()) == {'3.1.4'}
        assert path.read_bytes() == before
    project = release_project(tmp_path / 'invalid')
    before = snapshot_project(project)
    for replacement in ('1.2', '01.2.3', '1.2.3-01', '1.2.3+', '1.2.3.4'):
        try:
            semver.Version.parse(replacement)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid-version vector is accepted by the independent oracle')
        result = project_command(project, 'version', replacement)
        assert result.returncode == 2, (result.stdout, result.stderr)
        assert result.stderr, result
        assert snapshot_project(project) == before


def test_f13_t06(tmp_path):
    for level, expected in (('patch', '2.7.10'), ('minor', '2.8.0'), ('major', '3.0.0')):
        project = release_project(tmp_path / level)
        require_success(project_command(project, 'version', '--bump', level))
        assert set(declaration_versions(project).values()) == {expected}
    missing = tmp_path / 'missing'
    missing.mkdir()
    result = project_command(missing, 'version', '--bump', 'patch')
    assert result.returncode == 1, (result.stdout, result.stderr)
    assert result.stderr, result
    project = release_project(tmp_path / 'unreadable')
    path = project / 'quorvex.json'
    before = snapshot_project(project)
    path.chmod(0)
    try:
        result = project_command(project, 'version', '--bump', 'patch')
        assert result.returncode == 1, (result.stdout, result.stderr)
        assert result.stderr, result
    finally:
        path.chmod(0o644)
    assert snapshot_project(project) == before
