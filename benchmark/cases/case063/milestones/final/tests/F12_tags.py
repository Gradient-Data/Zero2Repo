# feature: F12
import os
import shutil

import pytest

from F01_build import CLI, FIXTURE, ROOT
from _helpers import run_command


@pytest.fixture(scope='session')
def tags_probe(tmp_path_factory):
    project = tmp_path_factory.mktemp('tags-rust')
    for name, source in [('grammar', 'F09_grammar.js'), ('scope', 'F11_scope_grammar.js')]:
        result = run_command(CLI, ['generate', '--output', str(project / name), str(FIXTURE / source)], product_dir=ROOT, env=os.environ, timeout=120)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
    (project / 'src').mkdir()
    shutil.copy(FIXTURE / 'F12_probe.rs', project / 'src/main.rs')
    (project / 'Cargo.toml').write_text('''[package]
name = "tags-probe"
version = "0.1.0"
edition = "2021"
[dependencies]
quorvex = { path = "/app/lib" }
quorvex-language = { path = "/app/crates/language" }
quorvex-tags = { path = "/app/crates/tags" }
[build-dependencies]
cc = "1"
''')
    (project / 'build.rs').write_text('''fn main() {
    cc::Build::new().include("grammar").file("grammar/parser.c").compile("traversal");
    cc::Build::new().include("scope").file("scope/parser.c").compile("scope_probe");
}''')
    env = dict(os.environ, CARGO_HOME='/opt/cargo', CARGO_TARGET_DIR=str(project / 'target'))
    result = run_command('cargo', ['build', '--offline', '--quiet', '--manifest-path', str(project / 'Cargo.toml')], product_dir=ROOT, env=env, timeout=1200)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return project / 'target/debug/tags-probe', env


def run_tags_scenario(probe, scenario):
    executable, env = probe
    result = run_command(executable, [scenario], product_dir=ROOT, env=env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_f12_t01(tags_probe):
    run_tags_scenario(tags_probe, 't01')


def test_f12_t02(tags_probe):
    run_tags_scenario(tags_probe, 't02')


def test_f12_t03(tags_probe):
    run_tags_scenario(tags_probe, 't03')


def test_f12_t04(tags_probe):
    run_tags_scenario(tags_probe, 't04')


def test_f12_t05(tags_probe):
    run_tags_scenario(tags_probe, 't05')


def test_f12_t06(tags_probe):
    run_tags_scenario(tags_probe, 't06')
