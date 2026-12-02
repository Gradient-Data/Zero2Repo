# feature: F03
import json
from collections import Counter
import os
import re
from pathlib import Path
import time

from _helpers import run_command, read_json, parse_sexpression, terminal_runs, terminal_color_matches
from F01_build import CLI, ROOT, build


def invoke(args, cwd, env):
    return run_command(CLI, args, product_dir=cwd, env=env, timeout=120)


def project(base, declarations):
    base.mkdir(parents=True)
    for item in declarations:
        folder = base / item['path']
        folder.mkdir(parents=True, exist_ok=True)
        name = item['name']
        grammar = folder / 'grammar.js'
        grammar.write_text("module.exports = grammar({name: '" + name + "', rules: {document: $ => $." + name + ", " + name + ": $ => /[a-z]+/}});\n")
        result = invoke(['generate', '--output', str(folder / 'src'), str(grammar)], folder, os.environ)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
    (base / 'quorvex.json').write_text(json.dumps({'grammars': declarations, 'metadata': {'version': '1.0.0'}}))
    return base


def config(tmp_path, search):
    path = tmp_path / 'config.json'
    path.write_text(json.dumps({'parser-directories': [str(search)]}))
    return path


def environment(tmp_path):
    home = tmp_path / 'home'
    home.mkdir(exist_ok=True)
    return dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / 'config'), XDG_CACHE_HOME=str(home / 'cache'))


def parse(cwd, env, cfg, source, *options):
    return invoke(['parse', '--no-ranges', '--config-path', str(cfg), *options, str(source)], cwd, env)


def assert_tree(result, name):
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert parse_sexpression(result.stdout) == ('document', (name,))


def assert_query(cwd, env, cfg, source, name, *options):
    query = source.parent / 'selection-query.scm'
    query.write_text('(' + name + ') @selected\n')
    result = invoke(['query', '--captures', '--config-path', str(cfg), *options,
                     str(query), str(source)], cwd, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    lines = result.stdout.decode().splitlines()
    assert lines[0] == str(source)
    assert len(lines) == 2
    text = source.read_text()
    record = re.fullmatch(r'\s*pattern:\s*(\d+), capture: (\d+) - (\S+), start: \((\d+), (\d+)\), end: \((\d+), (\d+)\), text: `([^`]*)`', lines[1])
    assert record, lines[1]
    assert record.groups() == ('0', '0', 'selected', '0', '0', '0', str(len(text.encode())), text)


def test_f03_t01(tmp_path):
    env = environment(tmp_path)
    single = project(tmp_path / 'repos/quorvex-single', [
        {'name': 'solo', 'path': '.', 'scope': 'source.solo', 'file-types': ['solo', 'single']},
    ])
    multi = project(tmp_path / 'repos/quorvex-multi', [
        {'name': 'alpha', 'path': 'alpha', 'scope': 'source.alpha', 'file-types': ['aa']},
        {'name': 'beta', 'path': 'beta', 'scope': 'source.beta', 'file-types': ['bb']},
    ])
    cfg = config(tmp_path, single.parent)
    result = invoke(['dump-languages', '--config-path', str(cfg)], tmp_path, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    records = re.split(r'\n\s*\n', result.stderr.decode().strip())
    expected_labels = {'name', 'scope', 'parser', 'file_types'}
    observed = []
    for record in records:
        fields = {}
        for line in record.splitlines():
            label, separator, value = line.partition(': ')
            if label not in expected_labels:
                continue
            assert separator and label not in fields, (label, record)
            fields[label] = value
        assert fields.keys() == expected_labels, record
        observed.append((fields['name'], fields['scope'],
                         Path(fields['parser']).resolve(),
                         tuple(sorted(json.loads(fields['file_types'])))))
    # FP-03.01: every declaration and association, exactly once; order is free.
    assert Counter(observed) == Counter([
        ('solo', 'source.solo', single.resolve(), ('single', 'solo')),
        ('alpha', 'source.alpha', (multi / 'alpha').resolve(), ('aa',)),
        ('beta', 'source.beta', (multi / 'beta').resolve(), ('bb',)),
    ])


def test_f03_t02(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-pair', [
        {'name': 'alpha', 'path': 'alpha', 'scope': 'source.alpha', 'file-types': ['aa']},
        {'name': 'beta', 'path': 'beta', 'scope': 'source.beta', 'file-types': ['bb']},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'input.aa'
    source.write_text('hello')
    assert_tree(parse(tmp_path, env, cfg, source, '--scope', 'source.beta'), 'beta')
    assert_query(tmp_path, env, cfg, source, 'beta', '--scope', 'source.beta')
    library = tmp_path / 'alpha.so'
    result = build(repo / 'alpha', library)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert_tree(parse(tmp_path, env, cfg, source, '--lib-path', str(library), '--lang-name', 'alpha', '--scope', 'source.beta'), 'alpha')
    assert_query(tmp_path, env, cfg, source, 'alpha', '--lib-path', str(library), '--lang-name', 'alpha', '--scope', 'source.beta')
    failure = parse(tmp_path, env, cfg, source, '--scope', 'source.missing')
    assert failure.returncode != 0 and failure.stderr


def test_f03_t03(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-pair', [
        {'name': 'short', 'path': 'short', 'scope': 'source.short', 'file-types': ['ext']},
        {'name': 'long', 'path': 'long', 'scope': 'source.long', 'file-types': ['compound.ext']},
        {'name': 'whole', 'path': 'whole', 'scope': 'source.whole', 'file-types': ['special.compound.ext']},
    ])
    cfg = config(tmp_path, repo.parent)
    for filename, expected in [('ordinary.ext', 'short'), ('other.compound.ext', 'long'), ('special.compound.ext', 'whole')]:
        source = tmp_path / filename
        source.write_text('hello')
        assert_tree(parse(repo / 'short', env, cfg, source), expected)
        assert_query(repo / 'short', env, cfg, source, expected)


def test_f03_t04(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-pair', [
        {'name': 'plain', 'path': 'plain', 'scope': 'source.plain', 'file-types': ['mix']},
        {'name': 'brief', 'path': 'brief', 'scope': 'source.brief', 'file-types': ['mix'], 'content-regex': 'ab|abcdef'},
        {'name': 'lengthy', 'path': 'lengthy', 'scope': 'source.lengthy', 'file-types': ['mix'], 'content-regex': 'abc'},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'sample.mix'
    for content, expected in [('abcdef', 'lengthy'), ('abzzz', 'brief'), ('zzzzz', 'plain')]:
        source.write_text(content)
        assert_tree(parse(tmp_path, env, cfg, source), expected)


def test_f03_t05(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-pair', [
        {'name': 'first', 'path': 'first', 'scope': 'source.first', 'file-types': ['one']},
        {'name': 'second', 'path': 'second', 'scope': 'source.second', 'file-types': ['two'], 'first-line-regex': '^hello'},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'unknown'
    source.write_text('hello')
    assert_tree(parse(repo, env, cfg, source), 'first')
    assert_tree(parse(tmp_path, env, cfg, source), 'second')
    assert_query(repo, env, cfg, source, 'first')
    assert_query(tmp_path, env, cfg, source, 'second')
    source.write_text('other')
    failure = parse(tmp_path, env, cfg, source)
    assert failure.returncode != 0 and failure.stderr


def test_f03_t06(tmp_path):
    env = environment(tmp_path)
    result = invoke(['init-config'], tmp_path, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    generated = tmp_path / 'home/config/quorvex/config.json'
    data = read_json(generated)
    data['parser-directories'] = []
    data['theme'] = {'keyword': 'red'}
    generated.write_text(json.dumps(data))
    result = invoke(['dump-languages', '--config-path', str(generated)], tmp_path, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    repo = project(tmp_path / 'repos/quorvex-styles', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    queries = repo / 'queries'
    queries.mkdir()
    (queries / 'highlights.scm').write_text('(sample) @keyword\n')
    source = tmp_path / 'style.sample'
    source.write_text('hello')
    data['parser-directories'] = [str(repo.parent)]
    for color, short, rgb in [('red', 1, (255, 0, 0)), ('blue', 4, (0, 0, 255))]:
        data['theme'] = {'keyword': {'color': color}}
        generated.write_text(json.dumps(data))
        result = invoke(['highlight', '--config-path', str(generated), str(source)], repo, env)
        assert result.returncode == 0, result.stderr.decode(errors='replace')
        runs = terminal_runs(result.stdout.decode())
        text = ''.join(text for text, _, _ in runs)
        styled = ''.join(text for text, foreground, _ in runs
                         if terminal_color_matches(foreground, short, rgb))
        assert text == 'hello' and styled == 'hello'
    for path in (tmp_path / 'missing.json', tmp_path / 'bad.json'):
        if path.name == 'bad.json':
            path.write_text('{ invalid')
        result = invoke(['dump-languages', '--config-path', str(path)], tmp_path, env)
        assert result.returncode != 0 and result.stderr


def replace_parser(folder, node):
    grammar = folder / 'grammar.js'
    grammar.write_text("module.exports = grammar({name: 'refresh', rules: {document: $ => $." + node + ", " + node + ": $ => /[a-z]+/}});\n")
    result = invoke(['generate', '--output', str(folder / 'src'), str(grammar)], folder, os.environ)
    assert result.returncode == 0, result.stderr.decode(errors='replace')


def test_f03_t07(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-refresh', [
        {'name': 'refresh', 'path': '.', 'scope': 'source.refresh', 'file-types': ['ref']},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'sample.ref'
    source.write_text('hello')
    assert_tree(parse(tmp_path, env, cfg, source), 'refresh')
    assert_query(tmp_path, env, cfg, source, 'refresh')
    time.sleep(1.1)
    replace_parser(repo, 'changed')
    assert_query(tmp_path, env, cfg, source, 'changed')
    assert_tree(parse(tmp_path, env, cfg, source), 'changed')

    grammar = repo / 'grammar.js'
    grammar.write_text("module.exports = grammar({name:'refresh', externals: $ => [$.external], rules:{document: $ => $.external}})")
    result = invoke(['generate', '--output', str(repo / 'src'), str(grammar)], repo, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    scanner = repo / 'src/scanner.c'
    scanner.write_text('''#include "quorvex/parser.h"
#include "extra.h"
void *quorvex_refresh_external_scanner_create(void) { return NULL; }
void quorvex_refresh_external_scanner_destroy(void *p) {}
unsigned quorvex_refresh_external_scanner_serialize(void *p, char *b) { return 0; }
void quorvex_refresh_external_scanner_deserialize(void *p, const char *b, unsigned n) {}
bool quorvex_refresh_external_scanner_scan(void *p, TSLexer *l, const bool *valid) {
  if (!valid[0] || (l->lookahead != 'a' && l->lookahead != EXTRA_CHAR)) return false;
  l->advance(l, false); l->result_symbol = 0; return true;
}
''')
    extra = repo / 'src/extra.h'
    extra.write_text("#define EXTRA_CHAR 'x'\n")
    metadata = json.loads((repo / 'quorvex.json').read_text())
    metadata['grammars'][0]['external-files'] = ['src/extra.h']
    (repo / 'quorvex.json').write_text(json.dumps(metadata))
    source.write_text('a')
    assert_query(tmp_path, env, cfg, source, 'external')
    assert_tree(parse(tmp_path, env, cfg, source), 'external')
    time.sleep(1.1)
    scanner.write_text(scanner.read_text().replace("!= 'a'", "!= 'b'"))
    source.write_text('b')
    assert_query(tmp_path, env, cfg, source, 'external')
    assert_tree(parse(tmp_path, env, cfg, source), 'external')
    time.sleep(1.1)
    extra.write_text("#define EXTRA_CHAR 'c'\n")
    source.write_text('c')
    assert_query(tmp_path, env, cfg, source, 'external')
    assert_tree(parse(tmp_path, env, cfg, source), 'external')


def test_f03_t08(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-refresh', [
        {'name': 'refresh', 'path': '.', 'scope': 'source.refresh', 'file-types': ['ref']},
    ])
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'sample.ref'
    source.write_text('hello')
    assert_tree(parse(tmp_path, env, cfg, source), 'refresh')
    replace_parser(repo, 'changed')
    assert_tree(parse(tmp_path, env, cfg, source, '--rebuild'), 'changed')
    assert_query(tmp_path, env, cfg, source, 'changed', '--rebuild')
    (repo / 'src/parser.c').write_text('invalid C source\n')
    result = parse(tmp_path, env, cfg, source, '--rebuild')
    assert result.returncode != 0 and result.stderr
    query = tmp_path / 'selection-query.scm'
    result = invoke(['query', '--config-path', str(cfg), '--rebuild', str(query), str(source)], tmp_path, env)
    assert result.returncode != 0 and result.stderr
