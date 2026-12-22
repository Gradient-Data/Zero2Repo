# feature: F07
import json
import socket

import pytest

from F06_helpers import (
    assert_package_rejected, export_package_values, run_package_cli, write_package_files,
)
from F07_helpers import (
    build_registry_reader, denied_registry, dependency_versions, make_module,
    module_command, module_environment, module_metadata, module_registry,
    read_registry, release_module,
)


@pytest.fixture(scope="module")
def f07_reader(tmp_path_factory):
    return build_registry_reader(tmp_path_factory.mktemp("f07-reader") / "registry")


@pytest.fixture(scope="module")
def f07_catalog(tmp_path_factory):
    root = tmp_path_factory.mktemp("f07-catalog")
    with module_registry(root / "server") as registry:
        env = module_environment(root / "publisher-env", registry)
        # Content is supplied by the caller, then published through the product.
        for version, value in [("v1.0.0", 100), ("v1.2.0", 120),
                               ("v1.4.2", 142), ("v1.4.7", 147),
                               ("v1.6.0-rc.1", 160), ("v2.0.0", 200)]:
            major = version.split(".")[0]
            release_module(root / version, env, f"modules.test/base@{major}", version,
                           f"value: {value}", files={"sub/p.velnora": f"package sub\nvalue: {value + 1}\n"})
        for name, version in [("left", "v1.0.0"), ("right", "v1.2.0")]:
            release_module(root / name, env, f"modules.test/{name}@v0", "v0.1.0",
                           'import b "modules.test/base@v1:lib"\nvalue: b.value',
                           {"modules.test/base@v1": {"v": version}})
        release_module(root / "replacement", env, "modules.test/replacement@v1", "v1.2.0",
                       "value: 312", files={"sub/p.velnora": "package sub\nvalue: 313\n"})
        yield registry


def test_module_metadata_lifecycle(tmp_path):
    env = module_environment(tmp_path / "env", "none")
    root = write_package_files(tmp_path / "main", {
        "main.velnora": 'package app\nimport s "lifecycle.test/old/sub@v1"\nanswer: s.value + 2\n',
        "sub/p.velnora": 'package sub\nvalue: 39\n',
    })
    module_command(root, env, "init", "--language-version", "v0.17.0", "lifecycle.test/old@v1")
    metadata = module_metadata(root, env)
    assert metadata["module"] == "lifecycle.test/old@v1"
    assert metadata["language"]["version"] == "v0.17.0"
    assert export_package_values(root, env=env) == [{"answer": 41}]
    module_command(root, env, "edit", "--language-version", "v0.18.0",
                   "--require", "other.test/dep@v2.3.0")
    metadata = module_metadata(root, env)
    assert metadata["language"]["version"] == "v0.18.0"
    assert dependency_versions(metadata) == {"other.test/dep@v2": "v2.3.0"}
    module_command(root, env, "edit", "--drop-require", "other.test/dep@v2")
    assert dependency_versions(module_metadata(root, env)) == {}
    module_command(root, env, "rename", "lifecycle.test/renamed@v1")
    assert module_metadata(root, env)["module"] == "lifecycle.test/renamed@v1"
    assert export_package_values(root, env=env) == [{"answer": 41}]
    module_command(root, env, "edit", "--module", "lifecycle.test/edited@v1")
    assert module_metadata(root, env)["module"] == "lifecycle.test/edited@v1"
    for args in [("edit", "--module", "bad path"),
                 ("edit", "--language-version", "not-a-version"),
                 ("edit", "--module", "other.test/dep@v1.2"),
                 ("edit", "--language-version", "v0.7.0"),
                 ("edit", "--language-version", "v0.99.0"),
                 ("edit", "--require", "other.test/dep@v2@v1.0.0"),
                 ("edit", "--require", "other.test/dep@v2.3")]:
        unchanged = (root / "velnora.mod/module.velnora").read_bytes()
        assert_package_rejected(run_package_cli(root, "mod", *args, env=env))
        assert (root / "velnora.mod/module.velnora").read_bytes() == unchanged, args
    assert_package_rejected(run_package_cli(root, "mod", "init", "lifecycle.test/again", env=env))
    assert module_metadata(root, env)["module"] == "lifecycle.test/edited@v1"
    for index, args in enumerate((["bad path"], ["other.test/dep@v1.2"],
                                  ["--language-version", "not-a-version", "other.test/dep"],
                                  ["--language-version", "v0.7.0", "other.test/dep"],
                                  ["--language-version", "v0.99.0", "other.test/dep"])):
        bad = tmp_path / ("invalid-init-" + str(index))
        bad.mkdir()
        assert_package_rejected(run_package_cli(bad, "mod", "init", *args, env=env))
        assert not (bad / "velnora.mod/module.velnora").exists(), args


def test_dependency_graph_and_major_selection(tmp_path, f07_catalog):
    env = module_environment(tmp_path / "env", f07_catalog)
    root = make_module(tmp_path / "main", "graph.test/main@v0", '''
import (
 l "modules.test/left@v0:lib"
 r "modules.test/right@v0:lib"
 b "modules.test/base:lib"
 v2 "modules.test/base@v2:lib"
)
values: [l.value, r.value, b.value, v2.value]
''', {"modules.test/left@v0": {"v": "v0.1.0"},
      "modules.test/right@v0": {"v": "v0.1.0"},
      "modules.test/base@v1": {"v": "v1.0.0", "default": True},
      "modules.test/base@v2": {"v": "v2.0.0"}})
    module_command(root, env, "get", "modules.test/right@v0.1.0")
    module_command(root, env, "tidy")
    assert dependency_versions(module_metadata(root, env)) == {
        "modules.test/left@v0": "v0.1.0", "modules.test/right@v0": "v0.1.0",
        "modules.test/base@v1": "v1.2.0", "modules.test/base@v2": "v2.0.0",
    }
    assert export_package_values(root, env=env) == [{"values": [120, 120, 120, 200]}]
    # With both majors present an unqualified import must not guess a default.
    text = (root / "velnora.mod/module.velnora").read_text()
    metadata = module_metadata(root, env)
    for dep in metadata["deps"].values():
        dep.pop("default", None)
    (root / "velnora.mod/module.velnora").write_text(json.dumps(metadata))
    assert_package_rejected(run_package_cli(root, "export", env=env))
    (root / "velnora.mod/module.velnora").write_text(text)
    metadata["deps"] = {}
    (root / "velnora.mod/module.velnora").write_text(json.dumps(metadata))
    (root / "main.velnora").write_text('package lib\nimport b "modules.test/base:lib"\nx: b.value\n')
    assert_package_rejected(run_package_cli(root, "export", env=env))


def test_dependency_version_queries_and_downgrade(tmp_path, f07_catalog):
    env = module_environment(tmp_path / "env", f07_catalog)
    root = make_module(tmp_path / "queries", "queries.test/main@v0",
                       'import b "modules.test/base:lib"\nvalue: b.value')
    for request, identity, version, value in [
        ("@v1.0.0", "@v1", "v1.0.0", 100),
        ("@v1", "@v1", "v1.4.7", 147),
        ("@v1.4.2", "@v1", "v1.4.2", 142),
        ("@v1.4", "@v1", "v1.4.7", 147),
        ("@latest", "@v2", "v2.0.0", 200),
    ]:
        # Each query starts with identical metadata, avoiding prior-query state.
        root = make_module(root, "queries.test/main@v0",
                           'import b "modules.test/base:lib"\nvalue: b.value')
        module_command(root, env, "get", "modules.test/base" + request)
        assert dependency_versions(module_metadata(root, env)) == {"modules.test/base" + identity: version}
        assert export_package_values(root, env=env) == [{"value": value}]
    graph = make_module(tmp_path / "graph", "queries.test/graph@v0",
                        'import r "modules.test/right@v0:lib"\nvalue: r.value',
                        {"modules.test/right@v0": {"v": "v0.1.0"}})
    module_command(graph, env, "tidy")
    assert export_package_values(graph, env=env) == [{"value": 120}]
    assert_package_rejected(run_package_cli(graph, "mod", "get", "modules.test/base@v1.0.0", env=env))
    assert export_package_values(graph, env=env) == [{"value": 120}]


def test_tidy_and_check_preserve_files(tmp_path, f07_catalog):
    env = module_environment(tmp_path / "env", f07_catalog)
    root = make_module(tmp_path / "main", "tidy.test/main@v0",
                       'import b "modules.test/right@v0:lib"\nvalue: b.value',
                       {"modules.test/left@v0": {"v": "v0.1.0"}})
    path = root / "velnora.mod/module.velnora"
    before = path.read_bytes()
    assert_package_rejected(run_package_cli(root, "mod", "tidy", "--check", env=env))
    assert path.read_bytes() == before
    module_command(root, env, "tidy")
    assert dependency_versions(module_metadata(root, env)) == {
        "modules.test/right@v0": "v0.1.0", "modules.test/base@v1": "v1.2.0",
    }
    assert export_package_values(root, env=env) == [{"value": 120}]
    after = path.read_bytes()
    module_command(root, env, "tidy", "--check")
    assert path.read_bytes() == after


def test_local_replacements_and_scope(tmp_path, f07_catalog):
    env = module_environment(tmp_path / "env", f07_catalog)
    body = '''import (
 b "modules.test/base@v1:lib"
 s "modules.test/base/sub@v1"
)
values: [b.value, s.value]
'''
    root = make_module(tmp_path / "main", "replace.test/main@v0", body,
                       {"modules.test/base@v1": {"v": "v1.0.0"}})
    assert export_package_values(root, env=env) == [{"values": [100, 101]}]
    original_metadata = module_metadata(root, env)
    # An existing target requirement takes precedence over a directive version.
    module_command(root, env, "edit", "--replace", "modules.test/base@v1=modules.test/base@v1.2.0")
    assert export_package_values(root, env=env) == [{"values": [100, 101]}]
    module_command(root, env, "edit", "--replace", "modules.test/base@v1=modules.test/replacement@v1.2.0")
    assert export_package_values(root, env=env) == [{"values": [312, 313]}]
    local = make_module(root / "local", "modules.test/base@v1", "value: 919",
                        files={"sub/p.velnora": "package sub\nvalue: 920\n"})
    module_command(root, env, "edit", "--replace", "modules.test/base@v1=./local")
    assert module_metadata(root, env) == original_metadata
    original = (root / "velnora.mod/module.velnora").read_bytes()
    module_command(root, env, "tidy", "--local-only")
    assert (root / "velnora.mod/module.velnora").read_bytes() == original
    assert module_metadata(root, env, local=True)["deps"]["modules.test/base@v1"]["replaceWith"] == "./local"
    assert export_package_values(root, env=env) == [{"values": [919, 920]}]
    # Publishing a dependency's development view must not propagate its override.
    module_command(root, env, "publish", "v0.1.0")
    consumer = make_module(tmp_path / "consumer", "replace.test/consumer@v0",
                           'import d "replace.test/main@v0:lib"\nvalues: d.values',
                           {"replace.test/main@v0": {"v": "v0.1.0"}})
    fresh = module_environment(tmp_path / "consumer-env", f07_catalog)
    module_command(consumer, fresh, "tidy")
    assert export_package_values(consumer, env=fresh) == [{"values": [100, 101]}]
    # The published version is unavailable while the local directory is usable.
    # This makes --local-only observable, rather than merely accepting a flag.
    module_command(root, env, "edit", "--require", "modules.test/base@v1.9.0")
    published = (root / "velnora.mod/module.velnora").read_bytes()
    assert_package_rejected(run_package_cli(root, "mod", "tidy", env=env))
    assert (root / "velnora.mod/module.velnora").read_bytes() == published
    module_command(root, env, "tidy", "--local-only")
    assert (root / "velnora.mod/module.velnora").read_bytes() == published
    assert export_package_values(root, env=env) == [{"values": [919, 920]}]
    module_command(root, env, "edit", "--require", "modules.test/base@v1.0.0")
    module_command(root, env, "edit", "--replace", "modules.test/base@v1=./absent")
    assert_package_rejected(run_package_cli(root, "export", env=env))
    make_module(local, "incompatible.test/other@v1", "value: 919")
    module_command(root, env, "edit", "--replace", "modules.test/base@v1=./local")
    assert_package_rejected(run_package_cli(root, "export", env=env))
    module_command(root, env, "edit", "--drop-replace", "modules.test/base@v1")
    assert export_package_values(root, env=env) == [{"values": [100, 101]}]


def test_registry_routing_fetch_and_failures(tmp_path, f07_catalog, f07_reader):
    with module_registry(tmp_path / "second-registry") as second:
        route = f"{f07_catalog},modules.test={f07_catalog},modules.test/special={second}"
        env = module_environment(tmp_path / "publish-env", route)
        release_module(tmp_path / "special", env, "modules.test/special/app@v0", "v0.3.0",
                       'import r "modules.test/right@v0:lib"\nvalue: r.value + 9',
                       {"modules.test/right@v0": {"v": "v0.1.0"}})
        read_env = module_environment(tmp_path / "read-env", route)
        assert set(read_registry(f07_reader, read_env, "modules.test/special/app@v0")["versions"]) == {"v0.3.0"}
        observed = read_registry(f07_reader, read_env, "modules.test/special/app@v0", "v0.3.0")
        assert not observed["not_found"]
        assert dependency_versions(observed["metadata"])["modules.test/right@v0"] == "v0.1.0"
        # Specificity decides the route, not the order the entries are written in.
        reordered = module_environment(tmp_path / "reordered-env",
                                       f"modules.test/special={second},modules.test={f07_catalog},{f07_catalog}")
        assert not read_registry(f07_reader, reordered, "modules.test/special/app@v0", "v0.3.0")["not_found"]
        assert not read_registry(f07_reader, reordered, "modules.test/right@v0", "v0.1.0")["not_found"]
        # The less-specific route cannot see the module published to the specific one.
        default_env = module_environment(tmp_path / "default-env", f07_catalog)
        assert read_registry(f07_reader, default_env, "modules.test/special/app@v0", "v0.3.0")["not_found"]
        root = make_module(tmp_path / "consumer", "fetch.test/main@v0",
                           'import a "modules.test/special/app@v0:lib"\nvalue: a.value',
                           {"modules.test/special/app@v0": {"v": "v0.3.0"}})
        module_command(root, read_env, "tidy")
        assert export_package_values(root, env=read_env) == [{"value": 129}]
        module_command(root, read_env, "edit", "--require", "modules.test/special/app@v0.9.9")
        assert_package_rejected(run_package_cli(root, "export", env=read_env))
        module_command(root, read_env, "edit", "--require", "modules.test/special/app@v0.3.0")
        # All failure probes use fresh caches, so previously fetched data cannot mask failure.
        with socket.socket() as unavailable:
            unavailable.bind(("127.0.0.1", 0))
            address = f"127.0.0.1:{unavailable.getsockname()[1]}+insecure"
            offline = module_environment(tmp_path / "offline-env", address)
            assert_package_rejected(run_package_cli(root, "export", env=offline))
        with denied_registry() as denied:
            forbidden = module_environment(tmp_path / "denied-env", denied)
            assert_package_rejected(run_package_cli(root, "export", env=forbidden))


def test_publication_validation_preview_and_immutability(tmp_path, f07_reader):
    with module_registry(tmp_path / "registry") as registry:
        env = module_environment(tmp_path / "env", registry)
        root = make_module(tmp_path / "main", "publish.test/item@v1", "value: 73")
        module_command(root, env, "tidy")
        for version in ["broken", "v2.0.0"]:
            assert_package_rejected(run_package_cli(root, "mod", "publish", version, env=env))
            assert_package_rejected(run_package_cli(root, "mod", "publish", "--dry-run", version, env=env))
        module_command(root, env, "publish", "--dry-run", "v1.0.0")
        assert read_registry(f07_reader, env, "publish.test/item@v1", "v1.0.0")["not_found"]
        module_command(root, env, "publish", "v1.0.0")
        module_command(root, env, "publish", "v1.0.0")
        assert set(read_registry(f07_reader, env, "publish.test/item@v1")["versions"]) == {"v1.0.0"}
        (root / "main.velnora").write_text("package lib\nvalue: 88\n")
        assert_package_rejected(run_package_cli(root, "mod", "publish", "v1.0.0", env=env))
        consumer = make_module(tmp_path / "consumer", "publish.test/consumer@v0",
                               'import i "publish.test/item@v1:lib"\nvalue: i.value',
                               {"publish.test/item@v1": {"v": "v1.0.0"}})
        fresh = module_environment(tmp_path / "fresh", registry)
        module_command(consumer, fresh, "tidy")
        assert export_package_values(consumer, env=fresh) == [{"value": 73}]
        # A valid dependency is deliberately listed but unused: publication requires tidiness.
        release_module(tmp_path / "unused", env, "publish.test/unused@v0", "v0.1.0", "value: 5")
        module_command(root, env, "edit", "--require", "publish.test/unused@v0.1.0")
        assert_package_rejected(run_package_cli(root, "mod", "publish", "--dry-run", "v1.1.0", env=env))
        assert_package_rejected(run_package_cli(root, "mod", "publish", "v1.1.0", env=env))
        assert read_registry(f07_reader, env, "publish.test/item@v1", "v1.1.0")["not_found"]


def test_mirror_content_dependencies_and_failures(tmp_path, f07_catalog, f07_reader):
    with module_registry(tmp_path / "full") as full, module_registry(tmp_path / "only") as only:
        env = module_environment(tmp_path / "mirror-env", f07_catalog)
        for destination, flags in [(full, ()), (only, ("--no-deps",))]:
            module_command(tmp_path, env, "mirror", "--from", f07_catalog, "--to", destination,
                           *flags, "modules.test/right@v0.1.0")
            dest_env = module_environment(tmp_path / ("full-env" if destination == full else "only-env"), destination)
            assert set(read_registry(f07_reader, dest_env, "modules.test/right@v0")["versions"]) == {"v0.1.0"}
            assert not read_registry(f07_reader, dest_env, "modules.test/right@v0", "v0.1.0")["not_found"]
            dep = read_registry(f07_reader, dest_env, "modules.test/base@v1", "v1.2.0")
            root = make_module(tmp_path / ("full-consumer" if destination == full else "only-consumer"),
                               "mirror.test/main@v0", 'import r "modules.test/right@v0:lib"\nvalue: r.value',
                               {"modules.test/right@v0": {"v": "v0.1.0"},
                                "modules.test/base@v1": {"v": "v1.2.0"}})
            if destination == full:
                assert not dep["not_found"]
                assert set(read_registry(f07_reader, dest_env, "modules.test/base@v1")["versions"]) == {"v1.2.0"}
                assert export_package_values(root, env=dest_env) == [{"value": 120}]
            else:
                assert dep["not_found"]
                assert_package_rejected(run_package_cli(root, "export", env=dest_env))
                # Once its separately requested dependency is available, the
                # named module copied with --no-deps must contain usable code.
                module_command(tmp_path, env, "mirror", "--from", f07_catalog, "--to", only,
                               "--no-deps", "modules.test/base@v1.2.0")
                completed = module_environment(tmp_path / "completed-only-env", only)
                assert export_package_values(root, env=completed) == [{"value": 120}]
        assert_package_rejected(run_package_cli(tmp_path, "mod", "mirror", "--from", f07_catalog,
                                                "--to", full, "modules.test/absent@v0.1.0", env=env))
        with denied_registry() as denied:
            assert_package_rejected(run_package_cli(tmp_path, "mod", "mirror", "--from", f07_catalog,
                                                    "--to", denied, "modules.test/right@v0.1.0", env=env))
