# feature: F12
"""Release planning fixtures; target expectations are supplied by each test."""
import json
from _helpers import fixture_commit, fixture_tag, snapshot
from F01_helpers import policy_repo, policy_success


def planning_repo(path, *, base='2.4.7', package=False, config='', hooks=False):
    if hooks:
        # Both phases leave fixture-owned evidence outside the repository.
        command = 'printf hook >> ' + str(path.resolve() / 'hooks-ran')
        config += '\npre_bump_hooks = [' + json.dumps(command) + ']\n'
        config += 'post_bump_hooks = [' + json.dumps(command) + ']\n'
        config += 'pre_package_bump_hooks = [' + json.dumps(command) + ']\n'
        config += 'post_package_bump_hooks = [' + json.dumps(command) + ']\n'
    if package:
        config += '\n[monorepo.packages.engine]\npath = "engine"\n'
        config += 'changelog_path = "ENGINE_CHANGELOG.md"\n'
    repo, env, cli = policy_repo(path, config or None)
    if package:
        fixture_commit(repo, 'chore: package foundation',
                       files={'engine/content': 'root'}, env=env)
    if base is not None:
        fixture_tag(repo, ('engine-' if package else '') + base, env=env)
    return repo, env, cli


def planning_change(repo, env, message, *, package=False):
    fixture_commit(repo, message,
                   files={('engine/content' if package else 'payload'): message}, env=env)


def planned_target(cli, expected, *args, package=False):
    selection = ('--package', 'engine') if package else ()
    result = policy_success(cli('bump', *selection, *args, '--dry-run'))
    # The dry-run stdout carrier is the full target tag, with no progress prose.
    assert result.stdout.splitlines() == [expected], result.diagnostics()
    return result


def no_release(result, *, package=False):
    policy_success(result)
    # A short status prefix; explanatory sentences and punctuation are not pinned.
    prefix = ('No conventional commits found for engine' if package
              else 'No conventional commits for your repository')
    assert result.stdout.startswith(prefix), result.diagnostics()


def unchanged_plan(repo, env, cli, expected, *args, package=False):
    before = snapshot(repo, env=env)
    planned_target(cli, expected, *args, package=package)
    assert snapshot(repo, env=env) == before
