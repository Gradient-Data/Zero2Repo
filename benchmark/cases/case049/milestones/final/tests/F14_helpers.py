# feature: F14
"""Repository release fixtures and direct artifact observations."""
import json
import shlex
from _helpers import (fixture_commit, fixture_tag, head, refs, commit_object,
                      markdown_blocks, executable_program)
from F01_helpers import policy_repo

F14_OLD = '# Changelog\n\n- - -\n\n## 2.4.7\n\n- retained historical entry\n'


def repository_release(path, config='', *, prefix=''):
    repo, env, cli = policy_repo(path, 'tag_prefix = ' + json.dumps(prefix) + '\n' + config)
    fixture_commit(repo, 'docs: prior release notes', files={'CHANGELOG.md': F14_OLD}, env=env)
    fixture_tag(repo, prefix + '2.4.7', env=env)
    fixture_commit(repo, 'feat: deliver release capability', files={'payload': 'release input'}, env=env)
    return repo, env, cli


def release_commit(repo, env, previous, *, tag='2.5.0', committed=True):
    current = head(repo, env=env)
    assert refs(repo, env=env)['refs/tags/' + tag][0] == current
    if committed:
        obj = commit_object(repo, env=env)
        assert obj['parents'] == (previous,)
        # Conventional version header; description must carry the released version.
        header = obj['message'].decode().splitlines()[0]
        assert header.startswith('chore(version): ')
        assert tag in header.split(': ', 1)[1].split()
    else:
        assert current == previous
    return current


def release_notes(text):
    records = markdown_blocks(text)
    headings = [r['text'] for r in records if r['kind'] == 'heading']
    assert any(h.split(' - ', 1)[0] == '2.5.0' for h in headings), headings
    assert '2.4.7' in headings
    entries = [r['text'] for r in records if r['kind'] == 'entry']
    assert 'retained historical entry' in entries
    assert any('deliver release capability' in entry for entry in entries), entries


def release_probe(path, record, *, fail=False):
    """Fixture hook captures changelog and explicit Git identities before exit."""
    body = '''import json, pathlib, subprocess, sys

def git(*args):
    return subprocess.run(['git', *args], check=True, capture_output=True, text=True).stdout.strip()
data = {'notes': pathlib.Path('CHANGELOG.md').read_text(),
        'head': git('rev-parse', 'HEAD'),
        'tags': git('for-each-ref', '--format=%(refname):%(objectname)', 'refs/tags').splitlines()}
pathlib.Path('payload').write_text('hook edited payload')
'''
    body += f'pathlib.Path({str(record)!r}).write_text(json.dumps(data))\n'
    body += f'sys.exit({19 if fail else 0})\n'
    return shlex.quote(str(executable_program(path, body)))
