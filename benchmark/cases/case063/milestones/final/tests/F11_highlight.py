# feature: F11
import os
import shutil

import pytest

from F01_build import CLI, FIXTURE, RELABEL_SHIM, ROOT
from _helpers import run_command


@pytest.fixture(scope='session')
def highlight_probe(tmp_path_factory):
    project = tmp_path_factory.mktemp('highlight-rust')
    shutil.copy(FIXTURE / 'F09_grammar.js', project / 'grammar.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'grammar'), str(project / 'grammar.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    shutil.copy(FIXTURE / 'F11_embedded_grammar.js', project / 'embedded.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'embedded'), str(project / 'embedded.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    shutil.copy(FIXTURE / 'F11_scope_grammar.js', project / 'scope.js')
    result = run_command(CLI, ['generate', '--output', str(project / 'scope'), str(project / 'scope.js')], product_dir=ROOT, env=os.environ, timeout=120)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    (project / 'src').mkdir()
    shutil.copy(FIXTURE / 'F11_probe.rs', project / 'src/main.rs')
    (project / 'Cargo.toml').write_text('''[package]
name = "highlight-probe"
version = "0.1.0"
edition = "2021"
[dependencies]
quorvex = { path = "/app/lib" }
quorvex-language = { path = "/app/crates/language" }
quorvex-highlight = { path = "/app/crates/highlight" }
[build-dependencies]
cc = "1"
''')
    (project / 'build.rs').write_text('''fn main() {
    cc::Build::new().include("grammar").file("grammar/parser.c").compile("traversal");
    cc::Build::new().include("embedded").file("embedded/parser.c").compile("embedded_probe");
    cc::Build::new().include("scope").file("scope/parser.c").compile("scope_probe");
    cc::Build::new().include("grammar").file("relabel.c").compile("relabel");
}''')
    (project / 'relabel.c').write_text(RELABEL_SHIM.replace('NAME', 'traversal'))
    env = dict(os.environ, CARGO_HOME='/opt/cargo', CARGO_TARGET_DIR=str(project / 'target'))
    result = run_command('cargo', ['build', '--offline', '--quiet', '--manifest-path', str(project / 'Cargo.toml')], product_dir=ROOT, env=env, timeout=1200)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return project / 'target/debug/highlight-probe', env


def run_highlight_scenario(probe, scenario):
    executable, env = probe
    result = run_command(executable, [scenario], product_dir=ROOT, env=env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_f11_t01(highlight_probe):
    run_highlight_scenario(highlight_probe, 't01')


def test_f11_t02(highlight_probe):
    run_highlight_scenario(highlight_probe, 't02')


def test_f11_t03(highlight_probe):
    run_highlight_scenario(highlight_probe, 't03')


def test_f11_t04(highlight_probe):
    run_highlight_scenario(highlight_probe, 't04')


def test_f11_t05(highlight_probe):
    run_highlight_scenario(highlight_probe, 't05')


def test_f11_t06(highlight_probe):
    run_highlight_scenario(highlight_probe, 't06')


def test_f11_t07(highlight_probe):
    run_highlight_scenario(highlight_probe, 't07')


def test_f11_t08(highlight_probe):
    run_highlight_scenario(highlight_probe, 't08')


def test_f11_t11(highlight_probe):
    run_highlight_scenario(highlight_probe, 't11')


def test_f11_t12(highlight_probe):
    run_highlight_scenario(highlight_probe, 't12')
    run_highlight_scenario(highlight_probe, 't03')
