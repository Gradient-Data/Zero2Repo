# feature: F13
"""Observe expressions only after binding through real release hooks."""
import json
import shlex
from _helpers import hook_program, write_file, fixture_commit, fixture_tag
from F01_helpers import policy_repo
from F12_helpers import planning_repo, planning_change


def hook_observer(path):
    path.mkdir(parents=True, exist_ok=True)
    record = write_file(path / 'effects.jsonl', '')
    program = hook_program(path / 'observe', record=record)
    def command(*values):
        return shlex.join([str(program), *values])
    def read():
        return [json.loads(line) for line in record.read_text().splitlines()]
    return command, read


def hook_lists(**lists):
    return ''.join(key + ' = ' + json.dumps(value) + '\n' for key, value in lists.items())


def hook_release(path, config, *, base='2.4.7', prefix=''):
    repo, env, cli = planning_repo(path, base=None,
                                  config='tag_prefix = ' + json.dumps(prefix) + '\n' + config)
    if base is not None:
        fixture_tag(repo, prefix + base, env=env)
    planning_change(repo, env, 'feat: release work')
    return repo, env, cli


def package_hook_release(path, config='', *, packages=None, base='2.4.7', prefix=''):
    packages = packages or {'engine': ''}
    text = 'tag_prefix = ' + json.dumps(prefix) + '\n' + config
    for name, extra in packages.items():
        text += f'\n[monorepo.packages.{name}]\npath = "{name}"\n' + extra
    repo, env, cli = policy_repo(path, text)
    fixture_commit(repo, 'chore: package foundations',
                   files={name + '/content': 'foundation' for name in packages}, env=env)
    fixture_tag(repo, prefix + '4.0.0', env=env)
    if base is not None:
        for name in packages:
            fixture_tag(repo, name + '-' + prefix + base, env=env)
    fixture_commit(repo, 'feat: package work',
                   files={name + '/content': 'changed' for name in packages}, env=env)
    return repo, env, cli
