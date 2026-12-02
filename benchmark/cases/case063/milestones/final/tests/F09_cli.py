# feature: F09
import re

from F03_selection import config, environment, invoke, project


def test_f09_t15(tmp_path):
    env = environment(tmp_path)
    repo = project(tmp_path / 'repos/quorvex-sample', [
        {'name': 'sample', 'path': '.', 'scope': 'source.sample', 'file-types': ['sample']},
    ])
    (repo / 'grammar.js').write_text("module.exports = grammar({name:'sample', rules:{document:$ => repeat($.sample), sample:$ => /[a-z]+/}});\n")
    generated = invoke(['generate'], repo, env)
    assert generated.returncode == 0, generated.stderr.decode(errors='replace')
    cfg = config(tmp_path, repo.parent)
    source = tmp_path / 'input.sample'
    query = tmp_path / 'query.scm'
    query.write_text('(sample) @word\n')
    for value in ('alpha', 'different'):
        source.write_text(value)
        for options in ([], ['--captures']):
            result = invoke(['query', '--config-path', str(cfg), *options, str(query), str(source)], repo, env)
            assert result.returncode == 0, result.stderr.decode(errors='replace')
            lines = result.stdout.decode().splitlines()
            assert lines[0] == str(source)
            if options:
                assert len(lines) == 2
                record = re.fullmatch(r'\s*pattern:\s*(\d+), capture: (\d+) - (\S+), start: \((\d+), (\d+)\), end: \((\d+), (\d+)\), text: `([^`]*)`', lines[1])
            else:
                assert len(lines) == 3
                assert re.fullmatch(r'\s*pattern:\s*0', lines[1])
                record = re.fullmatch(r'\s*capture: (\d+) - (\S+), start: \((\d+), (\d+)\), end: \((\d+), (\d+)\), text: `([^`]*)`', lines[2])
            assert record, lines
            fields = record.groups()
            if options:
                assert fields[0] == '0'
                fields = fields[1:]
            assert fields[1:] == ('word', '0', '0', '0', str(len(value)), value)
    source.write_text('alpha\nbeta')
    query.write_text('(document) @whole\n')
    result = invoke(['query', '--config-path', str(cfg), str(query), str(source)], repo, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    lines = result.stdout.decode().splitlines()
    assert lines[0] == str(source)
    assert re.fullmatch(r'\s*pattern:\s*0', lines[1])
    assert re.fullmatch(r'\s*capture: whole, start: \(0, 0\), end: \(1, 4\)', lines[2])
    assert len(lines) == 3
    result = invoke(['query', '--captures', '--config-path', str(cfg), str(query), str(source)], repo, env)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    lines = result.stdout.decode().splitlines()
    assert lines[0] == str(source)
    assert re.fullmatch(r'\s*pattern:\s*0, capture: 0 - whole, start: \(0, 0\), end: \(1, 4\), text: `alpha', lines[1])
    assert lines[2:] == ['beta`']
    query.write_text('(unknown) @word\n')
    failure = invoke(['query', '--config-path', str(cfg), str(query), str(source)], repo, env)
    assert failure.returncode != 0
    assert failure.stderr
