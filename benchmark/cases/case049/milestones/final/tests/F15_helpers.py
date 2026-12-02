# feature: F15
"""Monorepo fixtures and direct public artifact observations."""
import json
import re
import shlex
from _helpers import (fixture_commit, fixture_tag, refs, head, commit_object,
                      markdown_blocks, executable_program, write_file)
from F01_helpers import policy_repo, policy_success
from F13_helpers import hook_lists

F15_PRIOR = '# Changelog\n\n- - -\n\n## 0.1.0\n\n- historical material\n'


def coordinated_repo(path, config='', *, packages=None, resolver=None):
    packages = packages or {'alpha': '', 'beta': ''}
    text = config + '\n[monorepo]\n'
    if resolver:
        text += 'resolver = ' + json.dumps(resolver) + '\n'
    for name, extra in packages.items():
        text += (f'\n[monorepo.packages.{name}]\npath = "{name}"\n'
                 f'changelog_path = "{name}/CHANGELOG.md"\n' + extra)
    repo, env, cli = policy_repo(path, text)
    files = {'CHANGELOG.md': F15_PRIOR}
    files.update({name + '/content': 'foundation' for name in packages})
    files.update({name + '/CHANGELOG.md': F15_PRIOR for name in packages})
    fixture_commit(repo, 'chore: workspace foundation', files=files, env=env)
    fixture_tag(repo, '4.2.3', env=env)
    for name in packages:
        fixture_tag(repo, name + '-' + ('1.4.2' if name == 'alpha' else '2.1.5'), env=env)
    return repo, env, cli


def coordinated_changes(repo, env):
    fixture_commit(repo, 'feat: alpha capability', files={'alpha/content': 'new feature'}, env=env)
    fixture_commit(repo, 'fix: beta correction', files={'beta/content': 'fixed'}, env=env)


def coordinated_targets(cli, expected, *args):
    result = policy_success(cli('bump', *args, '--dry-run'))
    lines = result.stdout.splitlines()
    assert len(lines) == len(expected), result.diagnostics()
    assert set(lines) == set(expected), result.diagnostics()
    return result


def added_release_refs(repo, env, before, expected, *, previous=None, committed=True):
    after = refs(repo, env=env)
    # FP-15 fixes release tags, not auxiliary Git references used for bookkeeping.
    added_tags = {name for name in set(after) - set(before)
                  if name.startswith('refs/tags/')}
    assert added_tags == {'refs/tags/' + tag for tag in expected}, after
    assert all(after[name] == value for name, value in before.items() if name.startswith('refs/tags/'))
    current = head(repo, env=env)
    for tag in expected:
        assert after['refs/tags/' + tag][0] == current
    if previous is not None:
        if committed:
            assert commit_object(repo, env=env)['parents'] == (previous,)
        else:
            assert current == previous
    return current


def package_notes(repo, package, version, description):
    text = (repo / package / 'CHANGELOG.md').read_text()
    records = markdown_blocks(text)
    headings = [r['text'].split(' - ', 1)[0] for r in records if r['kind'] == 'heading']
    assert package + '-' + version in headings, headings
    entries = [r['text'] for r in records if r['kind'] == 'entry']
    assert any(description in entry for entry in entries), entries
    assert 'historical material' in entries


def phase_recorder(path):
    """Hook fixture records bound argv and hook-time Git refs, failing on probe errors."""
    path.mkdir(parents=True, exist_ok=True)
    record = write_file(path / 'events.jsonl', '')
    body = '''import json, subprocess, sys
result = subprocess.run(['git', 'for-each-ref', '--format=%(refname)', 'refs/tags'], capture_output=True, text=True, check=True)
'''
    body += f'with open({str(record)!r}, "a") as stream:\n'
    body += '    stream.write(json.dumps({"argv": sys.argv[1:], "tags": result.stdout.splitlines()}) + "\\n")\n'
    program = executable_program(path / 'observe', body)
    def command(*args):
        return shlex.join([str(program), *args])
    def read():
        return [json.loads(line) for line in record.read_text().splitlines()]
    return command, read


def phase_config(command):
    return hook_lists(pre_bump_hooks=[command('global-pre', '{{latest}}', '{{version}}')],
                      post_bump_hooks=[command('global-post', '{{latest}}', '{{version}}')],
                      pre_package_bump_hooks=[command('package-pre', '{{package}}', '{{latest}}', '{{version}}')],
                      post_package_bump_hooks=[command('package-post', '{{package}}', '{{latest}}', '{{version}}')])


def resolver_manifests(ecosystem, *, reversed_chain=False):
    """Fixture-owned local acyclic workspace: alpha -> beta -> gamma."""
    names = ('alpha', 'beta', 'gamma', 'independent')
    dependency = ({'gamma': 'beta', 'beta': 'alpha'} if reversed_chain
                  else {'alpha': 'beta', 'beta': 'gamma'})
    files = {}
    if ecosystem == 'Cargo':
        files['Cargo.toml'] = '[workspace]\nresolver = "2"\nmembers = ' + json.dumps(list(names)) + '\n'
        for name in names:
            dep = dependency.get(name)
            files[name + '/Cargo.toml'] = (f'[package]\nname="{name}"\nversion="0.1.0"\nedition="2021"\n' +
                (f'[dependencies]\n{dep} = {{path="../{dep}"}}\n' if dep else ''))
            files[name + '/src/lib.rs'] = 'pub fn available() {}\n'
        # This lockfile describes only local fixture packages; no registry is used.
        lock = 'version = 3\n'
        for name in names:
            lock += f'\n[[package]]\nname = "{name}"\nversion = "0.1.0"\n'
            dep = dependency.get(name)
            if dep:
                lock += 'dependencies = ' + json.dumps([dep]) + '\n'
        files['Cargo.lock'] = lock
    elif ecosystem == 'Npm':
        files['package.json'] = json.dumps({'name': 'workspace', 'private': True, 'workspaces': list(names)})
        for name in names:
            data = {'name': name, 'version': '0.1.0'}
            dep = dependency.get(name)
            if dep:
                kind = 'devDependencies' if name == 'beta' else 'dependencies'
                data[kind] = {dep: '*', 'outside': '*'}
            files[name + '/package.json'] = json.dumps(data)
    else:
        files['pom.xml'] = ('<project><modelVersion>4.0.0</modelVersion><groupId>fixture</groupId>'
            '<artifactId>workspace</artifactId><version>0.1.0</version><packaging>pom</packaging><modules>' +
            ''.join('<module>' + n + '</module>' for n in names) + '</modules></project>')
        for name in names:
            dep = dependency.get(name)
            dependencies = ([dep] if dep else []) + ['outside']
            files[name + '/pom.xml'] = ('<project><modelVersion>4.0.0</modelVersion><groupId>fixture</groupId>' +
                f'<artifactId>{name}</artifactId><version>0.1.0</version><dependencies>' +
                ''.join(f'<dependency><groupId>fixture</groupId><artifactId>{d}</artifactId><version>0.1.0</version></dependency>'
                        for d in dependencies) + '</dependencies></project>')
    return files


def package_updates(text, expected):
    """Read package/version associations in the newly framed Markdown release."""
    parts = text.split('\n- - -\n')
    assert len(parts) >= 3, text
    entries = []
    for record in markdown_blocks(parts[1]):
        if record['kind'] == 'entry':
            entries.append(''.join(t['content'] if t['type'] in ('text', 'code_inline')
                                   else ' ' if t['type'] in ('softbreak', 'hardbreak') else ''
                                   for t in record['inline']))
    for name, version in expected.items():
        # A full package tag or separate complete name and SemVer tokens carry
        # the same association. Trailing sentence punctuation is not version text.
        left = r'(?<![A-Za-z0-9_.+\-])'
        right = r'(?![A-Za-z0-9_+\-]|\.[A-Za-z0-9])'
        tag = left + re.escape(name + '-' + version) + right
        package = r'(?<![A-Za-z0-9_\-])' + re.escape(name) + r'(?![A-Za-z0-9_\-])'
        value = left + re.escape(version) + right
        assert any(re.search(tag, entry) or
                   (re.search(package, entry) and re.search(value, entry))
                   for entry in entries), (name, version, entries)
